# 索尼 A7R3A（ILCE-7RM3A）固件逆向工程与修改：完整流程设计

> 版本：v1.0 · 2026-11-20
> 性质：个人设备安全研究 / 互操作性研究的技术路线设计。本文不附带任何索尼版权固件二进制。
> 结论速览：**A7R3A 目前没有公开的一键破解固件，但它所属的 CXD90045 世代已有公开的离线解包工具链和已在同世代机型（A7M3）上验证过的 USB 服务模式通道。本文给出一套从"零"到"可复现修改"的九阶段工程流程。**

> ## ⚠ v1.1 重要修正（2026-11-21）
> 整合 `D:\The sony agent` 工作区 2026-11-04 会话的**本机实测产物**后，本文以下假设被修正：
> 1. **A7R3A 没有官方固件升级包**（索尼目录 0 条、CDN 全 404，实测确认）。阶段 1"下载 A7R3A 官方更新器"不成立，改为：**用已解包的 A7R3 v3.10 官方包当结构模板 + 从机身 dump 自己的固件**。
> 2. "更新包有密码学签名"需限定：**分区写入链实测只有 CRC32**（config.xml 全为 us_crc32sum.sh）；但 updater.img 加载层仍有未验证的真实性门槛（PMCA 称 CXD90045 updatershell 不可用）。见行动手册 Q1。
> 3. `libupdaterbody.so` 实测为 **ARM 32 位小端**（e_machine=0x28），Ghidra 用 ARMv7 LE。
> 4. CXD90045 解包密钥已公开（fwtool constants.py），离线解包**无需**在机密钥推导；q19032 的 FF03/BootROM 推导仅用于"在机 NAND 若为静态加密"的分支。
> 5. A7R3 v3.10 实测：model=0x71030013，updater PID 054C:03E2；分区表 partinf.conf（nflasha1–30，NAND ~1.3GB，nflasha2=设置 VFAT、nflasha6=Jiritsu 维修系统）。
> 6. **2026-11-21 实机实测**：A7R3A 为 **USB-C 接口**（非 Micro-USB）；MSC PID=**054C:0D99**（独立于 A7R3 白名单）；固件版本 **1.00**；PMCA v0.18 `info` 用默认驱动即可读出全部身份。详见 `a7r3a-research\baseline.json` 与实验日志。
> **执行层面请以 [A7R3A-下一步行动与固件导出手册.md](<E:\Agent\A7R3A-下一步行动与固件导出手册.md>) 为准**（含 E0–E6 行动序列与 dump SOP）。

---

## 1. 背景：2024–2026 相机固件修改浪潮

你提到的 Z8、A7M4 破解确实存在，且已工程化。先盘点可参考的公开项目（全部为社区独立研究，与厂商无关联）：

| 项目 | 机型 | 做到了什么 | 对本项目的价值 |
|---|---|---|---|
| [Erlla/sony-a7m4-custom-firmware](https://github.com/Erlla/sony-a7m4-custom-firmware) | A7M4（官方 6.02 基线） | 免 Fastboot 安装 + Fastboot 维护双路线；自定义更新签名、FL2/FL3 色彩移植、自定义 LUT/声音/画幅、副厂电池、Shell/SSH/Telnet/UART root | **工程化模板**：备份规范、补丁组织、密钥公开规范、Agent 辅助安装 |
| [DavidBuchanan314/ILCE-7M4-RE](https://github.com/DavidBuchanan314/ILCE-7M4-RE) | A7M4 | 发现 BootROM 秘密串行启动模式；RP2040 桥接 Multi 接口 UART；裸机 Fastboot payload；eMMC 全分区备份/恢复（AES-XTS 透明加解密，**无签名校验**） | **硬件级路线模板**（注意：A7M4 是 CXD90057 + eMMC，与 A7R3A 不同） |
| [OlliV/fx30_fw](https://github.com/OlliV/fx30_fw) | FX30（6.01） | 完整离线解包流水线（UFU→FDAT→tar→分区镜像）；USB 服务模式只读探测；BK4 设置容器读写；功能门控分析；像素位移/8K 可行性实验与变砖恢复记录 | **离线分析方法论 + 安全实验规范**（含失败案例教训） |
| [ma1co/Sony-PMCA-RE](https://github.com/ma1co/Sony-PMCA-RE) | 多代索尼机型 | USB 三通道：PMCA 应用安装（老机型）、updatershell（更新模式执行代码）、serviceshell（senser 服务模式 dump 固件/执行 Linux 命令） | **A7R3A 最可能可用的在机通道** |
| [ma1co/fwtool.py](https://github.com/ma1co/fwtool.py) | 多代 | 固件容器解包，**明确支持 CXD90045 世代 FDAT**（ILCE-7M3、ILCE-6600 等） | **A7R3A 离线解包的现成工具** |
| [q19032/Sony-firmware-unpacker](https://github.com/q19032/Sony-firmware-unpacker) | CXD90045 / CXD90057+58 | 公开了密钥推导方法：服务模式 FF03 命令读 BootROM 内存，Key = SHA256(A 32字节 + B 16字节 + 固定盐 32字节)；**CXD90045 的读取地址为 0xFFFF5000** | **A7R3A 解密密钥推导的直接线索** |
| [PIPA12344/NikonFirmwarePatch-04.18](https://github.com/PIPA12344/NikonFirmwarePatch-04.18) | Nikon Z8 | 实验性 H.265 Log3G10 / S-Log3 补丁（只发布源码与方法，不发布固件） | 你提到的 Z8 破解；"只发补丁配方不发固件"的发布范式 |
| [WonderLantern/nikon-fw-key-tool](https://github.com/WonderLantern/nikon-fw-key-tool) | Nikon Z8/Z9 | 恢复 legacy XOR 密钥表、解密固件镜像、重打包并修正校验和/头摘要 | 尼康路线的解包-重打包闭环参考 |
| [Hearts-Ace/sony-a7r5-custom-firmware](https://github.com/Hearts-Ace/sony-a7r5-custom-firmware) | A7R5 | 原生色彩参数、LUT 拟合 | 高像素机型色彩修改参考 |
| [YuuLuo/a7c2-camera-tools](https://github.com/YuuLuo/a7c2-camera-tools) / [QAQLeonard/a7c2-fl23-research](https://github.com/QAQLeonard/a7c2-fl23-research) | A7C2 | 免 Fastboot 安装方案；FL2/FL3 参数研究 | 免拆机路线参考 |
| [leogenot/sony-a7iv-feature-research](https://github.com/leogenot/sony-a7iv-feature-research) | A7 IV | 按产品类别解码的功能表（feature manager） | 功能门控逆向方法 |
| [DavidBuchanan314/Sony-ILCE-7M4-Linux](https://github.com/DavidBuchanan314/Sony-ILCE-7M4-Linux) | A7M4 | 平台 Linux 内核参考源码（mach-cxd900xx） | 理解索尼 CXD900xx 平台内存映射/驱动 |

另有 [Sony Alpha Rumors 报道的 A7S3 可变快门/BIG6 修改](https://www.sonyalpharumors.com/the-hacking-continues-variable-shutter-and-big6-added-on-the-sony-a7s-iii/)，以及早期奠基社区 [nex-hack](http://www.personal-view.com/faqs/sony-hack/hack-development)。

**关键判断：A7R3A 没有现成破解固件可刷，但"解包工具 + 在机通道 + 密钥推导方法"三块积木都已公开，缺的是针对 A7R3A 的适配、验证与工程整合。这正是本流程要设计的。**

---

## 2. A7R3A 平台定位（先搞清楚你在逆什么）

### 2.1 型号与固件线

- A7R3A = **ILCE-7RM3A**，2021 年发布，是 A7R3（ILCE-7RM3，2017）的屏幕/小改款版本，**型号代码独立，固件线与 ILCE-7RM3 不通用**。更新器会校验机型 ID，切勿把 A7R3 的 3.x 固件刷到 A7R3A 上（反之亦然）。
- 当前固件版本以索尼官网 ILCE-7RM3A 下载页为准（发布初期为 1.0x 线）。**逆向必须锁定一个确切版本作为基线，记录安装包 SHA-256。**

### 2.2 硬件/软件架构（依据 [OpenMemories 硬件文档](https://openmemories.readthedocs.io/hardware.html)）

| 部件 | A7R3A（推断属 CXD90045 世代） | 说明 |
|---|---|---|
| 主 SoC | **CXD90045 "Astra"（BIONZ X）**，4× ARM Cortex-A5 | 2017 年 4 月起用于 ILCE-9、ILCE-7M3、RX100M6、ILCE-6600 等；A7R3/A7R3A 属同世代 |
| 操作系统 | ARM 核上跑 **Linux + µITRON RTOS**（AV 实时系统） | 双系统：Linux 管 UI/文件/网络，RTOS 管成像实时链路 |
| DSP | 片内 SA DSP，执行 "sabin" 程序（32 位自定义指令集，16 寄存器） | 成像算法核心，逆向难度最高 |
| 前端 DFE | "Leo"（CXD900xx），内置 ARM 核，固件为 `dfe.bin`，私有 DRAM 甚至 PoP 堆叠 | 传感器与 SoC 之间 |
| 视频编码 | Beaune 系 codec（MIPS CPU，eSOL eBinder 开发；ipl 加载器 + 应用两个二进制） | CXD90045 上疑似片内/封装内 |
| 存储 | **NAND flash**（`/dev/nflasha` 分区），与 DRAM 同封装 MCP，再 PoP 堆叠在 SoC 上 | **与 A7M4 的 eMMC 不同！** 拆机读芯片极难 |
| 固件更新 | **密码学签名**（CXD90045/90057 世代均签名） | PMCA 的 updatershell 路线**明确不适用** |
| USB 身份 | MSC 海量存储（054C:0E0E 系）→ senser 服务模式（054C:0336 系） | 服务模式需 Senser 认证 + HASP token（FX30 上为 88 字节，A7R3A 待实测） |
| 调试口 | Multi 接口（配件口）内含 UART | A7M4 的 BootROM 串行启动即由此进入；CXD90045 是否有同类 BootROM 后门**待验证** |

### 2.3 与 A7M4（CXD90057 "Mira"，BIONZ XR）的关键差异

| 维度 | A7M4 / CXD90057 | A7R3A / CXD90045 | 对流程的影响 |
|---|---|---|---|
| CPU | 4× Cortex-A35（ARMv8） | 4× Cortex-A5（ARMv7） | Ghidra 反汇编架构设置不同；补丁指令集不同 |
| 存储 | eMMC，分区 AES-XTS 加密，**无签名校验**，已有全部密钥 | NAND（nflasha），加密/签名情况需实测 | A7M4 的 Fastboot 备份/恢复工具**不能直接套用** |
| BootROM | 已证实秘密串行启动模式（RP2040 桥） | 未知，需探测 | 硬件救砖路线不能假设有 |
| 更新包 | UFU 容器 + FDAT（CXD90057_k8 方案，AES-128-ECB 头 + AES-256-CBC 流） | FDAT（CXD90045 较早世代方案，fwtool.py 已支持） | 解包工具现成，但密钥推导地址不同（0xFFFF5000 vs 0xFFFFB800） |
| 在机通道 | 服务模式 + 串行启动 + Fastboot | 服务模式（同世代 A7M3 已验证可用） | **首选服务模式路线** |

> 同世代可用性证据：PMCA 社区已有大量 [A7M3（CXD90045，固件 4.01）通过 serviceshell + Zadig 驱动解锁语言限制的案例](https://github.com/ma1co/Sony-PMCA-RE/issues/308)。A7R3A 与 A7M3 同 SoC 世代，服务通道大概率可用，但**必须实测确认**（A7R3A 是 2021 年小改款，索尼可能收紧了某些通道）。

---

## 3. 总体路线图

```
阶段0 准备与红线 ──► 阶段1 固件获取与离线解包 ──► 阶段2 静态分析/攻击面测绘
                                                        │
        ┌───────────────────────────────────────────────┘
        ▼
阶段3 在机服务通道建立 ──► 阶段4 密钥推导与签名机制分析 ──► 阶段5 动态调试
        │                                                        │
        ▼                                                        ▼
阶段8 救砖预案（贯穿全程）◄── 阶段7 重打包/刷写/验证 ◄── 阶段6 分层修改（L0→L4）
        │
        ▼
阶段9 文档化与合规发布
```

原则：
1. **先离线、后在机；先只读、后写入；先 RAM、后持久化；先备份、后一切。**
2. 每一步产出可复现的"配方"（输入哈希 + 偏移 + 修改依据），而不是只留一个改好的二进制。
3. 任何写入前必须有对应层级的完整备份和已验证的回滚路径。

---

## 4. 九阶段详细流程

### 阶段 0：准备与红线（半天）

**目标**：把风险控制在可接受范围。

- [ ] 设备：仅操作本人合法持有的 A7R3A。**强烈建议用一台二手备用机身做实验**，主力机只做只读操作。
- [ ] 供电：索尼原厂满电电池（或假电池外接稳压电源）；写入全程禁止断电/拔线/拔卡。
- [ ] 主机：Windows 10/11（Zadig 驱动流程最成熟）或 Linux（libusb 原生）；Python 3.11+。
- [ ] 硬件工具（按需）：Multi 接口 breakout 线、RP2040-Zero（UART 桥）、逻辑分析仪、USB 电流表；拆机工具（仅备用机）。
- [ ] 备份策略：相机设置导出 + 存储卡数据清空另存；进入在机阶段前先做全 NAND dump（见阶段 3）。
- [ ] 法律红线（详见第 8 节）：不发布索尼固件本体；不篡改快门数用于二手交易欺诈；不冒充官方/授权服务。
- [ ] 建立实验日志：每次操作记录日期、固件基线哈希、工具版本、命令、结果、相机状态。

**出口准则**：基线固件版本与哈希锁定；备份/供电/日志就绪。

### 阶段 1：固件获取与离线解包（1–2 天，零风险）

**目标**：拿到 A7R3A 固件的完整明文镜像，全程不碰相机。

> v1.1 修正：A7R3A 无官方更新包（实测）。本阶段改为两条腿：
> **(a) 模板**：解包同平台 A7R3（ILCE-7RM3）v3.10 官方包——`D:\The sony agent\research\firmware\unpacked_a7r3\` 已有完整产物，可直接复用；
> **(b) 真身**：A7R3A 自己的固件必须从机身 dump（见行动手册 E1–E3 与 dump SOP），dump 后按本阶段方法解析。

1. ~~从索尼官网下载 A7R3A 更新器~~（不存在）。改为：复用/复核 A7R3 v3.10 包（`Update_ILCE7RM3V310.exe`，SHA-256 见旧方案附录 C），记录哈希。
2. 用 [ma1co/fwtool.py](https://github.com/ma1co/fwtool.py) 解包（其兼容性列表明确包含 CXD90045 世代 FDAT）：
   ```bash
   fwtool unpack -f Update_ILCE7RM3A_Vxxx.exe -o out/
   # 输入也接受从更新器中提取的 FirmwareData.dat，
   # 以及在相机上 dd if=/dev/nflasha of=dump.dat 得到的 dumps
   ```
3. 若 fwtool 对该版本报错，按 [OlliV/fx30_fw](https://github.com/OlliV/fx30_fw) 的方法手工分析容器：
   - 识别 `\x89UFU\r\n\x1a\n` 魔数与 DATV / PROV / UDID / FDAT 分块；
   - UDID 块列出该更新接受的索尼 USB 产品 ID（可确认 A7R3A 的机型 ID）；
   - FDAT 载荷为分块加密（参考附录 A 的 CXD90057_k8 格式；CXD90045 为较早世代方案，以 fwtool.py 源码 `fwtool/sony/` 为准）。
4. 解密后应见 `UDTRFIRM` 头，内含 firmware.tar；解 tar 得分区镜像（参照 FX30 布局，A7R3A 命名可能不同）：
   - ext4 根文件系统与 /usr（主应用二进制，FX30/A7M4 上为 `lib/appFw.so`）；
   - FAT 的 /system、/cp（协处理器固件）；
   - WBI2 引导/内核镜像；
   - `0110_backup/SYSIPSX-DSLR/<产品类>/` 设置配置文件（BK4 容器）。
5. 交叉验证：`binwalk -e`、`strings -n 6`、`file`、debugfs（ext4）/ 7z（FAT）。
6. 产出《解包报告》：容器结构图、分区表、关键文件清单、版本字符串（如 `version.txt`）、产品类别代码。

**工具**：fwtool.py、binwalk、debugfs/e2fsprogs、7-Zip、strings、Python + pycryptodomex。
**出口准则**：能列出根文件系统目录树和主应用二进制；解包结果可复现（脚本化）。
**风险**：无（纯离线）。若解包失败 → 转阶段 3 用服务通道 dump 在机固件再解。

### 阶段 2：静态分析与攻击面测绘（1–3 周）

**目标**：在 Ghidra/IDA 中建立 A7R3A 固件的"地图"，找到可修改点。

1. **主应用二进制**（appFw.so 或 A7R3A 对应物）载入 Ghidra（ARM Cortex-A5 / ARMv7，注意 Linux 用户态与 µITRON 模块区分）。
2. **字符串驱动的功能测绘**（FX30 研究验证过的方法）：
   - `STRID_FUNC_*` / `STRID_MENU_*`：UI 功能标签（FX30 共享应用中有 7000+ 条）；
   - `PRM_FEATURE_MANAGER_menu_item`、`VAL_FEATURE_MANAGER_menu_item_TYPE_MENU_ITEM_<产品类>`：按产品类别的菜单门控；
   - `PRM_HAITA_*`：功能排除/可用性属性（FX30 有 771 条）；
   - `BKID_APP_*`：设置项 ID（BK4 容器中的属性，如 0x02cfXXXX 系列）；
   - 搜索 A7R3A 的产品类别代码（参照 [leogenot/sony-a7iv-feature-research](https://github.com/leogenot/sony-a7iv-feature-research) 的产品类表：LS/YT/GL/LAX/SA/DZ/YS/GS 等）。
3. **判定"休眠功能"**：哪些功能代码完整存在但被菜单门控关闭（如像素位移、特殊画幅、Log 曲线）；哪些是其他机型的共享代码（硬件不支持，强开会崩——FX30 强开像素位移导致 bootloop 的教训）。**以 A7R3A 官方手册为"该机型实际暴露功能"的 ground truth。**
4. **更新验签链**：在更新器相关二进制/根文件系统中定位 RSA 公钥与验签调用（A7M4 路线是"替换更新公钥 + 修改公钥验证"实现自签；CXD90045 需找到对应位置）。
5. **设置容器格式**：解析 BK4 属性结构（属性 ID、长度、attr、默认值、bank 校验和算法），为 L0 层修改做准备。
6. **协处理器固件**：dfe.bin（Leo 的 ARM 核）、codec 的 ipl+app（MIPS）、sabin（SA DSP）——登记但暂不深入（难度最高，收益不确定）。
7. 产出《攻击面地图》：候选修改点清单，每项标注{位置、机制、预期效果、硬件可行性、风险等级}。

**工具**：Ghidra（免费）/IDA Pro、binwalk、sgrep/ripgrep、Python 解析脚本。
**出口准则**：至少 3 个低风险候选修改点（设置层/资源层）+ 验签机制初步结论。

### 阶段 3：在机服务通道建立（1–3 天，只读为主）

**目标**：通过 USB 进入 senser 服务模式，dump 在机固件，验证 FF03 内存读取。

1. 相机 MENU → USB 连接模式设为"海量存储器（MSC）"，连接电脑。
2. Windows：[Zadig](https://zadig.akeo.ie/) 将相机驱动替换为 libusb-win32（Options → List All Devices）。
3. 运行 [PMCA](https://github.com/ma1co/Sony-PMCA-RE)：
   ```bash
   pmca-console serviceshell
   # 工具会引导相机从 MSC(054C:0E0E系) 切换到服务模式(054C:0336系)
   # 切换后需再次用 Zadig 为新模式安装驱动（常见坑：只装了一次驱动会报
   # "only libusb drivers are supported for service mode"，见 issue #308）
   ```
   需要 Senser 认证与 HASP token 读取（FX30 参考实现：[fx30_service_probe.py](https://github.com/OlliV/fx30_fw)，只读探测）。
4. 成功后执行只读操作：
   - dump 固件：`dd if=/dev/nflasha of=/tmp/dump.dat` 分分区拉回（PMCA serviceshell 自带 dump 命令）；
   - 执行 Linux 命令：`uname -a`、`cat /proc/iomem`、`ls /dev`、`ps`（确认内核版本、内存映射、分区布局）；
   - **FF03 内存读取**：按 [q19032 的方法](https://github.com/q19032/Sony-firmware-unpacker)读 `/dev/mem` 的 **0xFFFF5000**（CXD90045 BootROM 密钥扰乱区；对照 CXD90057 为 0xFFFFB800）。
5. **全量备份**：所有 nflasha 分区 + 可访问的 BootROM 区域 + 设置容器，逐一 SHA-256，离线双副本。这是后续一切写入的回滚基础。
6. 若 serviceshell 在 A7R3A 上被拒：记录 USB 枚举/认证失败细节 → 备选路线：
   - 分析更新器与相机的更新协议（USB 抓包：Wireshark + USBPcap）；
   - Multi 接口 UART 探测（阶段 5）；
   - 对照 A7M3 成功案例排查驱动/时序问题（2021 改款可能改了认证，需对比协议差异）。

**出口准则**：拿到全 NAND 备份 + `/proc/iomem` + BootROM 关键区 dump；或形成明确的"通道被堵"证据与备选路线。
**风险**：低（只读）。注意：服务模式操作后正常重启相机；卸载 libusb 驱动恢复日常使用。

### 阶段 4：密钥推导与签名机制分析（3–7 天）

**目标**：打通"官方加密包 ⇄ 明文"双向转换，并回答"自签固件包是否可行"。

1. 用阶段 3 读到的 BootROM 数据推导 FDAT 密钥（q19032 公开公式）：
   ```
   Key = SHA256( A[32字节] + B[16字节] + 固定盐[32字节] )
   # 盐以 8b894f14 开头（CXD90057 例）；CXD90045 的盐与 A/B 来源
   # 以 fwtool.py 源码和实测为准
   # A/B 来自 FF03 读取的 BootROM 密钥扰乱表（CXD90045: 0xFFFF5000）
   ```
2. 验证：用推导密钥解密官方 FDAT，与阶段 1 fwtool 解包结果逐字节比对。一致 → 密钥链打通。
3. 分析更新验签：
   - 更新包签名算法与公钥位置（阶段 2 已初步定位）；
   - 公钥是否固化在 BootROM/受保护分区（决定"换公钥"路线可行性）；
   - 验签失败的行为（拒绝更新 vs 变砖）——**只在有完整备份的备用机上测试**。
4. 评估三条持久化写入路线的可行性并排序：
   - **R1 服务通道直写**：通过服务模式/Jiritsu 命令（FIRMUP、SET_FILE 等）直接写分区或设置容器（绕过更新验签，A7M3 语言解锁即此类）；
   - **R2 自签更新包**：替换公钥/补丁验签后走官方 SD 更新流程（A7M4 路线）；
   - **R3 引导链路线**：BootROM 串行启动（若 CXD90045 存在）+ 自制 payload（A7M4 Fastboot 路线的移植）。
5. 产出《密钥与签名报告》+ 可复现的 decrypt/encrypt 脚本。

**出口准则**：官方包可解密可重加密（校验通过）；三条写入路线有明确可行性结论。

### 阶段 5：动态调试（1–2 周，可选但强烈建议）

**目标**：获得运行时观测能力，让修改从"盲改"变成"可验证"。

1. **UART**：Multi 接口（配件口）引出 UART（A7M4 pinout 见 [ILCE-7M4-RE](https://github.com/DavidBuchanan314/ILCE-7M4-RE)，A7R3A 需实测确认引脚）；RP2040-Zero 或 USB-TTL 桥接；逻辑分析仪先嗅探波特率/启动日志。
   - 目标：Linux 内核 console、getty/shell；观察启动流程与验签时机。
   - 探测 BootROM 串行启动窗口：复位后向 RX 发送特定比特流（A7M4 的 `tools/uart_boot` 方法），**CXD90045 是否响应未知，属探索性实验**。
2. **服务模式 shell**：阶段 3 的 serviceshell 本身即可执行命令、读内存、观察进程。
3. **网络服务**：检查固件中是否残留 telnetd/adb/httpd（老 PMCA 机型有；CXD90045 需查字符串与启动脚本）。A7M4 项目的 Shell/SSH 方法（methods/09）展示了如何在修改固件中开启这些服务——A7R3A 可类比。
4. **JTAG/SWD**：拆机（仅备用机）寻找测试点；PoP 封装下难度高，作为最后手段。
5. 产出《调试通道手册》：引脚图、波特率、进入方法、可用命令。

**出口准则**：至少一条稳定的运行时观测通道（UART console 或服务 shell）。

### 阶段 6：分层修改路线（核心，2–6 周）

**按风险从低到高逐层推进，每层独立备份、独立回滚。**

| 层 | 修改对象 | 例子 | 写入方式 | 风险 | 回滚 |
|---|---|---|---|---|---|
| **L0 设置层** | BK4 设置容器属性（RAM 或持久化） | 解锁被门控的菜单项、改默认参数 | 服务通道属性写（0x603/4 写、0x603/3 保存，FX30 参考）+ bank 校验和重算 | 低–中 | 写前快照恢复；**注意 FX30 教训：RAM-only 写也可能在硬重启后被同步持久化；实验后必须冷启动（拔电池）验证** |
| **L1 资源层** | 字符串/图标/LUT/音频/菜单表 | 自定义快门声、创意外观参数、画幅选项 | 分区镜像改文件 → 服务通道写回或自签包 | 中 | 分区级备份恢复 |
| **L2 代码层** | 主应用二进制补丁 | 解除功能门控（PRM_HAITA/feature manager）、副厂电池提示、对焦参数过滤 | Ghidra 定位 → 定点字节补丁 → 重打包 | 中–高 | 分区级备份恢复；**固定地址补丁只能用于对应基线，禁止跨版本套用** |
| **L3 自签更新包** | 更新公钥/验签逻辑 + 完整固件包 | 让相机接受自己签名的 SD 更新包，实现"正常渠道"刷入 | R2 路线 | 高 | 恢复官方验签 + 官方包重刷（A7M4 项目有对应方法） |
| **L4 引导链** | BootROM 之后的启动 payload | 裸机维护环境（Fastboot 类），彻底救砖能力 | R3 路线（若存在串行启动） | 探索性 | 依赖 BootROM 本身不可写坏的特性 |

**L0 先行策略（推荐首个实机修改）**：
1. 离线解析 BK4 容器，找到目标属性（如某被门控功能的设置位）；
2. 用合成数据 + 真实配置文件做离线补丁回归测试（改 1 字节 + 校验和，其余不动）；
3. 实机：读快照 → RAM 写 → 读回比对 → 观察 UI → **不保存** → 冷启动验证是否残留 → 恢复快照；
4. 确认稳定后才考虑持久化，且持久化前再备一份。

**功能可行性纪律**（FX30 的血泪教训）：
- 共享代码里存在 ≠ 本机硬件支持（FX30 的 8K 代码完整但传感器只有 26MP，强开无意义）；
- 菜单门控 ≠ 设置位（FX30 像素位移：改了设置值但驱动模式枚举里没有该项 → bootloop）；
- 每个候选功能先回答三问：硬件支持吗？菜单注册了吗？设置链路完整吗？

### 阶段 7：重打包、刷写与验证（每次修改 1–2 天）

1. **重打包**：按阶段 4 的格式知识重建分区镜像/更新包；重算所有校验和、块头、签名（若走 R2）。
2. **刷写前检查单**：
   - [ ] 基线哈希匹配（补丁只适用于锁定的官方版本）；
   - [ ] 完整备份在手且哈希已验证；
   - [ ] 原厂满电电池/稳压供电；
   - [ ] 回滚脚本就绪并演练过（在备用机上）；
   - [ ] 救砖工具就绪（服务通道恢复脚本；若走 Fastboot 类路线则备齐刷机线+RP2040）。
3. **写入**：按选定路线（R1 服务直写 / R2 SD 更新 / R3 payload）执行；全程日志。
4. **读回校验**：写后完整读回，与预期镜像逐字节/哈希比对。**写入成功 ≠ 修改生效。**
5. **启动与功能验证矩阵**：
   - 冷启动（拔电池静置后上电）×3；
   - 拍照/录像/回放/菜单/USB/Wi-Fi 基本功能回归；
   - 目标功能专项测试；
   - 异常监测：bootloop、发热、报错弹窗、设置丢失；
   - 校准数据确认（对焦/IBIS/坏点映射未丢失）。
6. 失败 → 立即执行对应层级回滚；记录失败模式（这是最宝贵的研究数据）。

**出口准则**：修改在冷启动后稳定生效，基本功能无回归，全程可复现。

### 阶段 8：救砖预案（贯穿全程，先于一切写入建立）

按"砖的深度"分级：

| 级别 | 症状 | 恢复手段 |
|---|---|---|
| 软砖 | 设置异常/功能错乱/bootloop | 设置重置；BK4 快照恢复；拔电池冷启动（FX30 验证过的组合拳） |
| 系统砖 | Linux 起不来但更新模式/服务模式可进 | 服务通道 FIRMUP/SD 恢复更新（A7M4 项目 methods/00 思路）；分区级备份写回 |
| 引导砖 | 更新模式也进不去 | BootROM 串行启动 + 维护 payload（**若 CXD90045 存在该模式**；这是为什么阶段 5 要优先探测它） |
| 硬件级 | BootROM 无响应 | PoP NAND 编程器读写（难度极高，需拆封装）；换板。事实上不可救 → 所以只用备用机做高危实验 |

**铁律：没有对应级别的已验证恢复手段，不做该级别的写入。**

### 阶段 9：文档化与合规发布

参照 [Erlla 项目](https://github.com/Erlla/sony-a7m4-custom-firmware) 与 [NikonFirmwarePatch](https://github.com/PIPA12344/NikonFirmwarePatch-04.18) 的范式：

- 发布**补丁配方 + 工具源码 + 文档**（输入哈希、偏移、修改依据、验证记录），**不发布索尼固件本体/供体色彩数据/个人校准/机身备份**；
- 密钥管理：若公开 RSA 密钥对，明确声明"私钥已公开、签名不再能辨认发布者"，提醒使用者自行审核包内容；
- 许可证：原创代码建议 GPLv3（与社区主流一致），第三方组件按原许可；
- 免责声明：变砖/保修/维修风险、仅操作本人合法持有设备、不冒充官方、不提供有偿代刷；
- 基线管理：每个补丁绑定确切官方版本 + 文件哈希；新基线需重新验证地址映射。

---

## 5. 工具链清单

| 用途 | 工具 |
|---|---|
| 固件解包/重打包 | ma1co/fwtool.py（CXD90045 已支持）、DavidBuchanan314/fwtool.py a7iv 分支（格式参考）、binwalk |
| 加解密 | Python + pycryptodomex（AES-ECB/CBC/XTS、SHA-256） |
| 文件系统 | e2fsprogs/debugfs（ext4）、7-Zip/mtools（FAT）、SquashFS tools |
| 静态逆向 | Ghidra（ARMv7/ARMv8/MIPS）、IDA Pro、strings/sgrep |
| USB 在机通道 | Sony-PMCA-RE（pmca-console serviceshell）、pyusb/libusb、Zadig（Windows 驱动） |
| USB 抓包 | Wireshark + USBPcap |
| 硬件调试 | RP2040-Zero（UART 桥/启动桥）、USB-TTL、逻辑分析仪、Multi 接口 breakout |
| 校验与基线 | SHA-256（Get-FileHash / sha256sum）、Git（配方版本管理） |
| 参考源码 | Sony-ILCE-7M4-Linux（mach-cxd900xx 平台）、ILCE-7M4-RE（内存映射/启动） |

## 6. 风险矩阵

| 风险 | 概率 | 影响 | 缓解 |
|---|---|---|---|
| 服务通道在 A7R3A 上不可用（2021 改款收紧） | 中 | 路线受阻 | 先只读探测；备选 UART/更新协议分析；对照 A7M3 案例 |
| 强开不支持功能导致 bootloop | 中 | 软砖 | 功能三问纪律；RAM-only 先行；快照+冷启动恢复 |
| 写入中断电/拔线 | 低 | 系统砖 | 原厂电池/稳压；检查单；写入前备份 |
| 补丁跨版本套用 | 中 | 系统砖 | 哈希绑定基线；禁止"相近版本号"套用 |
| 校准数据丢失 | 低 | 成像质量永久下降 | 全分区备份含校准区；修改避开校准分区 |
| BootROM 无串行启动 → 深砖不可救 | 未知 | 硬件级损失 | 阶段 5 优先探测；高危实验只用备用机 |
| 法律/保修 | 确定 | 保修失效；分发侵权 | 只发配方不发固件；个人研究用途；见第 8 节 |

## 7. 里程碑建议

| 里程碑 | 内容 | 预估 | 风险 |
|---|---|---|---|
| M0 | 官方包离线解包成功（fwtool 或手工） | 1–2 天 | 零 |
| M1 | 静态攻击面地图 + ≥3 个候选修改点 | 1–3 周 | 零 |
| M2 | 服务模式打通 + 全 NAND 备份 + BootROM dump | 1–3 天 | 低 |
| M3 | 密钥推导验证（解密结果与 fwtool 一致） | 3–7 天 | 低 |
| M4 | 首个 L0 设置层修改实机生效并可回滚 | 1–2 周 | 低–中 |
| M5 | L2 代码层补丁（如解除一个菜单门控） | 2–4 周 | 中–高 |
| M6 | L3 自签更新包 or L4 维护 payload | 4–8 周 | 高/探索性 |

> 即使只完成 M0–M1，产出（A7R3A 固件结构文档 + 功能门控地图）对社区也已有价值；M2–M3 打通后，A7R3A 就进入了与 A7M3/A7M4 相同的"可修改"阵营。

## 8. 法律与伦理边界

- **设备权属**：仅操作本人合法持有或已获明确授权的机身。
- **研究目的**：个人学习、互操作性、安全研究。中国《计算机软件保护条例》第十七条允许为学习和研究软件内含的设计思想和原理而使用软件；但**逆向工程的合规边界（尤其涉及规避技术措施、商用分发）存在灰色地带**，商用前请咨询专业律师。参考美国 DMCA §1201 豁免讨论中"越狱/互操作"类先例的思路。
- **版权**：索尼固件、供体色彩数据、校准数据受版权/商业秘密保护——**只发布自己写的工具、补丁配方（偏移+字节）和文档，不发布索尼二进制本体**。
- **明确不做**：篡改快门数/机身序列号用于二手交易欺诈；冒充索尼官方或授权服务商收费；去除地区限制后用于违反出口管制/销售约定的商业行为。
- **保修**：刷写非官方固件几乎必然影响保修与维修，自担风险。
- **安全披露**：若发现可被他人恶意利用的漏洞（如远程代码执行），建议走负责任的披露流程，而不是直接公开武器化利用。

## 9. 参考资料

1. Erlla/sony-a7m4-custom-firmware — https://github.com/Erlla/sony-a7m4-custom-firmware
2. DavidBuchanan314/ILCE-7M4-RE — https://github.com/DavidBuchanan314/ILCE-7M4-RE
3. DavidBuchanan314/fwtool.py（a7iv 分支）— https://github.com/DavidBuchanan314/fwtool.py/tree/a7iv
4. DavidBuchanan314/Sony-ILCE-7M4-Linux — https://github.com/DavidBuchanan314/Sony-ILCE-7M4-Linux
5. OlliV/fx30_fw — https://github.com/OlliV/fx30_fw
6. ma1co/Sony-PMCA-RE — https://github.com/ma1co/Sony-PMCA-RE
7. ma1co/fwtool.py — https://github.com/ma1co/fwtool.py
8. q19032/Sony-firmware-unpacker — https://github.com/q19032/Sony-firmware-unpacker
9. OpenMemories 硬件文档（芯片世代表）— https://openmemories.readthedocs.io/hardware.html
10. OpenMemories 支持设备表 — https://openmemories.readthedocs.io/devices.html
11. PMCA issue #308（A7M3 服务模式语言解锁案例）— https://github.com/ma1co/Sony-PMCA-RE/issues/308
12. leogenot/sony-a7iv-feature-research — https://github.com/leogenot/sony-a7iv-feature-research
13. Hearts-Ace/sony-a7r5-custom-firmware — https://github.com/Hearts-Ace/sony-a7r5-custom-firmware
14. YuuLuo/a7c2-camera-tools — https://github.com/YuuLuo/a7c2-camera-tools
15. QAQLeonard/a7c2-fl23-research — https://github.com/QAQLeonard/a7c2-fl23-research
16. PIPA12344/NikonFirmwarePatch-04.18（Z8）— https://github.com/PIPA12344/NikonFirmwarePatch-04.18
17. WonderLantern/nikon-fw-key-tool（Z8/Z9）— https://github.com/WonderLantern/nikon-fw-key-tool
18. Sony Alpha Rumors：A7S3 可变快门/BIG6 — https://www.sonyalpharumors.com/the-hacking-continues-variable-shutter-and-big6-added-on-the-sony-a7s-iii/
19. Digital Camera World：A7 IV 路径穿越漏洞取得全解密固件 — https://www.digitalcameraworld.com/cameras/mirrorless-cameras/videographer-hacks-sony-a7-iv-to-add-this-feature-i-found-a-path-traversal-bug-allowing-me-to-get-the-fully-decrypted-firmware
20. nex-hack（早期索尼 hacking 社区）— http://www.personal-view.com/faqs/sony-hack/hack-development
21. Zenodo：ILCE-7SM3 更新文件可读内容与信任边界分析 — https://zenodo.org/records/23142465
22. Dyxum：索尼相机调试/诊断接口讨论 — https://www.dyxum.com/dforum/debugging-diagnostic-interface-for-sony-cameras_topic88483_post1038818.html

---

## 附录 A：UFU/FDAT 容器格式速查（以 FX30/CXD90057_k8 为例，CXD90045 为较早世代方案）

```
BODYDATA.DAT
└─ 魔数 \x89UFU\r\n\x1a\n 的分块容器
   ├─ DATV  版本信息
   ├─ PROV  供应商信息
   ├─ UDID  接受的 USB 产品 ID 列表（机型白名单）
   └─ FDAT  加密固件载荷
      · 数据按 1024 字节分块
      · 块尾 0x110 字节 trailer，其前 16 字节 = CBC IV
      · 块 0 前 512 字节：AES-128-ECB（索尼通用密钥）
      · 其余：AES-256-CBC 连续流（CXD90057_k8 密钥）
      · 每块解密后：u16 校验和 + u16 size|0x8000(末块标志) + 载荷
解密后：UDTRFIRM 头 → firmware.tar（FX30 上位于偏移 0x132200）
tar 内：0700_part_image/dev/nflashaX 分区镜像
  nflasha15 ext4 /usr（lib/appFw.so 主应用）
  nflasha7  ext4 根文件系统
  nflasha3/8 FAT /system、/cp
  nflasha5  WBI2 引导/内核
```

CXD90045（A7R3A 世代）：密钥方案较早，**fwtool.py 已内置支持**；密钥推导的 BootROM 读取地址为 **0xFFFF5000**（CXD90057 为 0xFFFFB800），公式 Key = SHA256(A32 + B16 + 盐32)。具体以 fwtool.py 源码与实机验证为准。

## 附录 B：常用命令速查

```bash
# 离线解包（零风险，先做这个）
fwtool unpack -f Update_ILCE7RM3A_Vxxx.exe -o out/
binwalk -e out/FirmwareData.dat
strings -n 6 out/.../appFw.so | grep -Ei 'STRID_|PRM_HAITA|BKID_'

# ext4 分区提取
debugfs -R "rdump / ./usr_dump" nflasha15

# 在机服务模式（先只读！）
pmca-console serviceshell
# shell 内：
uname -a; cat /proc/iomem; ls /dev
dd if=/dev/nflasha of=/tmp/nflasha_dump.dat   # 分分区备份

# 哈希基线（PowerShell）
Get-FileHash .\Update_ILCE7RM3A_Vxxx.exe -Algorithm SHA256
```

## 附录 C：术语表

| 术语 | 含义 |
|---|---|
| BIONZ X / XR | 索尼影像处理器品牌名；X = CXD90014/90045，XR = CXD90057 |
| FDAT / UFU / UDTRFIRM | 索尼固件更新容器的各层魔数/格式 |
| senser / 服务模式 | 索尼维修校准用 USB 模式（054C:0336 系），可执行命令/读内存 |
| Jiritsu / adjstctl | 服务模式命令集（SET_FILE/GET_FILE/FIRMUP/FF03 读内存等） |
| HASP | 服务模式认证 token 机制 |
| BK4 / BKID | 设置容器及其属性 ID 体系 |
| PRM_HAITA / feature manager | 按产品类别的功能可用性/菜单门控机制 |
| sabin | SA DSP 的自定义指令集程序 |
| µITRON | 日系嵌入式实时操作系统，索尼 AV 链路使用 |
| PoP / MCP | 封装堆叠/多芯片封装（DRAM+NAND 叠在 SoC 上，拆机读芯片极难） |
| Fastboot payload | A7M4 研究中自制的裸机维护引导程序（USB 备份/恢复 eMMC） |

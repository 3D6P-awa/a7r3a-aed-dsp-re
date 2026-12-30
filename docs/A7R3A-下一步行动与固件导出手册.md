# A7R3A 固件逆向：新旧方案整合评估 + 下一步行动手册（固件导出专篇）

> 版本：v1.0 · 2026-11-21
> 整合对象：
> - **旧方案**：`D:\The sony agent\索尼A7R3A固件逆向流程.md`（v1.1，2026-11-04，DeepSeek 4.1 Flash 1017 会话产物，含本机实测）
> - **新方案**：`E:\Agent\Sony-A7R3A-固件逆向工程流程设计.md`（v1.0，2026-11-20，联网调研）
> 本篇所有"实证"均指：有公开代码/文档直接支持，或本机留有可复核产物（路径见第 8 节）。

---

## 1. 旧方案评估：参考性极高，且是"实测级"的

**结论：旧方案不是纸上谈兵，它已经在你的电脑上把 A7R3 v3.10 官方包完整拆开，并留下了全部产物。** 它的价值高于我 11-20 的新方案，因为新方案是文献调研，旧方案有实测数据。两者必须合并，且以旧方案的实测事实为准。

### 1.1 旧方案已实证的事实（本机可复核）

| # | 事实 | 证据位置 |
|---|---|---|
| 1 | **A7R3A 没有官方固件升级包**：索尼中国目录 ILCE-7RM3A 固件条目 0 条（对照 7RM3 有 3 条）；CDN 上 `Update_ILCE7RM3AV100/101/110/120/200.exe` 全 404。出厂即最终固件 | 旧文档 §0/§P0.5；`research\sonycn\` 留有页面与接口 JS |
| 2 | A7R3 v3.10 官方 exe 是 Sony **PackTool 自解压器**，直接喂 fwtool 报 `Unknown exe file`；运行后释放到 `%TEMP%\SPackTool\{GUID}\Package\FirmwareData_ILCE7RM3V310.dat` | `research\firmware\Update_ILCE7RM3V310.exe`（313,011,160 B）+ 旧文档附录 C 哈希 |
| 3 | fwtool 一次解通：`crypter=CXD90045`、`model=0x71030013`、`region=0`、`version=3.10`；**updater 模式 PID `054C:03E2`**；普通模式 PID 列表 0448/047D/07C7/07C8/0BEE/0BEF/0BFE/0BFF/0C01/0C02 | `research\firmware\unpacked_a7r3\config.yaml`（今日已复核） |
| 4 | 包内是**整机 NAND 分区镜像**：nflasha3（vmlinux/initrd/av-cam/dfe_app/bonobo/ldr_drv）、nflasha5（WBI）、nflasha7（rootfs）、nflasha15（/usr）；语言包 CX62001_CN1/CN2/ALLLANG 等 13 变体；镜头固件 VX*.bin；中文字体 .ltt；**partinf.conf 分区表（nflasha1–30）** | `research\firmware\unpacked_a7r3\firmware.tar_unpacked\`（今日已复核 partinf.conf） |
| 5 | **分区写入链只校验 CRC32**：config.xml 每一步都是 `us_crc32sum.sh` + 写入脚本；`libupdaterbody.so` 的 KeyTag 全是 `*ChksumKeyTag`，无 RSA/ECDSA 符号 | `updater.img_unpacked\config\config.xml`（今日已复核全文） |
| 6 | **fwtool 第 4 代加密只实现解密**，`AesCbcCrypter.encrypt` 直接抛 `Encryption not supported` → 重打包必须自补 encrypt 方向 | `research\fwtool-src\fwtool.py-master\fwtool\sony\fdat.py:211`（今日已复核） |
| 7 | CXD90045 密钥已公开：`key_aes`（16B，ECB 头）+ `key_cxd90045`（32B，CBC 流） | `fwtool\sony\constants.py:11-14`（今日已复核） |
| 8 | 更新器存在 **SERVICE 动作模式**：`UPDATER_ACTION_MODE` = PRODUCT/LOADER_UPDATER/USER/**SERVICE**/MINOR/MSCRYPT/VERSKIP；SERVICE/USER/MINOR 模式跳过分区重建（edisx），只写 app 层 | `updater.img_unpacked\bin\us_mkfs.sh`（今日新发现） |
| 9 | **nflasha2 = VFAT 设置分区**（挂载 /setting，含 Backup.bin 校准备份，`ud_keep_backup.elf` 恢复）；**nflasha6 = Jiritsu（维修系统）分区**；nflasha16/17 = Android system/data 遗留分区 | `partinf.conf` + `keep_big_backup.sh` + `us_mkfs.sh`（今日已复核） |
| 10 | `chkfirm.sh` 只区分主/副 LSI（电源 IC 类型），**不校验型号**；型号门在 `libupdaterbody.so` 的 `setModelAndRegion` 与主机端 `IDS_ERR_STATUS_INVALID_MODEL` | `bin\chkfirm.sh`（今日已复核）+ 旧文档 §P0.5 |

### 1.2 旧方案需要修正的三处（今日复核发现）

| # | 旧方案说法 | 修正 | 证据 |
|---|---|---|---|
| 1 | `libupdaterbody.so` 是 **AArch64** | **错。是 ARM 32 位小端**（ELF EI_CLASS=1, e_machine=0x28）。Ghidra 应选 ARM v7 LE，不是 AARCH64。CXD90045 是 Cortex-A5（ARMv7），本就不可能跑 AArch64 | 今日读 ELF 头实测 |
| 2 | A7R3A 是"**Linux + eMMC**，AES-XTS 加密【假设】" | **eMMC/AES-XTS/boot0/boot1 是 CXD90057（A7M4/A7C2）的事实，被错误外推了。** A7R3/A7R3A 是 **NAND**（partinf.conf：nflasha1–30，总容量约 1.3GB），无 eMMC、无 boot0/boot1。备份对象是 nflasha 分区，不是 eMMC 分区 | partinf.conf 实证；ILCE-7M4-RE 只针对 A7M4 |
| 3 | "升级链只做 CRC32，**没有签名**" | **需限定范围**：这是 `updater.img` 内部"分区写入步骤"的事实（实证）。但 **不等于 updater.img 本身可以随便换**——PMCA 明确说 CXD90045/90057 的 updatershell 不可用、"firmware is cryptographically signed"。说明在"进入更新模式 / 加载 updater.img"这一层还有一道旧方案没验证的真实性门槛。**这是当前第一号未解问题（Q1）** | PMCA README（已抓取）vs config.xml（实证），两者不矛盾但层次不同 |

### 1.3 新方案对旧方案的补充

- **q19032 密钥推导**（FF03 读 BootROM 0xFFFF5000 + SHA256）：对 CXD90045 离线解包**不需要**（密钥已公开），但如果 dump 出的在机 NAND 是静态加密的（Q5），这套推导就是解密钥匙。
- **FX30 研究方法论**：BK4 设置容器、`PRM_HAITA_*`/feature manager 功能门控、"RAM 写也可能持久化"的教训、冷启动恢复组合拳。
- **Erlla A7M4 项目的工程规范**：哈希绑定基线、写后全量读回、密钥公开声明、只发配方不发固件。
- **A7C2 工具（QAQLeonard，旧方案已引用且本地留有源码）**：今日核实其已进化为 GUI 工具"索尼云创 A7C2 Tools"v3.0.3，**仅支持 ILCE-7CM2 fw2.01**，不能用于 A7R3A；但它的 `transport.py` 实现了完整的服务通道协议（见 §5），是写 A7R3A dump 工具的直接模板。
- **USB 2.0 口要求**（A7C2 文档实证）：部分电脑 USB3 高速链路下相机进不了服务模式——旧方案 P8 也提到，务必遵守。

---

## 2. 整合后的平台事实表（最终版）

| 项目 | 结论 | 置信度 |
|---|---|---|
| 型号 | ILCE-7RM3A（2021-04，A7R3 换屏版，**USB-C 接口**），**无官方固件包，出厂即最终版**；实测固件 **1.00**，机身序列号 05082383，产品代码 0032853125（详见 a7r3a-research\baseline.json） | 实证（2026-11-21 pmca info） |
| 固件版本 | **实测 1.00**（pmca info，2026-11-21）。固件内部 model ID 仍未知（不在 fwtool devices.yml；参照：7RM3=0x71030013，7RM4A=0x91030003），E3 dump 后从机身版本文件读取 | 版本实证 / model ID 待 E3 |
| SoC | CXD90045 "Astra"（BIONZ X），4× Cortex-A5，**ARMv7 32 位** | 实证（devices.yml + ELF） |
| 系统 | Linux（主应用）+ µITRON RTOS（AV 链路）；rootfs 只读挂载 | 同平台实证 |
| 存储 | **NAND ~1.3GB**，nflasha1–30；关键分区见下表 | 实证（partinf.conf） |
| 在机静态加密 | **未知（Q5）**：更新包内分区是明文，但机身 NAND 是否加密存储待 dump 后判断 | 待 E3 |
| 更新容器 | DAT（`89 55 46 55 0D 0A 1A 0A` + DATV/PROV/UDID/FDAT/DEND-CRC32）→ FDAT（CXD90045 第 4 代：首 512B AES-128-ECB `key_aes` + 其余 AES-256-CBC `key_cxd90045`，IV 在尾 -0x110，每块 2B 校验+2B 长度|0x8000）→ UDTRFIRM → firmware.tar + updater.img(cramfs) | 实证 |
| 更新校验 | 分区写入链 CRC32（实证）；updater.img 加载层门槛未知（Q1）；型号门在 setModelAndRegion + 主机端 | 部分实证 |
| USB 身份 | **A7R3A MSC 实测 054C:0D99**（不在 A7R3 UDID 白名单内）；updater：054C:03E2（A7R3 实测，A7R3A 未知）；服务：054C:0336 系预期 + Senser 认证 + HASP(88B)，待 E2 | MSC 实证 / 服务待 E2 |
| 服务通道协议 | SenserAuth(MSC) → 重枚举 0336 → 再认证 → Jiritsu 命令（0x40 包，0x1001 子协议：15 选路径/16 写/17 读/18 删，路径 /tmp/jiritsu/…）+ AdjustControl 0x603 读写 | 实证（本地 transport.py） |
| 更新器动作模式 | PRODUCT=1 / LOADER_UPDATER=2 / USER=3 / **SERVICE=4** / MINOR=5 / MSCRYPT=6 / VERSKIP=7 | 实证（us_mkfs.sh） |
| BootROM 串口引导 | CXD90057 已证实；**CXD90045 未知（Q4）** | 待探索 |

**关键 NAND 分区（A7R3 v3.10 包内 partinf.conf，A7R3A 以在机实测为准）：**

| 分区 | 大小 | 用途 | dump 优先级 |
|---|---|---|---|
| nflasha1 | 7.9MB | SYSTEM (Updater) | ★★★ |
| nflasha2 | 20MB | SYSTEM (Setting)，VFAT，/setting，Backup.bin 校准 | ★★★（最先） |
| nflasha3 | 48MB | SYSTEM (Main)：vmlinux/initrd/av-cam/dfe_app | ★★★ |
| nflasha4 | 12MB | MPR Flash Backup | ★★ |
| nflasha5 | 60MB | Warm Boot Image | ★★★ |
| nflasha6 | 16MB | **Jiritsu（维修系统）** | ★★★ |
| nflasha7 | 8MB | Rootfs | ★★★ |
| nflasha10/11/12/13 | 12/500/40/4MB | Work/Log/Network/UpdaterWork | ★（Log 含隐私，可选） |
| nflasha15 | 300MB | /usr（主应用 appFw 等） | ★★★ |
| nflasha16/17 | 140/100MB | Android system/data（遗留） | ★★ |
| nflasha18 | 20MB | LensData | ★★ |
| nflasha23 | 2MB | PMBP | ★★ |

---

## 3. 未解问题清单（诚实版，按优先级）

| # | 问题 | 决定什么 | 验证实验 |
|---|---|---|---|
| **Q1** | updater.img 加载/更新模式入口的真实性门槛到底是什么？（PMCA 说"signed" vs config.xml 只有 CRC） | 能否走"换 updater 执行代码"路线（pmca updatershell 类） | E5 静态分析 libupdaterbody.so + WBI；备用机上 USB 抓包一次官方升级；谨慎试 updatershell |
| **Q2** | A7R3A（2021 改款）是否仍接受 senser 服务模式？ | dump 主路线 D1 是否成立 | **E1/E2（下一步就做）** |
| **Q3** | A7R3A 的 model ID、固件版本、USB PID | 一切重打包/识别的基础 | E1：MSC 下 getCameraInfo |
| **Q4** | CXD90045 BootROM 是否有串口引导 | 深砖救回能力 | 逻辑分析仪 + RP2040 探测（可选） |
| **Q5** | 在机 NAND 是否静态加密 | dump 出来的是明文还是密文；密文则需 q19032 FF03 推导 | E3 dump 后看文件系统魔数 |

---

## 4. 下一步行动序列（本周就能做，按顺序）

```
E0 整理基线（零风险，30分钟）
 └─ 复核旧产物哈希；记录机身 MENU 版本号、序列号、购买区域
E1 读取机身身份 ✅ 已完成（2026-11-21，零风险，未换驱动）
 └─ pmca info → ILCE-7RM3A / fw 1.00 / 序列号 05082383 / PID 0D99 → Q3 已回答（见 baseline.json + 实验日志）
E2 建立服务通道（低风险，只读）
 └─ Zadig 两阶段驱动 → Senser 认证 → 0336 → HASP 88B → serviceshell → 回答 Q2
E3 全量只读 dump（低风险，不写机身）
 └─ shell 内 dd 各 nflasha → 拉回 → 双读比对 + SHA-256 → 回答 Q5
E4 离线解析 dump（零风险）
 └─ 与 A7R3 模板逐分区对比：model/版本/屏幕驱动/分区表差异
E5 更新器逆向（零风险）
 └─ Ghidra ARMv7 LE 分析 libupdaterbody.so → 回答 Q1（校验链/型号门/写入目标/回滚）
E6 （可选）协议抓包 / UART 探测
 └─ 备用机官方升级 USB 抓包；Multi 口 UART 嗅探 → Q4
```

**决策树：**
- E2 成功 → 直接 E3，这是最顺的路。
- E2 失败 → 先排除操作因素（驱动只装了一阶段？USB3 口？电量？没冷启动？对照 A7M3 issue #308 与 A7C2 驱动文档）→ 仍失败则记录 USB 枚举/认证细节，转 E6 UART 路线或更新协议分析，**不要反复重试认证**。
- E3 发现密文 → 走 q19032 FF03 读 BootROM 0xFFFF5000 推导密钥分支（需要服务通道或 UART 能读 /dev/mem）。
- E5 发现 updater.img 有强签名 → "换包"路线封死，专注服务通道直写（L0/L1）或运行时注入；若只有 CRC → 重打包路线（自补 fwtool encrypt）打开。

**E0 今天就能做**：旧产物都在 `D:\The sony agent\research\`，fwtool 源码、解包结果、A7C2 传输层源码齐全，不需要重新下载任何东西。

---

## 5. 固件导出（dump）SOP —— 严谨版

### 5.1 路线对比

| 路线 | 方法 | 前提 | 风险 | 推荐度 |
|---|---|---|---|---|
| **D0 模板** | 用已解包的 A7R3 v3.10 当结构模板+资源供体 | 已完成 | 零 | 已有，但不是 A7R3A 自己的固件 |
| **D1 服务模式 dd** | senser 服务通道 → Linux shell → dd 各 nflasha 分区 → 拉回 | E2 通过 | 低（只读） | **首选** |
| D2 更新模式执行 | 自制 updater 在更新模式跑 dd | Q1 答案允许 | 中 | 待 Q1 |
| D3 UART | Multi 口串口 console → shell → dd；或 BootROM 串口引导+payload | 接线+探测 | 中 | D1 失败时的备选 |
| D4 拆焊 NAND | PoP 堆叠封装编程器读取 | 专业设备 | 极高 | **不推荐**（PoP 拆焊≈毁板） |

### 5.2 D1 详细步骤（首选路线）

**准备（缺一不做）：**
- [ ] 原厂电池电量 >80%（或假电池稳压供电）；全程禁止断电/拔线/拔卡
- [ ] **USB 2.0 口直连**（台式机用后置口；不用 hub/坞站；USB3 高速链路可能导致进不了服务模式——A7C2 文档实证）
- [ ] 可靠数据线；一次只连一台相机
- [ ] Windows + [Zadig](https://zadig.akeo.ie/) + [PMCA 最新 release](https://github.com/ma1co/Sony-PMCA-RE/releases)（pmca-console）
- [ ] 关闭所有可能占用相机的软件（照片导入、Dropbox、Google Drive、杀毒实时扫描）
- [ ] 记录：机身版本（MENU→版本）、序列号、E0 基线哈希
- [ ] 准备 ≥2GB 空闲内存的 tmpfs 认知：大分区要分段 dd（见步骤 7）；或准备一张空 SD 卡做中转（写卡不写机身，安全）
- [ ] 本地建 `dump/<序列号短码>/` 目录 + manifest 模板；**备份永不上传网盘/公开仓库**

**步骤：**

1. **MSC 连接与枚举**：相机 MENU→USB 连接模式=海量存储器，开机连接。设备管理器/USBView 记录 VID:PID（对照 A7R3 UDID 列表；A7R3A 可能不同，以实测为准）。
2. **E1 身份读取（不换驱动即可做）**：用 PMCA 的 MSC 扩展命令读 `getCameraInfo`（modelName/serial）。确认 `ILCE-7RM3A`。参考实现：本地 `research\a7c2\src__fl23__transport.py` 的 `identity()`（把其中 A7C2 的 PID/型号常量换成实测值）。
3. **第一阶段驱动**：Zadig（管理员）→ Options→List All Devices → 选相机 MSC 身份 → 核对 VID:PID → 替换为 **libusb-win32**（PMCA 要求；libusbK/WinUSB 是 A7C2 工具的要求，用 PMCA 就选 libusb-win32）。
4. **触发服务模式**：`pmca-console serviceshell`。工具引导 Senser 认证，相机重枚举为 `054C:0336` 系（屏幕可能显示"请检查连接的设备"，**正常现象，不要拔线**）。
5. **第二阶段驱动（最常见的坑）**：0336 出现后，**再次**用 Zadig 给它装 libusb-win32。只装第一阶段会报 `only libusb drivers are supported for service mode`（A7M3 issue #308 的原坑）。
6. **进入 shell，先只读侦察**：
   ```sh
   uname -a
   cat /proc/partitions        # 或 cat /proc/mtd
   ls -l /dev/nflasha*
   cat /proc/mounts
   df
   cat /proc/iomem             # 记录内存映射（BootROM 区域位置）
   ```
   **以在机分区表为准**，与 A7R3 的 partinf.conf 对照，差异记入日志。
7. **逐分区 dd（只读机身）**。优先级：nflasha2 → 1 → 3 → 5 → 6 → 7 → 15 → 16/17 → 18 → 23 →（可选 10/11/12/13）。
   - tmpfs 放不下大分区时**分段**：
     ```sh
     dd if=/dev/nflasha15 of=/tmp/n15_part00.bin bs=1M count=64 skip=0
     # 拉回后继续 skip=64,128,... 直到覆盖分区全长
     ```
   - 若服务模式下 SD 卡可写（检查 /proc/mounts），**dd 到 SD 卡再拔卡用电脑读**是最快最稳的大分区方案（写的是卡，不是机身）。
   - 每个分区**读两遍**（第二遍可换 skip 顺序或重进会话），逐字节比对一致才归档。
8. **拉回主机**：PMCA serviceshell 自带 dump/文件传输命令（进 shell 后 `help` 查看）；底层即 Jiritsu 文件读（0x40 包 / 0x1001 / cmd17，参考 transport.py `read()`）。若 pmca 命令受限，可参照 transport.py 写一个最小读取脚本（把路径白名单放开到 /tmp 下自己的 dump 文件）。
9. **归档校验**：每分区 SHA-256 + 大小 + 分区表快照写入 manifest.json；离线用 `file`/`binwalk`/`debugfs`/`unsquashfs` 试解析：
   - 能直接认出 ext4/FAT/cramfs/squashfs → **明文**，Q5=否，直接进入 E4；
   - 全是高熵密文 → Q5=是，记录，转密钥推导分支（FF03 读 0xFFFF5000，见 q19032）。
10. **收尾**：退出服务会话 → 设备管理器卸载 libusb 驱动恢复默认 → 拔 USB → **冷启动**（关机、拔电池 ≥1 分钟、装回开机）→ 确认拍照/回放/菜单正常 → 记录"dump 后机身状态正常"。

**失败处理铁律：**
- 任何一步失败：**停，记录现象与日志，不盲目重试**（尤其认证与写入类操作）。
- 认证失败不暴力重试；先换线/换 USB2.0 口/冷启动/重装两阶段驱动这四个变量，一次换一个。
- 结果未知时绝不开始下一步。
- 全程**零写入机身**（dd 的 of 只能是 /tmp、SD 卡或主机）。

### 5.3 D3 UART 备选（D1 失败时）

1. Multi 接口（配件口）引脚参考 [ILCE-7M4-RE 的 pinout](https://github.com/DavidBuchanan314/ILCE-7M4-RE)（**A7R3A 必须实测确认**，不可直接照搬）；RP2040-Zero 或 USB-TTL 桥接，注意 RX↔TX 交叉。
2. 逻辑分析仪先嗅探：常见 115200/921600；开机抓内核日志 → 直接看到分区挂载、服务进程、更新器日志（性价比最高的一步）。
3. 若 console 有 getty/shell → 同 D1 步骤 7–9 做 dd。
4. BootROM 串口引导探测（Q4）：复位后向 RX 灌特定比特流（A7M4 `tools/uart_boot` 方法移植）；CXD90045 是否响应未知，属探索实验，失败无副作用。

---

## 6. dump 成功之后（衔接修改阶段）

1. **E4 对比**：A7R3A dump vs A7R3 v3.10 模板 → 标出 model/region/版本字符串、屏幕驱动、分区表、语言包差异 → 得到"A7R3A 专属基线"。
2. **E5 回答 Q1** → 选定修改路线：
   - 只有 CRC 且 updater 可换 → 重打包路线：自补 `AesCbcCrypter.encrypt`（镜像 decrypt：前 512B ECB + 其余 CBC、IV 写回 -0x110、块校验/结束标志、DEND CRC32、model/region/version 对齐），离线"解包-重打包-再解包"字节级闭环后才考虑实机。
   - 有强签名 → 服务通道直写（L0 设置层 BK4 / L1 资源层）或运行时注入（A7C2 式原生模块，但需 ARM32 适配）。
3. **功能测绘**：用 FX30 方法论扫 `STRID_*`/`PRM_HAITA_*`/`BKID_*` 与产品类别门控，找 A7R3A 的休眠功能；每个候选过"硬件支持？菜单注册？设置链路完整？"三问。
4. **首个实机修改**：L0 层、单字节、RAM 先行、快照回滚、冷启动验证（FX30 教训：RAM 写也可能被同步持久化）。
5. 工程规范全程沿用 Erlla 范式：哈希绑定基线、写后全量读回、只发配方不发固件、密钥公开声明。

---

## 7. 风险与合规（要点）

- 仅操作本人合法持有的机身；高危实验用备用机。刷写影响保修，有变砖风险。
- dump 阶段零写入，风险极低；但服务模式认证失败时不要暴力重试。
- 备份含校准数据与日志（隐私）：**永不上传公开仓库/网盘**。
- 不发布索尼固件本体；不篡改快门数用于交易欺诈；不冒充官方/授权服务；商用前咨询律师。
- 旧方案与新方案中的"禁止"清单继续有效（结果未知不重复写入、首刷不碰 bootloader/分区表/校准、不用第三方整合包）。

---

## 8. 证据索引

**本机产物（D:\The sony agent\）：**
- 旧方案文档：`索尼A7R3A固件逆向流程.md` / `.docx`
- 官方包与解包：`research\firmware\Update_ILCE7RM3V310.exe`、`research\firmware\unpacked_a7r3\{config.yaml, firmware.fdat, firmware.tar, updater.img}`
- 分区镜像与分区表：`...\firmware.tar_unpacked\0700_part_image\dev\nflasha*`、`...\0300_partconf\partinf.conf`
- 更新器：`...\updater.img_unpacked\{bodylib\libupdaterbody.so, config\config.xml, bin\*.sh}`
- fwtool 源码（含密钥）：`research\fwtool-src\fwtool.py-master\fwtool\sony\{constants.py, fdat.py, dat.py}`、`devices.yml`
- A7C2 服务通道源码：`research\a7c2\src__fl23__{transport.py, usbdev.py, backup.py, core.py}`、`README.zh-CN.md`、`docs__zh-CN__development.md`
- 索尼中国目录证据：`research\sonycn\`

**在线参考：**
- ma1co/fwtool.py — https://github.com/ma1co/fwtool.py
- ma1co/Sony-PMCA-RE — https://github.com/ma1co/Sony-PMCA-RE（serviceshell/Zadig 流程见 README）
- PMCA issue #308（A7M3 服务模式实例与驱动坑）— https://github.com/ma1co/Sony-PMCA-RE/issues/308
- DavidBuchanan314/ILCE-7M4-RE — https://github.com/DavidBuchanan314/ILCE-7M4-RE
- QAQLeonard/a7c2-fl23-research（现 a7c2-tools）— https://github.com/QAQLeonard/a7c2-fl23-research
- xyzhangxin/sony-a6700-powerful — https://github.com/xyzhangxin/sony-a6700-powerful
- q19032/Sony-firmware-unpacker — https://github.com/q19032/Sony-firmware-unpacker
- OlliV/fx30_fw — https://github.com/OlliV/fx30_fw
- Erlla/sony-a7m4-custom-firmware — https://github.com/Erlla/sony-a7m4-custom-firmware
- OpenMemories 硬件世代表 — https://openmemories.readthedocs.io/hardware.html

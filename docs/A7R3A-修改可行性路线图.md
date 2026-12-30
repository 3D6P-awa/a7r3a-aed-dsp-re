# 索尼 A7R3A 修改可行性路线图（基于完整固件 dump 的实证分析）

> 2026-11-21 · 基于本机完整固件镜像（17 分区 798MB，SHA-256 校验通过）+ A7R3/A7R4 三方对比
> 所有结论标注证据等级：【实证】=固件/对比直接证实；【推断】=需进一步逆向确认

---

## 0. 任务状态

- ✅ **全量固件 dump 完成**：17/17 分区，836,698,112 字节，双读比对零错误，清单见 `a7r3a-research/dump-manifest.txt`
- ✅ **BootROM dump**：24KB，含本机密钥扰乱区（0xFFFF5000）
- ✅ **/usr 文件系统提取**：830 文件 193MB（`a7r3a-research/n15_extracted/`）
- ✅ **A7R4 V120 解包对比**：dfe_app.bin 字节级相同
- ✅ **菜单功能目录**：456 个设置节点（`a7r3a-research/menu-feature-catalog.txt`）
- ⏳ **门控系统逆向**：需 Ghidra（二进制 feature-ID 表，非字符串）

相机已恢复正常使用。固件镜像建议离线备份，永不上传公开网络。

---

## 1. 平台核心事实

| 项 | 结论 | 证据 |
|---|---|---|
| 型号/固件 | ILCE-7RM3A，fw 1.00（出厂最终版，无官方更新） | 【实证】pmca info + CDN 探测 |
| SoC | CXD90045 "Astra"（BIONZ X），4× Cortex-A5，ARMv7 | 【实证】devices.yml + ELF |
| 系统 | Linux 3.0.27 RT + µITRON；/usr ext2 只读 | 【实证】uname + mounts |
| 存储 | NAND ~1.86GB，nflasha1–30 + B0/B1；**明文可读** | 【实证】partitions + Jiritsu 读出 |
| 前端 LSI | **与 A7R4 相同**（dfe_app.bin 字节级一致） | 【实证】三方对比 |
| 更新验签 | 分区写入链仅 CRC32；updater.img 加载层门槛待确认 | 【实证】config.xml / 【推断】 |
| 门控机制 | **view/product 系统**（libSysDef feature-ID 表 + viewUnified2–8.so），**非** CXD90057 的 feature_manager/PRM_HAITA | 【实证】字符串扫描 |
| 在机通道 | senser 服务模式 + Jiritsu(0x1001) 文件读写 + 终端，可干净收尾 | 【实证】今日打通 |

---

## 2. AF / 智能识别专项结论（用户核心问题）

###  firmware 里已经有什么【实证】
追踪/识别框架**完整存在**（与 A7R4 共享代码库）：
- `ObjectTracking`（234 处）、`IntelligentAF`、`LockOnAF`（含 Center/Circle/Contrast/Phase 变体）
- `AfTrackingSpeed`（116）、`AfTrackingDuration`（37）、`FacePriorityTracking`（24）
- `ModelIndivRecognition`（12）、`CustomFaceRecognition`（4）、`personal_recognition`（6）
- `RegisteredAfFrame` / `PriorityOnRegisteredFace`（**人脸注册识别**）
- `AnimalEyeFrameDisplay`（14）、`AnimalEye`（25）、`FaceEyeDetectTarget`

→ 你的 A7R3A **已有** Lock-on AF 追踪、人脸优先、动物眼 AF、人脸注册识别的代码基础。

### 缺什么【实证】
- `TouchTracking` = 0（A7R4 的触摸追踪，代码不存在）
- bird/vehicle/insect/neural/deep_learn = 0（**AI 主体分类完全 absent**——A7R5 代 AI 芯片能力）
- 识别质量差异在 **av-cam.bin（SA DSP 固件）** 的 Aed/Drt 检测模型层

### 结论
1. **硬件平台与 A7R4 基本相同**，"硬件代差完全不可能"已被排除。
2. **识别"弱"的本质**：本代 DSP 检测算法模型较旧 + 部分上层功能被门控/缺失。
3. **可做的**：
   - 菜单内 AF 参数（追踪灵敏度/持续/人脸优先）现在就能调【实证】
   - 服务级 AF 参数可能超出菜单范围（需 Jiritsu 属性分析）【推断】
   - 被门控的追踪/识别功能（如人脸注册）可能可解锁（需 view 门控逆向）【推断】
4. **难做的**：识别质量跨代提升 = DSP sabin 代码逆向 + 传感器适配，研究级工程，非设置开关。
5. **做不到的**：鸟/车/昆虫 AI 识别（代码与硬件都不存在）。

---

## 3. 可修改项分层清单（456 节点目录 + 对比推断）

### Tier 1 — 现在就能调（菜单内，零风险）
AF 追踪灵敏度/持续、人脸优先、动物眼框、对焦区域/模式、峰值、斑马、静音快门、间隔拍摄、包围曝光、PictureProfile（S-Log）、创意外观等——均在菜单。

### Tier 2 — 代码已在机，可能可解锁（需 view 门控逆向，中风险）
| 候选 | 依据 | 路线 |
|---|---|---|
| **语言/区域解锁** | SetupLanguage + NTSC/PAL 节点；A7M3 同代已有先例 | view 门控 + 区域属性 |
| **ObjectTracking / IntelligentAF 增强** | 代码大量存在 | 门控解锁 |
| **人脸注册识别**（CustomFaceRecognition/RegisteredAfFrame） | **已启用**（菜单"人脸登记"），无需解锁 | — |
| **电子快门声音** | 声音引擎+快门音资源齐全，但**电子快门声音触发代码缺失**（A7R3A/A7R4 同代均无；A7C2 为新代 CXD90057 原生功能，不可直接套用） | 需自定义代码注入（钩电子快门事件→beepPlay），**非门控解锁**，Tier 3，无同代先例 |
| **画幅比例**（StlImageAspectRatio） | 节点存在 | 资源/门控 |
| **APS-C 裁切模式**（APSCSizeCrop/Super35mm） | 节点存在 | 门控 |
| 快门声/音量（SetupAudioSignals/Beep） | 节点存在 | 资源替换 |
| 视频格式/录制限制（MovieFileFormat/MovieRecordingSetting） | 节点存在 | 门控/代码 |

### Tier 3 — 需移植或 DSP 逆向（高风险/研究级）
- 触摸追踪（TouchTracking，代码缺失 → 移植 A7R4 库）
- AI 主体识别质量（av-cam.bin DSP 模型 → sabin 逆向 + 传感器适配）
- 鸟/车/昆虫识别（不可行，硬件+代码均无）

### Tier 4 — 重打包/自签更新包（dump 已具备前提）
- 完整镜像 + 精确 model ID + BootROM 密钥 + CRC-only 链 → 可构建自定义 FirmwareData
- 需自补 fwtool encrypt 方向（格式已知）+ 确认 updater.img 加载门槛
- 全 NAND 备份 = 救砖底牌

---

## 4. 下一步行动（按性价比）

1. **Ghidra 门控逆向**（专项会话）：
   - 载入 libSysDef.so / viewUnified2.so / CautionConfig.so（ARMv7 LE）
   - 定位 feature-ID 表与 product-class 判定 → 找出 A7R3A 被关闭的功能位
   - 重点：SetupLanguage 区域锁、ObjectTracking/IntelligentAF/CustomFaceRecognition 门控
2. **Jiritsu 属性测绘**：用已打通的服务通道读 BK4/调整属性，映射 AF/语言/区域的可写属性 ID（A7C2 transport.py 为模板）
3. **首个低风险修改验证**：语言解锁或一个门控开关（备用机/可回滚）
4. **重打包闭环**（如需持久化修改）：自补 fwtool encrypt → 离线解包-重打包-再解包字节级闭环 → 实机

---

## 5. 资产清单（E:\Agent\a7r3a-research\）

| 资产 | 路径 |
|---|---|
| 17 分区固件镜像 | dump/n*.bin |
| SHA-256 完整性清单 | dump-manifest.txt |
| BootROM | bootrom.bin |
| /usr 提取文件系统 | n15_extracted/ |
| 菜单功能目录（456 节点） | menu-feature-catalog.txt |
| A7R4 解包 | a7r4/out/ |
| 身份基线 | baseline.json |
| 完整实验日志 | 实验日志.md |
| 可复现客户端 | a7client*.py（16=最终 dump） |
| PMCA 库 + fwtool | pmca-src/ + D:\The sony agent\research\fwtool-src |

---

## 6. 风险与合规

- 修改影响保修；Tier 2+ 有变砖风险，**全量备份在手可回滚**
- 仅操作本人合法持有设备；只发布补丁配方/工具，不发布索尼固件本体
- 不篡改快门数用于交易欺诈；不冒充官方
- 校准数据（n2）单独保全，修改避开校准区

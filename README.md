# Sony A7R3A SA-AED Recognition DSP — Reverse Engineering & Architecture Study / 识别 DSP 逆向与结构研究

**Languages:** [English](README.en.md) | 中文

**English summary** — Reverse-engineering and architecture study of the Sony A7R3A SA-AED recognition DSP pipeline: av-cam → AedDriver/AedDrv → Stage74 network → ResultStore/ResultCalculator → ResultConverter → FC_YC_FACE_INFO → AF. The repository contains 95 research notes (addresses, fixed-point rounding, threshold gating, ROI selection), 9 probe/reference scripts, and the 2026-12-29 full-chain report. No Sony firmware, original binaries or full weights are included. License: non-commercial research only.

**中文摘要** — 本项目逆向 Sony A7R3A 的 SA-AED 识别 DSP 整链：av-cam → AedDriver/AedDrv → Stage74 网络 → ResultStore/ResultCalculator → ResultConverter → FC_YC_FACE_INFO → AF；收录 95 篇研究文档（地址、定点舍入、阈值门控、ROI 选择）、9 个探针/参考脚本和 2026-12-29 全链报告。不含 Sony 固件、原厂二进制或完整权重。许可：仅限非商业研究。

> 范围：A7R3A（ILCE-7RM3A，固件 1.00，CXD90045 "Astra"）**整条识别链**的静态反编译、结构假设、定点数值核对与实验记录  
> 时间：2026-12-27 ～ 2026-12-29（核心报告为 `A7R3A-avcam全链反编译-20261229.md`、`A7R3A-技术侧闭合-rounding-grid-20261229.txt`）  
> 本仓库只含研究文档、探针/参考脚本与结果摘要；**不包含 Sony 固件、`av-cam.bin` / `sa_aed.bin` 原文件、完整权重或大段反编译代码**。
>
> **版权与许可**：原创内容版权 © 2026 3D6P-awa（A7R3A Research Contributors），采用《A7R3A 研究非商业许可 v1.0》（见 [LICENSE](LICENSE)）：仅限个人学习、非商业研究与非营利教学；**未经书面许可禁止商用、倒卖、转售、付费再分发、付费墙/会员分发及打包销售**（商业授权请联系 GitHub @3D6P-awa）。第三方内容遵循各自许可证。

## R3 / ILCE-7RM3 适用性

- R3 v3.10 和 A7R3A 的 `sa_aed.bin` **逐字节相同**（1,080,708 B，SHA-256 `a3e0d18d…e93d`）：本仓库的 SA-AED / Stage74 结构、定点语义、权重布局和 44B 输出映射对 R3 模型层同样成立。
- 但本仓库的**函数地址、阈值、ROI 调度和 `FC_YC_FACE_INFO` 接入点均来自 A7R3A `av-cam.bin`（18,381,424 B）**；R3 的 `av-cam.bin` 是另外一份（18,268,416 B），地址/阈值/调度需按 R3 重新定位和验证，不能直接套用。
- R3 侧的离线权重、V9-R2 Eye、初步真机眼框/连拍分析见 [Qiliyan-Apocalypse/a7r3-bird-eye](https://github.com/Qiliyan-Apocalypse/a7r3-bird-eye)。本仓库的文档不等于 R3 机内验证。

---

## 0. 结论速览（以 2026-12-29 报告为准）

1. **全链已闭合到可执行地址级（D）**：`SearchController / SearchRegionResolver / RegionProvider → AedDriver::submit(0x63b000a0) → AedDrv 60B IDT(0x63791608) → AedResultListener(0x63b001f4) → raw48→AedResult(0x63d97048) → ResultStore<AedResult,10,3> → ResultCalculator(0x63b03710 / 0x63b035ec / 0x63d98a54) → ResultConverter(0x63d991aa / 0x63b03b7c) → ResultSender(0x63b0419c) → FC_Sync 内联 getAnimalEyeParam 支路(0x63bc33aa，宿主 FUN_63bc3070) → FC_YC_FACE_INFO(0x10c) → AF 消费(0x639555e8 / 0x6395670c)`。
2. **结果链与 `FC_YC_FACE_INFO` 不读类别/模型位（D）**：`ResultCalculator / ResultConverter / AedDisplayEyeCalculator / ResultSender / getAnimalEyeParam` 只消费 score、P1/P2/P3、角度类辅助量、几何/有效标志与 Config 参数；未见 human/animal/鸟种类别判断。`DETECTION_TARGET_MODE` 是 **FC_Sync 输出层的路径开关**（`ctx+0x870 == 1` 才进入动物支路并覆盖人脸数组）。
3. **阈值有地址、有函数、有默认值**：`Config` 的 vtable `+0x60 / +0x64 / +0x68` 对应 **Tlow（默认 0.6）/ Thigh（默认 0.98）/ 时间窗（默认 0 ms）**；数据源是全局参数块 `[0x64746064] = 0x6464b520` 的 `u16 +0x10 / +0x12 / +0x14`，按 `/10000.0` 缩放，0 或越界回退默认值。后续真机复核读到该块为 **4928 / 8000 / 0 → Tlow 0.4928 / Thigh 0.8 / 0 ms**（见 `a7r3a-bird-eye`）。
4. **接受判定**：`ResultCalculator 0x63b035ec` 先用 Tlow 过滤；`0x63d98a54` 接受条件为  
   `(score >= Tlow && score > prev.score) || (score >= Thigh)`。`prev.score` 跨帧保留。
5. **几何/显示**：ROI 尺寸表为 **64..120、步长 8** 的 5×8 表；**未找到“3.1×眼距”公式**（A7R3A 前端无该常量引用），只有锚点候选 `2*(|dx|+|dy|)`。A7R3A 的**显示框在 ResultConverter `0x63b03b7c` 生成**；`AedDisplayEyeCalculator`（ctor `0x63b00014`，vptr `0x646b3870`）只做 0/1 眼选择与迟滞，不生成框——这修正了 R3 报告对该槽位的语义。
6. **前端 ROI 生成**：`RegionProvider` 内部池 **346×28B**；6 个 block 生成 1×1、1×1、3×1、4×3、9×7、19×14 网格，共 346 条候选记录；每条记录仍经过 `valid` 几何检查。主路径 `mode0` 每帧最终 **1 个 ROI**，特殊分支 `mode1` 一次 3 个 ROI；`score` 是“越小越优”的几何距离，不是置信度。b0 层到底由层索引/selector/rect 如何选定仍 **U**。
7. **动物支路输出（D）**：`FC_YC_FACE_INFO` 大小 `0x10c`，`+0x08` 起 8×0x18 数组，计数 `+0xf7`，眼有效位 `+0xfe/+0xff`，眼坐标 `+0x100..+0x107`；动物支路只取 **第 1 个动物条目**（`min(count,1)`），并把动物 score/属性字节清零（AF 侧看不到动物 score）。
8. **换 N0–N7 鸟眼权重的结论（C+/D）**：**没有发现必须改 FC_Sync / AF / STAPLE 代码的证据**；固定布局/字段可复用。但需保证/调参：`DETECTION_TARGET_MODE(+0x870)=1`、`ANIMAL_EYE_FRAME_MODE(+0x874)=1`、`INTERNAL_EYE_AF_MODE(+0x878)=1`、`ctx+0x834 != 0`、上游 `item+0x6c != 0`，并复核 score 阈值、ROI 选档、STAPLE 数值范围与镜头能力排他。
9. **Stage74 定点前向（C+，13 个同帧样本）**：最优配置 `x32=avg2(floor)`、`K01=manifest9(9-tap)`、`B64=minus`、warp corner/floor → score Q16 **10/13 精确、3 例 −1 LSB**；points Q16 **3/78 精确**，平均欧氏误差 **1.3748 px**；angles 平均 **0.1100°**、最大 **0.2802°**。**没有任何配置使 score/points/angles 全部逐位一致**；8-tap 被 13/13 否定；B64 minus 优于 plus；avg2 优于 linspace；OOB 规则为**边缘复制**（平移夹紧被回归否定）；13 个 ROI 边长均为 8 的倍数，warp floor/rint/trunc 逐位等价，非 8 倍数情形仍 U。
10. **打包/结构（D）**：`sa_aed` 为 1 primary + 8 nested（N0..N7），共 **95 个张量/记录**（N0=6、N1=4、N2=4、N3=8、N4=4、N5=16、N6=38、N7=15）；N5 真实输入 **14×14×42**（48 是补零宽度）；`stage74` 导出链路 **95 个权重文件逐一编码回环字节一致、26 个 layout 张量匹配、原样回填得到 1,080,708 B 与原版 `sa_aed.bin` 逐字节一致**。
11. **重要更正**：早期鸟眼训练（R1–R4）存在坐标约定错误（训练中心=0 ↔ 设备中心=8192）；已在 C1 修复并真机确认（同域留出 44.26 格/0% → 3.044 格/hit@3 65.4%/hit@5 84.6%）。详见 `a7r3a-bird-eye`。
12. **未闭（U）**：精确残差层与 Q16 转换方式、非 8 倍数 ROI 的 warp 舍入、b0 选档调度、ResultSender→FC 回调落点、STAPLE 逐字段回喂、70mm 镜头能力位等；报告保留的门禁为 `NATIVE_TRAINING_BLOCKED_U / INCOMPLETE_U`。

> 证据标签沿用文档约定：**D** = 文件字节/元数据/日志直证；**C+** = 宿主离线复算/高可信推断（不等于硅上实测）；**U** = 未知/未硅证。

---

## 1. 关键地址速查（A7R3A FW 1.00）

坐标约定：`av-cam.bin` 的 **VA = 0x635c6000 + 文件偏移**；kernel VA = PA + 0x60000000；ARM Thumb 函数入口常带 +1（如 `0x63b000a0` 记作 `0x63b000a1` 是 Thumb 位）。

| 对象 / 功能 | 地址 / 字段 |
|---|---|
| `SequenceMonAnimal` | ctor `0x63b02440`，dtor `0x63b02288`，vptr `0x646b3cd8` |
| `AedDriver::submit` / listener | `0x63b000a0`（Thumb +1 = `0x63b000a1`）/ `0x63b001f4` |
| AedDriver 静态对象 | `0x64197ae0`（getter `0x63b001e8`） |
| `AedDrv` 60B IDT | `0x63791608`（`AedDrv` vtable 记录见 LiveHook 文档） |
| raw48 → `AedResult` | `0x63d97048` |
| `ResultCalculator` | ctor `0x63b030c8`，vptr `0x646b3d58`；`0x63b03710` / Tlow 过滤 `0x63b035ec` / 接受判定 `0x63d98a54` |
| `AedDisplayEyeCalculator` | ctor `0x63b00014`，vptr `0x646b3870`；0/1 眼选择+迟滞 `0x63d96818`（不生成显示框） |
| `ResultConverter` | ctor `0x63b03b50`，vptr `0x646b3d88`；转换 `0x63d991aa`，**显示框生成 `0x63b03b7c`** |
| `ResultSender` | ctor `0x63b03e64`，vptr `0x646b3db8`；发送 `0x63b0419c` |
| `Config` | vptr `0x646b3aa8`（typeinfo `0x64714c28`，0x164 字节槽位）；阈值 vtable 槽 `+0x60/+0x64/+0x68` |
| 阈值全局参数块 | `[0x64746064] = 0x6464b520`；`+0x10` u16=4928、`+0x12`=8000、`+0x14`=0（真机复核） |
| FC_Sync 动物支路 | 内联于 `FUN_63bc3070`，动物入口 `0x63bc33aa`，个体循环 `0x63bc33e8` |
| `FC_YC_FACE_INFO` | 大小 `0x10c`；数组 `+0x08`（8×0x18）；计数 `+0xf7`；眼有效 `+0xfe/+0xff`；眼坐标 `+0x100..+0x107` |
| AF 消费点 | `0x639555e8` / `0x6395670c` |
| AF 路径开关 | `DETECTION_TARGET_MODE +0x870`、`ANIMAL_EYE_FRAME_MODE +0x874`、`INTERNAL_EYE_AF_MODE +0x878`（均为 1 才走动物眼路径） |

对象图：`SequenceMonAnimal`（构造器 `0x63b02440`）在单个大对象内嵌整条 AED 栈——`RegionProvider`(+0x18)、`SearchRegionResolver`(+0x200154)、`SearchController`(+0x20015c)、`ResultStore<AedResult,10,3>`(+0x200170)、`ResultStore<StapleTrackingResult,10,1>`(+0x200c7c)、`ResultCalculator`(+0x200fcc)、`AedStabilizer`(+0x200fe0)、`AedDisplayEyeCalculator`(+0x201040)、`ResultConverter`(+0x201050)、`ResultSender`(+0x201060)。详见 `docs/A7R3A-avcam全链反编译-20261229.md` §1。

---

## 2. 前端：候选 ROI / 选择 / 尺寸（D/C+）

- `SearchRegionResolver`（vptr `0x646b3df8`）：`resolve 0x63d9956a` → `0x63b046e0` 建 28B 候选；state 1→83×58，state 3/5→28×22 / 58×42 / 88×62（subMode），state 11→网格+1280×960，state 12→66×56，其余 1280×960。固定 3×3 网格中心 `0x63e76784`，gridIdx 置换 `[4,1,5,3,7,8,6,0,2]`。
- `SearchController 0x63b04294` 主路径组装 **1 个 selector0 + 4 个 selector4** 候选；特殊分支 `mode1` 生成 3 个 ROI。
- `RegionProvider`（vptr `0x646b3d10`）内部池 **346×28B**；6 个 block 参数 `(w,h,A,B,scale)`：`(64,64,1,1,4)`、`(96,96,1,1,3)`、`(64,64,3,1,3)`、`(64,64,4,3,2)`、`(64,64,9,7,1)`、`(64,64,19,14,0)`；生成网格 1×1、1×1、3×1、4×3、9×7、19×14，共 346 条候选记录。对应池索引依次为 `0`、`1`、`2..4`、`5..16`、`17..79`、`80..345`；每条记录仍经过 `valid` 几何检查。
- 选择 `0x63b02ce0`：mode0 按 block 顺序选 `valid && !used` 的最小**几何 score**（越小越优，非置信度），主路径 count=1；mode1（count=3）按 Config 锚点直接生成 3 个候选；mode2（count=1）锚点均值+偏移；Config `slot+0x4c != 0` 走特殊固定窗口路径（(160,120)/64×64、120×120，(80,60)/88×88）。
- ROI 尺寸全局表 `0x643c544c`（40 项×12B）：row 0..4 对应 2^0..2^4，col = **64,72,80,88,96,104,112,120**；使用 `0x63b029a0` 按 `T = col*2^row/640` 选首个 ≥f 的档；锚点尺寸 `2*(|dx|+|dy|)`。**没有 3.1×眼距**。
- b0/b1/b2 层：前端 4 类不引用层尺寸表；静态存在 3:2 族 `640×426→320×213→160×106→80×53→40×26` 等表（`0x63e6fc96`、`0x63e549f4`，后者代码 xref `0x6378ad1c` 函数 `0x6378acdc`）；`b0` 选层语义仍 **U**。

> 现场捕获的 ring 也显示相机大量使用 64×64 网格窗、约 33 个候选一轮（320×213:16、160×106:10、80×53:5、40×26:2）；这与 C1 实机“轮到的 ROI 未覆盖眼中心”和 64×64 分数贴阈值问题直接相关，详见 `a7r3a-bird-eye`。

---

## 3. Stage74 网络结构与数值模型

- `sa_aed` 结构：1 primary + 8 nested（N0..N7），95 个张量/记录（N0=6 / N1=4 / N2=4 / N3=8 / N4=4 / N5=16 / N6=38 / N7=15）。N6=38 张量：5×(1×1, 60→12)、5×(5×5, 12→30)、SE 150→15→150、G 1350→100、7 个 FC 头共 12 输出。
- 真实拓扑（协作者标量帧）：`N0(64×64×1)+N1(32×32×1) → 28×28×24 → N3(1×1 24→12、3×3 pad1 12→30、SE 30→10→30、1×1 30→12) → N4(3×3 12→30、SE 30→10→30、2×2 缩减到 14×14×30) → N2(14×14：1×1 24→12、dw3×3 12，写共享缓冲 ch30..41) → N5(真实 42 通道) → N6(7×7×60)`；N5 的 48 列是补零宽度；N7 为独立 24×24×1 辅分支（15 ops，FC 648→1/2），不在 N0→N6 主链内。
- N6 codebook 随 stage 切换：k0（stage 1–11，B/A 前端）、k1（stage12 E + stage13 F，SE 150→15、15→150）、k2（stage14 D，gate 应用并去第 4 列）。
- 定点前向：13 个同帧样本下，PC 参考模型（`sa_aed_pc_model_stage74.py`，SHA-256 `406B6CFD…F5A7A5`）与 proto 基线结果见 `docs/A7R3A-pc-model-stage74-20261229.txt`；corner warp + x128 后 `sync_b0` score 0.999828，独立硬件 `sync_w0=0.999817` 仅差约 1.1e-5。
- 一致性（`A7R3A-技术侧闭合-rounding-grid-20261229.txt`）：13 样本 warp x64 13/13 逐位一致；P1/P2、P3、角度、hidden100 原始 i16 最大绝对差均 0.0；acc29 精确 13/13；score 浮点最大差 0；95 权重文件编码回环字节一致；26 layout 张量匹配；26 张量原样回填的 1,080,708 B 与原版 `sa_aed.bin` 逐字节一致。
- 与真机 w0 Q16 对比（Stage74 基线口径）：score Q16 精确 10/13、3 例 −1 LSB；点坐标逐位 3/78；三点平均欧氏误差 1.3748 px；角度平均 0.1100°、最大 0.2802°。**这是 Q16 一致，不等于 acc29/各层逐元素一致**。

---

## 4. 结果链、阈值与 FC_YC_FACE_INFO

- 全链：`ResultStore<AedResult,10,3>` → `ResultCalculator`（Tlow 过滤 / `(score>=Tlow && score>prev.score) || (score>=Thigh)`）→ `ResultConverter`（显示框生成）→ `ResultSender` → `FC_Sync`（`DETECTION_TARGET_MODE` 路径开关）→ `FC_YC_FACE_INFO` → AF 消费。
- `FC_Sync::getAnimalEyeParam` 被内联：动物支路入口 `0x63bc33aa`、循环 `0x63bc33e8`；`DETECTION_TARGET_MODE(+0x870)==1` 时走动物支路并**覆盖**人脸数组。动物支路只处理第 1 个动物条目，写入 `FC_YC_FACE_INFO` 的 `+0x08` 数组、计数 `+0xf7`、眼有效 `+0xfe/+0xff`、眼坐标 `+0x100..+0x107`，并清掉动物 score/属性字节。
- 结果链不读类别/模型位；换权重不需要（目前也没有证据需要）改 FC_Sync/AF/STAPLE 代码，但要满足 §0 第 8 条的路径开关和数值条件。
- **对连拍影响的已知机制**（用于后续验证，不是已闭环实测）：`prev.score` 跨帧保留 → 连拍/AF-C 中若不高于上一帧且未达 Thigh 0.8，就不刷新眼点；叠加 64×64 窗分数接近 Tlow、ROI 轮转周期与覆盖问题，会表现成“单张能认、连拍拍几帧后框离开鸟眼/不刷新”。目前这是假设，需用 `aed_sync9` ring 抓取验证（见 `a7r3a-bird-eye`）。

---

## 5. 文档导览（`docs/`，共 95 份）

| 分组 | 代表文件 |
|---|---|
| **核心总览** | `A7R3A-avcam全链反编译-20261229.md`、`A7R3A-STATUS.txt`、`A7R3A-LiveHook-进展-20261229.md`、`A7R3A-下一步行动与固件导出手册.md`、`A7R3A-修改可行性路线图.md`、`A7R3A-免代码可调参数.md`、`Sony-A7R3A-固件逆向工程流程设计.md`、`A7R3A-回复-R3二号开发者-PROJECT-STATUS-310-20261229.md` |
| **AED 结构与记录** | `A7R3A-AED-结构假设验证-形状表与指针参数-20261227.txt`、`A7R3A-AED-所有记录与问题-20261227.txt`、`A7R3A-AED-格式与加载方式说明-20261227.txt`、`A7R3A-AED-上游ROI定位-20261227.md`、`A7R3A-AED-第一步…`、`…第二步/第四步…`、`A7R3A-AED-阶段69结果与下一轮问题-20261227.txt`、fc29 常数探针 3 篇、T4a 数值参考 2 篇、旧权重/暂停项/归一化基线等共 22 篇 |
| **定点数值与结构闭合** | `A7R3A-pc-model-stage74-20261229.{txt,json}`、`A7R3A-hidden100-golden-20261228.{txt,json}`、`A7R3A-sixcore-preSE-20261228.{txt,json}`、`A7R3A-N6-5x5-featpre-20261228.{txt,json}`、`A7R3A-ba-featpre-score-20261228.{txt,json}`、`A7R3A-input-chain-20261229.{txt,json}`、`A7R3A-K01-8v9-20261229.{txt,json}`、`A7R3A-DMA-direction-20261228.txt`、`A7R3A-upstream-audit-20261228.{txt,json}`、`A7R3A-rounding-1lsb-20261228.{txt,json}`、`A7R3A-技术侧闭合-rounding-grid-20261229.{txt,json}`、`A7R3A-技术侧闭合-sensitivity-20261229.json` |
| **H2 结果链** | `ResultCalculator_H2_ghidra_20261228.txt`、`ResultCalculator_H2_ghidra_even_20261228.txt`、`ResultStore_H2_ghidra_20261228.txt`、`ResultStore_H2_candidates_20261228.txt`、`ResultStore_H2_global_scan_20261228.txt`、`ResultStore_H2_raw_instructions_20261228.txt`、`ResultStore_H2_scan_20261228.txt`、`ResultStore_H2_writer_20261228.txt`、`ResultStore_reader_candidates_20261228.txt`、`A7R3A-ResultStore-H2-20261228.txt` |
| **实验/核对记录** | P2 上机前核对/实测结果、P3 预注册、zero-control 系列、Q05 最小静态判定（md/json）、`A7R3A-Q18E2-RAM-only-ABA-协议-草案-20261227.md`、`A7R3A-自写AED-*`、`A7R3A-sa_aed-all-overlays-static-audit-20261227.txt`、`A7R3A-req-A/B-*`、`A7R3A-待回答问题表-回答-20261227.txt`、`A7R3A-鸟眼AED-问题收集与核对表-回填-20261227.txt`、`overlay-tail*` |
| **任务书** | `DeepSeek新会话任务书-A7R3A-技术侧闭合-20261229.md`、`DeepSeek新会话任务书-A7R3A-avcam全链反编译-20261229.md`、`DeepSeek新会话任务书-A7R3A-AED替换底座闭环与记录0前端追索-20261226.md`、`DeepSeek新会话交接-A7R3A-AED-20261228.txt`、阶段 70/71/72/73/74 任务书 |

> `docs/A7R3A-研究结论中文版.md` 为 2026-11-21 的早期综合（偏电子快门/AF 调优），**不代表最新 DSP 结论**，仅作历史背景保留。

### 脚本（`scripts/`，9 个）

`a7r3a_probe_sim.py`、`a7r3a_probe_precision.py`、`a7r3a_probe_fc29.py`、`a7r3a_probe_fullchain_check.py`、`a7r3a_aed_ref.py`、`a7r3a_fc29_g_round_check.py`、`a7r3a_p2_postrun_analysis.py`、`A7R3A-Q05-static-check-20261227.py`、`gen_sa_aed_overlay_audit.py`。

这些是原工作区（`E:\Agent`）里的研究脚本/探针，**不是独立可运行工具**：很多路径写死在原工作区（`E:\Agent\backbone_work\...`、`a7r3a-research\...`），并依赖原厂权重/镜像与原始 dump；本仓库不提供这些数据。它们用于保留方法学、探针输入与结论复现路径（详见各报告末节的“复现/产物”）。

---

## 6. 推荐阅读顺序

1. `A7R3A-avcam全链反编译-20261229.md`（最新、最完整的总览）
2. `A7R3A-技术侧闭合-rounding-grid-20261229.txt` + `sensitivity` json + `A7R3A-pc-model-stage74-20261229.txt`
3. `A7R3A-STATUS.txt`（2026-12-28 的结构/门禁状态，注意其后由 12-29 报告更新）
4. AED 结构：`A7R3A-AED-结构假设验证…` → `第一步` → `第二步` → `第四步` → `阶段69结果…` → `T4a 数值参考`
5. 阶段 70–74 任务书与对应数值报告（hidden100 → sixcore/preSE → N6 5×5 → BA/feat_pre → input-chain/K01）
6. 结果链：`H2` 系列 + `ROI/阈值` 相关（`avcam` §2/§5）
7. 应用侧：`A7R3A-下一步行动与固件导出手册.md`、`A7R3A-修改可行性路线图.md`、`A7R3A-免代码可调参数.md`

---

## 7. 基础资产与边界

- `sa_aed.bin`：**1,080,708 B**，MD5 `4c22de8c53b0a77f63e843bd7675f401`，SHA-256 `a3e0d18dea450b1faf49ace7cba0ba1eb1cd3f118b88d21e076438b584a2e93d`；**R3 v3.10 与 A7R3A 的 `sa_aed.bin` 逐字节相同**。
- `av-cam.bin`：A7R3A 18,381,424 B（R3 的函数地址/偏移不能直接套到 A7R3A；本仓库文档中的地址均为 A7R3A 的）。
- 所有报告状态：**PC 只读分析为主，未写 Flash**；真机操作记录见 `a7r3a-bird-eye`（RAM-only bind mount，全程未写 Flash）。
- 不发布：Sony 固件、`av-cam.bin`/`sa_aed.bin` 原文件、完整权重文件、大段反编译代码；如需复现请自备合法获取的固件与本地模型权重。
- 本仓库为历史研究归档：**结论以后期报告为准**；早期报告中的推断/撤回项在各文档内均有标注（D/C+/U）。

---

## 8. 许可与合规

- 原创文档与脚本版权 © 2026 3D6P-awa（A7R3A Research Contributors），采用 **《A7R3A 研究非商业许可 v1.0》**（见 [LICENSE](LICENSE)）：仅限个人学习、非商业研究与非营利教学；**未经书面许可，禁止商用、倒卖、转售、付费再分发、付费墙/会员分发、打包销售或以任何方式收费提供**（商业授权请联系 GitHub @3D6P-awa）。
- 文件中另有许可声明、引用/转载的第三方内容遵循其各自许可证。
- Sony 固件版权归 Sony 所有；本仓库不分发固件。逆向工程仅用于互操作性与安全研究，请遵守所在地法律法规。

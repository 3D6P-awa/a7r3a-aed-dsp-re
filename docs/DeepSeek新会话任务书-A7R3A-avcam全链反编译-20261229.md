# DeepSeek 新会话任务书：A7R3A av-cam.bin 全链静态反编译（2026-12-29 晚）

## 0. 一句话

对 **A7R3A 自己的 `av-cam.bin`**（18,381,424 B，基址 0x635c6000）做静态反编译/反汇编调查，覆盖 `av-cam.bin` 里整条 AED 栈：**输入提交 → FC/aed 调度前端（候选 ROI / 层选择 / 选档）→ 结果链（48B → AedResult → 阈值/转换/显示/发送）→ 下游 `getAnimalEyeParam → FC_YC_FACE_INFO → AF`**。产出地址、字段、阈值、规则；回答“换 N0–N7 鸟眼权重后下游是否自动适配”，并顺带把 b0 层调度、ROI 选档阈值等 U 收掉。**只读静态分析，不改原文件，不训练，不写 Flash。**

> 说明：上一版任务书只写了“下游”一段——因为 `ResultCalculator / ResultConverter / AedDisplayEyeCalculator / ResultSender / getAnimalEyeParam / FC_YC_FACE_INFO` 这些 RTTI 字符串全都在 `av-cam.bin` 里找到（见 §3），所以它们就是 `av-cam.bin` 的代码。本版把范围扩回整条链。

## 1. 硬约束

- `av-cam.bin` 只读；新建分析脚本/报告，不改旧文件/旧报告。
- 结论标 `D/已证实`、`C+/宿主离线`、`U/未知`；中文。
- **不要照搬 R3 的地址**：A7R3A `av-cam.bin` 与 R3 不同（18,381,424 B vs 18,268,416 B），地址必须用 A7R3A 自己的。
- 不提 Pico（已移出范围）。
- 目标约束：N0–N7 重训为鸟眼；人眼不走 `sa_aed`；猫狗可放弃；门禁仍 `NATIVE_TRAINING_BLOCKED_U / INCOMPLETE_U`。

## 2. 资产与基线

### 2.1 A7R3A av-cam.bin

- 路径：`E:\Agent\a7r3a-research\n3_extracted\av-cam.bin`
- 18,381,424 B；SHA-256 `775d8dac2cf09bdedb20259c14276575f50022445fe423d85f4b7f1272167adf`
- 基址 **0x635c6000**；**VA = 0x635c6000 + 文件偏移**（Stage42/43 已确认）
- 同目录：`vmlinux.bin`（3,991,552 B）、`sabin/`（含 sa_aed.bin）；A7R3A 的 `sa_aed.bin` 与 R3 逐字节相同（1,080,708 B，SHA-256 `a3e0d18dea450b1faf49ace7cba0ba1eb1cd3f118b88d21e076438b584a2e93d`）

### 2.2 A7R3A 已核实的 AED 地址（本会话，D）

- `AedDrv` 主虚表 `0x646ac6a8`，**+0x5c 槽 `0x646ac704`**，原函数 **`0x6378db01`**（setSaInputParam）
- `AedDriver` 主虚表 `0x646b38c0`，+0x08 提交槽 `0x63b000a1`，listener `0x63b001f4`
- `AedDriver` 次虚表 `0x646b38e4`，**+0x08 槽 `0x646b38ec`**，原函数 **`0x63d96a81`**
- `AedInputParam`（0x38B，与 R3 同布局）：b0/b1/b2 的 PA+宽高+stride；**ROI = 中心(cx,cy)+宽高(rw,rh)**（p10/p11）
- **w0（0x30B，12 个 32-bit 字）**：`[0]` valid 字节；`[1]` score Q16；`[2..7]` P1,P2,P3（x,y Q16）；`[8..10]` 三个角度 Q16 度；`[11]` = `param[13]` tag
- 真机拉到的同帧样本在 `E:\Agent\backbone_work\a7r3a_v5\*_good\`（13 个），可随时对照字段
- 同帧抓取链：`aed_sync8` 纯 RAM 钩子（当前地址见主任务书 §4）；内核 VA=PA+0x60000000

### 2.3 R3 参考报告（A 开发者，R3 v3.00 地址，**不能直接当 A7R3A 地址用**）

- 报告：`E:\Agent\另一位R3开发者A协助\文件2\A7R3-v210-v300-v310-AED-DIFF.md`
- **本地 R3 av-cam 文件也在**：`D:\The sony agent\research\firmware\unpacked_a7r3\firmware.tar_unpacked\0700_part_image\dev\nflasha3_unpacked\av-cam.bin`（18,268,416 B，SHA-256 `35e3ff3f931fa725928ab8c7493d4b9842e1f90c3fa7b90ab4e23274256dd800`）。**注意**：这份 R3 av-cam 与报告里 v3.00 的 18,218,228 B 不同，具体对应哪版固件先确认（报告称 v3.00→v3.10 对焦/动物眼无改动，只有闪光灯菜单小改）；对照时以实际字节为准。
- 结论：v3.00 一次性引入 AED + STAPLE；`av-cam.bin` 新增 12 个 `FC/*.cpp`（7 AED + 5 STAPLE）；结果最终经 **`Camera::FC_Sync::getAnimalEyeParam()`** 汇入统一 **`FC_YC_FACE_INFO`**，**复用人脸/人眼的绿框与相位追焦管线**；v3.00→v3.10 无对焦/动物眼改动。
- R3 已还原的链路语义（供对照）：
  - 数据流：`PRC 金字塔 → SequenceMonAnimal (SearchRegionResolver 3×3 网格+尺寸表→5 组 28B ROI；RegionProvider 评分→1~3 ROI；STAPLE 回喂) → AedDriver (60B IDT 消息: 3×12B 图像描述 + 28B ROI) → sa_aed.bin → AedResult 0x54B → ResultCalculator/ResultConverter/AedDisplayEyeCalculator → getAnimalEyeParam → FC_YC_FACE_INFO`
  - `AedResult` 0x54 B；`ResultStore<AedResult>` 环形 10×0x100 B（有效数 `[r0+0xa04]`、游标 `[r0+0xa00]`）
  - `AedDriver::slot1c`（R3 `0x63af111c`）→ `0x63d81092`：**48B SA 原始输出（12×4B）→ AedResult 0x54B**（映射表见报告 §6 行 238–245）
  - Q16→float helper（R3 `0x63af1ea4`）：`(float)(int32)r0 * (1.0f/65536.0f)`
  - `ResultCalculator` 核心（R3 `0x63af4514`）：遍历 0x54B 项（步距 0x54），**float score `[r3+4]` 与阈值 `[vptr+0x60]()`** 比较；并调用 `AedDisplayEyeCalculator`（`vptr+0x0c`）生成显示眼框
  - 原始 48B → AedResult 偏移：`+0x2c`→`+0x00`（状态/region_id/标志）；`+0x04`→`+0x04`（score float）；`+0x08,+0x0c`→`+0x24/+0x28/+0x2c`（坐标组 1）；`+0x10,+0x14`→`+0x30/+0x34/+0x38`（坐标组 2）；`+0x18,+0x1c`→`+0x3c/+0x40/+0x44`（坐标组 3，双写一份）；`+0x20,+0x24,+0x28`→`+0x48/+0x4c/+0x50`（3 个辅助 float）
  - R3 虚表地址（参考）：`ResultCalculator` typeinfo `0x646ee584` / vtable `0x6468e394`；`ResultConverter` `0x646ee598` / `0x6468e3c4`；`AedDisplayEyeCalculator` `0x646ee45c` / `0x6468deac`

## 3. 本会话已定位的 A7R3A 起点（D：字符串/RTTI 实测）

脚本：`E:\Agent\backbone_work\a7r3a_avcam_aed_strings.py`、`a7r3a_avcam_rtti_ctx.py`、`a7r3a_avcam_aed_vtables.py`、`a7r3a_avcam_aed_frontend_rtti.py`

### 3.1 源文件名（VA，对应 R3 报告的 12 个 FC/*.cpp）

- `FC/aed/aed_driver.cpp` `0x63f76f78`
- `FC/aed/fc_seq_mon_animal.cpp` `0x63f76fa1`
- `FC/aed/region_provider.cpp` `0x63f76fd8`
- `FC/aed/result_calculator.cpp` `0x63f7704f`
- `FC/aed/result_sender.cpp` `0x63f77103`
- `FC/aed/search_controller.cpp` `0x63f7712e`
- `FC/Alg/fc_alg_staple_handle_controller.cpp` `0x63f7842e`
- `FC/Alg/fc_alg_staple.cpp` `0x63f78499`
- `FC/Drv/fc_drv_staple.cpp` `0x63f7963a`
- `FC/Feature/fc_feature_mon_obj_for_animal.cpp` `0x63f7984c`
- `FC/Seq/fc_seq_mon_object_staple.cpp` `0x63f7b96e`
- `FC/Seq/fc_seq_track_init_staple.cpp` `0x63f7bd2f`

（`result_converter.cpp` 未单列，可能该类实现在别的 cpp；由 RTTI 类名定位即可。）

### 3.2 关键字符串（VA）

- `getAnimalEyeParam` `0x63f837b8`（上下文：`void Camera::FC_Sync::<unnamed>::getAnimalEyeParam(const Camera::SyncModuleDataAll*, const Camera::IDT::AnimalFaceData&, __uint8_t, Camera::FC_Sync::FC_YC_FACE_INFO*)`，`fc_sync_main.cpp`）
- `FC_YC_FACE_INFO` `0x63f8382c`；`AnimalFaceData` `0x63f837ff`
- `SequenceMonAnimal` RTTI 名 `0x63f7f60a`（另有 `0x63f7f53c`）；`RegionProvider` `0x63f7f62a`；`SearchRegionResolver` 名单 in `0x63f7f72a/0x63f7f76e`；`ResultStore` `0x63f7f57c/0x63f7f5c0`；`StapleTrackingResult` `0x63f7f58e`
- RTTI 名：`ResultCalculator` `0x63f7f670`；`ResultConverter` `0x63f7f6b7`；`AedDisplayEyeCalculator` `0x63f76f09`；`ResultSender` `0x63f7f6fa`；`ResultConverterIFE` `0x63f7f693`
- `DETECTION_TARGET_MODE` `0x63f89516`（PARAMID 相关）

### 3.3 已定位的 A7R3A vtable / typeinfo（字符串→typeinfo→vtable）

| 类 | typeinfo VA | vtable VA | 虚函数指针（vtable+0x08 起的原始字） |
|---|---|---|---|
| `Camera::FC::SequenceMonAnimal` | `0x64714c60` | `0x646b3cd0` | `0x63b02289, 0x63d97823, 0x63d975f7, 0x63d975ed, 0x63d975cf, 0x63d97641, 0x63b01d89, 0x63b01df5` |
| `Camera::FC::aed::RegionProvider` | `0x64714ce4` | `0x646b3d08` | `0x63b01f41, 0x63d97713, 0x63d983af, 0x63b028a1, 0x63d98403, 0x63b02879, 0x63d97911, 0x63b02ce1` |
| `Camera::FC::aed::ResultCalculator` | `0x64714cf8` | `0x646b3d50` | `0x63b03711, 0x63b03941, 0x63b03091, 0x63d9884f` |
| `Camera::FC::aed::ResultConverter` | `0x64714d0c` | `0x646b3d80` | `0x63b03a05, 0x63d98f5d, 0x63d991ab, 0x63d98f47` |
| `Camera::FC::aed::AedDisplayEyeCalculator` | `0x64714bd0` | `0x646b3868` | `0x63afffdd, 0x63d9693d, 0x63d96819, 0x63d96811` |
| `Camera::FC::aed::ResultSender` | `0x64714d20` | `0x646b3db0` | `0x63b03e2d, 0x63d993f3, 0x63b0419d` |
| `...::ResultCalculatorIFE` | `0x64714d04` | `0x646b3d68` | `0x63b039ed, 0x63d98f6f, 0x63abe3a5 ...` |
| `...::ResultConverterIFE` | `0x64714d18` | `0x646b3d98` | （待 dump） |
| `...::SearchRegionResolver` / `SearchController` | 待定位 | 待定位 | 字符串在，类名需按实际 mangled 名/xref 找 |

注：`0x63abe3a5` 反复出现，疑似纯虚/占位；槽位函数签名/语义均**待反汇编确认**。

### 3.4 工具

- Python：`C:\Users\18793\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`（无 capstone）
- capstone 5.0.7 可用：`$env:PYTHONPATH='E:\Agent\wb-research\pylibs'`（已测）
- Ghidra 11.3.2：`E:\Agent\a7r3a-research\ghidra\ghidra_11.3.2_PUBLIC`；工程 `E:\Agent\a7r3a-research\ghidraproj\cp.gpr`（先确认是否就是 A7R3A av-cam 的工程；数据库 2026-11-23 建）
- 参考脚本：`E:\Agent\backbone_work\a7r3a_dump_vtables.py`
- 本环境无 Unicorn；以静态为主

## 4. 调查范围（`av-cam.bin` 里整条 AED 栈）

### A. 输入与调度前端（FC/aed，av-cam 内）

- `AedDriver / AedDrv`（提交路径已核实：`0x6378db01`、`0x63d96a81`、`0x63b000a1`、`0x63b001f4`）
- `SequenceMonAnimal`、`RegionProvider`、`SearchRegionResolver`、`SearchController`
- 要回答：候选 ROI 怎么生成（3×3 网格 + 尺寸表？）、`RegionProvider` 权重/状态/距离怎么评分排序、1~3 个 ROI 怎么选、**b0 层怎么选**（160×90 / 160×106 / 320×180 / 320×213 / 640×360 / 640×426）、**ROI 窗口大小怎么定**（是否代码里有 3.1×眼距→8 倍数 64..120 的换算/阈值）、候选与 job 的排队/胜负规则。

### B. 结果链（FC/aed，av-cam 内）

- `48B raw → AedResult 0x54B → ResultCalculator（score 阈值 [vptr+0x60]）→ ResultConverter → AedDisplayEyeCalculator → ResultSender → ResultStore`
- 要回答：逐字段映射、Q16→float、阈值数值/来源、坐标变换与几何检查、显示框规则、是否与 R3 同构。

### C. 下游

- `getAnimalEyeParam → FC_YC_FACE_INFO → AF` 采纳链；额外 gate（`af_area_num`、`af_area_diff`、`defocus`、`faceAngle`、镜头能力位等）；A 报告 §3 提到的动物眼排他规则；STAPLE 是否回喂 ROI。
- 要回答：换鸟眼权重后下游是否自动适配、哪里会被拦。

### D. 参数/菜单 wiring

- `PARAMID_DETECTION_TARGET_MODE`（HUMAN / ANIMAL_COMMON）、`PARAMID_ANIMAL_EYE_FRAME_MODE`、`PARAMID_INTERNAL_EYE_AF_MODE` 在哪里检查/下发；是路径开关还是结果过滤。

## 5. 调查问题（按优先级）

**Q1（前端与调度）** `SearchController / RegionProvider / SearchRegionResolver / SequenceMonAnimal` 如何生成和挑选 ROI 候选？b0 层怎么选？ROI 尺寸 3.1×眼距、8 倍数 64..120 的换算/阈值在代码哪里？（收掉 U：b0 层调度、选档阈值）
**Q2（输入提交）** 60B IDT 消息 / `AedInputParam` 0x38B 在 av-cam 的构造点；ROI 中心/宽高如何从候选变成 p10/p11；多 ROI 与 job/ring 的对应。
**Q3（结果映射）** A7R3A 的 48B → AedResult 0x54B 函数与字段映射，是否与 R3 逐字段同构。
**Q4（阈值/几何/类别）** ResultCalculator 的 score 阈值（`[vptr+0x60]` 对应 A7R3A 哪个槽/函数、值、来源）；ResultConverter/AedDisplayEyeCalculator 对 P1/P2/P3 做什么变换、有无最小眼距/角度/face box 检查；有无类别/类型位判断；`DETECTION_TARGET_MODE` 在哪检查。
**Q5（下游 AF）** `getAnimalEyeParam` 到 `FC_YC_FACE_INFO` 的字段映射；AF 采纳 gate；镜头能力位排他规则；STAPLE 回喂；鸟眼是否会被卡。
**Q6（换权重影响面）** 纯数值替换哪些自动工作、哪些要调阈值/参数、哪些需要改代码（尽量证明不需要）。
**Q7（函数地图）** 产出 FC/aed 各源文件的函数地址清单（vtable 槽 + 调用点 + 字段偏移），供后续参考。
**Q8（可选）** A7R3A 与 R3 的差异清单。
**Q9（A7R3A↔R3 同构核验）** 对关键函数（ResultCalculator 阈值、ResultConverter、AedDisplayEyeCalculator、getAnimalEyeParam、SearchController/RegionProvider）做归一化函数比对：**只差重定位（同逻辑）还是逻辑有变（差异清单）**。结论必须按函数给出，不能整体拍脑袋说“一样/不一样”。

## 6. 方法建议

1. 复核资产 SHA、基址；确认 Ghidra 工程对应 A7R3A av-cam。
2. 用 RTTI 链（字符串→typeinfo→vtable）定位类，dump 全虚表；对每个虚函数做 Thumb 反汇编（capstone，注意最低位 1 = Thumb）。
3. 对关键字符串（源文件名、类名、`getAnimalEyeParam`、`fc_sync_main.cpp`）做 xref：搜 4 字节小端字面量池 + 找引用它的代码 / BL 目标。
4. 反汇编/反编译关键函数（Ghidra headless 或 capstone 片段）；记录：地址、指令、字段偏移、常量、调用关系。
5. 与 R3 报告对比：同构部分引用 R3 语义，差异单独列出。
6. **A7R3A↔R3 函数级归一化比对（回答“怎么知道和 R3 一样”）**：
   - 两侧用类名 RTTI → typeinfo → vtable 定位同类、同槽位函数（R3 可先用 A 报告里的 vtable 地址；A7R3A 用 §3.3 的地址）；
   - Capstone Thumb 反汇编 → 归一化：分支绝对目标换算为函数内相对偏移/标签；literal pool 里的绝对指针解析为目标符号（函数/数据）；数值常量保留原样；
   - 比较：指令 opcode 序列、调用图（callee 集合）、字符串引用、常量位模式（尤其 float 阈值）；给出匹配率与差异列表；
   - 判定：匹配率≥99% 且差异仅为重定位 → “同逻辑（C+）”；有实质差异 → 逐条列出差异地址与语义，**A7R3A 的行为以 A7R3A 自己的代码为准**；
   - 注意：`sa_aed.bin` 已逐字节相同（D），所以模型/DSP 侧不用比；要比值的是 av-cam（AP 侧）代码。
7. 可选运行时确认（不改相机）：A7R3A 当前挂 `aed_sync8`，可用 `/dev/mem` 读内存验证；本任务以静态为主。
8. 按 Q1–Q9 产出报告。

## 7. 报告格式要求

- 一条结论一条证据（地址、指令、调用点、字段偏移、常量值）。
- 标 D/C+/U；未验证不写死。
- 大段反汇编不贴，给地址 + 关键几条。
- 建议报告文件名：`E:\Agent\A7R3A-avcam全链反编译-20261229.md`

## 8. 文件索引

- 本任务书：`E:\Agent\DeepSeek新会话任务书-A7R3A-avcam全链反编译-20261229.md`
- 主任务书（技术侧闭合）：`E:\Agent\DeepSeek新会话任务书-A7R3A-技术侧闭合-20261229.md`
- A 开发者 R3 报告：`E:\Agent\另一位R3开发者A协助\文件2\A7R3-v210-v300-v310-AED-DIFF.md`
- A7R3A av-cam：`E:\Agent\a7r3a-research\n3_extracted\av-cam.bin`
- 钩子源码：`E:\Agent\backbone_work\a7r3a_cap_src\`（aed_sync8.c、a3_unhook*.c、build_module.py 等）
- 本会话新分析脚本：`E:\Agent\backbone_work\a7r3a_avcam_aed_strings.py`、`a7r3a_avcam_rtti_ctx.py`、`a7r3a_avcam_aed_vtables.py`、`a7r3a_avcam_aed_frontend_rtti.py`
- 旧参考：`E:\Agent\backbone_work\a7r3a_dump_vtables.py`
- 进展文档：`E:\Agent\A7R3A-LiveHook-进展-20261229.md`

## 9. 一句话待办

**对 A7R3A av-cam.bin 做全链静态反编译：输入提交 → FC/aed 调度（候选 ROI/层选择/选档）→ 48B→AedResult→ResultCalculator/Converter/DisplayEye/ResultSender → getAnimalEyeParam→FC_YC_FACE_INFO→AF，给出地址+字段+阈值+规则，并回答换鸟眼权重后下游是否要动手。**

## 10. 完成标准（DoD，静态版）

报告必须逐条给出以下答案，每条带地址/指令/常量作为证据并标 D/C+/U：

1. **score 阈值**：ResultCalculator 的阈值在 A7R3A 的地址、函数、数值/来源（常量、参数还是配置）；以及它与 R3 是否同构（Q9）。
2. **类别/模型判断**：下游是否读任何类别/类型位；`DETECTION_TARGET_MODE` 是路径开关还是结果过滤；是否有“必须两只眼 / 头部朝向”等猫狗式假设。
3. **几何/一致性检查**：ResultConverter、AedDisplayEyeCalculator 对 P1/P2/P3 做了哪些变换与检查（最小眼距、角度、face box 等）。
4. **AF 采纳 gate**：`FC_YC_FACE_INFO` 之后到 AF 之间的全部 gate（af_area_num、af_area_diff、defocus、faceAngle、镜头能力位等），以及 STAPLE 是否回喂 ROI。
5. **换权重影响面清单**：纯权重替换自动工作的部分 / 需要调参数（阈值）的部分 / 需要改代码的部分——尽量给出“不需要改代码”的证据，列出所有可能拦住的点。
6. **调度侧**：b0 层选择规则、ROI 尺寸与眼距的关系（3.1× 眼距 / 8 倍数 64..120）在代码里的位置；如追不到，给出 first-missing（哪个函数/哪层数据断的）。

拿不到运行时行为（例如“AF 实际是否采纳鸟眼”）的，明确写 U 并说明需要什么运行时数据——静态报告只对代码语义负责。

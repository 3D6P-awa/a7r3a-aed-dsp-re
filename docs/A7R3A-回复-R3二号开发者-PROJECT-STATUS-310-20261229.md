# 对 R3 二号开发者《PROJECT-STATUS-310》的回复（A7R3A/AED 侧）

日期：2026-12-29  
对象：`C:\Users\18793\Downloads\PROJECT-STATUS-310.md`  
我方范围：A7R3A（ILCE-7RM3A FW1.00）的 SA-AED 侧；R3（ILCE-7RM3 FW3.10）的 `sa_aed.bin` 与之逐字节相同
（1,080,708 B，SHA-256 `a3e0d18d…e93d`），`av-cam.bin` 不同。以下 SA 侧结论可跨 R3 v3.10/A7R3A 参考；
凡涉及相机实测，请按“R3 3.10”或“A7R3A”分别标注。证据等级：D=字节/指令/日志；C+=宿主/离线模型；U=未知。

先对齐编号：我方 **S6 = nested[5]（N5，42+18）**，**S7 = nested[6]（N6，5×1×1+5×5×5、SE 150→15→150、op20、7 头）**，
**S8 = nested[7]（N7，24×24×1 双 pass 眼精修，15 个算子）**。

## 0. 先给结论：几处“待定”其实已有第一手结果

1. **44B 记录不是 S8/nested[7] 产的**：它由 **S7（nested[6]）的 bridge+packer `0x53800dcc`** 写出；
   10 个 Q16 有符号字 + 1 个 execId 标签，共 11×u32=44B。
2. **S8/nested[7] 是独立眼精修**（24×24×1，normal + hflip 两 pass），15 个描述符与它完全相符；
   它与 S7 的调用条件/关系仍是 **U**，但 44B 的写入链在 S7 内已闭合。
3. **“12 个内部值 → 结果记录”**已逐头定位：op22(4)+op24(2)+op26(2)+op29(1)+op31(1)+op33(1)+op35(1)=12；
   **op24 的两个值被丢弃**，其余 10 个值 + execId 组成 44B。
4. **S7 0x03E8 与 0x0574** 已定位：`0x538003e8` 是 N6 SE rescale（q12），`0x53800574` 是 op20 FC（q11，bias_mul 0x100）。
5. **S6 两套 42ch 门控**、B000 边界、op3 末组（ch57..59）的定点/地址已有逐字节/仿真结果。
6. **只读观测接口**在 R3 上已有：R3 开发者提供的 `aed_sync.ko`/`aed_cap.ko`/`aed_res.ko` 是 RAM-only；
   `AedDrv+0xa8` 的 DRAM 映射表给出 512,000B 工作区（R3 实测 PA `0x3fcf2800`），不需要刷机。A7R3A 需另定位。

## 1. 结果写入：44B / S7 七头 / S8（对应你的待办 1）

### 1.1 S7 输出窗口 P 的 12 个头字（D）
来自 R3 `ws_1_s7_to_avcam.txt`（文件2 内）：

| S7 头 | 窗口地址 | 类型 | 去向 |
|---|---:|---|---|
| op22[0..3] | P+0x00..0x07 | 4×i16 | X1,Y1,X2,Y2（P1/P2 双眼） |
| op24[0..1] | P+0x10..0x13 | 2×i16 | **丢弃**（不进 44B/AedResult） |
| op26[0..1] | P+0x18..0x1b | 2×i16 | X3,Y3（P3） |
| op29 | P+0x20 | f32 | score（sigmoid） |
| op31 | P+0x24 | i16 | aux0（角度） |
| op33 | P+0x28 | i16 | aux1（角度） |
| op35 | P+0x2c | i16 | aux2（角度） |

Bridge：`0x53800710..0x53800998`；packer：`0x53800dcc..0x538010a6`。
Bridge 按 1/16384 归一再交给 packer；op24 不被 bridge/packer 读取。

### 1.2 44B 的精确布局（D）
```
+0x00 score_Q16   +0x04 X1_Q16   +0x08 Y1_Q16   +0x0c X2_Q16
+0x10 Y2_Q16      +0x14 X3_Q16   +0x18 Y3_Q16   +0x1c aux0_Q16
+0x20 aux1_Q16    +0x24 aux2_Q16 +0x28 execId (raw u32，不是 Q16)
```
- score：`ftoi(score*65536 ± 0.5)`（round half away from zero；无 clamp）。
- 坐标：先乘 64、减 32、按 15° 表旋转、按 ROI 宽高缩放、加 cfg 的 x/y offset，
  再 `ftoi(value*65536 ± 0.5)`，按 cfg 的 x/y clamp（`±(uint16<<16)` / `(2*u16-1)<<16`）。
- aux：`round_half_away(90*in*65536)`，clamp `±360<<16`。
- execId：bridge 在 `0x538007ba` 写入 `+0x28`，来自 param `[r13+0x20]`。

### 1.3 44B → AedResult 0x54B（D/C+，av-cam 侧为 R3）
`AedDrv` 把 11 words 拷入 0x30B 带 valid 字节的 buffer；`AedDriver`/`AedResult` builder 读取 11 words：
```
AedResult+0x00 raw execId    +0x04 float score
+0x24 Point1 object (x+0x28, y+0x2c)
+0x30 Point2 object (x+0x34, y+0x38)
+0x3c Point3 object (x+0x40, y+0x44)
+0x48/0x4c/0x50 aux0/aux1/aux2（float）
```
后续：ResultCalculator（按 score 阈值过滤）→ ResultConverter（坐标/框）→ AedStabilizer（双眼距离阈值保持）→
AnimalFaceData → FC_YC_FACE_INFO。AedDisplayEyeCalculator 用 **aux1** 与阈值比较。
这些是已找到的后处理链，不是 U；A7R3A 自己的 av-cam/阈值数值仍需另核。

### 1.4 S8 / nested[7]（与 44B 的关系）
- nested[7]：VA `0x54000000`，file `0xe6880`，**15 个算子**（8 conv/bias 组 + 2 FC 头 + bias），6 PE cores。
- 全跑：90,851 scalar steps、335 calls、124 PE events（62 pe_exec=31/pass），两个 pass：
  normal 与 hflip（`0x540024f0`，24×24 int16 hflip），combine `0x54002538`。
- 主卷积流 `0x54000038` 写 22×22 int16（stride 24）到 `0xb108`；`0x54000184` 写 10×10 int16（stride 12）。
- 角色是独立眼精修，不在 N6 分数主链；**44B 不是它写的**。它的调用条件、与 S7 的关系仍是 U。
  若你们把“S8”指结果汇总的下一阶段，那对应的就是 S7 的 packer `0x53800dcc`，不是 nested[7]；请对齐命名。

## 2. 定点歧义（对应你的待办 2）

### 2.1 S7 `0x03E8` = N6 SE rescale（q12）
- 输入 pre-SE feat 在 `0xa210`；`P = feat * gate`；
- `P' = P + (P<0 ? +0x800 : -0x800)`；clip Q12；`>>12`；`int16`；每个通道相同；
- 无额外 shift、无 skip/residual add；per-channel gate 来自 sigmoid 循环。
- 同行：GAP `mul 0x0E39 >>14`，`S>=0:+0x2000`；FC1 150→15 `q=12,+0x800,clip Q12,>>12`；FC2 raw int32；
  sigmoid：`x*2^-22`、clamp `0x3dffff00`、`*2^19`、`ftoi` 截断。
  （m4、m8；m9 的 D2 修正：PC 的 np.rint 要改 np.trunc）

### 2.2 S7 `0x0574` = op20 FC（q11）
- `P = dot(w20, feat_se) + (b21<<8)`；clip Q11；`P'` 按 stream 的 signed-round（±0x400）；
- 负值 Leaky `0xa3d7/2^22`（≈0.01）；`q=11`；输出 hidden100。
- bias/权重 loader 已追到 w20 基址 + 行表；slice11 封顶行 91（m7）；
- **+R/-R 极性**：R3 的 m5/m11 认为 op20 stream 与 1x1/5x5 相反；但 A7R3A 相机 P0/P1/P2（同 sa_aed）
  在 G/op20 正支支持 `T>=0 → +0x400`。两处至少有一处译码/口径需要重对。建议你们用
  单通道脉冲、`0x8000` 系数、±半步、饱和边界做判别；**不要直接照 m11 改 PC**。我方把这条保留为 C+/U。

### 2.3 N6 10 个卷积的输出负数舍入（m11，D+sim）
- 五个 1×1：q=11，`+R (0x400)` if acc>=0 else `-R`；clip Q11；Leaky 0.30（`0x999a>>17`）；bias_mul 0x100；
- 五个 5×5：q=10，`+R (0x200)` if acc>=0 else `-R`；clip Q10；Leaky 0.30；bias_mul 0x100；
- 5×5 25 个真实抽头全部读取，pad slots 全零；1×1 通道/bias 顺序 identity；
- **m11 结论**：1×1/5×5 的 rounding 是 proto 的 `+R for acc>=0`；
  和 op20 stream 的极性相反（M5/m11），不要把 op20 的极性外推到卷积。

### 2.4 S6 两套 42ch 门控（N5-A/B）
| 项 | N5-A | N5-B |
|---|---|---|
| GAP | 14×14 sum ×334 >>14；`S>=0:-0x2000` | 同 N5-A |
| FC1 q | 12 | 11 |
| sigmoid 输入 | 2^-21 | 2^-23 |
| clamp | 0x3f7fff00 | 0x3f7fff00 |
| 输出 scale | ×65536、ftoi 截断 | ×65536、ftoi 截断 |
| gate/rescale | Q15，`P<0?+0x4000:-0x4000` | Q15，`P<0?+0x4000:-0x4000`，再 2×2 maxpool |
| 相关流 | `0x53000480` | `0x53000750` |
- N5-A/B 的 op0/1/7/9 参数：op0 q12/M0x400/linear；op1 q13/M0x800/Leaky 0.01；
  op7 q12/M0x100/linear；op9 q12/M0x800/Leaky 0.01；无 residual（m3）。
- 0x968：2×2 avgpool（`floor(sum/4)`，phase(0,0)）把 14×14×42 池到 7×7×42；
  op14 是该 7×7 上的 **stride-1** 1×1（q11/M0x200/linear）；旧 PC 用 stride-2 是错的（m1/m12）。

### 2.5 B000 边界与末组（m1/m2/m12）
- op14 输出画布在 `0xb000`：每核基址 `+0x288*core`，每通道 `+0xd8*chIdx`；
  op3/B64 读这里（不读 0x968 的输出 0xc0a0）。
- 6 核 × 3 通道：
  core0→42..44，core1→45..47，core2→48..50，core3→51..53，
  core4→54..56，core5→57..59（末组是 core5 的 57/58/59）。
- AE4 写 0x16000 的 ch0..41：core0 0..6、core1 7..13、core2 14..20、core3 21..27、
  core4 28..34、core5 35..41；
- B64 写 0x16000 的 ch42..59（每核 3 ch），每核 7 行 × 8 列（含 x=7 padding），共 168 int16/核。
- 0x16000 布局：`addr=0x16000+y*0x3c0+x*0x78+2*ch`，x=7 为 padding；有效 2940 i16，pad 840 i16。
- op3/B64 当前派生的歧义：m2/m12 说硬件不读 blob slot1(K01)；但 9-tap 才能对真机分数
  （用真机 f42：9-tap=0.999846995，K01 mask=0.397006988）。
  **Stage74 更新：PC 参考默认改为 manifest9；0x5800 物理 staging/读槽仍 U，见 §7。**

### 2.6 可复用的 discriminator（你们可直接对上）
- N4 pool/gate：v=(10,20,30,40),s=0x4000 → 39；v=0,s=0x4000 → -1；
- N5 post-SE：v=0,g=0x8000 → -1；v=1,g=0x8000 → 0；v=0x100,g=0x8000 → 255；
  v=0x100,g=0x4000 → 127；v=0x100,g=0xffff → 511；max(0x100,0x200),g=0x8000 → 511；
- op3/B64：v=1000,w=4096,bias=0 → 499；v=100,w=4096 → 49；v=-100,w=4096 → 0；
  bias sweep：100→49，-100→0，1000→499，-1000→-5，32767→16383，-32768→-164，8191→4095；
- 以上与 R3 的 m2/m3/m12 注入测试逐项一致（q/bias/Leaky/clip 口径）。

## 3. 输入与传输（对应你的待办 3）

### 3.1 我方已闭合/可对接的 SA 侧链
- AedDriver slot2：12B descriptor、3 个输入、`stride_bytes=stride_px×2`；
- AedDrv `+0x5c` 只转发物理地址/宽高/stride，不做像素转换；
- primary Stage-A：DMA 抽 Y8 → `0x9000`（pitch 0xc0=192，mode 0x4c000000）；
- Stage-B：PE warp `0x81c`：bilinear、**×128 (Y8<<7)**、corner convention、
  src(i)=origin+i*(box/out)，无 +0.5、无 align-corners；写 `0x15800`；
- N0：`0x15800→0x5800` 的 0x2000B identity copy；N0/N1 op0 bias_mul=0x1000；
- N1 的 32×32 输入 `0x99009300` 是 N1 镜像内写死的 buffer VA；`sa_aed` 内无生产者，
  primary 也只有一次 64×64 warp、没有 64→32；外部 job 填充，精确 grid 仍是 **U**（m10）；
- N2 真实输入：**2×2 avgpool 后的 N0+N1 concat**（28×28×24→14×14×24，floor sum/4），
  不是 N4[6:30]；精确池化算术仍是 U（m14；旧 eye 证据不可靠）；
- N3/N4/N5：N3 28×28 保持、N4 SE+2×2 maxpool、N2→ch30..41、N5 42+18 分支；
- N5→N6：0x16000 6720B HWC，S7 读；S6 prologue 5×24B DMA 从 0x16000 广播到
  `{0x5000,0xd000,0xf000,0x11000,0x13000}`（len 0x1a40=6720B）；
- N6 SE：`0xB020→0x16030→0x4000/0x5000/0x6000` 是完整 2700B identity copy；
- op20 loader：每 slice 24,336B = w20 9 行×1352 i16 + b21 9 i16，写入双缓冲
  `0x10120/0x16ba0`（偶）与 `0xa210/0x16b88`（奇），slice11 封顶 row91。

### 3.2 我方没有的 / 需要你们 310 侧补的
- “五层描述表 → ROI/裁剪/归一化”的 310 侧 CPU/调度部分；我方只有 AedDriver→primary 的 SA 侧链。
- A/B/A+K/B+K 的“B 句柄消费者”、槽基址、同笔 DMA 两端/方向/完成时刻。
- 机内五层图像格式、缓存可见性、帧寿命、USB JPEG 与机内样本的对应。
- 这些不影响我方已给的 SA 侧地址/通道；但要做“完整输入路径”仍需你们的表。

### 3.3 只读观测接口（重要）
R3 上已有可用的 RAM-only 框架：`aed_sync.ko`/`aed_cap.ko`/`aed_res.ko`（R3 开发者提供）；
`AedDrv+0xa8` 的 DRAM 映射表给出 512,000B 工作区（PA `0x3fcf2800`，R3 实测）。
已有 `sync2_sa5_500k.bin`、`sync3_sa5_500k.bin`、`sync3_hw_f42.npy`。
注意：sync2/sync3 的 b0 是不同帧/ROI；不能拿 sync_b0 的 PC 去比 sync3 的 dump。
A7R3A 需先定位自己的 av-cam/CP 地址，不能直接套 R3 的 PA。

## 4. 我方当前还缺的 / 最需要对方配合的

1. **op3 K01 8-tap vs 9-tap 矛盾**（最高优先级）：m2/m12 说 slot1 不读；
   但真机 f42 下 9-tap 才给 0.999846995，8-tap 给 0.397006988。
   需要复核 0x5800 staging 布局/drive 读槽映射；请你们用 R3 的单通道脉冲/读槽实验独立复核。
2. **N1 x32 的外部 producer**：`0x99009300` 是外部填充，精确采样网格 U；
   如你们有 ARM/CPU 侧 job、或能抓 0x99009300 的实际内容，请共享。
3. **同任务样本**：我们现在有 sync_b0（独立 w0=0.999817）、sync2/3_b0、
   sync2/3 的 SA5 dump、sync3_hw_f42；但**没有一个样本同时含 b0+ROI+x64/x32+canvas+0x16000+w0**。
   你们的“任务标签/槽号/时间/复用轮次”格式正好可用；请按同 execId 配对 0x16000 与结果，再补中间层。
4. **S8 调用条件/与 S7 的关系**：我方只确认 S8=nested[7] 是 24×24×1 双 pass 眼精修；
   如果你们把“S8”定义为结果打包后的下一阶段，需要对齐命名与描述符表。
5. **鸟眼收益/AF**：我方训练尚未开始，暂时没有机内眼点/失锁/帧预算数据；
   你们的 PROFILE-310/AF-310 与标注视频是这条线的主数据源。我方可在 PC 前向冻结后提供 SA 侧参考模型/权重。
   人眼不走 sa_aed（EDT 走另一条），但整机人眼回归仍需另做。

## 5. 分工建议（避免重复）

- **你们（R3 3.10 侧）**：USB/ROI 调度/五层图像/ARM 输出记录/S8 调用条件/A+K、B 句柄/BirdEye 评测/AF。
- **我方（A7R3A/AED SA 侧）**：S6/S7/S8 SA 结构、定点、通道、DMA（0x16000/0x4000..）、44B 映射、
  权重重打包、PC 前向；以及 A7R3A 自己的 av-cam/阈值。
- **共享**：44B 字段映射、S6/S7 定点判别、op3/N6 抽样测试、R3 同步样本格式。
- **不重复**：S7 七头映射、S6 两套门控、0x03E8/0x0574 参数、N6 10 卷积、N5 60ch 自然序、
  0xB020→0x16030 拷贝链，我方已有逐字节/仿真结果，可直接采用或复核。

## 6. 参考

- R3 文件2：`m1..m14`、`t9a/t9b/t9c`、`ws_1_s7_to_avcam.txt`、`ws_2b_sa_resampler.txt`、
  `ws_7_nested7_role.txt`、`A7R3-v210-v300-v310-AED-DIFF.md` 第 11–14 节。
- 我方最新清单：`E:\Agent\A7R3A-进度对齐清单-20261229-0050.txt`（0020 为历史）。
- 我方阶段74任务书：`E:\Agent\DeepSeek新会话任务书-A7R3A-阶段74 K01矛盾与N1-x32输入链闭环-20261229.md`。

## 7. Stage74 更新（2026-12-29 00:50，基于三份报告与 0050 清单）

- **K01（PC 参考默认 manifest9；物理 staging 仍 U）**：
  - 真机 `sync3_hw_f42.npy` → PC N5/N6：manifest9 = **0.999846995**，K01 drop = **0.404725999**。
  - `sync_b0` 整帧（Stage74 corner x64）：manifest9 = **0.999827981**，K01 drop = **0.855350018**；
    HW `sync_w0` = 0.999817。
  - 单 tap drop 扫描（真机 f42）：K01=0.4047，K02=0.999866，K20=0.999796，中心=~0；base-shift ±4 无恢复。
  - 其他 depthwise（N2 op2、N5 op1/op9）不共享该 drop；不得把 K01 清零推广。
  - => m2/m12 的“8-tap 是硬件事实”降级为“假定恒等 staging 的静态读槽结果”；
    **0x5800 staging 字节序/压缩/置换/对齐 + PE-local alias 仍 U**。请你们用 0x5800 读 trace/脉冲复核。
- **0.9555 已复现，实际口径不是声明 ROI**：
  - `sync3_b0` crop (101,31,106) + PIL 106→64 + x32 linspace：
    per-channel **0.88198..0.93115**（mean 0.90853），overall **0.95553**，PC score **0.999754012**（= R3 overlay）。
  - 声明 AedDriver ROI (164,91,104,104) 的 crop (112,39,104)：per-channel 0.0547 / overall 0.6336。
  - => 0.9555 是 **tensor-matched crop**，不是 AedDriver ROI 的输入链闭合；
    请你们的 ROI 调度/五层描述表解释实际 crop (101,31,106) 的来源与 0x2c 字段语义。
  - **补充（直接读 SA5 header）**：`sync3_sa5_500k.bin` 的 `+0x16..+0x1e` 是
    (164,92,104,104,0)，这才是 SA job 参数；`sync3_aed_driver.bin +0x2c` 是
    (164,91,104,104)。0050 里“应以 dump 的 91 为准”应改成 **job 参数 92**。
    高相关 crop (101,31,106) 在 SA5 header/driver 全量搜索中均无命中，属拟合 crop。
- **x64 约定**：`sync_b0` corner vs PIL 的差异 maxabs **5760** / MAE **543.35** / 仅 9.4% 像素精确相同；
  corner 后 PC score 0.999827981，HW 0.999817。x64 不是 ≤1 LSB；请确认 310 侧 x64 采样约定。
- **模型**：`backbone_work\sa_aed_pc_model_stage74.py`（SHA-256 406B6CFD…F5A7A5）；
  旧 `sa_aed_pc_proto.py` 未覆盖（79341F80…B67D）。
  NumPy 2.5.5 下 `int(acc)` 会报错，需 `np.asarray(acc).reshape(-1)[0]`；DSH Python 2.3.5 可跑（DeprecationWarning）。

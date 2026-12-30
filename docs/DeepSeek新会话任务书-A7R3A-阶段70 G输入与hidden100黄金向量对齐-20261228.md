# DeepSeek 新会话任务书：A7R3A AED 阶段70 G 输入与 hidden[100] 黄金向量对齐

日期：2026-12-28  
工作区：`E:\Agent`  
适用：新会话接手；先读本任务书，再按“先读这些”顺序读取。  
授权边界：**只做 PC 端静态/离线分析；不连接相机、不加载或挂载固件、不写 Flash、不训练、不生成替换包、不上机执行探针。** R3 的相机数据只读使用；任何上机/R3 抓拍必须先记录为“需用户另行明确同意”，本任务不执行。

## 0. 先读这些（按顺序）

1. **当前唯一工作清单**：[A7R3A-进度对齐清单-20261228-2255.txt](<E:/Agent/A7R3A-进度对齐清单-20261228-2255.txt>)，353 行。它优先于 H3、旧 A/B、R3 整合稿和旧交接。
2. **hidden[49] 复核报告**：[A7R3A-R3新包评审-hidden49机制-20261228.txt](<E:/Agent/A7R3A-R3新包评审-hidden49机制-20261228.txt>)，349 行。
3. **H3 底稿**：[A7R3A-STATUS.txt](<E:/Agent/A7R3A-STATUS.txt>)，468 行。只作背景；其中 AE4/B64、N4/N2/N5、输入预处理等旧条目已被最新清单覆盖。
4. **R3 新包**（22:37，ILCE-7RM3 FW3.10）：
   - `E:\Agent\另一位R3开发者协助\reports\`：25 份（WS-1..7、WS-2a/b/c、T1..T7、T6b/T6c 等）。
   - `E:\Agent\另一位R3开发者协助\live_aed_dumps\sync_b0.bin`、`sync_w0.bin`、`sync_meta.json`。
   - `E:\Agent\另一位R3开发者协助\sa_aed_pc_proto.py`（616 行）、`sa_aed_weights\`、`A7R3-v210-v300-v310-AED-DIFF.md`。
5. **我方 22:50 复核脚本/数据**：
   - `E:\Agent\backbone_work\repro_sync_pc.py`
   - `E:\Agent\backbone_work\run_unit2_g_real2.py`
   - `E:\Agent\backbone_work\run_all_units_g_slice5.py`
   - `E:\Agent\backbone_work\sync_featSE.npy`、`sync_hidden_pc.npy`
   - `E:\Agent\A7R3A-codebook-t3-units-20261227.json`
   - `E:\Agent\probe_codebook_switch_t3.py`、`probe_codebook_switch_units_t3.py`
6. **A7R3A 实测历史（不能丢）**：
   - `E:\Agent\A7R3A-zero-control-merged-report-20261228.txt`
   - `E:\Agent\A7R3A-P2-postrun-analysis-20261228.txt`
   - `E:\Agent\A7R3A-ResultStore-H2-20261228.txt`
   - `E:\Agent\A7R3A-G3-negative-and-DBA-audit-20261228.txt`

## 1. 当前状态（不要重新推导）

### 1.1 目标与门禁

- 目标：不改原厂网络架构，把 `sa_aed.bin` 的 N0–N7 权重重训为鸟类眼部识别；人眼不受影响（用户确认人眼识别不使用 `sa_aed`）；猫狗能力可放弃。
- 当前门禁：`NATIVE_TRAINING_BLOCKED_U / INCOMPLETE_U`；未训练；无最终 bird-only 包。
- **当前唯一核心目标**：用 R3 的 `sync_b0`/`sync_w0` 黄金真值对，把 PC 的 score 从 ≈0.000001 对齐到真机 0.999817；在 score 未对齐前不训练、不生成最终包。

### 1.2 R3 与 A7R3A 的边界

- R3 实机是 **ILCE-7RM3 FW3.10**；本任务目标是 **ILCE-7RM3A FW1.00**。
- `sa_aed.bin` 两者逐字节相同（1,080,708B；MD5 `4c22de8c53b0a77f63e843bd7675f401`）；`av-cam.bin` 不同。
- 所以：
  - **可迁移**：sa_aed 的主链、权重、量化、N4/N2/N5、N6/N7、隐藏层、R3 的 PC 原型/SA 数学。
  - **不能直接当 A7R3A 已证**：R3 av-cam 地址、AedResult 字段映射、ROI 参数、R3 相机观测（1.66px、0.999817 是 R3 相机结果）。
- R3 的 `sync_b0`/`sync_w0` 因为 sa_aed 相同，可作为 **A7R3A 的 SA 模型黄金测试向量**（不是 A7R3A 相机验收）。

### 1.3 已闭合/可复用（摘要）

- 95 权重导出；R3/A7R3A sa_aed 同源；主链 N0+N1→N3→N4→N2→N5→N6。
- N4 Phase2 2×2 max pooling：主核 bank0 + R3 PC 实证；worker N55/6 核展开 U。
- N2 24ch = N4 ch6..29：实证结论（1.66px vs 6.20px）；+12 gather 机制 U。
- N5 真实输入 42ch；N5 18 分支 stride-2（主核/结构；worker U）；
  N5 42 分支 post-SE max pooling（主核/PC 实证；worker U）。
- N5 主核输出：AE4 7 个 M0 `st.h` 写 ch0..6；B64 2 个 M0 `st.h` 写 ch42..44；M1 只写栈；0x750 只写 scratch。
- S6→S7 HWC 几何、6720B、1→5 DMA 广播（强静态）。
- N6 7 头/12 输出布局；op29 scale=2^-18；S7 输出语义（op22→P1/P2、op24 丢弃、op26→P3、op29→score、op31/33/35→角度，R3 av-cam）。
- N7：独立 24×24×1 normal+hflip 双路眼精修（R3 SA 侧）。
- 输入侧 SA 内部：primary Y8 提取、双线性 warp ×128 写 0x15800；N0 identity copy 0x15800→0x5800；N0/N1 bias_mul=0x1000 正确。
- N3/N4/N5 的 SE GAP 精确公式（N3 ±0x1000/Q13；N4 ±0x400/Q11；N5 ±0x2000/Q14）。
- N6 bank3 六核 codebook：core0 0xddd48、core1 0xdf860、core2 0xe1390、core3-5 39-bundle。
- 六核 G 行分工；hidden49/50 由 **subunit2（base 0x1800）用 CB 0xe1390 自己的 G 流（入口 0x1cec，模板26/30 imm_a=6）** 第 5 轮写 0x16b22/0x16b24。
- 我方 C+：用 PC feat_se + w20 行45..53 喂 subunit1..5，slice5 的 **7 个值（hidden47..53）** 全部匹配 PC（≤1 LSB）；**unit0 的 hidden45/46 尚未用 PC 数据单独复核**。

### 1.4 仍 U（当前最高优先）

1. **G 输入 feat_se 内容**：0xB020→0x16030→0x4000/0x5000/0x6000 的 2700B 拷贝链；0x16030 是否等于 PC feat_se 未测。
2. **G weight/bias tile 装载源**：`[frame+0x118]/[frame+0x11c]` 的 loader src base 未追；unit2 的 tile 是否等于 w20 行45..53/b21 行45..53 未证。
3. **N6 SE 通道/分片协议**：ws_6 §8.1；PC 按全局 150→15→150；硬件可能分片/多次调用；这是“眼点对、score 错”的最大上游候选。
4. **hidden49 数值符号**：用 PC 数据，unit2 得 +2079（PC +2080）；真机 score 需要的 h49≈-58 只是“其余99个不变”的反推，不是直接观测。
5. **N5 60ch / worker / T4c**：N5 最终 60ch [42,18] 还是 6-PE 7+3；worker ch7..41/45..59；B64 ptr0/LMEM；T4c。
6. **N4 worker N55 / N2 +12 gather 机制**。
7. **G T<0 q 舍入、D/B/A 极性、G 正T 1 LSB 口径统一**。
8. **A7R3A 外部输入桥**：CP/PRC/av-cam→primary 输入、b0/b1/ROI/相位；A7R3A 自己的 av-cam/AedResult 映射与同步 b0/w0。
9. **训练/回填/上机**：鸟眼数据/标签/QAT、95 张量重打包、A7R3A A/B/A、人眼回归，全部 0。

### 1.5 明确不要再做的

- 不要再挖 CB `0xe1390` 是否写 hidden49——写者/地址/多核行分工已经闭合；T7 的“e1390 不终止”是把 subunit2 流套到主核流的测试口径错误。
- 不要再查 crop/resize/rotation：R3 t6b 1,855 组已排除。
- 不要再讨论 N5 48ch；真实输入 42ch。
- 不要再查人眼共享 sa_aed：用户已确认人眼不走 sa_aed。
- 不要把 R3 av-cam 地址/ROI 直接套到 A7R3A。
- 不要在本任务内训练或生成最终包。

## 2. 本任务只做三件事（P0）

### 任务 A（最高优先）：补完 hidden[100] 全量对比

**目的**：把“G 行数学是否已清”彻底钉死。目前只验证了 subunit1–5 的 slice5（7 个值）；unit0 的 45/46 未用 PC 数据复核；其他 11 个 slice 未全量对比。

**步骤**：

1. 用 R3 新 `sa_aed_pc_proto.py`（WEIGHTS_DIR 指向 `...\sa_aed_weights`）复现 sync_b0 基线：
   - 320×213 UYVY 取 odd bytes Y；ROI (170,91,96×96)；PIL bilinear→64；`<<7`；
   - 确认 PC `acc49=+4,260,447`、`hidden49=+2080`、`hidden50=-39`；
   - 重新生成 `feat_se` 与 `hidden_pc[100]`，不要盲信旧 npy。
2. **unit0 的 hidden45/46**：
   - 用主核 G 流 `0x53800574` + CB `0xddd48`，喂 PC feat_se、w20 行45..53、b21 行45..53；
   - 参考 `probe_codebook_switch_t3.py`（unit0）和 `t7_me_op20_sim.txt` 的 in-memory proven-set patch；
   - 记录 hidden45/46 与 PC 的差（预期 ≤1 LSB，但以实际为准）。
3. **六核 12 个 slice 全量**：
   - unit0 主核 + unit1..5 各自的标量镜像/流/CB（`probe_codebook_switch_units_t3.py` 路径；banks[unit][3]）；
   - 每轮把对应 9 行 tile 放到对应 weight/bias base（按 snapshot 的 r1/r2/r3/r6/r7 地址）；feat 副本 base 按 unit 的 r6（0x4000/0x5000/0x6000/0x16030）；
   - 记录 108 次写/100 唯一地址；关注尾部 91/92 重复写是否一致。
4. 输出 `hidden[100]` 表：行号、owner core、PC hidden、六核 sim hidden、差值、写址；**unit0 不得跳过**。
5. 若某行不匹配：优先检查该 unit 的 weight/bias tile 基址/流入口/loop 计数；不要先怀疑 CB 行分工。

**验收**：

- 生成 `E:\Agent\A7R3A-hidden100-golden-20261228.txt`（可附 JSON）；
- 100/100 与 PC hidden 匹配（≤1 LSB）→ G 数学/多核行映射排除，score 差异锁定在 G 输入；
- 若有 mismatch → 明确列出 owner/行/差值，作为下一步定位入口。

### 任务 B（最高优先）：G 输入数据源审计

**目的**：判断真实硬件 G 的输入是不是 PC 的 feat_se / w20 / b21。做静态能做的；不能做的明确列 U，不编造。

**B1：weight/bias loader 源基址**

- 追主核/subunit1..5 的 `[frame+0x118]/[frame+0x11c]`；
- 列出每个 unit、每个 slice 的 weight/bias 源地址、目标 base、长度、stride；
- 验证 unit2 iter5 是否确为 w20 行45..53 / b21 行45..53；
- 参考：`t6_me_hidden49.txt` L29-35、L86-88；`t6c_me_row49_audit.txt`；`ws_5_n5_postse_b64.txt` 中 DMA/loader 方法。

**B2：feat_se copy 链**

- 核实 D1–D4：0xB020→0x16030→0x4000/0x5000/0x6000，2700B；
- 说明 H1/H2 方向依据，指出提交口/物理落点仍 U；
- 确认 0x16030 的布局/长度是否等于 PC feat_se（150×3×3 int16）。

**B3：N6 SE 分片协议**

- 读 `ws_6_extra_stream_quant.txt` §8.1；
- 静态追 op18/op19/后续 PE 调用的外层循环/重复次数/通道覆盖；
- 明确 PC 的全局 SE 150→15→150 与硬件分片是否一致；
- 若不一致，给出正确的分片/通道顺序/scale 表；若仍无法定，列清缺的判据（不要猜）。

**若静态无法闭合**：写一份“R3 最小抓拍请求”，同一 execId 下读取：
`0x16030`、`0x4000/0x5000/0x6000`、`0xa210`、`0x16b88`、`0x16ac0..0x16b88`。
只写请求，不执行；标注“需用户明确同意”。

**验收**：

- 生成 `E:\Agent\A7R3A-G-input-audit-20261228.txt`；
- 表：项目、源/目标、长度/stride、证据、D/C+/U；
- 必须正面回答：PC feat_se/权重是否可能是硬件真实值？如果不是，差在哪一侧（SE/loader/其它）？

### 任务 C（P1，任务 A/B 后再做）：更新状态入口

- 把 A/B 的闭合/U 写入新的状态或更新清单；不要覆盖历史报告；
- 若 A 证明 G 已清、B 锁定 G 输入，则把 `hidden49` 等旧 U 重新标注；
- 若仍无法定，明确写“卡在哪个源、缺哪个 dump/证据”；保持门禁。

## 3. 交付文件（建议名）

- `E:\Agent\A7R3A-hidden100-golden-20261228.txt`（+ 可选 JSON）
- `E:\Agent\A7R3A-G-input-audit-20261228.txt`
- `E:\Agent\A7R3A-G-input-dump-request-20261228.txt`（只在需要时写，不执行）
- 可选：更新 `A7R3A-进度对齐清单-20261228-2255.txt` 的后续版本；**不要覆盖旧报告/旧清单**。

## 4. 结论标注要求

所有结论必须标：

- `D` / `已证实`：文件字节、指令、上机日志、原始输出；
- `C+`：宿主 PC 模拟/控制仿真；
- `U`：未知；写清缺失的判据；
- 不得把 C+ 写成硅上实测；不得把 R3 结果写成 A7R3A 已证实。

## 5. 关键证据速查

- R3 sync 真值：`E:\Agent\另一位R3开发者协助\live_aed_dumps\sync_meta.json`（score 0.999817、P1/P2/P3、ROI）。
- T3 六核写址：`E:\Agent\A7R3A-codebook-t3-units-20261227.json`；T3 报告 `E:\Agent\A7R3A-AED-codebook-switch-T3-验证结果-20261227.txt`。
- 主核 G 仿真/补丁：`E:\Agent\另一位R3开发者协助\reports\t7_me_op20_sim.txt`。
- N6 SE 分片 U：`E:\Agent\另一位R3开发者协助\reports\ws_6_extra_stream_quant.txt` §8.1。
- 输入 Y8/warp：`...\reports\t3_ds_input_y_scale.txt`、`t3_me_input_y_scale.txt`、`ws_2b_sa_resampler.txt`。
- N3/N4/N5 SE GAP：`...\reports\t1_ds_n3_n4_gap.txt`、`t2_ds_n5_gap.txt`。
- A7R3A 实测：`A7R3A-P2-postrun-analysis-20261228.txt`、`A7R3A-zero-control-merged-report-20261228.txt`。
- 当前门禁与旧状态：`A7R3A-进度对齐清单-20261228-2255.txt`、`A7R3A-STATUS.txt`。

## 6. 新会话第一动作

不要先全盘扫描。先读 §0 的 1、2；然后直接做：

1. 用 `repro_sync_pc.py` 复核 PC 基线（`acc49=4,260,447`、`hidden49=2080`）；
2. 做 unit0 hidden45/46 与六核全 12 轮；
3. 输出 `hidden[100]` 表。

完成后再做任务 B。若任务 A 已能证明 G 行数学全对，任务 B 就是唯一的 score 入口。

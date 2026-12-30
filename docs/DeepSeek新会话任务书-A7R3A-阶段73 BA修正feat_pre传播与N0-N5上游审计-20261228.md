# DeepSeek 新会话任务书：A7R3A AED 阶段73 BA 修正 feat_pre 传播与 N0–N5 上游审计

日期：2026-12-28  
工作区：`E:\Agent`  
适用：在 Stage72 结果之后开新会话；先读本任务书，再按“先读这些”读取。  
授权边界：**只做 PC 端静态/离线分析；不连接相机、不加载或挂载固件、不写 Flash、不训练、不生成替换包、不上机执行探针。** 任何 R3/A7R3A 抓拍或上机都需用户另行明确同意；本任务不执行。

## 0. 先读这些（按顺序）

1. **最新状态入口**：[A7R3A-进度对齐清单-20261228-2335.txt](<E:/Agent/A7R3A-进度对齐清单-20261228-2335.txt>)，269 行。Stage72 的结果尚未并入新清单，先以 2335 + Stage72 报告为准。
2. **Stage72 产出**：
   - [A7R3A-G-positivefix-hidden100-20261228.txt](<E:/Agent/A7R3A-G-positivefix-hidden100-20261228.txt>)、同名 `.json`
   - [A7R3A-N6-5x5-featpre-20261228.txt](<E:/Agent/A7R3A-N6-5x5-featpre-20261228.txt>)、同名 `.json`
3. **Stage71 产出**：
   - [A7R3A-sixcore-preSE-20261228.txt](<E:/Agent/A7R3A-sixcore-preSE-20261228.txt>)、同名 `.json`
   - [A7R3A-rounding-1lsb-20261228.txt](<E:/Agent/A7R3A-rounding-1lsb-20261228.txt>)、同名 `.json`
4. **Stage70 产物**（旧基线保留）：
   - [A7R3A-hidden100-golden-20261228.txt](<E:/Agent/A7R3A-hidden100-golden-20261228.txt>)、同名 `.json`
   - [A7R3A-G-input-audit-20261228.txt](<E:/Agent/A7R3A-G-input-audit-20261228.txt>)
   - [A7R3A-G-input-dump-request-20261228.txt](<E:/Agent/A7R3A-G-input-dump-request-20261228.txt>)
5. **R3 新包（22:37，ILCE-7RM3 FW3.10）**：
   - `E:\Agent\另一位R3开发者协助\reports\`：WS-1..7、WS-2a/b/c、T1..T7；
     重点 `ws_6_extra_stream_quant.txt`、`ws_3_n4_downsample.txt`、`ws_5_n5_postse_b64.txt`、`t1_ds_n3_n4_gap.txt`、`t2_ds_n5_gap.txt`、`t3_ds_input_y_scale.txt`、`t4_me_n4_to_n2_map.txt`、`t6_me_hidden49.txt`、`t7_me_op20_sim.txt`。
   - `E:\Agent\另一位R3开发者协助\sa_aed_pc_proto.py`、`sa_aed_weights\`、`live_aed_dumps\sync_b0.bin`、`sync_w0.bin`、`sync_meta.json`。
6. **参考实现**：`E:\Agent\a7r3a_aed_ref.py`（`sigmoid_gate_q19`）；`backbone_work\run_sixcore_preSE.py`、`run_hidden100_feat6.py`、`run_hidden100_positivefix.py`、`run_n6_featpre_audit.py`。
7. **A7R3A 实测历史**：`A7R3A-P2-postrun-analysis-20261228.txt`、`A7R3A-zero-control-merged-report-20261228.txt`、`A7R3A-STATUS.txt`（H3 仅作底稿）。

## 1. Stage72 后当前状态

### 1.1 目标与门禁

- 目标：不改原厂网络架构，将 `sa_aed.bin` 的 N0–N7 权重重训为鸟类眼部识别；人眼不受影响（用户确认人眼识别不使用 `sa_aed`）；猫狗可放弃。
- 门禁：`NATIVE_TRAINING_BLOCKED_U / INCOMPLETE_U`；未训练；无最终 bird-only 包。
- **当前唯一核心目标**：用 R3 `sync_b0`/`sync_w0` 黄金真值对，解释 PC score ≈6.4e-7 与真机 0.999817 的差距；先找大差异，不再为 1–5 LSB 精度差投入。

### 1.2 已闭合（不要重做）

- G 正支修补后 **实际 PE 模拟器重跑**（6 核×12 slice，108 写/100 唯一）：
  - 99/100 与 PC 一致；
  - 唯一差异 row25（acc=-512699，T<0，负支 U，差1 LSB）；
  - hidden49=2080；18 个正支行全部 +1 并达到 exact。
  - 依据：`A7R3A-G-positivefix-hidden100-20261228.txt`。
- Stage72 TaskA N6 5×5 分支：
  - 六核 1×1/5×5 共 210 次实际 PE 流；
  - B 层 1×1、A 层 5×5 的通道顺序、地址布局、卷积 tap、bias、q/clip/Leaky、六核分片均与 PE 流一致；
  - 当前 PC `pe_epilogue_fixed` 用 `a>=0:+half`，Stage69/PE 流用 `a>=0:-half`；逐层差 1 LSB，经 5×5 卷积传播后 `feat_pre` 端到端 exact=527/1350、diff1=531、diff>1=292、max5；
  - PC_BA_stream（`a>=0:-half`）与六核 PE 流 **1350/1350 精确相等**；
  - feat_pre 范围 PC_ref `[-3919,9082]`，PE/BA `[-3917,9078]`，mean 491.915→491.465。
  - **B/A 极性仍是 C+/U**；A7R3A P0/P1/P2 只证明 G/op20 正支 +0x400，不能证明 B/A。不要把 PC_ref 或 PC_BA_stream 哪一方当硬件。
- Stage71：
  - N6 SE 六核分片/通道/GAP/FC1/FC2/stage14 结构/数值（PC feat_pre 固定下）已闭；
  - 旧 PC SE sigmoid/scale 近似 bug 已定位：77/150 scale 差 1–2 LSB；改用 `a7r3a_aed_ref.sigmoid_gate_q19` 后全局/六核 feat_se 1350/1350；18/18 真实 E/F/D PE 流 exact；
  - 修正后 score 仍约 6.4e-7，大差异不在 SE/G/GAP/FC1/FC2/stage14 公式。
- 不要重做：G/CB/行写者、loader 源、SE 六核分片地址审计、N6 5×5 结构/权重/地址、hidden49 写者。

### 1.3 当前 U（按优先级）

1. **BA-corrected `feat_pre` 尚未传播到 SE/G/op20/op29/score**：Stage72 TaskA 只到 feat_pre；max5 LSB 是否能改变 score 未知，必须先算。
2. **N0–N5/输入管线**：Stage72 TaskB 未做；N5 60ch/worker/T4c、N4 worker N55、N2 +12 gather、N5→N6 f60 HWC、N0/N1/N3/N4/N5 数值都未逐位核对。这可能是大差异上游。
3. **B/A epilogue 极性**：C+/U；需要静态判据或另行同意的独立探针；不能由 G 的 P0-P2 外推。
4. **真机 `0x16030`/feat_pre**：无硅上 dump；`0x16030 == 修正后 PC feat_se`、`feat_pre == PC feat_pre` 都未证。
5. G 负 T（T<0）、D/B/A 极性、op29 head sigmoid/scale 的 1 LSB。
6. A7R3A 外部输入/av-cam/输出映射、训练/上机（先不放）。

### 1.4 明确不要再做

- 不在 1–5 LSB 的 G/SE/5×5 舍入上继续打磨，先看是否影响 score；
- 不把 PC_BA_stream 当硬件；B/A 极性未证；
- 不重做 Stage70/71/72 已闭合项；
- 不训练、不生成最终包、不上机；需要抓拍只写请求。

## 2. 本任务三件事

### 任务 A（先做，P0）：把 BA 修正后的 feat_pre 传播到 score

**目的**：量化 Stage72 的 1–5 LSB B/A 差异能否解释 score；若不能，正式停止精度支线。

**步骤**：
1. 从 `A7R3A-N6-5x5-featpre-20261228.json`（或重算 `run_n6_featpre_audit.py`）取：
   - PC_ref feat_pre；
   - PC_BA_stream feat_pre（a>=0:-half）；
   - 六核 PE feat_pre（= PC_BA_stream，1350/1350）。
2. 用 Stage71 的修正模型（N6 SE 用 `sigmoid_gate_q19`）分别从这两份 feat_pre 计算：
   - `feat_se`；
   - Stage70 六核 G/op20（或与 Stage70 同一 G 模型）；
   - hidden[100]；
   - op29 acc29/score（用当前 op29 公式，注明仍是 PC sony_exp）；
   - 对照 PC 基线 `acc49=4,260,447`、h49=2080、score≈6.47e-7。
3. 比较：
   - PC_ref vs PC_BA_stream 的 hidden[100]/score 差异；
   - 若 score 仍 ~6.4e-7，写“B/A 极性不是大差异原因”并结束该支线；
   - 若 score 有实质变化，记录具体行/通道/差值，继续定位。
4. 不要调输入或改权重迎合 0.999817；只做模型内传播。

**验收**：
- `E:\Agent\A7R3A-ba-featpre-score-20261228.txt`（可附 JSON）；
- 必须给出两份 feat_pre 的 score 数值、隐藏行变化、结论“能/不能解释大差异”。

### 任务 B（P0，任务A后）：N0–N5/输入管线审计

**目的**：Stage71/72 已把 N6 5×5、SE、G 的 PC/PE 模型检查到 feat_pre；若 score 仍错，大差异只能来自 `f60` 之前的 N0–N5 或真实输入内容。

**步骤/范围**：
1. 输入：`sync_b0` 的 320×213 UYVY → primary Y8×128 → 0x15800 → N0 copy 0x5800；ROI/格式/归一化（R3 sync 向量，不是 A7R3A 相机验收）。
2. N0/N1 → N3 → N4 → N2 → N5：
   - 对每层用 R3 的 exact 公式/PE 流（`t1_ds_n3_n4_gap`、`t2_ds_n5_gap`、`ws_3/4/5/6`）对 PC 模型逐层核算；
   - 重点：N4 worker N55/6核、N2 +12 gather、N5 60ch/worker、N5 post-SE、N5→N6 f60 HWC；
   - 找第一个 PC 模型与 R3 exact 公式/PE 流不一致的数值规则（像 Stage71 的 sigmoid bug 一样）。
3. 若发现 PC bug：给出修正模型和传播到 feat_pre/score 的结果；
4. 若全部与 R3 证据一致：明确“PC 上游模型已按现有 R3 证据一致；真机 feat_pre 仍 U，需要 dump”。

**验收**：
- `E:\Agent\A7R3A-upstream-audit-20261228.txt`；
- 每层/每分支：PC 值/摘要 vs R3 exact 公式/PE 值，差异、证据、是否影响 feat_pre/score；
- 不把结构等价当作数值已证。

### 任务 C（P1，任务A/B之后）：B/A 极性、抓拍请求与状态

- **B/A 极性**：
  - 先找静态判据（是否与 G 同族、是否有别的 A7R3A 实测）；
  - 若不能，单独准备一个 B/A 极性的最小探针请求；
  - **不能**用 P0/P1/P2（G 正支）外推 B/A；
  - 不改 PC 参考或共享模拟器默认语义来“猜”B/A。
- **抓拍请求**：
  - 更新 `A7R3A-G-input-dump-request-20261228.txt`，同 execId 抓 `0x16030/0x4000/0x5000/0x6000/0xA210/0xB020/0x16b88`、feat_pre 相关 intermediates；只写请求，不执行；
- 更新新清单（不要覆盖 2335/旧报告）。

**验收**：`E:\Agent\A7R3A-stage73-status-...txt` 或更新清单；B/A 仍 U 就写 U，不编造。

## 3. 交付文件

- `E:\Agent\A7R3A-ba-featpre-score-20261228.txt`（任务A）
- `E:\Agent\A7R3A-upstream-audit-20261228.txt`（任务B）
- 可选更新 dump request/状态清单（任务C）
- 不覆盖旧报告；不修改 `sa_aed.bin`/`av-cam.bin`；不训练。

## 4. 结论标注

- `D`：文件字节/指令/原始日志；
- `C+`：宿主仿真；
- `U`：未知，写清缺判据；
- 严禁把 C+ 或 host PE 仿真写成硅上实测；R3 的 1.66px/0.999817 是 R3 相机数据，不是 A7R3A 相机验收。

## 5. 新会话第一动作

1. 读 2335 清单、Stage72 两份报告、Stage71 两份报告；
2. 直接做任务A：把 PC_BA_stream feat_pre 传播到 SE/G/op29/score；
3. 如果 score 仍 ~6.4e-7，停止 1–5 LSB 打磨，立刻做任务B（N0–N5/输入管线）。

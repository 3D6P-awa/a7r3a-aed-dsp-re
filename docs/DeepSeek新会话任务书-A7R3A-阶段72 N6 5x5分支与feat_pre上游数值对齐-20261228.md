# DeepSeek 新会话任务书：A7R3A AED 阶段72 N6 5×5 分支与 feat_pre 上游数值对齐

日期：2026-12-28  
工作区：`E:\Agent`  
适用：在 Stage71 结果之后开新会话；先读本任务书，再按“先读这些”读取。  
授权边界：**只做 PC 端静态/离线分析；不连接相机、不加载或挂载固件、不写 Flash、不训练、不生成替换包、不上机执行探针。** 任何 R3/A7R3A 抓拍或上机都需用户另行明确同意；本任务不执行。

## 0. 先读这些（按顺序）

1. **当前唯一工作清单**：[A7R3A-进度对齐清单-20261228-2335.txt](<E:/Agent/A7R3A-进度对齐清单-20261228-2335.txt>)，269 行。2315/2255 为历史。
2. **Stage71 产出**：
   - [A7R3A-sixcore-preSE-20261228.txt](<E:/Agent/A7R3A-sixcore-preSE-20261228.txt>)、同名 `.json`
   - [A7R3A-rounding-1lsb-20261228.txt](<E:/Agent/A7R3A-rounding-1lsb-20261228.txt>)、同名 `.json`
3. **Stage70 产出（基线/旧结果保留）**：
   - [A7R3A-hidden100-golden-20261228.txt](<E:/Agent/A7R3A-hidden100-golden-20261228.txt>)、同名 `.json`
   - [A7R3A-G-input-audit-20261228.txt](<E:/Agent/A7R3A-G-input-audit-20261228.txt>)
   - [A7R3A-G-input-dump-request-20261228.txt](<E:/Agent/A7R3A-G-input-dump-request-20261228.txt>)
4. **R3 新包（22:37，ILCE-7RM3 FW3.10）**：
   - `E:\Agent\另一位R3开发者协助\reports\`：WS-1..7、WS-2a/b/c、T1..T7；
     重点 `ws_6_extra_stream_quant.txt`、`ws_3_n4_downsample.txt`、`ws_5_n5_postse_b64.txt`、`t1_ds_n3_n4_gap.txt`、`t2_ds_n5_gap.txt`、`t3_ds_input_y_scale.txt`、`t4_me_n4_to_n2_map.txt`、`t5_me_op29_score.txt`、`t6_me_hidden49.txt`、`t7_me_op20_sim.txt`。
   - `E:\Agent\另一位R3开发者协助\sa_aed_pc_proto.py`、`sa_aed_weights\`、`live_aed_dumps\sync_b0.bin`、`sync_w0.bin`、`sync_meta.json`。
5. **参考实现**：`E:\Agent\a7r3a_aed_ref.py`（含硬件逐位 `sigmoid_gate_q19`）；`backbone_work\run_sixcore_preSE.py`、`run_hidden100_feat6.py`、`run_rounding_1lsb.py`、`validate_sixcore_se_pe.py`。
6. **A7R3A 实测历史**：`A7R3A-P2-postrun-analysis-20261228.txt`、`A7R3A-zero-control-merged-report-20261228.txt`、`A7R3A-STATUS.txt`（H3 仅作底稿）。

## 1. Stage71 后当前状态

### 1.1 目标与门禁

- 目标：不改原厂网络架构，将 `sa_aed.bin` 的 N0–N7 权重重训为鸟类眼部识别；人眼不受影响（用户确认人眼识别不使用 `sa_aed`）；猫狗可放弃。
- 门禁：`NATIVE_TRAINING_BLOCKED_U / INCOMPLETE_U`；未训练；无最终 bird-only 包。
- **当前唯一核心目标**：用 R3 `sync_b0`/`sync_w0` 黄金真值对，把 PC 的 score 从 ≈6.4e-7 对齐到真机 0.999817。

### 1.2 Stage71 已闭合（不要重做）

- 六核 pre-SE 结构/通道：
  - 5×5 分支 branch-major 5×30=150；分支基址 0xA210/0xA4E0/0xA7B0/0xAA80/0xAD50；
  - pre-SE 区 0xA210..0xB020，150ch×12i16；有效位置 {0,1,2,4,5,6,8,9,10}；
  - SE 消费 6×25 通道；hidden 15 分片 3/3/3/2/2/2；stage13 150 logits 25/核；stage14 25 scale/25ch 每核；六核输出覆盖。
- 数值：GAP 150/150、FC1 15/15、FC2 150/150 与 PC 全局相等；真实 18 次 E/F/D PE 流注入数据后 exact（C+）。
- **PC N6 SE 标量 sigmoid/scale 是旧参考模型的 bug**：
  - 旧 `sony_exp + np.rint` 与硬件逐位 float32 + 截断 `ftoi` 在 77/150 个 scale 上差 1~2 LSB；
  - 改用 `a7r3a_aed_ref.sigmoid_gate_q19` 后，全局与六核 `feat_se` 1350/1350 完全相等；
  - 旧 `sync_featSE.npy` 保留为历史；新的 `backbone_work\sync_feat_se_6core.npy` 是修正模型（C+）。
- **G 正支舍入**：
  - 相机 P0/P1/P2 已证 `T>=0 → +0x400`；PC `pe_epilogue_fixed` 与 `a7r3a_aed_ref.g_row` 正支正确；
  - Stage70/T7 的 G 流模拟器把正支译成 `-0x400`，应修的是模拟器侧；
  - 算术上只改正支：旧 feat_se 下 99/100 与 PC 一致，仅 row25（acc<0）差 1 LSB；hidden49 2079→2080；
  - **实际 G 流 PE 模拟器尚未 patch/重跑**；99/1 目前是算术预测，不是新的模拟器结果。
- 修复后的 score：`feat_se_6core` + PC epilogue hidden49=2081；Stage70 G 重跑 hidden49=2080；score 仍约 **6.4e-7**，远未到 0.999817。
- 结论：**大 score 差异不在 G/CB、SE 分片、GAP/FC1/FC2、stage14 公式、或 1–2 LSB sigmoid/G 舍入**；下一步是上游 `feat_pre`（N6 5×5 分支输出）或更上游 N0–N5/输入管线。

### 1.3 当前 U（按优先级）

1. **N6 5×5 分支输出 `feat_pre` 与 PC `feat_pre` 的数值一致性**未做逐分支/逐核/逐 PE 流验证；
2. **N0–N5/输入管线**数值一致性未做；包括 N5 60ch 最终 layout/worker、N4 worker N55、N2 +12 gather、N5→N6 输入 HWC；
3. **真机 `0x16030` 逐元素内容**是否等于修正后的 PC `feat_se`（无硅上 dump）；
4. **G 负 T（T<0）舍入**（正支 +0x400 已由 P0-P2 支持，负支仍 U）；
5. **D/B/A 的 compare/select 极性、±half/leaky**（同族风险，非本轮）；
6. **op29 head 的 sigmoid/scale 的 1 LSB**（低优先；量级上不解释大 score 差）；
7. N5 60ch/worker/T4c、N4 worker N55、N2 +12 gather、A7R3A 外部输入/av-cam、训练/上机验收。

### 1.4 明确不要再做

- 不重做 G/CB 行分工、hidden49 写者、loader 源、SE 六核分片/通道顺序的地址审计；
- 不用 hidden49=2079/2080 或 1-LSB 差当上游/pre-SE 证据；
- 不把 Stage70/T7 的 G 流模拟器符号错误当成硬件行为；
- 不把 R3 av-cam 地址/ROI 直接套 A7R3A；
- 不训练、不生成最终包、不上机。

## 2. 本任务四件事

### 任务 0（快速、优先）：修补 G 流模拟器正支并重跑 hidden[100]

- 目标：把 Stage70/T7 的 G 流模拟器 bank3 op20 模板21/29/30 的 compare/select 极性改成 `T>=0 → +0x400`；
- 保留旧文件/旧哈希；新结果另起文件名；
- 用 Stage71 的旧 feat_se 重跑 12 slice×6 核；
- 验收：实际 PE 模拟器重跑得到 **99 exact + row25（acc<0，负支 U）差1**，hidden49=2080；而不是只做算术“plus_all”。
- 若修补后仍与算术预测不符：报告 PE 模拟器/谓词解释的具体差异，不要改 PC 正支来迁就。

### 任务 A（最高优先）：N6 5×5 分支输出 `feat_pre` 数值审计

**目的**：Stage71 把 `feat_pre` 当成固定输入；现在必须证明 PC 的 `feat_pre`（5 个 5×5 分支输出，150×3×3）与硬件六核逐分支计算一致。

**输入/证据**：
- sync_b0 PC 基线（`f60`、`feat_pre`、`feat_se`；PC `acc49=4,260,447`、h49=2080、h50=-39）；
- R3 `ws_6` 量化/激活；`ws_3` N4 maxpool、`ws_5` N5；`t1/t2/t3` SE GAP/输入 Y×128；
- T3 JSON 的 N6 stage6..10（5×5 分支）写址/读址、权重指针、每核每分支 5ch 的分工；
- `ws_b/t7` 的区段/权重布局；PC proto 的 `run_s7_nested6` 5 个 pair。

**步骤**：
1. 在 PC 上按 5 个分支分别重算 `feat_pre`（不先做 SE）：branch0 `(op7/8)` … branch4 `(op15/17)`，每分支 30ch×3×3；确认权重大小、bias、q/clip/Leaky、padding。
2. 核对 branch-major 通道顺序、5×5 分支 pre-SE 存储布局（0xA210..0xB020；每分支 0x2D0）与 T3 stage6..10 写址；确认每核每分支 5ch 与 SE 25ch 分片边界不同但全局顺序相同。
3. 用 `AedPeVliwSimulator68` + `probe_codebook_switch_units_t3.py` 的六核快照/码本，执行实际 stage6..10 的 PE 流，注入真实 `f60`/5×5 权重/偏置，得到六核 5×5 输出；与 PC 全局 `feat_pre` 逐值比较。
4. 若差异：
   - 定位到分支、通道、空间位置、量化步骤（1×1 vs 5×5、bias、q/clip/Leaky、branch order、padding/地址）；
   - 给出修正模型（C+），不要调输入拟合真机。
5. 若全部一致：
   - 说明 PC `feat_pre` 在给定 `f60` 下与六核 PE 模型一致；下一步必须查 **N0–N5/输入管线**（任务 B）或真机 0x16030 dump；
   - **不能宣布真机 feat_pre 已一致**；只说明 PC/宿主模型内部一致。

**验收**：
- `E:\Agent\A7R3A-N6-5x5-featpre-20261228.txt`（可附 JSON）；
- 表：branch、层（1×1/5×5）、输出 shape、每核覆盖、PC 值/摘要、六核 PE 值/摘要、差异、证据；
- 明确：全部 exact？还是首差在何层/何通道/何量化规则？是否影响 `feat_pre` 范围/均值？

### 任务 B（最高优先，任务 A 后）：N0–N5/输入管线数值审计

**目的**：如果 `feat_pre`（5×5 分支）与 PC 一致，score 大差异只能来自 `f60` 之前的 N0–N5 或真实输入内容。按上游顺序逐段审计。

**顺序/重点**：
1. 输入：sync_b0 UYVY → primary Y8×128 → 0x15800 → N0 copy 0x5800；ROI/格式/相位（本轮 PC 只用 R3 sync_b0，不是 A7R3A 相机）；
2. N0/N1 → N3 → N4（2×2 maxpool 主核/bank0；N4 worker N55 U）；
3. N2（N4 ch6..29；+12 gather U）；
4. N5（真实输入 42ch；post-SE maxpool；N5 60ch/worker U）；
5. N5→N6 的 60×7×7 HWC / 0x16000（结构已闭，数值需比对）；
6. 用 R3 新报告的 exact SE GAP/输入 Y×128/量化公式对 PC 模型逐层核算；找第一个与报告/实际 PE 流不一致的数值规则（尤其是旧 PC proto 的近似 sigmoid/舍入/通道顺序）。
7. 若发现 PC 模型 bug（像 Stage71 的 SE sigmoid），给出修正和传播结果；若全部一致，明确“PC 上游模型与 R3 证据一致，但真机 feat_pre 仍需 dump”。

**验收**：
- `E:\Agent\A7R3A-upstream-audit-20261228.txt`；
- 每层/每分支：PC 值 vs R3 exact 公式/PE 流值、差异、是否存在通道顺序/量化/池化/SE/入口缩放问题；
- 若不能定，列清缺的 R3 参数/PE 流快照/真机 dump。

### 任务 C（P1）：状态与抓拍请求

- 更新 `A7R3A-进度对齐清单-...`（不要覆盖 2335/旧报告）；
- 若 A/B 仍不能解释 score，更新 `A7R3A-G-input-dump-request-20261228.txt`：同一 execId 抓 `0x16030`、`0x4000/0x5000/0x6000`、`0xB020`、`0xA210`、`0x16b88`、`0x16b20/0x16b22/0x16b24` 等；**只写请求，不执行**；
- 不连接相机、不训练、不生最终包。

## 3. 交付文件（建议名）

- `E:\Agent\A7R3A-G-positivefix-hidden100-20261228.txt`（任务0）
- `E:\Agent\A7R3A-N6-5x5-featpre-20261228.txt`（任务A）
- `E:\Agent\A7R3A-upstream-audit-20261228.txt`（任务B）
- 可选更新清单；保留旧文件/旧哈希，不覆盖历史报告。

## 4. 结论标注要求

- `D`：文件字节/指令/原始日志；
- `C+`：宿主仿真；
- `U`：未知，写清缺失判据；
- 严禁把 C+ 写成硅上实测；R3 的 1.66px/0.999817 是 R3 相机结果，不是 A7R3A 相机验收。

## 5. 新会话第一动作

1. 读 `A7R3A-进度对齐清单-20261228-2335.txt` 与 Stage71 两份报告；
2. 先做任务0（G 流模拟器正支修补并重跑 hidden100，确认 99/1）；
3. 再做任务A：N6 5×5 分支 `feat_pre` 六核/PC 逐值对拍；不要重做 G/SE/loader/hidden49 写者。

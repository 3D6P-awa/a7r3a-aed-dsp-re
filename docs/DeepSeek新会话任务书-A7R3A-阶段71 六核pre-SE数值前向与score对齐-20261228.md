# DeepSeek 新会话任务书：A7R3A AED 阶段71 六核 pre-SE 数值前向与 score 对齐

日期：2026-12-28  
工作区：`E:\Agent`  
适用：在 Stage70 结果之后开新会话；先读本任务书，再按“先读这些”读取。  
授权边界：**只做 PC 端静态/离线分析；不连接相机、不加载或挂载固件、不写 Flash、不训练、不生成替换包、不上机执行探针。** 任何 R3/A7R3A 抓拍或上机都需用户另行明确同意；本任务不执行。

## 0. 先读这些（按顺序）

1. **当前唯一工作清单**：[A7R3A-进度对齐清单-20261228-2315.txt](<E:/Agent/A7R3A-进度对齐清单-20261228-2315.txt>)，371 行。2255 版为历史。
2. **Stage70 产物**：
   - [A7R3A-hidden100-golden-20261228.txt](<E:/Agent/A7R3A-hidden100-golden-20261228.txt>)、同名 `.json`
   - [A7R3A-G-input-audit-20261228.txt](<E:/Agent/A7R3A-G-input-audit-20261228.txt>)
   - [A7R3A-G-input-dump-request-20261228.txt](<E:/Agent/A7R3A-G-input-dump-request-20261228.txt>)
3. **R3 新包（22:37，ILCE-7RM3 FW3.10）**：
   - `E:\Agent\另一位R3开发者协助\sa_aed_pc_proto.py`（616 行）
   - 实际报告在 `E:\Agent\另一位R3开发者协助\reports\`：
     `ws_1_s7_to_avcam.txt`、`ws_2a_avcam_preproc.txt`、`ws_2b_sa_resampler.txt`、
     `ws_3_n4_downsample.txt`、`ws_4_n2_channel_map.txt`、`ws_5_n5_postse_b64.txt`、
     `ws_6_extra_stream_quant.txt`、`ws_7_nested7_role.txt`、
     `t1_ds_n3_n4_gap.txt`、`t2_ds_n5_gap.txt`、`t3_ds_input_y_scale.txt`、
     `t4_me_n4_to_n2_map.txt`、`t5_me_op29_score.txt`、`t6_me_hidden49.txt`、`t7_me_op20_sim.txt`。
4. **黄金真值对**：`E:\Agent\另一位R3开发者协助\live_aed_dumps\sync_b0.bin`（320×213 UYVY）、`sync_w0.bin`（48B）、`sync_meta.json`（score=0.999817，ROI 170,91,96×96）。
5. **A7R3A 实测历史**：`A7R3A-P2-postrun-analysis-20261228.txt`、`A7R3A-zero-control-merged-report-20261228.txt`、`A7R3A-STATUS.txt`（H3 仅作底稿）。
6. **Stage70 复现脚本/数据**：`backbone_work\repro_sync_pc.py`、`run_hidden100_all.py`、`sync_featSE.npy`、`sync_hidden_pc.npy`、`A7R3A-codebook-t3-units-20261227.json`。

## 1. 当前状态（Stage70 后）

### 1.1 目标与门禁

- 目标：不改原厂网络架构，将 `sa_aed.bin` 的 N0–N7 权重重训为鸟类眼部识别；人眼不受影响（用户确认人眼识别不使用 `sa_aed`）；猫狗可放弃。
- 当前门禁：`NATIVE_TRAINING_BLOCKED_U / INCOMPLETE_U`；未训练；无最终 bird-only 包。
- **当前唯一核心目标**：用 R3 `sync_b0`/`sync_w0` 黄金真值对，把 PC 的 score 从 ≈0.000001 对齐到真机 0.999817。

### 1.2 已确定、不要重做

- `sa_aed.bin` R3 v3.10 与 A7R3A 逐字节相同；`av-cam.bin` 不同。R3 的 av-cam 地址/ROI/相机观测不能直接套 A7R3A；R3 sync 对只作 SA 模型黄金测试向量。
- G/CB/行写者：hidden49/50 由 subunit2（base 0x1800，CB `0xe1390`，自有 G 流 0x1cec，模板26/30 imm_a=6）第5轮写 0x16b22/0x16b24；六核 12 slice 共 108 写/100 唯一。
- Stage70 `hidden[100]`：**81/100 逐值相等，19/100 差 1 LSB，0/100 >1 LSB**；unit0 hidden45=-29、46=-24 与 PC 一致；尾部重复 91..98 值一致。**G 行数学/多核行分工/CB 分工已排除（C+）**。
- G weight/bias loader：源基址 `[frame+0x118]=[0x7a38]=0x5382de08`、`[frame+0x11c]=[0x7a3c]=0x5386fe48`；unit2 iter5 对应 w20 行45..53 / b21 行45..53；每 slice 行表与 T3 地址一致（C+；字节 D）。
- D1–D4：`0xB020→0x16030→0x4000/0x5000/0x6000`，2700B；方向按 H1（C+/静态；物理落点 U）。
- N6 SE 结构：stage12 hidden 15 按 3/3/3/2/2/2 分片；stage13 150 logits 按 25/核；stage14 每核 25 scale + 25 pre-SE 通道，六核输出连续覆盖 0xB020..0xBAAC；stage12 读全 150 GAP，stage13 读全 15 hidden（T3 JSON 读覆盖）。
- **Stage70 只把上述“结构/写址/读覆盖”记 C+；没有硅上逐元素验证。特别是 “PC 全局 SE 与硬件六核分片数学等价” 仍是结构性结论，不得直接当数值已证。**

### 1.3 当前剩余 U（score 路径）

1. **六核 pre-SE 数值前向未跑完**：5×5 分支输出 → GAP → FC1 150→15 → FC2 15→150 → 标量 sigmoid/scale → stage14 gate。PC 原型目前走单核全局 SE；需按硬件六核分片做逐核数值，比较是否与全局等价。
2. **通道顺序**：PC 的 5×5 分支是 5×30=150（branch-major）；硬件 stage14 是 6×25=150 每核 25 通道。必须确认两者是同一全局顺序还是需要置换；不能仅凭写址连续覆盖断言等价。
3. **0x16030 逐元素内容**是否等于 PC `feat_se`；没有硅上 dump，只有路由/长度/形状/布局证据。
4. **1 LSB 舍入口径**：Stage70 发现 PC `pe_epilogue_fixed`（acc>=0→+0x400）与 G 流（acc<0→+0x400，否则 -0x400）不同，导致 19/100 差 1 LSB；需与 A7R3A 的 P0/P1/P2（H3 支持 G 正 T +0x400）及 R3 T7 统一。不要把 1 LSB 差当成上游证据。

### 1.4 其他 U（先停放，不在本任务）

- N5 最终 60ch 顺序/worker ch7..41、45..59、B64 ptr0/LMEM、T4c；
- N4 worker N55/多核、N2 +12 gather；
- G T<0 q 舍入、D/B/A 极性；
- A7R3A 外部 CP/PRC/av-cam→primary 输入、A7R3A 自己的 b0/w0、A7R3A av-cam/AedResult 映射；
- 鸟眼数据/标签/QAT、95 张量重打包、A7R3A 上机 A/B/A、人眼回归。

## 2. 本任务只做三件事

### 任务 A（最高优先）：六核 pre-SE 数值前向

**目的**：把 Stage70 的“结构等价”变成“数值可比”，找到 score 差异是否来自 `0xB020` 之前的 pre-SE。

**输入**：
- `sync_b0.bin` 的 PC 基线（odd Y、ROI 170,91,96×96、PIL bilinear→64、<<7；PC `acc49=4,260,447`、`h49=2080`、`h50=-39`）。
- PC proto 的 N0..N5、N6 5×5 五个分支输出（150×3×3 pre-SE）与 w20/b21。
- T3 unit0..5 stage12/13/14 的读/写地址（`A7R3A-codebook-t3-units-20261227.json`）与 R3 `ws_6` 的 quant 公式。
- 硬件的 6×25 分片：stage12 hidden 3/3/3/2/2/2；stage13 25 logits/核；scale 150；stage14 25 channels/核。

**步骤**：
1. 复核 PC 基线并保存 `feat_pre`（5×5 输出，SE 前）、`feat_se_global`。
2. 建立 **六核分片模型**：
   - 5×5 分支输出到 stage14 pre-SE 通道的映射：先验证 PC branch-major（5×30）与硬件 6×25 的顺序；若不同，给出置换/依据（T3 读/写地址、R3 参数/权重布局）。
   - 每核 GAP（stage12 读 150 GAP；FC1 输出 15 hidden 3/3/3/2/2/2）；
   - 每核 FC2（读 15 hidden，写 25 logits/核，150 总）；
   - 标量 sigmoid/scale（150 个，按核 25）；
   - stage14 gate（每核 25 channel；6×225=1350 int16）；
   - 得到 `feat_se_6core`（150×3×3）。
3. 逐项比较 `feat_se_6core` 与 `feat_se_global`，必须找 **第一个差异步骤**（5×5 输出/GAP/FC1/FC2/sigmoid/gate/channel order）和差异通道。
4. 若可，继续把 `feat_se_6core` 喂给 Stage70 的六核 G/op20 与 op29，观察 hidden[100]/score 变化；只做模型内传播，不调输入去“拟合”0.999817。

**验收**：
- 生成 `E:\Agent\A7R3A-sixcore-preSE-20261228.txt`（可附 JSON）；
- 表项：阶段、输入/输出 shape、每核覆盖、PC 值、六核值、差异、结论；
- 结论只能是：
  - `A`：六核与全局在全部通道/全部阶段数值一致（C+）→ score 差异不在 pre-SE 的 PC 模型内，下一步需硬件 dump 0x16030；
  - `B`：在某一步/通道首次不一致 → 给出精确位置与修正模型；
  - `C`：无法判定，列清缺的权重/参数/读覆盖。
- **不能只凭地址覆盖宣布 “SE 数值等价”。**

### 任务 B（低一档，任务 A 之后）：1 LSB 舍入口径统一

- 对照：
  - A7R3A G3 审计/相机 P0/P1/P2 的 G 正 T +0x400（H3 L208-221）；
  - Stage70 hidden100 的 PC `pe_epilogue_fixed` vs G 流 `acc<0:+0x400 else -0x400`；
  - R3 T7 的 stream 仿真。
- 目标：确定 op20/G 的正负分支到底用哪个符号；明确是 **PC 参考模型** 要改，还是 **Stage70 的 G 流模拟器** 要改。
- 不得把“差 1 LSB”当成上游差异证据；在未统一前，`hidden49=2079/2080` 都只作为 C+/条件结论。
- 交付：一段结论 + 证据；若需改参考，先保留旧文件/旧哈希，不覆盖历史报告。

### 任务 C（P1）：状态更新/抓拍请求

- 把 A/B 的结果更新到新的 `A7R3A-进度对齐清单-...`（不要覆盖 2315/旧报告）；
- 若 A 证明六核 pre-SE 与 PC 不一致，更新 `feat_se` 模型和后续 G 结果；
- 若 A 一致但 score 仍错，说明需要 R3 同 execId dump；现有 `A7R3A-G-input-dump-request-20261228.txt` 只作请求，不执行；
- 不连接相机、不训练、不生最终包。

## 3. 交付文件（建议名）

- `E:\Agent\A7R3A-sixcore-preSE-20261228.txt`（+ 可选 JSON）
- `E:\Agent\A7R3A-rounding-1lsb-20261228.txt`（任务 B）
- 更新后的状态清单（新文件或追加；保留 2315 作为历史）
- 不覆盖原始/历史报告；不修改 `sa_aed.bin`/`av-cam.bin`。

## 4. 证据等级要求

- `D`/已证：文件字节、指令、原始日志；
- `C+`：宿主仿真；
- `U`：未知，写清缺的判据；
- 严禁把 C+ 写成硅上实测；R3 的 1.66px/0.999817 是 R3 相机结果，不是 A7R3A 相机验收。

## 5. 新会话第一动作

1. 读 `A7R3A-进度对齐清单-20261228-2315.txt` 和 `A7R3A-hidden100-golden-20261228.txt` 的结论/统计；
2. 在 PC 上复核 `repro_sync_pc.py`（不应改动的基线：`acc49=4,260,447`、`h49=2080`）；
3. 直接做任务 A 的六核 pre-SE 数值前向；不要重做 hidden49 写者、loader 源、SE 分片地址审计。

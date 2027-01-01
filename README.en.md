# Sony A7R3A SA-AED Recognition DSP — Reverse Engineering & Architecture Study

**English** | [中文](README.md)

**Summary** — Reverse-engineering and architecture study of the Sony A7R3A (ILCE-7RM3A, firmware 1.00, CXD90045 "Astra") SA-AED recognition DSP pipeline: av-cam → AedDriver/AedDrv → Stage74 network → ResultStore/ResultCalculator → ResultConverter → FC_YC_FACE_INFO → AF. The repository contains 95 research notes (addresses, fixed-point rounding, threshold gating, ROI selection), 9 probe/reference scripts and the 2026-12-29 full-chain report. No Sony firmware, original camera binaries or full weights are included. License: non-commercial research only.

> Scope: static decompilation, structural hypotheses, fixed-point verification and experiment records for the **entire recognition chain** of the A7R3A.  
> Dates: 2026-12-27 to 2026-12-29. The core reports are `A7R3A-avcam全链反编译-20261229.md` and `A7R3A-技术侧闭合-rounding-grid-20261229.txt`.  
> This repository contains only research documents, probe/reference scripts and result summaries; it **does not contain Sony firmware, the original `av-cam.bin`/`sa_aed.bin`, full weights or large decompiled code blocks**.
>
> **Copyright & license**: original content © 2026 3D6P-awa (A7R3A Research Contributors), under the **A7R3A Research Non-Commercial License v1.0** (see [LICENSE](LICENSE)): personal study, non-commercial research and non-profit teaching only; **commercial use, resale, paid redistribution, paywalled/members-only distribution and bundled sales are prohibited without written permission** (contact @3D6P-awa on GitHub). Third-party content retains its own license.

## A7R3 / ILCE-7RM3 relevance

- R3 v3.10 and A7R3A have **byte-identical `sa_aed.bin`** (1,080,708 B, SHA-256 `a3e0d18d…e93d`): the SA-AED / Stage74 structure, fixed-point semantics, weight layout and 44B output mapping in this repository also apply to the R3 model layer.
- However, all **function addresses, thresholds, ROI scheduling and `FC_YC_FACE_INFO` integration points come from the A7R3A `av-cam.bin` (18,381,424 B)**. R3 has a different `av-cam.bin` (18,268,416 B); its addresses/thresholds/scheduling must be re-located and verified on R3 and must not be copied from these A7R3A notes.
- R3-side offline weights, V9-R2 Eye, and preliminary camera eye-box/burst analysis are in [Qiliyan-Apocalypse/a7r3-bird-eye](https://github.com/Qiliyan-Apocalypse/a7r3-bird-eye). This repository is not R3 on-camera verification.

---

## 0. Key conclusions (per the 2026-12-29 reports)

1. **The full chain is closed to executable-address level (D)**: `SearchController / SearchRegionResolver / RegionProvider → AedDriver::submit(0x63b000a0) → AedDrv 60B IDT(0x63791608) → AedResultListener(0x63b001f4) → raw48→AedResult(0x63d97048) → ResultStore<AedResult,10,3> → ResultCalculator(0x63b03710 / 0x63b035ec / 0x63d98a54) → ResultConverter(0x63d991aa / 0x63b03b7c) → ResultSender(0x63b0419c) → FC_Sync inline getAnimalEyeParam branch(0x63bc33aa, host FUN_63bc3070) → FC_YC_FACE_INFO(0x10c) → AF consumer(0x639555e8 / 0x6395670c)`.
2. **The result chain and `FC_YC_FACE_INFO` do not read class/model bits (D)**: `ResultCalculator / ResultConverter / AedDisplayEyeCalculator / ResultSender / getAnimalEyeParam` consume only score, P1/P2/P3, angle-like auxiliary values, geometry/valid flags and Config parameters; no human/animal/bird category check was found. `DETECTION_TARGET_MODE` is a **path switch at the FC_Sync output layer** (`ctx+0x870 == 1` enters the animal branch and overwrites the face array).
3. **Thresholds have addresses, functions and defaults**: `Config` vtable `+0x60 / +0x64 / +0x68` correspond to **Tlow (default 0.6) / Thigh (default 0.98) / time window (default 0 ms)**. The data source is the global parameter block `[0x64746064] = 0x6464b520`, `u16 +0x10 / +0x12 / +0x14`, scaled by `/10000.0`; 0 or out-of-range falls back to defaults. Later hardware re-checks read **4928 / 8000 / 0 → Tlow 0.4928 / Thigh 0.8 / 0 ms** (see `a7r3a-bird-eye`).
4. **Acceptance rule**: `ResultCalculator 0x63b035ec` filters by Tlow first; `0x63d98a54` accepts when  
   `(score >= Tlow && score > prev.score) || (score >= Thigh)`. `prev.score` persists across frames.
5. **Geometry/display**: the ROI size table is **64..120, step 8**, a 5×8 table. The "3.1× eye distance" formula was **not found** (no reference to that constant in the A7R3A front end); only the anchor candidate `2*(|dx|+|dy|)`. The A7R3A display box is generated in **ResultConverter `0x63b03b7c`**; `AedDisplayEyeCalculator` (ctor `0x63b00014`, vptr `0x646b3870`) only performs 0/1 eye selection and hysteresis, and does not generate the box — this corrects the R3 report's interpretation of that slot.
6. **Front-end ROI generation**: `RegionProvider` internal pool **346×28B**; six blocks generate 1×1, 1×1, 3×1, 4×3, 9×7, 19×14 grids, for 346 candidate records total. Each record still undergoes the `valid` geometry check. The main path `mode0` yields **one ROI per frame**; special branch `mode1` yields three ROIs at once. `score` is a geometry distance where **smaller is better**, not a confidence. How the b0 layer is chosen from layer index/selector/rect remains **U**.
7. **Animal-branch output (D)**: `FC_YC_FACE_INFO` size `0x10c`; an 8×0x18 array at `+0x08`, count `+0xf7`, eye-valid bits `+0xfe/+0xff`, eye coordinates `+0x100..+0x107`. The animal branch uses only the **first animal entry** (`min(count,1)`) and zeros the animal score/attribute bytes (AF cannot see the animal score).
8. **Conclusion on swapping N0–N7 bird-eye weights (C+/D)**: **no evidence was found that FC_Sync / AF / STAPLE code must be changed**; the fixed layout/fields are reusable. However you must ensure/tune: `DETECTION_TARGET_MODE(+0x870)=1`, `ANIMAL_EYE_FRAME_MODE(+0x874)=1`, `INTERNAL_EYE_AF_MODE(+0x878)=1`, `ctx+0x834 != 0`, upstream `item+0x6c != 0`; re-check score thresholds, ROI selection, STAPLE value ranges and lens capability exclusion.
9. **Stage74 fixed-point forward (C+, 13 same-frame samples)**: best config `x32=avg2(floor)`, `K01=manifest9(9-tap)`, `B64=minus`, warp corner/floor → score Q16 **10/13 exact, 3 × −1 LSB**; points Q16 **3/78 exact**, mean Euclidean error **1.3748 px**; angles mean **0.1100°**, max **0.2802°**. **No configuration makes score/points/angles all bit-exact**; 8-tap is rejected 13/13; B64 minus beats plus; avg2 beats linspace; OOB uses **edge replication** (shift clamping was rejected by regression); all 13 ROI sides are multiples of 8, so warp floor/rint/trunc are bit-identical; non-multiple-of-8 cases remain U.
10. **Packing/structure (D)**: `sa_aed` is 1 primary + 8 nested (N0..N7), **95 tensors/records** (N0=6, N1=4, N2=4, N3=8, N4=4, N5=16, N6=38, N7=15); N5's real input is **14×14×42** (48 is the zero-padded width). The Stage74 export chain encodes all **95 weight files** with byte-identical round-trips, matches **26 layout tensors**, and refilling the 26 tensors reproduces the original **1,080,708 B `sa_aed.bin`** byte-for-byte.
11. **Important correction**: early bird-eye training (R1–R4) had a coordinate-convention error (training center=0 vs device center=8192); fixed and verified on hardware in C1 (same-domain holdout 44.26 grid px/0% → 3.044 grid px/hit@3 65.4%/hit@5 84.6%). See `a7r3a-bird-eye`.
12. **Open (U)**: exact residual layer and Q16 conversion, warp rounding for non-multiple-of-8 ROIs, b0 layer scheduling, ResultSender→FC callback site, STAPLE per-field feedback, 70mm lens capability bits, etc. The remaining gate is `NATIVE_TRAINING_BLOCKED_U / INCOMPLETE_U`.

> Evidence labels follow the documents: **D** = direct proof from file bytes/metadata/logs; **C+** = host offline recomputation/high-confidence inference (not silicon measurement); **U** = unknown/unverified on silicon.

---

## 1. Key addresses (A7R3A FW 1.00)

Convention: `av-cam.bin` **VA = 0x635c6000 + file offset**; kernel VA = PA + 0x60000000; ARM Thumb function entries often carry +1 (e.g. `0x63b000a0` is written `0x63b000a1` with the Thumb bit).

| Object/function | Address / field |
|---|---|
| `SequenceMonAnimal` | ctor `0x63b02440`, dtor `0x63b02288`, vptr `0x646b3cd8` |
| `AedDriver::submit` / listener | `0x63b000a0` (Thumb +1 = `0x63b000a1`) / `0x63b001f4` |
| AedDriver static object | `0x64197ae0` (getter `0x63b001e8`) |
| `AedDrv` 60B IDT | `0x63791608` (`AedDrv` vtable record in the LiveHook notes) |
| raw48 → `AedResult` | `0x63d97048` |
| `ResultCalculator` | ctor `0x63b030c8`, vptr `0x646b3d58`; `0x63b03710` / Tlow filter `0x63b035ec` / acceptance `0x63d98a54` |
| `AedDisplayEyeCalculator` | ctor `0x63b00014`, vptr `0x646b3870`; 0/1 eye selection+hysteresis `0x63d96818` (no display box) |
| `ResultConverter` | ctor `0x63b03b50`, vptr `0x646b3d88`; conversion `0x63d991aa`, **display box generation `0x63b03b7c`** |
| `ResultSender` | ctor `0x63b03e64`, vptr `0x646b3db8`; send `0x63b0419c` |
| `Config` | vptr `0x646b3aa8` (typeinfo `0x64714c28`, 0x164-byte slots); threshold vtable slots `+0x60/+0x64/+0x68` |
| Threshold global block | `[0x64746064] = 0x6464b520`; `+0x10` u16=4928, `+0x12`=8000, `+0x14`=0 (hardware re-check) |
| FC_Sync animal branch | inlined in `FUN_63bc3070`; entry `0x63bc33aa`, per-item loop `0x63bc33e8` |
| `FC_YC_FACE_INFO` | size `0x10c`; array `+0x08` (8×0x18); count `+0xf7`; eye valid `+0xfe/+0xff`; eye coords `+0x100..+0x107` |
| AF consumers | `0x639555e8` / `0x6395670c` |
| AF path switches | `DETECTION_TARGET_MODE +0x870`, `ANIMAL_EYE_FRAME_MODE +0x874`, `INTERNAL_EYE_AF_MODE +0x878` (all must be 1 for the animal-eye path) |

Object graph: `SequenceMonAnimal` (ctor `0x63b02440`) embeds the whole AED stack in one large object — `RegionProvider` (+0x18), `SearchRegionResolver` (+0x200154), `SearchController` (+0x20015c), `ResultStore<AedResult,10,3>` (+0x200170), `ResultStore<StapleTrackingResult,10,1>` (+0x200c7c), `ResultCalculator` (+0x200fcc), `AedStabilizer` (+0x200fe0), `AedDisplayEyeCalculator` (+0x201040), `ResultConverter` (+0x201050), `ResultSender` (+0x201060). See `docs/A7R3A-avcam全链反编译-20261229.md` §1.

---

## 2. Front end: candidate ROI / selection / sizes (D/C+)

- `SearchRegionResolver` (vptr `0x646b3df8`): `resolve 0x63d9956a` → `0x63b046e0` builds 28B candidates; state 1 → 83×58; state 3/5 → 28×22 / 58×42 / 88×62 (subMode); state 11 → grid + 1280×960; state 12 → 66×56; otherwise 1280×960. Fixed 3×3 grid centers `0x63e76784`; gridIdx permutation `[4,1,5,3,7,8,6,0,2]`.
- `SearchController 0x63b04294` main path builds **1 selector0 + 4 selector4** candidates; special branch `mode1` yields 3 ROIs.
- `RegionProvider` (vptr `0x646b3d10`) pool **346×28B**; six blocks `(w,h,A,B,scale)` = `(64,64,1,1,4)`, `(96,96,1,1,3)`, `(64,64,3,1,3)`, `(64,64,4,3,2)`, `(64,64,9,7,1)`, `(64,64,19,14,0)`; grids 1×1, 1×1, 3×1, 4×3, 9×7, 19×14 (346 candidate records). Their pool index ranges are `0`, `1`, `2..4`, `5..16`, `17..79`, and `80..345`, respectively. Each record still undergoes the `valid` geometry check.
- Selection `0x63b02ce0`: mode0 picks the smallest **geometric score** among `valid && !used` in block order (smaller is better, not confidence), main count=1; mode1 (count=3) generates 3 candidates directly from Config anchors; mode2 (count=1) anchor mean+offset; Config `slot+0x4c != 0` uses special fixed windows ((160,120)/64×64, 120×120, (80,60)/88×88).
- Global ROI size table `0x643c544c` (40 entries×12B): row 0..4 = 2^0..2^4, col = **64,72,80,88,96,104,112,120**; `0x63b029a0` selects the first bin with `T >= f` using `T = col*2^row/640`; anchor size `2*(|dx|+|dy|)`. **No 3.1× eye distance.**
- b0/b1/b2 layers: the four front-end classes do not reference the layer-size tables. Static 3:2 tables exist (`640×426→320×213→160×106→80×53→40×26`, `0x63e6fc96`, `0x63e549f4`; the latter has code xref `0x6378ad1c` in `0x6378acdc`); b0 layer-selection semantics remain **U**.

> Hardware ring captures also show the camera using mostly 64×64 grid windows, about 33 candidates per round (320×213:16, 160×106:10, 80×53:5, 40×26:2), which is directly relevant to C1's "the ROI in turn did not cover the eye center" and 64×64 near-threshold issues; see `a7r3a-bird-eye`.

---

## 3. Stage74 network structure and numerical model

- `sa_aed`: 1 primary + 8 nested (N0..N7), **95 tensors/records** (N0=6 / N1=4 / N2=4 / N3=8 / N4=4 / N5=16 / N6=38 / N7=15). N6 has 38 tensors: 5×(1×1, 60→12), 5×(5×5, 12→30), SE 150→15→150, G 1350→100, and 7 FC heads with 12 outputs.
- Real topology (collaborator scalar frame): `N0(64×64×1)+N1(32×32×1) → 28×28×24 → N3(1×1 24→12, 3×3 pad1 12→30, SE 30→10→30, 1×1 30→12) → N4(3×3 12→30, SE 30→10→30, 2×2 downsample to 14×14×30) → N2(14×14: 1×1 24→12, dw3×3 12, writing shared buffer ch30..41) → N5(actual 42 channels) → N6(7×7×60)`; N5's 48 columns are zero-padded width; N7 is an independent 24×24×1 auxiliary branch (15 ops, FC 648→1/2), not part of the N0→N6 main path.
- N6 codebook changes with stage: k0 (stages 1–11, B/A front end), k1 (stage12 E + stage13 F, SE 150→15, 15→150), k2 (stage14 D, gate applied and column 4 dropped).
- Fixed-point forward: across 13 same-frame samples, the PC reference (`sa_aed_pc_model_stage74.py`, SHA-256 `406B6CFD…F5A7A5`) and proto baselines are in `docs/A7R3A-pc-model-stage74-20261229.txt`; with corner warp + x128, `sync_b0` score is 0.999828 vs independent hardware `sync_w0=0.999817` (≈1.1e-5 difference).
- Consistency (`A7R3A-技术侧闭合-rounding-grid-20261229.txt`): 13-sample warp x64 13/13 bit-identical; P1/P2, P3, angles, hidden100 raw i16 max absolute difference 0.0; acc29 exact 13/13; score float max difference 0; all 95 weight files encode/decode round-trip byte-identical; 26 layout tensors match; refilling the 26 tensors reproduces the original 1,080,708 B `sa_aed.bin` byte-for-byte.
- Hardware w0 Q16 comparison (Stage74 baseline): score Q16 exact 10/13, 3 cases −1 LSB; point coordinates exact 3/78; mean 3-point Euclidean error 1.3748 px; angle mean 0.1100°, max 0.2802°. **Q16 agreement does not mean acc29/every layer is element-wise equal.**

---

## 4. Result chain, thresholds and FC_YC_FACE_INFO

- Full chain: `ResultStore<AedResult,10,3>` → `ResultCalculator` (Tlow filter / `(score>=Tlow && score>prev.score) || (score>=Thigh)`) → `ResultConverter` (display box) → `ResultSender` → `FC_Sync` (`DETECTION_TARGET_MODE` path switch) → `FC_YC_FACE_INFO` → AF consumer.
- `FC_Sync::getAnimalEyeParam` is inlined: animal branch entry `0x63bc33aa`, loop `0x63bc33e8`. When `DETECTION_TARGET_MODE(+0x870)==1`, the animal branch runs and **overwrites** the face array. It processes only the first animal entry, writes the `FC_YC_FACE_INFO` `+0x08` array, count `+0xf7`, eye valid `+0xfe/+0xff`, eye coords `+0x100..+0x107`, and clears the animal score/attribute bytes.
- The result chain does not read category/model bits; swapping weights does not (so far, no evidence that it does) require changing FC_Sync/AF/STAPLE code, but the path switches and numeric conditions in §0 item 8 must hold.
- **Known mechanism relevant to bursts** (hypothesis for later verification): `prev.score` persists across frames; during burst/AF-C, if the new score does not exceed the previous one and does not reach Thigh 0.8, the eye point is not refreshed. Combined with 64×64 windows near Tlow, ROI rotation period and coverage problems, this appears as "single shot works, after a few burst frames the box leaves the bird eye / stops refreshing." This is currently a hypothesis and must be verified by `aed_sync9` ring captures (see `a7r3a-bird-eye`).

---

## 5. Documentation guide (`docs/`, 95 files)

| Group | Representative files |
|---|---|
| **Core overviews** | `A7R3A-avcam全链反编译-20261229.md`, `A7R3A-STATUS.txt`, `A7R3A-LiveHook-进展-20261229.md`, `A7R3A-下一步行动与固件导出手册.md`, `A7R3A-修改可行性路线图.md`, `A7R3A-免代码可调参数.md`, `Sony-A7R3A-固件逆向工程流程设计.md`, `A7R3A-回复-R3二号开发者-PROJECT-STATUS-310-20261229.md` |
| **AED structure/records** | `A7R3A-AED-结构假设验证-形状表与指针参数-20261227.txt`, `A7R3A-AED-所有记录与问题-20261227.txt`, `A7R3A-AED-格式与加载方式说明-20261227.txt`, `A7R3A-AED-上游ROI定位-20261227.md`, the `A7R3A-AED-第一步…` / `第二步/第四步` documents, `A7R3A-AED-阶段69结果与下一轮问题-20261227.txt`, three fc29 constant-probe notes, two T4a numeric-reference notes, old-weight/paused/normalization-baseline notes, etc. (22 files) |
| **Fixed-point closure** | `A7R3A-pc-model-stage74-20261229.{txt,json}`, `A7R3A-hidden100-golden-20261228.{txt,json}`, `A7R3A-sixcore-preSE-20261228.{txt,json}`, `A7R3A-N6-5x5-featpre-20261228.{txt,json}`, `A7R3A-ba-featpre-score-20261228.{txt,json}`, `A7R3A-input-chain-20261229.{txt,json}`, `A7R3A-K01-8v9-20261229.{txt,json}`, `A7R3A-DMA-direction-20261228.txt`, `A7R3A-upstream-audit-20261228.{txt,json}`, `A7R3A-rounding-1lsb-20261228.{txt,json}`, `A7R3A-技术侧闭合-rounding-grid-20261229.{txt,json}`, `A7R3A-技术侧闭合-sensitivity-20261229.json` |
| **H2 result chain** | `ResultCalculator_H2_ghidra_20261228.txt`, `ResultCalculator_H2_ghidra_even_20261228.txt`, `ResultStore_H2_ghidra_20261228.txt`, `ResultStore_H2_candidates_20261228.txt`, `ResultStore_H2_global_scan_20261228.txt`, `ResultStore_H2_raw_instructions_20261228.txt`, `ResultStore_H2_scan_20261228.txt`, `ResultStore_H2_writer_20261228.txt`, `ResultStore_reader_candidates_20261228.txt`, `A7R3A-ResultStore-H2-20261228.txt` |
| **Experiment/check records** | P2 pre-run checklist/results, P3 preregistration, zero-control series, Q05 minimum static checks (md/json), `A7R3A-Q18E2-RAM-only-ABA-协议-草案-20261227.md`, `A7R3A-自写AED-*`, `A7R3A-sa_aed-all-overlays-static-audit-20261227.txt`, `A7R3A-req-A/B-*`, `A7R3A-待回答问题表-回答-20261227.txt`, `A7R3A-鸟眼AED-问题收集与核对表-回填-20261227.txt`, `overlay-tail*` |
| **Task books** | `DeepSeek新会话任务书-A7R3A-技术侧闭合-20261229.md`, `DeepSeek新会话任务书-A7R3A-avcam全链反编译-20261229.md`, `DeepSeek新会话任务书-A7R3A-AED替换底座闭环与记录0前端追索-20261226.md`, `DeepSeek新会话交接-A7R3A-AED-20261228.txt`, and the stage 70/71/72/73/74 task books |

> `docs/A7R3A-研究结论中文版.md` is an early 2026-11-21 summary (mostly shutter/AF tuning), **not the latest DSP conclusion**; it is retained for historical context only.

### Scripts (`scripts/`, 9 files)

`a7r3a_probe_sim.py`, `a7r3a_probe_precision.py`, `a7r3a_probe_fc29.py`, `a7r3a_probe_fullchain_check.py`, `a7r3a_aed_ref.py`, `a7r3a_fc29_g_round_check.py`, `a7r3a_p2_postrun_analysis.py`, `A7R3A-Q05-static-check-20261227.py`, `gen_sa_aed_overlay_audit.py`.

These are research scripts/probes from the original workspace (`E:\Agent`), **not standalone tools**: many paths are hard-coded to the original workspace (`E:\Agent\backbone_work\...`, `a7r3a-research\...`) and depend on factory weights/images/dumps that this repository does not provide. They preserve the methodology, probe inputs and reproduction path for the conclusions (see the "reproduction/artifacts" section at the end of each report).

---

## 6. Recommended reading order

1. `A7R3A-avcam全链反编译-20261229.md` (latest, most complete overview)
2. `A7R3A-技术侧闭合-rounding-grid-20261229.txt` + the sensitivity JSON + `A7R3A-pc-model-stage74-20261229.txt`
3. `A7R3A-STATUS.txt` (2026-12-28 structure/gate status; note that the 12-29 reports update it)
4. AED structure: `A7R3A-AED-结构假设验证…` → `第一步` → `第二步` → `第四步` → `阶段69结果…` → T4a numeric reference
5. Stage 70–74 task books and numeric reports (hidden100 → sixcore/preSE → N6 5×5 → BA/feat_pre → input-chain/K01)
6. Result chain: the H2 series + ROI/threshold material (`avcam` §2/§5)
7. Application side: `A7R3A-下一步行动与固件导出手册.md`, `A7R3A-修改可行性路线图.md`, `A7R3A-免代码可调参数.md`

---

## 7. Base assets and boundaries

- `sa_aed.bin`: **1,080,708 B**, MD5 `4c22de8c53b0a77f63e843bd7675f401`, SHA-256 `a3e0d18dea450b1faf49ace7cba0ba1eb1cd3f118b88d21e076438b584a2e93d`; **R3 v3.10 and A7R3A have byte-identical `sa_aed.bin`**.
- `av-cam.bin`: A7R3A 18,381,424 B (R3 function addresses/offsets cannot be applied directly to A7R3A; all addresses in these documents are A7R3A's).
- All reports: **PC read-only analysis, no Flash writes**; hardware operations are documented in `a7r3a-bird-eye` (RAM-only bind mount, no Flash writes).
- Not published: Sony firmware, original `av-cam.bin`/`sa_aed.bin`, full weight files, large decompiled code blocks; for reproduction you must provide your own lawfully obtained firmware and local model weights.
- This repository is a historical research archive: **later reports take precedence**; early reports' inference/withdrawal items are marked in each document (D/C+/U).

---

## 8. License and compliance

- Original documentation and scripts: © 2026 3D6P-awa (A7R3A Research Contributors), under the **A7R3A Research Non-Commercial License v1.0** (see [LICENSE](LICENSE)): personal study, non-commercial research and non-profit teaching only; **commercial use, resale, paid redistribution, paywalled/members-only distribution, bundled sales or charging any fee are prohibited without written permission** (contact GitHub @3D6P-awa for commercial licensing).
- Files with their own license notices and third-party content retain their respective licenses.
- Sony firmware is copyrighted by Sony; this repository does not distribute firmware. Reverse engineering is for interoperability and security research only; follow local law.

# A7R3A 同帧抓取进展（2026-12-29）

## 0. 一句话状态

- 在线相机是 **ILCE-7RM3A**（USB 054c:0d99 MSC，序列号 D048504D8D0F），不是 R3。
- 已进入 A7R3A Service Terminal，定位其自己的 `AedDrv`/`AedDriver` 虚表，用 Zig 编译并加载 A7R3A 专用纯 RAM 钩子模块。
- 已实现 **同帧抓取**：在 `setSaInputParam` 被调用的当下，内核里用 `VA=PA+0x60000000` 直接拷贝 b0 帧（当前 v4 已带 160×160 上下文快照 + 32 条环形记录）。
- 配对已证实：`out#s ↔ in#s` 一一对应（见 §4）。
- 当前未闭合：**x64 输入的取景规则**（ROI 窗口 vs 子框、金字塔层级选择、越界处理）。

## 1. 相机与地址（D，已证实）

- 内核：`Linux (none) 3.0.27_nl-rt106+ #1 SMP PREEMPT RT Wed Mar 24 04:11:13 JST 2021 armv7l`
- `im.elf` PID = **155**（R3 为 158）
- `/proc/kallsyms` 可读（28375 条），`kptr_restrict=0`，`panic_on_oops=0`
- `_stext` VA `0x60108160` ↔ 物理 `0x00108160` → **直接映射 VA = PA + 0x60000000**
- `/proc/iomem`: RAM `0-0x3fffffff` 与 `0x80000000-0x8fffffff`；内核 text 物理 `0x108000`；modules/vmalloc 在 `0x5f000000` 起
- A7R3A `av-cam.bin`（18,381,424 B，SHA 见本地）：**加载基址 0x635c6000**，与 R3 相同
  - `AedDrv` 主虚表 `0x646ac6a8`；**+0x5c 槽 VA `0x646ac704`**，原函数 **`0x6378db01`**（setSaInputParam，指令序列与 R3 `0x6377f091` 等价）
  - `AedDriver` 次虚表 `0x646b38e4`；**+0x08 槽 VA `0x646b38ec`**，原函数 **`0x63d96a81`**（`sub r0,#4; b.w 0x63b001f4` = listener 0x63b001f5）
  - `AedDriver` 主虚表 `0x646b38c0`，+0x08 提交槽 `0x63b000a1`（与 R3 `0x63af114d` 的 0x38B `AedInputParam` 构造一致）
  - AedDriver 结果 listener `0x63b001f4` 与 R3 `0x63af12a0` 逐指令一致

## 2. 构建链（C+）

- Zig 0.13.0（`E:\Agent\a7r3a-research\tools\zig-windows-x86_64-0.13.0\zig.exe`）
  - `zig cc --target=arm-freestanding-eabi -mcpu=arm926ej_s -marm -mfloat-abi=soft -Os -ffreestanding -fno-builtin -fno-pic -fno-stack-protector -fno-unwind-tables -fno-asynchronous-unwind-tables -Wall -Wextra -Werror -Wno-unused-parameter`
  - 汇编 meta：同 target + `-c`
  - 链接：`zig ld.lld -r -o out.ko a.o meta.o`（LLD 18.1.6）
  - 剥离 `.ARM.exidx` / `.rel.ARM.exidx` / `.ARM.extab` / `.rel.ARM.extab`：Python 把对应 section header 10×u32 清零（`build_module.py`）
  - 校验：只允许重定位 `R_ARM_ABS32(2)`、`R_ARM_CALL(28)`；UND 仅 `printk` / `stop_machine` / `kallsyms_lookup_name`；`.gnu.linkonce.this_module` 0x13c；vermagic `3.0.27_nl-rt106+ SMP preempt mod_unload ARMv7 `
  - 注：`zig cc` 对 `arm-linux-gnueabi` 加 `-fno-pic` 会被拒绝；用 `arm-freestanding-eabi` 才可加 `-fno-pic`（reloc 才只有 2/28）。`zig objcopy` 不支持 `-R`。
- A7R3A 的 `/tmp_bt` 原本不是 tmpfs；用 `busybox mount -t tmpfs -o size=16m tmpfs /tmp_bt` 挂成 RAM。全程纯 RAM（无 flash 写）。

## 3. 已加载过的模块（均为纯 RAM）

| 版本 | 说明 | 备注 |
|---|---|---|
| `aed_sync` v1 | A7R3A 钩子（apply=0） | 旧 hook in=0x5f009174 out=0x5f0091f0；已还原卸载 |
| `aed_sync2` | + setSaInputParam 同帧快照 ROI 窗口(≤160×160) | hook in=0x5fb99354 out=0x5fb993d4 |
| `aed_sync3` | 同 v2，但快照改为 ROI 中心的 160×160 上下文窗 | hook in=0x5fc92348 out=0x5fc923c8 |
| `aed_sync4`（当前） | v3 + 32 条环形记录 `g_ring_in/out` | 当前地址见 §4 |

辅助模块：`a3_unhook`（还原 v1 槽）、`a3_unhook2`（v2）、`a3_unhook3`（v3）、`a3_rearm`（写 g_sync_arm=1）、`rd_aedsync`（轮询/打印 param,w0）、`rdall`（printk hex 快照）、`rdall2`（`__kmalloc` 51KB 导出快照，经 /dev/mem 读）、`rdring`（`__kmalloc` 4KB 导出环形记录）。

**换装流程**：insmod `a3_unhookN`（校验当前槽值==vN 钩子后写回 0x6378db01/0x63d96a81 + cache flush）→ `rmmod aed_syncN` → `insmod aed_syncN+1` → 从 dmesg 读新地址 → 重建读取器。**不要对挂着钩子的模块直接 rmmod**。

### 当前 v4 地址（D）

```
arm_va=0x5fcb76f4 in_hits=0x5fcb76f8 out_hits=0x5fcb76fc
param=0x5fcb7708 res=0x5fcb7740 w0=0x5fcb7780
snap_info=0x5fcb77b0 snap_px=0x5fcb83d8
ring_in=0x5fcb77d0 ring_out=0x5fcb7bd0 ring_in_idx=0x5fcb83d0 ring_out_idx=0x5fcb83d4
```
（模块加载基址每次不同，重启/重新加载后地址都会变：从 init 的 `aed_sync2: apply=0 arm_va=...` 与 `aed_sync4: ring_in=...` 两行 dmesg 取新值并重建读取器。）

## 4. 结构事实（D，A7R3A 实测）

### AedInputParam（0x38 B，与 R3 同布局）

- `p0` exec-ish id（0xe06cf/0xe06d2/0xe06d3 等，变化缓慢）
- `p1` b0 PA；`p2` = w0|(h0<<16)；`p3` 低 16 = stride0
- `p4` b1 PA；`p5` dims；`p6` stride
- `p7` b2 PA；`p8` dims；`p9` stride
- `p10` = `cx | (cy<<16)`；`p11` = `rw | (rh<<16)`，**ROI 是中心+宽高**
- `p12` 0x65ca0000 / 0x65ca005a …；`p13` tag（0xffd0 细档 / 0x12..0x3c 粗档，随 job 变化）

### 金字塔

- 同一时刻三层可能有不同分辨率：
  - 80 档（185157）：b0 160×90 s384、b1 320×180 s640、b2 640×360 s1280
  - 72 档（185759）：b0 160×90 s384、b1 320×180 s640、b2 640×360 s1280
  - 104 档（184253）：b0=b1=b2=640×360 s1280
  - 64 粗网格：b0 320×180 s640（0x24554a00/0x24489200 等轮换 PA）、b1/b2 640×360
- b0 PA 会轮换（0x24554a00/0x24489200/0x2415b200/0x2457a200/0x24180a00…）

### w0（0x30B，S7 输出）

- `w0[0]` 低字节 = valid（1），高 3 字节偶尔有非零噪声
- `w0[1]` = score Q16
- `w0[2..7]` = P1(x,y)、P2(x,y)、P3(x,y) Q16（b0 坐标域）
- `w0[8..10]` = 三个角度，Q16 度
- `w0[11]` = tag，**等于 param[13]**

### 配对（D，rdring 实证）

`in#s ↔ out#s` 一一对应（s=1335..1346 连续验证）：midpoint(P1,P2) 与 ROI 中心差几像素（如 ROI(256,96) → mid(251.7,93.0)；ROI(64,160) → mid(59.6,156.3)；ROI(288,96) → mid(278.6,93.0)）。
→ **“next onResult 不是该 param 的结果”这个担心不成立**。in/out 计数差 0–3 只是流水线并发。
- 注意粗网格里也有越界 ROI：例 (64,160,64,64) → 若按中心 64 窗，top-left (32,128)，底 192>180（b0 h=180），硬件照常出结果（score 0，mid (59.6,156.3)）。

## 5. 同帧样本与 PC 比对（C+）

Stage74 模型：`E:\Agent\backbone_work\sa_aed_pc_model_stage74.py`（R3 调参）。输入为 Y8 ROI 裁剪 → warp_roi_corner_u8→64×64 <<7 → N0..N6 → head；decode_s7_packer( roi_w=w, cx=top-left x …)。

1. **184253**（旧 fastsnap，慢 dump，帧已漂移）：hw score 0.9962769，ROI 中心(358,178) 104×104，b0 640×360；PC 用声明裁剪 0.999803；**但 dump 帧已漂移 ~8px（P1/P2 差 (+8,-8)）**——弃用。
2. **185157**（v2 同帧，ROI 窗 80×80 快照，无上下文）：hw score **0.3151245**，ROI(70,71,80,80)，b0 160×90 s384。
   - 声明窗口 top-left (30,31) 越界 → clamp 到 (30,10,80,80)：PC linspace **0.971644**（avg2 0.9838），P1(57.45,65.28) P2(83.59,66.04) P3(69.82,83.9) vs hw (60.0,65.62) (81.91,66.49) (70.39,83.18)。
   - 实测快照眼斑 (58.9,65.8) (81.1,66.5) 鼻 (69.3,84.6) → **hw 与眼斑吻合（<1.2px），PC 眼距 26.1 vs 真实 22.2**。
   - 子框扫描（在这张截断快照内）：size 68 @ abs (33,21) → PC **0.314988**（acc29 −203,660，hw 隐含 −203,494；差 166），眼点误差合计 2.39；size 69 @ (34,21) 0.313123；size 66 @ (44,24) 0.312969；size 64 @ (33,18) 0.315837 等。**这提示真正输入是更小的子框或其它层级**。
   - 测过 "80×59 裁剪（按帧内可用区域）→ warp 64×64" = 0.033（否）。
3. **184635**（旧 fastsnap）：hw score 0.319153，ROI(156,97,72,72)，b0 320×180；PC b0 裁剪 0.7088（不匹配，但为旧 dump 帧、未同帧验证）。
4. **185759**（v3 同帧，全帧 160×90 快照）：hw score **0.9976807**，ROI(80,36,72,72)，b0 160×90 s384。
   - 声明 72×72 @ (44,0)（y0=0 不越界）：PC **0.998184**（差 0.0005），P1(67.91,37.84) P2(91.78,37.78) P3(81.63,55.17) vs hw (70.04,38.36) (93.05,38.35) (81.73,55.38) → 误差 2.2/1.3/0.2px。
   - 子框搜索也能找到 66×66@(40,24) 0.999074 等（高分饱和区区分度低）。
5. **185157 的 eye-blob truth**：眼睛 (58.9,65.8) & (81.1,66.5)；硬件 P1/P2 与眼斑几乎一致；**PC 在整 80 窗预测偏大**（眼距 26.1 vs 22.2）。

**结论：** 72 档（不越界）声明窗口基本对上；80 档（越界）对不上，且整窗 PC 眼距偏大。怀疑因素是 **像素来自哪一层（金字塔）** 或 **越界/取框规则**。当前无定论（U）。

## 6. 当前假设（U，待验证）

- H1：x64 输入的像素来自**更高分辨率层**（b1 甚至 b2），ROI 按 dims 比例换算；
- H2：ROI 越界时硬件的取框不是“整体平移夹紧”，也不是“裁短后重缩放”，而是其它（可能越界读相邻内存）；
- H3：x64 warp 的尺度/相位在高分辨率层上另有约定。

验证方案 v5：在 `setSaInputParam` 时刻同时快照 **b0 窗口 + b1 窗口（按 w1/w0 缩放 ROI）**（b1 窗口最大 160×160 正好 51200B），然后在同帧下分别跑 PC，看哪层给出 hw 的 score/P（对比 0.315125 那类中置信帧最敏感）。

## 7. 关键本地文件

- 源/构建：`E:\Agent\backbone_work\a7r3a_cap_src\`
  - `aed_sync.c`(v1) `aed_sync2.c` `aed_sync3.c` `aed_sync4.c`
  - `a3_unhook.c`/`a3_unhook2.c`/`a3_unhook3.c`
  - `gen_v2_readers.py` `gen_v3.py` `gen_v3_readers.py` `gen_v4.py` `gen_rdring.py`
  - `build_module.py`（编译+strip+校验）`snap.sh`/`snap2.sh`
  - 构建出的 .ko 全在同一个目录
- 数据：
  - `E:\Agent\backbone_work\a7r3a_live_20261229_184253\`（第 1 个 104 样本）
  - `...\a7r3a_fast\20261229_184635_116\`（72 旧）
  - `...\a7r3a_v2\20261229_185157_good\`（80 同帧）
  - `...\a7r3a_v2\20261229_185759_good\`（72 v3 全帧）
  - `...\a7r3a_rings\ring_raw.bin` + `dmesg.txt`（环验证）
  - `...\a7r3a_cur\`、`...\a7r3a_levels\`（一些画面/层 dump）
- 脚本：`E:\Agent\backbone_work\p0_a7r3a_*.py`、`subbox_*.py`、`targeted_v3_72.py`、`test_clip_warp.py`、`test_v2_80_stage74.py` 等

## 8. 当前相机状态

- `aed_sync4` 已加载（arm=3 状态），`/tmp_bt` tmpfs，`rdring` 也在（insmod 返回 0，未 rmmod；下次用前先 rmmod rdring）。
- 最近画面：相机对着暗处（Y≈9）——需要用户再把镜头对准屏幕上的狗图并保持稳定，才能继续抓同帧样本。
- 任何相机断电/重启都会清掉所有 RAM 钩子；重新上机需要：重新进 service terminal → 重新装 `aed_syncX.ko` → 读新地址 → 重建读取器。

## 9. 下一步

1. v5：同时快照 b0 窗口 + b1 窗口（必要时 b2 局部）；重抓同帧正样本（尤其是 80 档那种中置信分数）。
2. 用同帧数据判定输入层与取框规则 → 修正 Stage74 输入链，再对 A7R3A 的硬件 w0 逐位核对。
3. 之后再回头处理：K01/B64 的 A7R3A 行为（R3 的 8/9-tap 问题）、N1 x32 生成等。

## 10. v5 追加（2026-12-29 19:18 之后）

- `aed_sync5` 已加载：在 v4 基础上**同时快照 b0 窗口 + b1 窗口**（b1 仅当其为 b0 的 1× 或 2×；ROI 中心按比例缩放）。
- v5 地址（当前）：
  ```
  arm_va=0x5fcd18d4 in_hits=0x5fcd18d8 out_hits=0x5fcd18dc
  param=0x5fcd18e8 res=0x5fcd1920 w0=0x5fcd1960
  snap_info=0x5fcd1990 snap_px=0x5fcd25d8  (b0 窗口)
  info1=0x5fcd19b0 px1=0x5fcdedd8        (b1 窗口)
  ring_in=0x5fcd19d0 ring_out=0x5fcd1dd0 ring_in_idx=0x5fcd25d0 ring_out_idx=0x5fcd25d4
  ```
- **v5 新样本 191843**：hw score **0.9998627**，ROI (160,72,120,120)，b0 320×180 s640，b1 640×360 s1280；s0 window (80,0,160,160)，s1 window (240,64,160,160)
  - b0 声明裁剪 (100,12,120×120) → PC **linspace 0.999857008**（差 5.7e-6）；angles (1.04,1.31,7.11) vs hw (1.0437,1.3019,7.0587) ← 0.06°！P1 (138.7,70.48) vs hw (142.0,71.86)；P2 (179.82,70.61) vs (181.10,71.85)；P3 (162.2,98.62) vs (162.31,99.57) → 差 3.4/1.6/1.0px
  - avg2 0.999867976（差 5e-6），pterr 5.61
  - **结论：在不越界的 120 档、72 档，声明 ROI 的中心裁剪几乎完全正确（score 与角度很准，眼点差 1–3px）。**
- **唯一不符：80×80 底部越界那档**（ROI (70,71) 在 160×90 b0 上，80 窗越界）。
  - 已试：整体上移夹紧（0.9716）、裁成 80×59 缩放（0.033）、补边（replicate 0.256、zero 0.2746、mirror 0.426、edge_mean 0.657）、缩到可容纳 38×38/36/34（→0）——**没有一种给出 hw 的 0.315125**。
  - 子框最佳拟合仍是 68×68 @ (33,21) → 0.314988（acc29 差 166），但无法解释成规则。
  - 仍 U：越界 ROI 的实际取框/边界处理（或该档另有其他机制）。
- 文件：`E:\Agent\backbone_work\a7r3a_v5\20261229_191843_good\`（Y0/Y1.npy、snapA/B.bin、meta.json）；脚本 `p0_a7r3a_v5_fastcap.py`、`gen_v5.py`、`gen_v5_readers.py`、`test_v5_b0roi.py`、`oob_tests_80.py`。

## 11. v5 第二个样本（19:23:51）→ 输入层 = b0（D+）

- **192351**：hw score **0.9966431**，ROI (80,41,72,72)，b0 160×90 s384、b1 320×180 s640、b2 640×360 s1280
  - s0 快照 = 整帧 160×90（x0=0,y0=0）；s1 = b1 窗口 (80,2,160,160)
  - **b0 声明裁剪 (44,5,72×72)**（72×72 在 160×90 内，不越界）：
    - linspace: score 0.996578991（d 6.4e-5），P(66.69,40.98)(91.57,40.85)(80.25,57.01)，ang (0.24,-0.58,6.02)
    - avg2: **0.996635020（d 8.05e-6）**，P(66.72,41.06)(91.64,41.04)(80.17,57.54)，ang (0.04,-0.83,6.42)；hw P=(69.33,41.01)(92.76,40.86)(80.12,57.63)，hw ang=(-0.187,-1.011,6.284) → pt_err 3.85、ang_err 0.54
  - **b1 144×144 裁剪**（=ROI×2）：PC 0.99919（d 2.5e-3）→ **明显不匹配，否定 b1 层假设**
  - 结论：**x64 输入取自 b0 层**、中心裁剪、ROI 窗口即取景窗；avg2（N0 内部 2×2 mean）在此帧比 linspace 更接近硬件（8e-6 vs 6.4e-5）。
- 另外查了 b0 缓冲（0x2457a200）90 行之后的内存：非零、像 UYVY 数据（mean 118，83%非零）→ 支持“越界会读到相邻缓冲”的可能（尚未定论）。
- 文件：`E:\Agent\backbone_work\a7r3a_v5\20261229_192351_good\`（Y0/Y1.npy、snapA/B.bin、meta.json）；脚本 `test_v5_192351_levels.py`、`dump_b0_tail.py`。

## 12. 距离实验（70mm 最近档）与越界样本（2026-12-29 19:27–19:30）

- 用户设：70mm 最近距离，对着狗图。连续 3 次 v5/v6 fastcap，全部 score 非零且全部**越界**（b0 一直 160×90）：
  - `192711`: hw 0.9998627，ROI (74,58,**96×96**)，b0 160×90 → 顶 (26,10) 底 106 > 90（底越界 16 行）
  - `192834`: hw 0.9989319，ROI (98,44,**96×96**)，b0 160×90 → 顶 y=-4，底 92（上下都越界）
  - `192939`: hw 0.9997406，ROI (92,44,**104×104**)，b0 160×90 → 顶 -8，底 96（上下都越界）
- 与之前较远时的 72×72 / 80×80、以及更早的 120×120(b0 320×180)、104×104(b0 640×360) 对比：
  - **支持“距离（脸大小）→ 选档大小 → 是否越界”的链条**：70mm 最近 → 96/104 大窗落在 160×90 b0 上 → 必然越界。
  - 同距离两次得到 96 与 104，说明选档还受位置/候选路径影响，不是距离唯一决定。
- v6（`aed_sync6`）：b0 快照固定抓 160 行（0..159），**包含 90 行之后的框外内存**（读相邻内存）。
  - 当前 v6 地址：arm=0x5fd238f4，param=0x5fd23908，w0=0x5fd23980，snap_info=0x5fd239b0，snap_px=0x5fd245f8，info1=0x5fd239d0，px1=0x5fd30df8，ring_in=0x5fd239f0，ring_out=0x5fd23df0
  - v6 hooks: in=0x5fcd1638(原) — 已用于 a3_unhook5 还原（v5 hooks 值），v6 当前槽值需再读
- 越界处理的假设测试（都没精确对上）：
  - 96 顶越界样本：clampTop (0.9917)、裁 90 行缩放 (0.99824)、0..91 92行按 -4 (score 0.998964 但点差 15.7)、top-pad rep/zero/mirror (0.99921/0.99937/0.99923)、rep both (0.999219) — 都对不上 hw 0.998932/角度
  - 96 底越界样本（192711）：clip80 (0.9774)、pad rep/zero/mirror/mean (0.999867/0.998326/0.999864/0.99986) — 分数接近但角度 1.4–2.1° 略差，无法定论
  - 80 底越界（旧 185157）：之前测试同样无解
  - **结论：越界规则仍 U**。可能硬件直接读相邻内存（before/after b0 都是图像数据：b0 后者 mean 118，之前 mean 180）。缺“负行”(-4..-8) 与底部越界时的框外行快照。
- 下一步建议 v7：b0 快照从 row -16 开始（覆盖负行）；再抓到 96/104 OOB 样本即可做决定性验证。
- 文件：`E:\Agent\backbone_work\a7r3a_v5\20261229_192711_good\`、`...192834_good\`、`...192939_good\`；脚本 `oob_tests_96.py`、`oob_tests_192834.py`、`oob_edge_variants_96.py`、`dump_b0_tail.py`、`dump_pre_buffer.py`。

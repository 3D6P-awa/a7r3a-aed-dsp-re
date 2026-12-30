# DeepSeek 新会话任务书：A7R3A 技术侧闭合（2026-12-29 晚）

## 0. 一句话

在已用 A7R3A 真机同帧数据验证过输入链的前提下，把 **K01（9/8-tap）、B64 舍入、warp 舍入等量化细节定案**，让 Stage74 PC 参考模型与真机 w0 逐位（或说明清楚残差）一致——为后续鸟眼重训提供可信基线。
**本任务：不训练、不生成最终 bird-only 包、不写 Flash。**

## 1. 硬约束

- 工作区 `E:\Agent`；结论必须标 `D/已证实`、`C+/宿主离线`、`U/未知`。
- 原版 `sa_aed.bin` / `av-cam.bin` 只读；不覆盖/不改旧报告与旧脚本（新建文件）。
- 不训练、不生成最终鸟类权重包、不写 Flash。
- 中文回答。不要再提 Pico（已移出范围）。人眼不走 `sa_aed`；猫狗可放弃。
- 相机 A7R3A 目前还连着（3:2、70mm），RAM 里挂着 `aed_sync8`；断电后需按 §6 重建（耗时约几分钟）。
- R3 与 A7R3A 的 `sa_aed.bin` 逐字节相同：1,080,708 B，MD5 `4c22de8c53b0a77f63e843bd7675f401`，SHA-256 `a3e0d18dea450b1faf49ace7cba0ba1eb1cd3f118b88d21e076438b584a2e93d`。**av-cam.bin 不同**（不能拿 R3 的 av-cam 地址）。

## 2. 已证实/已验证（可直接依赖）

### 2.1 A7R3A 输入链（真机同帧，D）

- 相机：ILCE-7RM3A（FW1.00），USB 054c:0d99 MSC，序列号 D048504D8D0F；Service Terminal 内核 `3.0.27_nl-rt106+`，`im.elf` PID **155**。
- 内核直接映射：**VA = PA + 0x60000000**（`_stext` VA 0x60108160 ↔ 物理 0x108160 验证）。
- A7R3A 自己的钩子（RTTI + 反汇编核实）：
  - `AedDrv` 主虚表 `0x646ac6a8`，**+0x5c 槽 VA `0x646ac704`**，原函数 `0x6378db01`
  - `AedDriver` 次虚表 `0x646b38e4`，**+0x08 槽 VA `0x646b38ec`**，原函数 `0x63d96a81`
  - `AedDriver` 主虚表 `0x646b38c0`，+0x08 提交槽 `0x63b000a1`；listener `0x63b001f4`（与 R3 `0x63af12a0` 同指令）
- `AedInputParam`（0x38 B，与 R3 同布局）：
  - p0 exec-ish；p1 b0 PA；p2 = w0|(h0<<16)；p3 低 16 位 = stride0
  - p4 b1 PA；p5 dims；p6 stride；p7 b2 PA；p8 dims；p9 stride
  - **p10 = cx|(cy<<16)；p11 = rw|(rh<<16)（ROI=中心+宽高）**
  - p12 = 0x65ca0000 等；p13 tag（0xffd0 / 0x12..0x3c）
- `w0`（0x30B，结果）：[0] valid 字节（低字节=1，高 3 字节可能有噪声）；[1] score Q16；[2..7] P1,P2,P3 Q16；[8..10] 角度 Q16 度；[11] = param[13]。
- **配对正确**：环形记录 `in#s ↔ out#s` 一一对应（out 中点≈该 job 的 ROI 中心）。不是“对上一个 job”。
- **x64 输入来自 b0 层**：b1 缩放裁剪不匹配（0.99919 vs 0.99664），b0 匹配。
- **ROI 窗口 = 以 (cx,cy) 为中心、rw×rh**：top-left=(cx−rw/2, cy−rh/2)。在 in-bounds 样本上 Stage74 预测与硬件 w0 吻合验证了这一点。
- **越界规则（C+强）= 边缘复制（replicate / 采样坐标 clamp 到 0..h−1）**：
  - 深越界样本 194805（88×88, center (142,20), b0 320×213, top=−24）：
    - replicate avg2：score 差 5.8e-6、角度误差 0.41° ✅
    - 读相邻内存 1.57°、clamp（平移夹紧）12.83°、pad-zero 13.17°、pad-mirror 3.89° ❌
  - 早先 80 底越界样本：replicate avg2 角度误差 0.30°（zero 9.32°、mirror 3.89°）
- **ROI 窗口 ≈ 3.1–3.2× 眼距（P1–P2 像素距离）**，量化到 8 的倍数（64..120）：
  23.0→72、23.75→72、24.34→72、25.01→80、30.2→88、30.5→96、31.2→104、35.7→104、39.1→120
- 画幅：16:9 → b0/b1/b2 = 160×90 / 320×180 / 640×360；**3:2 → 160×106 / 320×213 / 640×426**。
- **x32 = avg2（N0 内部 2×2 mean）在真机样本上普遍优于 linspace**；但 score 仍差 1e-6~1e-5、角度 0.27–0.54°、眼点 1–2px/点 —— 不是逐位。
- 调度：b0 层选择不是独立规则——调度器多尺度枚举，哪个层候选赢就带出那一层的 b0 缓冲区；同一段 64×64 粗扫在两个层（160×90、320×180）上各扫一批。**未完整建模（U，不挡主线）**。

### 2.2 Stage74 PC 参考模型（勿覆盖）

- 模型：`E:\Agent\backbone_work\sa_aed_pc_model_stage74.py`
  SHA-256 `406B6CFD41998FB6C40F7A24DBAECA3F731DA1C033FA12D185B7233049F5A7A5`
- 基线 proto：`E:\Agent\另一位R3开发者A协助\文件2\sa_aed_pc_proto.py`
  SHA-256 `79341F80751DEDBDDC2389391373AC342CEDD185DAEB7BBDCA9F85280666B67D`
- 权重：`E:\Agent\另一位R3开发者A协助\文件2\sa_aed_weights\`（manifest SHA-256 `251E9F20EB4DC420C3CD78198C1116EFBBF62B9C09520A2A9DD0C4332BB44D8F`）
- 关键入口：
  - `run_roi_u8_stage74(manifest, roi: np.ndarray, mode="fixed", x32_mode=..., k01_policy=..., b64_rounding=..., warp_round=...)` → `(summary, details)`
    - `x32_mode ∈ {"linspace","avg2"}`；`k01_policy ∈ {"manifest9","b64_stream8"}`；`b64_rounding ∈ {"minus","plus"}`；`warp_round ∈ {"floor","rint","trunc"}`
    - summary: `score`, `acc29`, `h49`, `h50`, `head`, `f42`, `f60`, `x64` …
  - `decode_s7_packer(head, roi_w, roi_h, cx, cy, rot_deg)` → 绝对坐标 P1/P2/P3、score、angles_deg（cx/cy = ROI top-left）。
- 重要：`warp_roi_corner_u8` 内部对源坐标有 clip（边界夹取）——**越界时需自己构建 replicate 后的 crop**（把 0..h−1 外的行用边缘行复制填到 w×h 再传进去）。

## 3. 同帧样本（核心数据）

目录：`E:\Agent\backbone_work\a7r3a_v5\<时间>_good\`
每目录：`Y0.npy`（b0 快照窗口，灰度）、`Y1.npy`（b1 窗口，若可得）、`snapA.bin`/`snapB.bin`（UYVY 原始窗口）、`dmesg_rdall5.txt`、`dmesg_snap.txt`、`meta.json`。

**读法**：`meta.json` → `s0` 给窗口：`x0`, `y0`（**uint32，负值要先转 signed int32**）, `w`, `h`（快照行数），`dims`=原 b0 的 w|h<<16。`Y0` 形状 (s0.h, s0.w)；第 i 行对应 b0 的 `y = s0.y0_signed + i` 行。`meta.param.roi` = [cx,cy,rw,rh]；`meta.w0_raw` = 12 个 hex 字（按上文布局解析）。

| 目录(suffix) | score | ROI (cx,cy,w,h) | b0 | 眼距px | 越界 | 快照 x0,y0 |
|---|---:|---|---|---:|---|---|
| 191843_good | 0.999863 | (160,72,120,120) | 320×180 | 39.10 | - | x0=80,y0=0 |
| 192351_good | 0.996643 | (80,41,72,72) | 160×90 | 23.43 | - | x0=0,y0=0 |
| 192711_good | 0.999863 | (74,58,96,96) | 160×90 | 30.48 | bot16 | x0=0,y0=0 |
| 192834_good | 0.998932 | (98,44,96,96) | 160×90 | 30.57 | top-4,bot2 | x0=0,y0=0 |
| 192939_good | 0.999741 | (92,44,104,104) | 160×90 | 31.24 | top-8,bot6 | x0=0,y0=0 |
| 193305_good | 0.999847 | (88,35,72,72) | 160×90 | 23.55 | top-1 | x0=0,y0=0 |
| 193356_good | 0.999832 | (336,156,88,88) | 640×360 | 30.24 | - | x0=256,y0=76 |
| 193443_good | 0.999847 | (178,73,80,80) | 320×180 | 25.01 | - | x0=98,y0=0 |
| 193713_good | 0.999847 | (176,73,80,80) | 320×180 | 24.34 | - | x0=96,y0=-7 |
| 193751_good | 0.999847 | (92,34,72,72) | 160×90 | 24.07 | top-2 | x0=0,y0=-16 |
| 193944_good | 0.999832 | (86,42,72,72) | 160×106 | 23.75 | - | x0=0,y0=-16 |
| 194715_good | 0.999832 | (146,20,88,88) | 320×213 | 28.66 | top-24 | x0=66,y0=-16 |
| 194805_good | 0.999832 | (142,20,88,88) | 320×213 | 27.88 | top-24 | x0=62,y0=-60 |

（注：192711/192834/192939 是 v5/v6 时代快照，**没有负行**；能覆盖所需区域的程度要按上表 x0/y0 判定。v7 起 y0 可为负。Y1 窗口因 v6 的 b1 比例判定（必须 h1==2h0）在 3:2 的 213/106 情况下会 ready=0——遇到就用 Y0/b0。）

另有旧快照：`E:\Agent\backbone_work\a7r3a_v2\20261229_185157_good`（80 OOB 底）、`...185759_good`（72 全帧 160×90）、`E:\Agent\backbone_work\a7r3a_live_20261229_184253`（104，旧漂移帧，勿用于精确比对）、`a7r3a_fast\...`。

## 4. 待做的技术项（主线）

### A. K01 / B64 / warp 舍入网格（最高优先）

用上表**所有同帧样本**，对每个样本构造 ROI 窗口（含越界 replicate：先取 (cx−rw/2, cy−rh/2, rw, rh)，越界行/列用边缘行复制；用快照窗口坐标换算到 Y0 后再取值），然后跑：

```
for x32 in {avg2, linspace}:
  for k01 in {manifest9(9-tap), b64_stream8(8-tap)}:
    for b64 in {minus, plus}:
      for wr in {floor, rint, trunc}:
          summary = run_roi_u8_stage74(manifest, crop, ...)
```

与硬件 `w0_raw` 对比三样（尽量看**原始整数**）：
- score：`w0[1]`（Q16 int）vs PC 的 score×65536
- 角度：`w0[8..10]` vs decode 的 angles×65536（或直接对比 head 的 raw i16）
- 点：`w0[2..7]` vs decode P1/P2/P3×65536

输出：每个配置在 13 个样本上的误差总表（D/C+），找出能逐位匹配的配置。若都不逐位，记录每个样本的残差与指向（哪一层/哪个值）。

可疑残差来源：x32 舍入（avg2 的右移是 floor 还是 round）、warp 的取整/相位、N3..N6 SE gate sigmoid、池化舍入、x64 的 ×128 增益、B64 流 8/9 tap、K01 0x5800 别名。已有结论：`manifest9` 在早先样本上远好于 `b64_stream8`（9-tap 好），avg2 好于 linspace。

### B. 若 A 仍不逐位：残差定位

- 逐层比较（f42/f60 中间量无真机值，只能用“改一处看差多少”的敏感性分析）。
- 可考虑对若干样本做“逐位/逐值小扰动”测试，看哪一处能把 score/角度对齐。
- 需要新数据时再抓（相机仍在；读法同 §5）。

### C. 把 OOB 规则写进评估辅助

- 写一个 `crop_roi_replicate(meta, Y0)` 之类的辅助：按 center 裁剪 + 边界复制，供所有样本统一使用。
- 随机抽 1–2 个 OOB 样本做回归（应为 replicate 对，clamp 错）。

### D.（可选，不挡主线）b0 层/选档

- ring 数据在 `g_ring_in/out`（当前 v8 地址见 §5）→ 可导出 (dims, roi size, center) 序列，看调度/阈值。
- 现有规律：ROI≈3.1–3.2×眼距，量化 8 步进 64..120。

## 5. 相机状态（截至 2026-12-29 19:48 后）

- 连接：A7R3A 在 Service Terminal（可随时通过 deploy_ram 重连）；`/tmp_bt` tmpfs（16MB）已挂；**当前加载 `aed_sync8`**。
- **aed_sync8 地址**（模块重载/断电后会变，需从 dmesg 重新取）：
  ```
  arm_va=0x5f78f8b0 in_hits=0x5f78f8b4 out_hits=0x5f78f8b8
  param=0x5f78f8c4 res=0x5f78f8fc w0=0x5f78f93c
  snap_info=0x5f78f96c snap_px=0x5f7905b4   (b0 窗口: 从 max(-64, cy-80) 起 160 行)
  info1=0x5f78f98c px1=0x5f79cdb4          (b1 窗口, 需 1x/2x 比例才 ready)
  ring_in=0x5f78f9ac ring_out=0x5f78fdac ring_in_idx=0x5f7905ac ring_out_idx=0x5f7905b0
  ```
- 采集用脚本：`E:\Agent\backbone_work\p0_a7r3a_v5_fastcap.py`（名字沿用，实际通用于 v5~v8；它上传 `rdall5.ko` 导出 Y0/Y1/snapA/B/meta）。
  - 重新跑之前要确保 `rd_aedsync.ko` / `a3_rearm.ko` / `rdall5.ko` 是与当前模块地址对应的构建（`gen_v8_readers.py` 生成的版本）。
- **换装流程**（如要 v9）：
  1. 用 /dev/mem 读当前两个槽（PA = VA − 0x60000000）：in `0x646ac704`、out `0x646b38ec`；
  2. 生成 `a3_unhookN.c`（填当前 hook 值；写回 0x6378db01 / 0x63d96a81 + cache flush）→ `build_module.py` 编译；
  3. `insmod a3_unhookN.ko` → `rmmod aed_syncN` → `insmod 新 aed_sync.ko`；
  4. 从 dmesg 读新 `arm_va/.../snap_px/info1/px1` 等，改 `gen_*_readers.py` 重新生成 & 编译读取模块。
  - **不要对挂着钩子的模块直接 rmmod**（会崩）。
- 构建：`E:\Agent\backbone_work\a7r3a_cap_src\build_module.py`（Zig 0.13 的 cc + ld.lld 18.1.6；freestanding arm；strip ARM.exidx）。
- 如果相机断电：重新进 Service Terminal（`deploy_ram.ensure_service_terminal(force=False)`，DSH python 需 sys.path 加 `...\menu-migration\vendor\src-v1.32\A7R3A-expanded-menu-1.32\.toolchain` 才有 usb/keystone）→ `/tmp_bt` 上 `busybox mount -t tmpfs -o size=16m tmpfs /tmp_bt` → 重新上传对应 .ko 装载（aed_sync8 可直接 insmod；地址会变 → 重建读取器）。

## 6. 关键文件索引

- 进展文档：`E:\Agent\A7R3A-LiveHook-进展-20261229.md`（含 §1–§12 记录）
- 同帧数据：`E:\Agent\backbone_work\a7r3a_v5\`、`a7r3a_v2\`、`a7r3a_live_20261229_184253\`
- 图片导出：`E:\Agent\a7r3a-photos\`（A7R3A 狗图 + R3 猫图，彩色/灰度 PNG；raw 在数据目录）
- 模块源码/构建：`E:\Agent\backbone_work\a7r3a_cap_src\`（aed_sync.c…aed_sync8.c、a3_unhook.c…a3_unhook7.c、gen_v*.py、build_module.py、snap2.sh 等）
- 分析/测试脚本：`E:\Agent\backbone_work\` 下 `test_v7_*.py`、`oob_*.py`、`subbox_*.py`、`tabulate_v5_samples.py` 等
- 旧 R3/A 包：`E:\Agent\另一位R3开发者A协助\文件2\`（sa_aed_weights、live_aed_dumps、sa_aed_pc_proto.py）
- B 包：`E:\Agent\另一位R3开发者B协助\`（N1 报告、crop.txt、slots.csv、roi310.csv 等）

## 7. 一句话待办

**用 13 个同帧样本跑 K01/B64/warp 网格，找让 Stage74 与真机 w0（score Q16 / 角度 / 眼点）逐位一致或残差最小的配置；不训练、不改原文件、不写 Flash；新文件、新报告。**

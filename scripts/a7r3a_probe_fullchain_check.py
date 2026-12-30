#!/usr/bin/env python3
"""Full-chain (B/A/GAP/SE/E/F/D/G/FC) recheck of the single-channel probe.

Uses the same SINGLE parameters as a7r3a_probe_sim.py, builds the complete
modified weight set, and runs:
  5 B branches -> 5 A branches -> GAP150 -> E(record18) -> F(record19)
  -> sigmoid gates -> D (6 units x 25 channels) -> G (100 rows) -> FC (7 heads).

PC-only; no camera, no Flash, no payload.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import numpy as np

ROOT = Path(r"E:\Agent")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "a7r3a-research/af-next/liveview-stage69"))
sys.path.insert(0, str(ROOT / "a7r3a-research/af-next/native-aed-20261225"))

import a7r3a_aed_ref as ref  # noqa: E402
import stage69_ref as s69  # noqa: E402
from aed_native import quant  # noqa: E402
import a7r3a_probe_sim as probe  # noqa: E402


def build_probe_tail() -> s69.TailWeights:
    base = s69.load_tail_weights()
    c = probe.SINGLE["input_channel"]

    # 5 branches of B weights/rowscales: only branch0/channel0 survives.
    bw = [[[0] * 64 for _ in range(12)] for _ in range(5)]
    b_rs = [[0] * 12 for _ in range(5)]
    bw[0][0][c] = probe.SINGLE["wB"]
    b_rs[0][0] = probe.SINGLE["rowscale_B"]

    # 5 branches of A weights/biases: only branch0/out0 target and out1 const bias.
    aw = [[[0] * 480 for _ in range(30)] for _ in range(5)]
    ab = [[0] * 30 for _ in range(5)]
    aw[0][0][(0 * 5 + 2) * 8 + 2] = probe.SINGLE["wA"]
    ab[0][1] = 32767  # constant gate source channel (A output channel1)

    # record18/E: row0 col1 = wE; everything else zero.
    r18 = [0] * (15 * 152)
    r18[0 * 152 + 1] = probe.SINGLE["wE"]
    # record19/F: row0 col0 = wF; everything else zero.
    r19 = [0] * (150 * 16)
    r19[0] = probe.SINGLE["wF"]
    # record20/G: row0 feature4 = wG; rest zero.
    r20flat = [0] * (100 * 1352)
    r20flat[4] = probe.SINGLE["wG"]
    r20 = [r20flat[r * 1352:(r + 1) * 1352] for r in range(100)]
    r21 = [0] * 100

    # FC: only fc22 row0 x0 = wFC22; everything else zero.
    fc_w, fc_b = {}, {}
    for wr, br in s69.FC_PAIRS:
        rows = len(base.fc_weights[f"r{wr}"])
        fc_w[f"r{wr}"] = [[0] * 100 for _ in range(rows)]
        fc_b[f"r{br}"] = [0] * rows
    fc_w["r22"][0][0] = probe.SINGLE["wFC22"]

    return s69.TailWeights(
        b_weights=tuple(tuple(tuple(v for v in row) for row in branch) for branch in bw),
        b_rowscales=tuple(tuple(v for v in b) for b in b_rs),
        a_weights=tuple(tuple(tuple(v for v in row) for row in branch) for branch in aw),
        a_bias=tuple(tuple(v for v in b) for b in ab),
        record18=r18, record19=r19, rec20=r20, rec21=r21,
        fc_weights=fc_w, fc_bias=fc_b,
        meta={"probe": "single-channel", **probe.SINGLE},
    )


def fc_tensors_from_tail(tail: s69.TailWeights) -> dict[str, np.ndarray]:
    out = {}
    for wr, br in s69.FC_PAIRS:
        out[f"r{wr}.weight"] = np.asarray(tail.fc_weights[f"r{wr}"], dtype=np.int64)
        out[f"r{br}.bias"] = np.asarray(tail.fc_bias[f"r{br}"], dtype=np.int64)
    return out


def full_chain(arr: list[int], tail: s69.TailWeights) -> dict:
    # Five B and five A branches, all computed (no branch skipped).
    b_branches, a_branches = [], []
    for branch in range(5):
        bf = s69.b_branch(tail, branch, arr)
        b_branches.append(bf)
        a_branches.append(s69.a_branch(tail, branch, bf))

    gap = s69.gap_from_branches(a_branches)["packed150"]

    # SE: record18 E rows x150 -> hidden15; record19 F rows x15 -> 150 gates.
    hidden = [ref.e_row(tail.record18[r * 152:r * 152 + 150], gap)
              for r in range(15)]
    pre = [ref.f_row(tail.record19[ch * 16:ch * 16 + 15], hidden)
           for ch in range(150)]
    gates = [ref.sigmoid_gate_q19(v) for v in pre]

    # Global channel order is branch-major (5 branches x30 =150).
    global_a = []
    for branch in a_branches:
        for ch in range(30):
            global_a.append(branch[ch * 12:(ch + 1) * 12])

    # Six D units x25 channels (each D yields 25x9=225).
    d_features = []
    for unit in range(6):
        channels = global_a[unit * 25:(unit + 1) * 25]
        input300 = [v for ch in channels for v in ch]
        d_features.extend(ref.d_layer(input300, gates[unit * 25:(unit + 1) * 25]))

    # G: 100 rows.
    x100 = [ref.g_row(d_features, tail.rec20[row][:1350], tail.rec21[row])
            for row in range(100)]

    heads = quant.fixed_heads(np.asarray(x100, dtype=np.int64),
                              fc_tensors_from_tail(tail))
    return {
        "b_branches": b_branches,
        "a_branches": a_branches,
        "gap": gap,
        "hidden": hidden,
        "F_pre": pre,
        "gates": gates,
        "d_features": d_features,
        "x100": x100,
        "heads": heads,
    }


def main() -> None:
    tail = build_probe_tail()
    values = [-32768, -30000, -20000, -10000, -1000, -1, 0, 1,
              1000, 10000, 20000, 30000, 32767]
    rng = random.Random(20261227)
    values += [rng.randint(-32768, 32767) for _ in range(20)]
    rows = []
    for x in values:
        arr = [0] * 3360
        arr[27 * 60 + probe.SINGLE["input_channel"]] = x
        full = full_chain(arr, tail)
        fast = probe.single_direct(x)
        got = int(full["heads"]["fc22"]["out"][0])
        rows.append({
            "x": x,
            "full_fc22_0": got,
            "fast_fc22_0": fast["fc22_0"],
            "match": got == fast["fc22_0"],
            "full_x0": full["x100"][0],
            "fast_x0": fast["x0"],
            "full_B": full["b_branches"][0][27],
            "full_A": full["a_branches"][0][5],
            "full_D4": full["d_features"][4],
            "full_gate0": full["gates"][0],
            "full_hidden0": full["hidden"][0],
            "full_F0": full["F_pre"][0],
            "full_gap1": full["gap"][1],
        })
    out = {"values": rows, "all_match": all(r["match"] for r in rows)}
    path = ROOT / "A7R3A-probe-fullchain-check-20261227.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

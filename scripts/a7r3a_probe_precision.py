#!/usr/bin/env python3
"""PC-only precision study for the corrected single-channel AED probe.

Uses:
  * corrected G rounding (T + 0x400) >> 11 for q >= 0;
  * camera-observed Q16 (1/65536) FC29 score grid;
  * AedResult+0x04 = round_Q16(hardware_sigmoid(s/2**18)).

It measures how B/A gain changes the number of input LSBs that collapse to one
x0, how the clean positive range shrinks, and how FC29 bias30=-c segments
improve x0 read precision.
"""
from __future__ import annotations

import json
import math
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

OUT = ROOT / "A7R3A-probe-precision-20261228.json"
Q = 65536
W29 = 64
GATE = 4098
WG = 4096
ROWSCALE = 32767
WA = 2048

CONFIGS = [
    {"name": "baseline", "wB": 256, "wA": WA, "rowscale_B": ROWSCALE},
    {"name": "balanced", "wB": 1024, "wA": WA, "rowscale_B": ROWSCALE},
    {"name": "high_resolution", "wB": 2048, "wA": WA, "rowscale_B": ROWSCALE},
]


def q16_scalar(p: float) -> float:
    return round(p * Q) / Q


def g_one_feature(d_value: int, weight: int = WG, bias_u16: int = 0) -> int:
    """Exact g_row for one nonzero feature/weight pair (same arithmetic)."""
    s = ref.wrap32(ref.s16(weight) * ref.s16(d_value))
    t = ref.wrap32(s + ref.s16(bias_u16) * 256)
    q = ref.clamp_s16((t + 0x400) >> 11)
    if q >= 0:
        return q
    return (q * 0xA3D7 + 0x200000) >> 22


def chain(x: int, wB: int, wA: int = WA, rowscale: int = ROWSCALE) -> dict:
    B = s69.activation_b(wB * x, rowscale * 0x100)[0]
    A = s69.activation_a(wA * B, 0)[0]
    D = ref.d_one(A, GATE)
    x0 = g_one_feature(D)
    return {"x": x, "B": B, "A": A, "D": D, "x0": x0}


def plateau_stats(xs: list[int], vals: list[int], i0: int, i1: int) -> dict:
    spans = []
    start = i0
    for i in range(i0 + 1, i1 + 2):
        if i == i1 + 1 or vals[i] != vals[start]:
            spans.append({
                "x0": vals[start],
                "x_min": xs[start],
                "x_max": xs[i - 1],
                "span": i - start,
            })
            start = i
    lens = [s["span"] for s in spans]
    return {
        "plateau_count": len(spans),
        "input_step_min": int(min(lens)),
        "input_step_max": int(max(lens)),
        "input_step_avg": sum(lens) / len(lens),
        "input_step_histogram": {str(k): lens.count(k) for k in sorted(set(lens))},
        "first_plateaus": spans[:3],
        "last_plateaus": spans[-3:],
    }


def analyze_config(cfg: dict) -> dict:
    xs = list(range(-32768, 32768))
    vals = []
    for x in xs:
        vals.append(chain(x, cfg["wB"], cfg["wA"], cfg["rowscale_B"])["x0"])

    # Cross-check the one-feature shortcut against the full g_row on a sample.
    for x in (-32768, -10000, -1, 0, 1, 10000, 32767):
        c = chain(x, cfg["wB"], cfg["wA"], cfg["rowscale_B"])
        feats = [0] * 1350
        feats[4] = c["D"]
        weights = [0] * 1350
        weights[4] = WG
        assert ref.g_row(feats, weights, 0) == c["x0"]

    blocks = []
    start = None
    for i, v in enumerate(vals):
        ok = 0 < v < 32767
        if ok and start is None:
            start = i
        if not ok and start is not None:
            blocks.append((start, i - 1))
            start = None
    if start is not None:
        blocks.append((start, len(vals) - 1))
    i0, i1 = max(blocks, key=lambda z: z[1] - z[0])
    stats = plateau_stats(xs, vals, i0, i1)
    lower = vals[:i0]
    upper = vals[i1 + 1:]
    # Saturation/leaky ranges from the actual chain.
    x_lo_out = xs[i0 - 1] if i0 > 0 else None
    x_hi_out = xs[i1 + 1] if i1 + 1 < len(xs) else None
    summary = {
        "x0_min_all": min(vals),
        "x0_max_all": max(vals),
        "x0_distinct_all": len(set(vals)),
        "clean_positive_input_range": [xs[i0], xs[i1]],
        "clean_positive_input_count": i1 - i0 + 1,
        "clean_positive_x0_range": [vals[i0], vals[i1]],
        "clean_positive_distinct_x0": len(set(vals[i0:i1 + 1])),
        "clean_positive_plateaus": stats,
        "outside_lower": {
            "input_range": [xs[0], xs[i0 - 1]] if i0 > 0 else None,
            "x0_min": min(lower) if lower else None,
            "x0_max": max(lower) if lower else None,
            "constant_zero": all(v == 0 for v in lower) if lower else None,
        },
        "outside_upper": {
            "input_range": [xs[i1 + 1], xs[-1]] if i1 + 1 < len(xs) else None,
            "x0_min": min(upper) if upper else None,
            "x0_max": max(upper) if upper else None,
            "constant_32767": all(v == 32767 for v in upper) if upper else None,
        },
        "boundary_examples": [
            chain(x, cfg["wB"], cfg["wA"], cfg["rowscale_B"])
            for x in [xs[max(i0 - 2, 0)], xs[i0], xs[0],
                      xs[len(xs) // 2], xs[i1], xs[min(i1 + 2, len(xs) - 1)]]
        ],
    }
    return {"config": cfg, "result": summary}


def segment(c: int, x_lo: int, x_hi: int) -> dict:
    """FC29 bias30=-c; read x0 over [x_lo,x_hi]."""
    xs0 = np.arange(x_lo, x_hi + 1, dtype=np.int64)
    s = W29 * xs0 - (c << 6)
    raw = quant.fc29_hardware_sigmoid_from_s(s).astype(np.float64)
    obs = np.round(raw * Q) / Q
    # Invert with exact log; this is the mathematical inverse, not the
    # hardware's polynomial exp path.
    s_est = float(1 << 18) * np.log(obs / (1.0 - obs))
    x0_est = c + s_est / W29
    err = x0_est - xs0.astype(np.float64)
    # Boundary of the usable window for this c using raw hardware output.
    all_x0 = np.arange(0, 32768, dtype=np.int64)
    all_raw = quant.fc29_hardware_sigmoid_from_s(
        W29 * all_x0 - (c << 6)
    ).astype(np.float64)
    usable = np.where((all_raw >= 0.10) & (all_raw <= 0.90))[0]
    return {
        "c": c,
        "bias30": -c,
        "bias30_hex": f"0x{(-c) & 0xFFFF:04x}",
        "assigned_x0_range": [x_lo, x_hi],
        "p_range_raw": [float(raw.min()), float(raw.max())],
        "p_range_q16": [float(obs.min()), float(obs.max())],
        "usable_p_0.10_0.90_x0_range": [int(usable.min()), int(usable.max())] if len(usable) else None,
        "x0_error_max": float(np.abs(err).max()),
        "x0_error_rmse": float(np.sqrt((err ** 2).mean())),
        "x0_error_max_at_edges": [
            {"x0": int(xs0[0]), "error": float(err[0])},
            {"x0": int(xs0[-1]), "error": float(err[-1])},
        ],
        "q16_codes_for_one_x0_at_p05": float(
            W29 / 4.0 / 262144.0 * Q
        ),
    }


def main() -> None:
    configs = [analyze_config(c) for c in CONFIGS]

    # Segment choices under w29=64: c=8192 covers x0 in [0, ~17190] at
    # p<=0.900; c=24576 covers x0 in [~15578, 32767]. The overlap is
    # intentional. p is ~0.119 at x0=0 (c=8192) and ~0.881 at x0=32767
    # (c=24576). c=16384 is the single-bias baseline for comparison.
    segs = [
        segment(8192, 0, 17190),
        segment(24576, 15578, 32767),
        segment(16384, 0, 32767),
    ]

    # Global readout statistics for the recommended two-segment scheme:
    # use c=8192 below x0=16384 and c=24576 at/above 16384.
    all_err = []
    for x0 in range(0, 32768):
        c = 8192 if x0 < 16384 else 24576
        raw = float(quant.fc29_hardware_sigmoid_from_s(
            np.array([W29 * x0 - (c << 6)], dtype=np.int64)
        )[0])
        obs = q16_scalar(raw)
        s_est = float(1 << 18) * math.log(obs / (1.0 - obs))
        x_est = c + s_est / W29
        all_err.append(x_est - x0)
    all_err_arr = np.asarray(all_err, dtype=np.float64)

    result = {
        "date": "2026-12-28",
        "scope": "PC-only precision study; no camera access",
        "assumptions": {
            "G_rounding": "(T + 0x400) >> 11, positive-q camera-verified 2026-12-28",
            "score_output": "AedResult+0x04 on Q16 (1/65536) grid; nearest rounding, ties unresolved",
            "fc29": "s = 64*x0 + (bias30<<6), hardware float32 sigmoid(s/2^18)",
            "single_channel": "C+ model; SE/gate mapping and G row-to-x mapping remain conditional",
        },
        "configs": configs,
        "fc29_segments": segs,
        "recommended_two_segment_rule": {
            "c_rule": "x0 < 16384 -> c=8192; x0 >= 16384 -> c=24576",
            "x0_error_max": float(np.abs(all_err_arr).max()),
            "x0_error_rmse": float(np.sqrt((all_err_arr ** 2).mean())),
            "note": "Use both measurements in the overlap [15578,17190] to cross-check.",
        },
        "recommendation": {
            "balanced": "wB=1024/wA=2048: 2 input LSB per x0 step, clean input [-8186,8187]",
            "high_resolution": "wB=2048/wA=2048: 1 input LSB per x0 step, clean input [-4093,4093]",
            "warning": "The single-channel path still uses unchanged D/B/A C+ rounding assumptions; these gains do not establish silicon-level D/B/A semantics.",
        },
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "output": str(OUT),
        "configs": [
            {
                "name": c["config"]["name"],
                "wB": c["config"]["wB"],
                "wA": c["config"]["wA"],
                "clean_input_range": c["result"]["clean_positive_input_range"],
                "x0_range": c["result"]["clean_positive_x0_range"],
                "distinct_x0": c["result"]["clean_positive_distinct_x0"],
                "input_step_min": c["result"]["clean_positive_plateaus"]["input_step_min"],
                "input_step_max": c["result"]["clean_positive_plateaus"]["input_step_max"],
                "input_step_avg": c["result"]["clean_positive_plateaus"]["input_step_avg"],
                "outside_lower": c["result"]["outside_lower"],
                "outside_upper": c["result"]["outside_upper"],
            }
            for c in configs
        ],
        "segments": [
            {
                "c": s["c"], "bias30_hex": s["bias30_hex"],
                "usable_x0": s["usable_p_0.10_0.90_x0_range"],
                "p_range_raw": s["p_range_raw"],
                "max_error": s["x0_error_max"], "rmse": s["x0_error_rmse"],
            }
            for s in segs
        ],
        "two_segment": result["recommended_two_segment_rule"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

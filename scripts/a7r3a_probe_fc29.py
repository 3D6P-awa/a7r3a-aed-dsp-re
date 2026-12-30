#!/usr/bin/env python3
"""Single-channel probe read through FC29 probability (PC only).

Same B/A/SE/D/G path as a7r3a_probe_sim.py, but the final observable is
fc29 = hardware_sigmoid((w29*x[0] + (bias30<<6)) / 2**18), with
w29=64, bias30=-16384 (0xC000). The 2026-12-28 rerun uses the
camera-verified +0x400 G rounding and the camera-observed Q16
(1/65536) score grid for AedResult+0x04.

No camera/Flash; this is a C+ model. AedResult+0x04 is *assumed* to be the
fc29 probability for this readout; that CP mapping is still U.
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
import a7r3a_probe_sim as probe  # noqa: E402

W29 = 64
BIAS30 = -16384
BIASTERM = BIAS30 << 6
USABLE_P = (0.05, 0.95)
Q16 = 65536


def q16_value(p):
    """Round a float probability to the camera-observed Q16 grid.

    Ties-to-even vs ties-away are not resolved by the available camera points;
    no measured point was exactly on a half-Q16 tie.
    """
    return np.round(np.asarray(p, dtype=np.float64) * Q16) / Q16


def x0_from_x(x: int) -> int:
    M = probe.SINGLE["rowscale_B"] * 0x100
    B = s69.activation_b(probe.SINGLE["wB"] * x, M)[0]
    A = s69.activation_a(probe.SINGLE["wA"] * B, 0)[0]
    D = ref.d_one(A, probe.GATE_FIXED_EXPECTED)
    return probe._g_from_d(D)


def inverse_from_prob(p: float) -> float:
    """Invert p=hardware_sigmoid(s/2^18) with math log (float32 p)."""
    if not (0.0 < p < 1.0):
        return float("nan")
    return float(1 << 18) * math.log(p / (1.0 - p))


def main() -> None:
    xs = np.arange(-32768, 32768, dtype=np.int64)
    x0 = np.array([x0_from_x(int(x)) for x in xs], dtype=np.int64)
    s = W29 * x0 + BIASTERM
    p_hw = quant.fc29_hardware_sigmoid_from_s(s)
    p_math = quant.sigmoid_head_from_s(s)
    p_obs = q16_value(p_hw)

    p = p_obs.astype(np.float64)
    s_est = float(1 << 18) * np.log(p / (1.0 - p))
    x0_est = (s_est - BIASTERM) / W29
    x0_err = x0_est - x0.astype(np.float64)

    # Build x0 plateaus: x0 monotone nondecreasing, so each value is contiguous.
    groups = []
    start = 0
    for i in range(1, len(xs) + 1):
        if i == len(xs) or x0[i] != x0[start]:
            groups.append({
                "x0": int(x0[start]),
                "x_min": int(xs[start]),
                "x_max": int(xs[i - 1]),
                "x_midpoint": (int(xs[start]) + int(xs[i - 1])) / 2.0,
                "span": i - start,
            })
            start = i
    lev = np.array([g["x0"] for g in groups], dtype=np.float64)
    mid = np.array([g["x_midpoint"] for g in groups], dtype=np.float64)

    idx = np.clip(np.searchsorted(lev, x0_est), 0, len(lev) - 1)
    prev = np.where(idx > 0, idx - 1, idx)
    d1 = np.abs(x0_est - lev[idx])
    d0 = np.abs(x0_est - lev[prev])
    pick = np.where(d0 <= d1, prev, idx)
    x_est = mid[pick]
    err_input = x_est - xs

    mask = (p_obs >= USABLE_P[0]) & (p_obs <= USABLE_P[1])
    reps = [-32768, -30000, -20000, -10000, -1000, -1, 0, 1,
            1000, 10000, 20000, 30000, 32767]
    rep_table = []
    for v in reps:
        i = int(v + 32768)
        rep_table.append({
            "x": v, "x0": int(x0[i]), "s": int(s[i]),
            "prob_hw_raw": float(p_hw[i]), "prob_math": float(p_math[i]),
            "prob_obs_q16": float(p_obs[i]),
        })

    result = {
        "scope": "PC-only conditional model; no camera/Flash",
        "fc29_variant": {
            "w29_record29_x0": W29,
            "bias30_record30": BIAS30,
            "bias_term": BIASTERM,
            "fc29_edits": {
                "record29": {"offset": "0xd5f68", "length": 200,
                             "zero_all": True,
                             "row0_x0_at": "0xd5f68", "value": W29},
                "record30": {"offset": "0xd6030", "length": 8,
                             "zero_all": True,
                             "row0_bias_at": "0xd6030", "value": BIAS30},
                "record22_and_23": "zero all (not used for this variant)",
                "other_fc_heads": "zero all (clean single output)",
                "note": "B/A/SE/D/G edits are identical to 4.2 single-channel probe edits",
            },
        },
        "range": {
            "x0_min": int(x0.min()), "x0_max": int(x0.max()),
            "s_min": int(s.min()), "s_max": int(s.max()),
            "p_min_q16": float(p_obs.min()), "p_max_q16": float(p_obs.max()),
            "p_min_raw": float(p_hw.min()), "p_max_raw": float(p_hw.max()),
            "monotonic_prob": bool(np.all(np.diff(p_obs.astype(np.float64)) >= 0)),
        },
        "representative": rep_table,
        "usable_prob_range_0.05_0.95": {
            "p_bounds": list(USABLE_P),
            "x_min": int(xs[mask].min()), "x_max": int(xs[mask].max()),
            "samples": int(mask.sum()),
        },
        "inverse_metrics": {
            "x0_estimate_error_max": float(np.abs(x0_err).max()),
            "x0_estimate_error_rmse": float(np.sqrt((x0_err ** 2).mean())),
            "input_error_max_full": float(np.abs(err_input).max()),
            "input_error_rmse_full": float(np.sqrt((err_input ** 2).mean())),
            "input_error_mean_abs_full": float(np.abs(err_input).mean()),
            "input_error_max_p05_p95": float(np.abs(err_input[mask]).max()),
            "input_error_rmse_p05_p95": float(np.sqrt((err_input[mask] ** 2).mean())),
            "max_x0_group_span": int(max(g["span"] for g in groups)),
        },
        "assumption_warning": (
            "AedResult+0x04 being the fc29 probability is a C+/U assumption; "
            "Part 3 says the exact 12-output-to-AedResult mapping is not closed."
        ),
        "score_quantization": "Q16 (1/65536), established by 2026-12-28 P1/P2/original camera run",
    }
    path = ROOT / "A7R3A-probe-fc29-20261228.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

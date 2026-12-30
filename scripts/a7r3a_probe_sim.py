#!/usr/bin/env python3
"""A7R3A AED PC probe simulation (offline only).

This script does NOT connect to, mount on, or modify any camera. It reads the
original sa_aed.bin through the existing C+ references and records the edits
that a future RAM-only probe payload would need.

Evidence boundary
-----------------
- E/F/D/G primitives: a7r3a_aed_ref.py. G now uses the camera-verified
  +0x400 rounding for the positive-q branch (2026-12-28; D compare/select
  polarity remains silicon-U).
- B/A/GAP: stage69_ref.py, C+ fixed-point references; input layout and
  branch/unit routing are still C+ not silicon-D.
- FC heads: aed_native.quant, C+ (FC22/24/26/31/33/35 integer rule; FC29
  hardware sigmoid). FC31/33/35 shift/bounds are C+ per Stage13-derived rule.
- SE/gate mapping, G 100-row-to-x order, x writer, and CP AedResult exposure
  are U. The single-channel probe below is therefore a conditional model,
  not a claim that the camera will reproduce it.

Run:
  E:\\Agent\\af-train-env\\Scripts\\python.exe -B E:\\Agent\\a7r3a_probe_sim.py
"""
from __future__ import annotations

import functools
import json
import math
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

OUT = ROOT / "A7R3A-probe-sim-20261228.json"

# Single-channel probe parameters chosen for a monotone full-range response.
# c=0 -> B branch 0 (record 0 weight, record 16 rowscale).  The target A
# output is branch 0 output channel 0, input ci=0, ky=2,kx=2, which is A
# output position shift=9 in a_row's 12-output order.
SINGLE = {
    "input_channel": 0,
    "center_position_index": 27,  # (3,3) in 7x8 padded layout => 3*8+3
    "wB": 256,
    "rowscale_B": 32767,
    "wA": 2048,
    "wE": 32767,
    "wF": -620,
    "wG": 4096,
    "gB": 0,
    "wFC22": 128,
}
# Constant gate channel uses A output channel 1, its bias=32767; GAP1 drives
# E row0->hidden0; F row0 uses wF=-620; the resulting gate is checked below.
GATE_FIXED_EXPECTED = 4098


def fc_tensors_original(tail: s69.TailWeights) -> dict[str, np.ndarray]:
    """Original FC tensors in the names expected by aed_native.quant."""
    out: dict[str, np.ndarray] = {}
    for wr, br in s69.FC_PAIRS:
        rows = len(tail.fc_weights[f"r{wr}"])
        out[f"r{wr}.weight"] = np.asarray(tail.fc_weights[f"r{wr}"], dtype=np.int64)
        out[f"r{br}.bias"] = np.asarray(tail.fc_bias[f"r{br}"], dtype=np.int64)
    return out


def fc_tensors_probe_single(tail: s69.TailWeights) -> dict[str, np.ndarray]:
    """FC weights for the single-channel probe: only FC22 row0 x0 weight."""
    out: dict[str, np.ndarray] = {}
    for wr, br in s69.FC_PAIRS:
        rows = len(tail.fc_weights[f"r{wr}"])
        out[f"r{wr}.weight"] = np.zeros((rows, 100), dtype=np.int64)
        out[f"r{br}.bias"] = np.zeros(rows, dtype=np.int64)
    out["r22.weight"][0, 0] = SINGLE["wFC22"]
    return out


def fixed_heads_json(xs: list[int], tensors: dict[str, np.ndarray]) -> dict:
    h = quant.fixed_heads(np.asarray(xs, dtype=np.int64), tensors)
    out: dict[str, object] = {}
    for name in ("fc22", "fc24", "fc26", "fc29", "fc31", "fc33", "fc35"):
        o = h[name]
        if "out" in o:
            out[name] = {
                "values": [int(v) for v in np.atleast_1d(o["out"])],
                "evidence": "C+ integer head (aed_native.quant)",
            }
        else:
            out[name] = {
                "pre_sigmoid": [int(v) for v in np.atleast_1d(o["s"])],
                "prob_hw": [float(v) for v in np.atleast_1d(o["prob_hw"])],
                "prob_math": [float(v) for v in np.atleast_1d(o["prob"])],
                "evidence": "C+ hardware sigmoid approximation",
            }
    return out


def constant_probe(tail: s69.TailWeights) -> dict:
    """G(record20) weights zero; record21 bias sets a constant x[100]."""
    # Under the corrected +0x400 rounding, bias 8*k+4 gives x[k]=k+1 for
    # k=0..99 (x=1..100), and bias 0 gives x=0.
    bias = [8 * k + 4 for k in range(100)]
    x_ramp = [ref.g_row([0] * 1350, [0] * 1350, b) for b in bias]
    x_zero = [ref.g_row([0] * 1350, [0] * 1350, 0) for _ in range(100)]
    tensors = fc_tensors_original(tail)
    return {
        "description": "record20 all zero; record21 bias=8*k+4 (ramp x[k]=k+1 under +0x400), and bias=0 (x=0)",
        "x_ramp_equals_1_100": x_ramp == list(range(1, 101)),
        "x_ramp_equals_0_99_old_minus0x400": x_ramp == list(range(100)),
        "x_zero_all_0": x_zero == [0] * 100,
        "fc_ramp": fixed_heads_json(x_ramp, tensors),
        "fc_zero": fixed_heads_json(x_zero, tensors),
        "edits": {
            "record20_zero": {"offset": "0x93208", "length": 270400},
            "record21_bias_ramp": {
                "offset": "0xd5248", "count": 100, "int16_values": bias,
                "note": "file byte k*2 gets little-endian int16(8*k+4)"
            },
            "record21_bias_zero_x": {
                "offset": "0xd5248", "count": 100, "int16_values": [0] * 100,
            },
        },
    }


# ---- single-channel probe conditional model -------------------------------

@functools.lru_cache(maxsize=None)
def _g_from_d(d: int) -> int:
    feats = [0] * 1350
    feats[4] = d
    weights = [0] * 1350
    weights[4] = SINGLE["wG"]
    return ref.g_row(feats, weights, SINGLE["gB"])


@functools.lru_cache(maxsize=None)
def _fc22_from_x0(x0: int) -> int:
    # only fc22 is needed here; construct its row0 mathematically.
    w = np.zeros((4, 100), dtype=np.int64)
    w[0, 0] = SINGLE["wFC22"]
    b = np.zeros(4, dtype=np.int64)
    h = quant.integer_head(np.asarray([x0] + [0] * 99, dtype=np.int64), w, b,
                           bias_shift=6, out_shift=7)
    return int(h["out"][0])


def single_direct(x: int) -> dict:
    """Conditional single-channel path using the documented layer formulas."""
    M = SINGLE["rowscale_B"] * 0x100
    B = s69.activation_b(SINGLE["wB"] * x, M)[0]
    A = s69.activation_a(SINGLE["wA"] * B, 0)[0]
    D = ref.d_one(A, GATE_FIXED_EXPECTED)
    x0 = _g_from_d(D)
    y = _fc22_from_x0(x0)
    return {"x": int(x), "B": int(B), "A": int(A), "D": int(D),
            "x0": int(x0), "fc22_0": int(y)}


def fixed_gate_check() -> dict:
    """Verify the constant channel1 -> gate ~= 4098 under T4a formulas."""
    Aconst = s69.a_row([0] * 672, [0] * 480, 32767)
    gap1 = s69.gap_quantize(s69.gap_sum9(Aconst))
    gap150 = [0] * 150
    gap150[1] = gap1
    Erow = [0] * 150
    Erow[1] = SINGLE["wE"]
    h = ref.e_layer([Erow], gap150)[0]
    Frow = [0] * 16
    Frow[0] = SINGLE["wF"]
    fout = ref.f_row(Frow, [h] + [0] * 14)
    gate = ref.sigmoid_gate_q19(fout)
    return {"Aconst0": int(Aconst[0]), "gap1": int(gap1), "hidden0": int(h),
            "Fout": int(fout), "gate": int(gate),
            "expected_gate": GATE_FIXED_EXPECTED}


def _input_array(x: int, random_other: bool, seed: int = 0) -> list[int]:
    if random_other:
        rng = random.Random(seed)
        arr = [rng.randint(-32768, 32767) for _ in range(3360)]
    else:
        arr = [0] * 3360
    arr[SINGLE["center_position_index"] * 60 + SINGLE["input_channel"]] = x
    return arr


def full_b_a_check(x_values: list[int], trials: int = 50) -> dict:
    """Validate direct path against full B/A reference on random other data."""
    bw = [0] * 64
    bw[SINGLE["input_channel"]] = SINGLE["wB"]
    aw = [0] * 480
    aw[(0 * 5 + 2) * 8 + 2] = SINGLE["wA"]
    bad = 0
    for i, x in enumerate(x_values):
        arr = _input_array(x, True, seed=1234 + i)
        canon = s69.b_call_canonical(arr, bw, SINGLE["rowscale_B"], unit=0)
        bflat = [0] * 672
        bflat[0:56] = canon
        Aout = s69.a_row(bflat, aw, 0)
        direct = single_direct(x)
        if int(Aout[5]) != direct["A"]:
            bad += 1
            return {"trials": i + 1, "mismatches": bad,
                    "example": {"x": x, "full_A5": int(Aout[5]),
                                "direct_A": direct["A"]}}
    return {"trials": len(x_values), "mismatches": bad, "all_match": bad == 0}


def scan_single() -> dict:
    xs = list(range(-32768, 32768))
    vals = []
    for x in xs:
        B = s69.activation_b(SINGLE["wB"] * x,
                             SINGLE["rowscale_B"] * 0x100)[0]
        A = s69.activation_a(SINGLE["wA"] * B, 0)[0]
        D = ref.d_one(A, GATE_FIXED_EXPECTED)
        x0 = _g_from_d(D)
        vals.append(_fc22_from_x0(x0))
    y = np.asarray(vals, dtype=np.float64)
    xarr = np.asarray(xs, dtype=np.float64)
    mono = bool(np.all(np.diff(y) >= 0))
    uniq = np.unique(y)
    slope, intercept = np.polyfit(xarr, y, 1)
    pred = slope * xarr + intercept
    err = y - pred
    sat0 = [int(xs[i]) for i in np.where(y == 0)[0]]
    satmax = [int(xs[i]) for i in np.where(y == 32767)[0]]
    steps = np.diff(y)
    nonzero_steps = steps[steps > 0]
    spans = []
    start = 0
    for i in range(1, len(xs) + 1):
        if i == len(xs) or vals[i] != vals[start]:
            spans.append((int(vals[start]), i - start,
                          int(xs[start]), int(xs[i - 1])))
            start = i
    max_span = max(s[1] for s in spans)
    nonsat_spans = [s[1] for s in spans if s[0] not in (0, 32767)]
    max_span_nonsat = max(nonsat_spans) if nonsat_spans else 0
    # choose representative values
    reps = [-32768, -30000, -20000, -10000, -1000, -1, 0, 1, 1000,
            10000, 20000, 30000, 32767]
    rep = [single_direct(v) for v in reps]
    rng = random.Random(20261227)
    random_inputs = [rng.randint(-32768, 32767) for _ in range(20)]
    random_values = [single_direct(v) for v in random_inputs]
    return {
        "samples": len(xs),
        "monotonic": mono,
        "min_output": int(y.min()),
        "max_output": int(y.max()),
        "distinct_output_values": int(len(uniq)),
        "output_step_values": sorted(set(int(v) for v in nonzero_steps)),
        "saturation_zero_input_range": [min(sat0), max(sat0)] if sat0 else None,
        "saturation_zero_count": len(sat0),
        "saturation_32767_input_range": [min(satmax), max(satmax)] if satmax else None,
        "saturation_32767_count": len(satmax),
        "max_input_span_same_output": int(max_span),
        "max_input_span_same_output_nonsat": int(max_span_nonsat),
        "max_inverse_error_half_span": int((max_span + 1) // 2),
        "linear_fit_slope": float(slope),
        "linear_fit_intercept": float(intercept),
        "max_abs_linear_error": float(np.abs(err).max()),
        "rmse_linear": float(np.sqrt((err ** 2).mean())),
        "max_linear_equiv_input_error": float(np.abs(err).max() / abs(slope)),
        "representative_values": rep,
        "random_values": random_values,
    }


def single_probe_edits() -> dict:
    """The exact file edits for the conditional single-channel probe."""
    return {
        "assumption": "U: G row0 maps to x[0]; record19 F row0 maps to gate channel0; shift/order from Stage67/Stage69 references",
        "records": {
            "r0_B_branch0_weight": {
                "offset": "0x6c158", "length": 1536, "action": "zero all",
                "patch_i16": [{"offset": "0x6c158", "index": "row0*tap0 (c=0)",
                               "value": SINGLE["wB"]}]},
            "r16_B_branch0_rowscale": {
                "offset": "0x90d20", "length": 24, "action": "zero all",
                "patch_i16": [{"offset": "0x90d20", "index": "channel0",
                               "value": SINGLE["rowscale_B"]}]},
            "r27,r1,r3,r5_other_B_weights": {
                "offsets": ["0xd5960", "0x6c758", "0x6cd70", "0x6d388"],
                "lengths": [1536, 1536, 1536, 1536], "action": "zero all"},
            "r37,r2,r4,r6_other_B_rowscales": {
                "offsets": ["0xd62a8", "0x6cd58", "0x6d370", "0x6d988"],
                "lengths": [24, 24, 24, 24], "action": "zero all"},
            "r7_A_branch0_weight": {
                "offset": "0x6d9a0", "length": 28800, "action": "zero all",
                "patch_i16": [{"offset": "0x6d9c4",
                               "index": "out0,ci0,ky2,kx2", "value": SINGLE["wA"]}]},
            "r8_A_branch0_bias": {
                "offset": "0x74a20", "length": 64, "action": "zero all",
                "patch_i16": [{"offset": "0x74a22", "index": "channel1",
                               "value": 32767}]},
            "r9,r11,r13,r15_other_A_weights": {
                "offsets": ["0x74a60", "0x7bb20", "0x82be0", "0x89ca0"],
                "length": 28800, "action": "zero all"},
            "r10,r12,r14,r17_other_A_biases": {
                "offsets": ["0x7bae0", "0x82ba0", "0x89c60", "0x90d38"],
                "length": 64, "action": "zero all"},
            "r18_E_weight": {
                "offset": "0x90d78", "length": 4560, "action": "zero all",
                "patch_i16": [{"offset": "0x90d7a", "index": "row0,col1",
                               "value": SINGLE["wE"]}]},
            "r19_F_weight": {
                "offset": "0x91f48", "length": 4800, "action": "zero all",
                "patch_i16": [{"offset": "0x91f48", "index": "row0,col0",
                               "value": SINGLE["wF"]}]},
            "r20_G_weight": {
                "offset": "0x93208", "length": 270400, "action": "zero all",
                "patch_i16": [{"offset": "0x93210", "index": "row0,feature4",
                               "value": SINGLE["wG"]}]},
            "r21_G_bias": {
                "offset": "0xd5248", "length": 200, "action": "zero all"},
            "r22_fc22_weight": {
                "offset": "0xd5310", "length": 800, "action": "zero all",
                "patch_i16": [{"offset": "0xd5310", "index": "row0,x0",
                               "value": SINGLE["wFC22"]}]},
            "r23_fc22_bias": {
                "offset": "0xd5630", "length": 8, "action": "zero all"},
            "r24,r26,r29,r31,r33,r35_other_fc_weights": {
                "offsets": ["0xd5638", "0xd57d0", "0xd5f68", "0xd6038",
                            "0xd6108", "0xd61d8"],
                "lengths": [400, 400, 200, 200, 200, 200],
                "action": "zero all (for clean 12-output prediction)"},
            "r25,r28,r30,r32,r34,r36_other_fc_biases": {
                "offsets": ["0xd57c8", "0xd5f60", "0xd6030", "0xd6100",
                            "0xd61d0", "0xd62a0"],
                "length": 8, "action": "zero all"},
        },
    }


def main() -> None:
    tail = s69.load_tail_weights()
    gate = fixed_gate_check()
    # Verify the gate constant from the chosen parameters.
    assert gate["gate"] == GATE_FIXED_EXPECTED, gate
    # Full scan first, cache values.
    scan = scan_single()
    checks = full_b_a_check([-32768, -30000, -1000, -1, 0, 1, 1000,
                             30000, 32767] * 4, trials=36)
    result = {
        "date": "2026-12-27",
        "scope": "offline PC simulation; no camera, no Flash, no payload written",
        "gate_check": gate,
        "constant_probe": constant_probe(tail),
        "single_channel_probe": {
            "parameters": SINGLE,
            "edits": single_probe_edits(),
            "scan": scan,
            "full_B_A_random_other_data_check": checks,
            "interference_note": (
                "With B tap=c only at row0 and A weight only at ci0,ky2,kx2, "
                "only input channel c at (3,3) affects the target feature. "
                "The full B/A check fills all other channels/positions with "
                "random int16 and confirms the target A output is unchanged."
            ),
        },
        "conclusion": {
            "constant_probe": (
                "Always gives a fixed x[100] and fixed FC values regardless of "
                "input image, provided G output=x mapping is correct."
            ),
            "single_channel_probe": (
                "Conditionally feasible on the C+ composite model with the "
                "camera-verified G rounding. The baseline scan is monotone "
                "over all 65536 int16 input values; input plateau/step size "
                "is reported in single_channel_probe.scan. High-resolution "
                "B/A gain tuning is in a7r3a_probe_precision.py; silicon "
                "mapping of the single-channel path remains unverified."
            ),
            "gate": "NATIVE_TRAINING_BLOCKED_U; this simulation does not close Q05",
        },
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")
    print(json.dumps({
        "output": str(OUT),
        "gate_check": gate,
        "x_ramp_ok": result["constant_probe"]["x_ramp_equals_1_100"],
        "constant_fc_ramp": result["constant_probe"]["fc_ramp"],
        "constant_fc_zero": result["constant_probe"]["fc_zero"],
        "single_scan": result["single_channel_probe"]["scan"],
        "B_A_check": checks,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

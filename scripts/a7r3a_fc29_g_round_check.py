#!/usr/bin/env python3
"""PC-only: record29/FC29 score check under two G-rounding hypotheses.

Reads the original sa_aed.bin (no camera, no Flash, no writes to the image),
extracts record29 (100 int16) and record30 (row0 bias), and computes the FC29
score for P0, P1 and the preregistered P2 reverse-ramp probe under:

  original   : G rounding uses -0x400 (x = 0, k, 99-k)
  corrected  : G rounding uses +0x400 (x = 1, k+1, 100-k)

The measured AedResult+0x04 values are on a 1/32768 (Q15) grid. Both the raw
fc29 float32 sigmoid and the Q15-rounded expected values are emitted.
"""
from __future__ import annotations

import json
import math
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(r"E:\Agent")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "a7r3a-research/af-next/liveview-stage69"))
sys.path.insert(0, str(ROOT / "a7r3a-research/af-next/native-aed-20261225"))

from aed_native import quant  # noqa: E402

ORIG = ROOT / "a7r3a-research/n15_extracted/sabin/sa_aed.bin"
SPEC = ROOT / "a7r3a-research/af-next/native-aed-20261225/specs/records_v12.json"
OUT = ROOT / "A7R3A-fc29-G-round-Q15-P2-20261227.json"
ORIG_MD5 = "4c22de8c53b0a77f63e843bd7675f401"
Q15 = 32768


def score(s: int) -> dict:
    a = np.array([s], dtype=np.int64)
    hw = float(quant.fc29_hardware_sigmoid_from_s(a)[0])
    mathp = float(quant.sigmoid_head_from_s(a)[0])
    q = int(math.floor(hw * Q15 + 0.5))
    return {
        "s": int(s),
        "z_s_over_2p18": s / float(1 << 18),
        "fc29_hw_float32": hw,
        "fc29_hw_bits": hex(struct.unpack("<I", struct.pack("<f", hw))[0]),
        "fc29_math_float32": mathp,
        "p_times_32768": hw * Q15,
        "q15_integer": q,
        "aedresult_expected": q / Q15,
        "aedresult_expected_hex": hex(struct.unpack("<I", struct.pack("<f", q / Q15))[0]),
    }


def main() -> None:
    import hashlib
    raw = ORIG.read_bytes()
    md5 = hashlib.md5(raw).hexdigest()
    assert md5 == ORIG_MD5, md5
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    offsets = {}
    for o in spec["objects_r3a"]:
        if o.get("group") == 6 and o.get("index") in (29, 30):
            offsets[o["index"]] = o["data_offset"]
    off29, off30 = offsets[29], offsets[30]
    weights = list(struct.unpack_from("<100h", raw, off29))
    bias30 = struct.unpack_from("<h", raw, off30)[0]
    W = sum(weights)
    K = sum(k * w for k, w in enumerate(weights))
    B = bias30 << 6

    cases = {
        "P0_original_minus0x400": score(B + 0),
        "P1_original_minus0x400": score(B + K),
        "P0_corrected_plus0x400": score(B + W),
        "P1_corrected_plus0x400": score(B + K + W),
        "P2_original_minus0x400": score(B + 99 * W - K),
        "P2_corrected_plus0x400": score(B + 100 * W - K),
    }
    # P2 x-order check: original x[k]=99-k, corrected x[k]=100-k.
    for label, xs in (
        ("P2_original", [99 - k for k in range(100)]),
        ("P2_corrected", [100 - k for k in range(100)]),
    ):
        assert sum(w * x for w, x in zip(weights, xs)) == (
            99 * W - K if label.endswith("original") else 100 * W - K
        )

    measured = {
        "P0": {"value": 0.99737548828125, "bits": "0x3f7f5400", "q15_integer": 32682},
        "P1": {"value": 0.652587890625, "bits": "0x3f271000", "q15_integer": 21384},
    }
    comparison = {}
    for p in ("P0", "P1"):
        comparison[p] = {
            "measured": measured[p],
            "original_expected": cases[f"{p}_original_minus0x400"]["aedresult_expected"],
            "corrected_expected": cases[f"{p}_corrected_plus0x400"]["aedresult_expected"],
            "original_q15_delta": measured[p]["q15_integer"] - cases[f"{p}_original_minus0x400"]["q15_integer"],
            "corrected_q15_delta": measured[p]["q15_integer"] - cases[f"{p}_corrected_plus0x400"]["q15_integer"],
            "corrected_raw_delta": measured[p]["value"] - cases[f"{p}_corrected_plus0x400"]["fc29_hw_float32"],
        }

    p2_orig = cases["P2_original_minus0x400"]
    p2_corr = cases["P2_corrected_plus0x400"]
    result = {
        "date": "2026-12-27",
        "scope": "PC-only; original image read-only; no camera/Flash",
        "original_md5": md5,
        "record29": {
            "offset": hex(off29),
            "length_bytes": 200,
            "count": 100,
            "elem_size": 2,
            "weights": weights,
            "W": W,
            "sum_k_times_w": K,
        },
        "record30": {
            "offset": hex(off30),
            "bias30_row0": bias30,
            "bias_term": B,
        },
        "formula": {
            "dot": "sum_{k=0..99} w29[k]*x[k]",
            "s": "dot + (bias30 << 6)",
            "score_raw": "hardware fc29 float32 sigmoid(s / 2^18)",
            "score_observed": "round(score_raw * 32768) / 32768 (Q15 grid)",
            "g_rounding_original": "-0x400: P0 x=0, P1 x=k, P2 x=99-k",
            "g_rounding_corrected": "+0x400: P0 x=1, P1 x=k+1, P2 x=100-k",
        },
        "cases": cases,
        "measured_comparison": comparison,
        "p2_preregistration": {
            "bias21": [8 * (99 - k) + 4 for k in range(100)],
            "expected_original_formula": p2_orig["aedresult_expected"],
            "expected_original_s": p2_orig["s"],
            "expected_original_raw": p2_orig["fc29_hw_float32"],
            "expected_original_q15_integer": p2_orig["q15_integer"],
            "expected_corrected_formula": p2_corr["aedresult_expected"],
            "expected_corrected_s": p2_corr["s"],
            "expected_corrected_raw": p2_corr["fc29_hw_float32"],
            "expected_corrected_q15_integer": p2_corr["q15_integer"],
            "delta_corrected_minus_original": p2_corr["aedresult_expected"] - p2_orig["aedresult_expected"],
            "delta_q15_integer": p2_corr["q15_integer"] - p2_orig["q15_integer"],
            "decision": (
                "Measured AedResult+0x04 == 0.4332275390625 confirms +0x400; "
                "== 0.46197509765625 confirms -0x400; neither means the simple "
                "+/-0x400 G-rounding hypothesis is insufficient or the P2 file "
                "was not actually reloaded."
            ),
        },
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "out": str(OUT),
        "W": W,
        "sum_k_w": K,
        "bias30": bias30,
        "bias_term": B,
        "cases": {k: {"s": v["s"], "raw": v["fc29_hw_float32"],
                      "q15": v["aedresult_expected"]} for k, v in cases.items()},
        "comparison": comparison,
        "p2": result["p2_preregistration"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

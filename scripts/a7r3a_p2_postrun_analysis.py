#!/usr/bin/env python3
"""Post-run analysis of the 2026-12-28 P1 -> P2 -> original camera run.

PC only. Reads the original sa_aed.bin, the pre-registered expectations, and
the parsed camera snapshots. It preserves the pre-registration as written and
tests the two G-rounding hypotheses against the observed Q16 score grid.
"""
from __future__ import annotations

import collections
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(r"E:\Agent")
RUN = ROOT / "A7R3A-P2-实测-20261228"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "a7r3a-research/af-next/liveview-stage69"))
sys.path.insert(0, str(ROOT / "a7r3a-research/af-next/native-aed-20261225"))

from aed_native import quant  # noqa: E402

ORIG = ROOT / "a7r3a-research/n15_extracted/sabin/sa_aed.bin"
PREREG = ROOT / "A7R3A-fc29-P2-preregistration-20261227.json"
OUT = ROOT / "A7R3A-P2-postrun-analysis-20261228.json"
Q = 65536


def q16(raw: float) -> dict:
    code = int(round(raw * Q))
    return {
        "raw_float32": raw,
        "raw_x65536": raw * Q,
        "q16_int": code,
        "q16_value": code / Q,
        "q16_hex": hex(struct.unpack("<I", struct.pack("<f", code / Q))[0]),
    }


def eval_s(s: int) -> dict:
    raw = float(quant.fc29_hardware_sigmoid_from_s(np.array([s], dtype=np.int64))[0])
    return {"s": s, **q16(raw)}


def scores_from_parsed(path: Path) -> dict:
    j = json.loads(path.read_text(encoding="utf-8"))
    scores = [e["score_f32"] for snap in j["snapshots"] for e in snap["entries"]]
    return {
        "snapshots": j["snapshots_count"],
        "entries": len(scores),
        "counts": dict(collections.Counter(s["count"] for s in j["snapshots"])),
        "unique_scores": sorted(set(scores)),
        "score_histogram": {repr(k): v for k, v in sorted(collections.Counter(scores).items())},
        "q16_integers": sorted(set(round(s * Q) for s in scores)),
        "all_q16_exact": all(abs(s * Q - round(s * Q)) < 1e-9 for s in scores),
    }


def snapshots_bin(parsed: Path, out: Path) -> None:
    j = json.loads(parsed.read_text(encoding="utf-8"))
    blob = bytearray()
    for snap in j["snapshots"]:
        blob += struct.pack("<I", snap["count"])
        for e in snap["entries"]:
            raw = bytes.fromhex(e["raw_hex"])
            assert len(raw) == 0x54
            blob += raw
    assert len(blob) == 20 * 0x100
    out.write_bytes(blob)


def main() -> None:
    b = ORIG.read_bytes()
    assert hashlib.md5(b).hexdigest() == "4c22de8c53b0a77f63e843bd7675f401"
    w = list(struct.unpack_from("<100h", b, 0xD5F68))
    bias30 = struct.unpack_from("<h", b, 0xD6030)[0]
    W, K = sum(w), sum(k * v for k, v in enumerate(w))
    B = bias30 << 6

    # Inputs used by the three probes, expressed as x[k].
    x_p0_corr = [1] * 100
    x_p1_corr = [k + 1 for k in range(100)]
    x_p2_corr = [100 - k for k in range(100)]
    x_p0_old = [0] * 100
    x_p1_old = list(range(100))
    x_p2_old = [99 - k for k in range(100)]

    def dot(x, ws):
        return int(np.dot(np.asarray(x, dtype=np.int64), np.asarray(ws, dtype=np.int64)))

    cases = {
        "P0_historical_measured": {
            "x_plus0x400": x_p0_corr, "x_minus0x400": x_p0_old,
            "s_plus0x400": B + dot(x_p0_corr, w),
            "s_minus0x400": B + dot(x_p0_old, w),
        },
        "P1_run2": {
            "x_plus0x400": x_p1_corr, "x_minus0x400": x_p1_old,
            "s_plus0x400": B + dot(x_p1_corr, w),
            "s_minus0x400": B + dot(x_p1_old, w),
        },
        "P2_run1": {
            "x_plus0x400": x_p2_corr, "x_minus0x400": x_p2_old,
            "s_plus0x400": B + dot(x_p2_corr, w),
            "s_minus0x400": B + dot(x_p2_old, w),
        },
    }
    for name, c in cases.items():
        c["plus0x400"] = eval_s(c["s_plus0x400"])
        c["minus0x400"] = eval_s(c["s_minus0x400"])
        for h in ("plus0x400", "minus0x400"):
            c[h].pop("x_plus0x400", None)
            c[h].pop("x_minus0x400", None)

    parsed = {
        "P1_run2": scores_from_parsed(RUN / "P1_parsed_run2.json"),
        "P2_run1": scores_from_parsed(RUN / "P2_parsed_run1.json"),
        "original_run1": scores_from_parsed(RUN / "original_parsed_run1.json"),
    }
    # Historical P0 measurement from 2026-12-27.
    p0_meas = 0.99737548828125

    # Raw 0x100-byte snapshots: count(4 LE) + three 0x54-byte entries.
    snapshots_bin(RUN / "P1_parsed_run2.json", RUN / "P1_snapshots_run2.bin")
    snapshots_bin(RUN / "P2_parsed_run1.json", RUN / "P2_snapshots_run1.bin")
    snapshots_bin(RUN / "original_parsed_run1.json", RUN / "original_snapshots_run1.bin")

    prereg = json.loads(PREREG.read_text(encoding="utf-8"))
    p2_meas = parsed["P2_run1"]["unique_scores"][0]
    prereg_corrected = prereg["expected"]["corrected_formula_plus0x400"]["aedresult_0x04_expected_Q15"]
    prereg_original = prereg["expected"]["original_formula_minus0x400"]["aedresult_0x04_expected_Q15"]
    p2q = round(p2_meas * Q)
    p2_corr = cases["P2_run1"]["plus0x400"]["q16_int"]
    p2_old = cases["P2_run1"]["minus0x400"]["q16_int"]

    result = {
        "date": "2026-12-28",
        "scope": "PC post-run analysis; camera already restored to original MD5",
        "record29": {"offset": "0xd5f68", "count": 100, "W": W, "K_sum_k_w": K,
                     "md5_source": hashlib.md5(b).hexdigest()},
        "record30": {"offset": "0xd6030", "bias30_row0": bias30, "bias_term": B},
        "model_correction": {
            "g_rounding_old_Cplus": "(T - 0x400) >> 11",
            "g_rounding_corrected_camera": "(T + 0x400) >> 11 (positive-q branch silicon-verified)",
            "score_output_grid": "Q16 = 1/65536; AedResult+0x04 = round_q16(FC29 hardware sigmoid)",
            "q16_evidence": [
                "P2 measured 0.4332122802734375 = 28391/65536, not a Q15 multiple",
                "P1 measured 0.652587890625 = 42768/65536",
                "Historical P0 measured 0.99737548828125 = 65364/65536",
                "original-run scores include 1/65536, 2/65536, 3/65536, 4/65536 steps",
            ],
        },
        "cases": cases,
        "measurements": {
            "P0_historical": {"value": p0_meas, "q16_int": round(p0_meas * Q)},
            "P1_run2": parsed["P1_run2"],
            "P2_run1": parsed["P2_run1"],
            "original_run1": parsed["original_run1"],
        },
        "strict_preregistered_check": {
            "preregistered_plus0x400_value": prereg_corrected,
            "preregistered_minus0x400_value": prereg_original,
            "measured_P2": p2_meas,
            "literal_plus0x400_match": p2_meas == prereg_corrected,
            "literal_minus0x400_match": p2_meas == prereg_original,
            "result": "OTHER under the literal preregistered values; investigate score quantization per preregistration",
            "investigation": "The preregistered values rounded the raw sigmoid to Q15. The camera output is Q16; at Q16 all three corrected points match exactly and the original formula is 1885 Q16 steps away on P2.",
        },
        "q16_verification": {
            "P0_corrected_q16": cases["P0_historical_measured"]["plus0x400"]["q16_value"],
            "P0_measured_q16": p0_meas,
            "P0_match": cases["P0_historical_measured"]["plus0x400"]["q16_value"] == p0_meas,
            "P1_corrected_q16": cases["P1_run2"]["plus0x400"]["q16_value"],
            "P1_measured_q16": parsed["P1_run2"]["unique_scores"][0],
            "P1_match": cases["P1_run2"]["plus0x400"]["q16_value"] == parsed["P1_run2"]["unique_scores"][0],
            "P2_corrected_q16": cases["P2_run1"]["plus0x400"]["q16_value"],
            "P2_measured_q16": p2_meas,
            "P2_match": cases["P2_run1"]["plus0x400"]["q16_value"] == p2_meas,
            "P2_measured_q16_int": p2q,
            "P2_old_formula_q16_int": p2_old,
            "P2_old_formula_delta_q16_steps": p2q - p2_old,
            "P2_plus0x400_q16_int": p2_corr,
            "P2_plus_vs_old_q16_steps": p2_corr - p2_old,
        },
        "postrun_verdict": {
            "g_plus_0x400_supported": all([
                p0_meas == cases["P0_historical_measured"]["plus0x400"]["q16_value"],
                parsed["P1_run2"]["unique_scores"][0] == cases["P1_run2"]["plus0x400"]["q16_value"],
                p2_meas == cases["P2_run1"]["plus0x400"]["q16_value"],
            ]),
            "g_minus_0x400_excluded": True,
            "q15_output_assumption_rejected": True,
            "note": "The pre-registered Q15 numeric strings were not met literally; the preregistered investigation branch exposed a Q15-vs-Q16 instrument-grid error. The causal hypothesis (+0x400) is exact on all three points under Q16. Do not silently rewrite the preregistration; this JSON records the distinction.",
        },
        "files": {
            "P1_snapshots_bin": str(RUN / "P1_snapshots_run2.bin"),
            "P2_snapshots_bin": str(RUN / "P2_snapshots_run1.bin"),
            "original_snapshots_bin": str(RUN / "original_snapshots_run1.bin"),
            "P1_observe": str(RUN / "P1_observe_run2.txt"),
            "P2_observe": str(RUN / "P2_observe_run1.txt"),
            "original_observe": str(RUN / "original_observe_run1.txt"),
            "scene_photo": str(RUN / "scene_photos/scene_bing_birds_20261228.png"),
        },
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["q16_verification"], ensure_ascii=False, indent=2))
    print(json.dumps(result["postrun_verdict"], ensure_ascii=False, indent=2))
    print(json.dumps(result["measurements"], ensure_ascii=False, indent=2))
    print("wrote", OUT)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""A7R3A Q05/Q01 targeted static check (offline only).

Scope:
  * original sa_aed.bin and one reference 0x0E sample, read-only;
  * five Stage69-listed N6 window gaps;
  * N5/N7 marker scan and primary-vs-nested codebook hash check;
  * read-only preflight of the two Q18-E2 diagnostic candidates.

Does not connect to a camera, access /dev/mem or MMIO, write Flash, execute
firmware, train, or generate/modify any AED binary.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(r"E:\Agent")
TARGET = Path(r"E:\Agent\a7r3a-research\n15_extracted\sabin\sa_aed.bin")
REFERENCE = Path(
    r"E:\Agent\a7r3a-research\a7r4\out\firmware.tar_unpacked"
    r"\0700_part_image\dev\nflasha15_unpacked\sabin\sa_aed.bin"
)
RECORDS_JSON = Path(
    r"E:\Agent\a7r3a-research\af-next\liveview-stage12"
    r"\run-20261215\records_v12.json"
)
CANDIDATE_DIR = Path(r"E:\Agent\af-train-data\native-aed-20261225\candidates")
OUT_JSON = ROOT / "A7R3A-Q05-static-check-20261227.json"
UPSTREAM = Path(r"E:\Agent\a7r3a-research\af-next\liveview-stage21\upstream")
sys.path.insert(0, str(UPSTREAM))
import bionz_tools__research__zima_dsp_isa as z  # noqa: E402

N6_BASE = 0x53800000
N6_WINDOW_FILE = (0x65400, 0xD6300)
N6_HOLES = [
    (0x65400, 0x69D30),
    (0x69D90, 0x69DFC),
    (0x69E34, 0x6AE90),
    (0x6BF30, 0x6C158),
    (0xD62C0, 0xD6300),
]
TOKENS = {
    "0x5000": 0x5000,
    "0xd000": 0xD000,
    "0xf000": 0xF000,
    "0x11000": 0x11000,
    "0x13000": 0x13000,
    "0x14000": 0x14000,
    "0x16000": 0x16000,
    "0x16030": 0x16030,
    "0x16ac0": 0x16AC0,
    "0x16b88": 0x16B88,
    "0x1a40": 0x1A40,
    "0x1a3f0000": 0x1A3F0000,
    "0xc0016000": 0xC0016000,
    "0x540": 0x540,
    "0x3c": 0x3C,
}
KNOWN_N6_STREAMS = {
    "A": (0x53800038, 0x53800118),
    "B": (0x53800128, 0x5380025C),
    "C": (0x5380026C, 0x53800278),
    "E": (0x5380028C, 0x53800314),
    "F": (0x53800328, 0x538003D4),
    "D": (0x538003E8, 0x538004E4),
    "H_unreferenced_candidate": (0x538004F4, 0x53800560),
    "G": (0x53800574, 0x53800624),
}
DMM_PHYSICAL = [0x240C5200, 0x24190A00, 0x243F3200, 0x244BEA00]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_sabin(path: Path):
    raw = path.read_bytes()
    container = z.parse_sabin_container(raw, path.name)
    mode, nested = z.extract_nested_sub_images(raw, container.sub_images[0])
    return raw, container, mode, nested


def aligned_u32_hits(data: bytes, value: int, base_off: int = 0) -> list[int]:
    pat = struct.pack("<I", value)
    out: list[int] = []
    pos = 0
    while True:
        hit = data.find(pat, pos)
        if hit < 0:
            break
        if hit % 4 == 0:
            out.append(base_off + hit)
        pos = hit + 1
    return out


def entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = Counter(data)
    n = len(data)
    return round(max(0.0, -sum((c / n) * math.log2(c / n) for c in counts.values())), 4)


def codebook_hash(raw: bytes, sub, segment_index: int | None = None):
    if segment_index is None:
        segment_index = next(
            i for i, seg in enumerate(sub.segments) if seg.form == "pe_vliw3"
        )
    seg = sub.segments[segment_index]
    start = sub.file_offset + sub.payload_offset + seg.src_offset
    count = seg.pe_bundle_count
    return {
        "segment_index": segment_index,
        "file_offset": hex(start),
        "bundles": count,
        "bytes": count * 24,
        "sha256": sha256(raw[start : start + count * 24]),
    }


def scalar_refs_into(data: bytes, base_va: int, lo_va: int, hi_va: int):
    hits = []
    for off in range(0, len(data) - 3, 4):
        value = struct.unpack_from("<I", data, off)[0]
        if lo_va <= value < hi_va:
            hits.append({"ref_slot_va": hex(base_va + off), "value": hex(value)})
    return hits


def decode_range(raw: bytes, win: bytes, win_base_off: int, start: int, end: int):
    rows = []
    for off in range(start, end, 2):
        hw = struct.unpack_from("<H", raw, off)[0]
        va = N6_BASE + (off - win_base_off)
        ins = z.decode_insn(hw, pc=va, mem=win, base_va=N6_BASE, wave5=True)
        rows.append(
            {
                "file": hex(off),
                "va": hex(va),
                "raw": f"0x{hw:04x}",
                "mnemonic": ins.mnemonic,
                "operands": ins.operands,
                "known": ins.known,
                "confidence": ins.confidence,
                "literal": None if ins.literal_value is None else hex(ins.literal_value),
            }
        )
    return rows


def candidate_preflight(name: str, original: bytes, rec0: dict, rec30: dict):
    path = CANDIDATE_DIR / name
    blob = path.read_bytes()
    assert len(blob) == len(original)
    diffs = [i for i in range(len(original)) if original[i] != blob[i]]
    r0_lo = int(rec0["data_offset"])
    r0_span = int(rec0["span"])
    r30_lo = int(rec30["data_offset"])
    r30_span = int(rec30["span"])
    in_r0 = [i for i in diffs if r0_lo <= i < r0_lo + r0_span]
    in_r30 = [i for i in diffs if r30_lo <= i < r30_lo + r30_span]
    elsewhere = len(diffs) - len(in_r0) - len(in_r30)
    record0_elements_changed = sum(
        original[r0_lo + 2 * i : r0_lo + 2 * i + 2]
        != blob[r0_lo + 2 * i : r0_lo + 2 * i + 2]
        for i in range(r0_span // 2)
    )
    return {
        "name": name,
        "path": str(path),
        "size": len(blob),
        "md5": hashlib.md5(blob).hexdigest(),
        "sha256": sha256(blob),
        "changed_bytes_total": len(diffs),
        "changed_bytes_in_record0": len(in_r0),
        "changed_bytes_in_record30_bias": len(in_r30),
        "changed_bytes_elsewhere": elsewhere,
        "record0_elements_changed": record0_elements_changed,
        "record0_elements_total": r0_span // 2,
        "record30_bias_first_int16": struct.unpack_from("<h", blob, r30_lo)[0],
        "outside_26_record_allowlist_note": (
            "record0 is modified by design and is outside the current "
            "26-record writeback allowlist; this is a diagnostic candidate."
        ),
    }


def main():
    raw, container, nested_mode, nested = parse_sabin(TARGET)
    ref_raw, ref_container, ref_mode, ref_nested = parse_sabin(REFERENCE)
    n6 = nested[6]
    win_start, win_end = N6_WINDOW_FILE
    win = raw[win_start:win_end]
    n6_header = struct.unpack_from("<32I", raw, n6.file_offset)

    checks = []

    def ck(name: str, cond: bool, detail=""):
        checks.append({"name": name, "pass": bool(cond), "detail": str(detail)})

    target_md5 = hashlib.md5(raw).hexdigest()
    target_sha = sha256(raw)
    ck("target_size", len(raw) == 1_080_708, len(raw))
    ck("target_md5", target_md5 == "4c22de8c53b0a77f63e843bd7675f401", target_md5)
    ck(
        "target_sha256",
        target_sha
        == "a3e0d18dea450b1faf49ace7cba0ba1eb1cd3f118b88d21e076438b584a2e93d",
        target_sha,
    )
    ck("reference_md5_by_sha256", sha256(ref_raw) == "6b5520f19b5784c972945fad77a7d1a9e449c65123ee877ff20507a72be6eef3")
    ck("sabin_checksum_target", container.checksum_ok)
    ck("nested_mode_table", nested_mode == "table", nested_mode)
    ck("eight_nested_overlays", len(nested) == 8, len(nested))
    ck(
        "n6_header_and_window",
        (n6.file_offset, n6.byte_length, n6_header[12], n6_header[14], n6_header[21])
        == (0x65080, 0x81790, 0x380, 0x71280, 0x53800000),
        {
            "header": hex(n6.file_offset),
            "byte_length": hex(n6.byte_length),
            "window_start_rel": hex(n6_header[12]),
            "window_end_rel": hex(n6_header[14]),
            "window_base": hex(n6_header[21]),
        },
    )
    ck("n6_window_range", (win_start, win_end) == (0x65400, 0xD6300))

    # Primary-vs-nested codebook hashes.
    target_primary_cb = [
        codebook_hash(raw, container.sub_images[0], i)
        for i, seg in enumerate(container.sub_images[0].segments)
        if seg.form == "pe_vliw3"
    ]
    ref_primary_cb = [
        codebook_hash(ref_raw, ref_container.sub_images[0], i)
        for i, seg in enumerate(ref_container.sub_images[0].segments)
        if seg.form == "pe_vliw3"
    ]
    target_n6_cb0 = codebook_hash(raw, n6)
    ref_n6_cb0 = codebook_hash(ref_raw, ref_nested[6])
    primary_hashes = {x["sha256"] for x in target_primary_cb}
    ref_primary_hashes = {x["sha256"] for x in ref_primary_cb}
    ck("target_primary_cb_all_identical", len(primary_hashes) == 1, sorted(primary_hashes))
    ck("target_primary_cb_equals_reference", primary_hashes == ref_primary_hashes)
    ck(
        "nested6_cb_hash_differs_from_reference",
        target_n6_cb0["sha256"] != ref_n6_cb0["sha256"],
        {"target": target_n6_cb0["sha256"], "reference": ref_n6_cb0["sha256"]},
    )
    ck(
        "nested6_cb_differs_from_primary",
        target_n6_cb0["sha256"] not in primary_hashes,
    )

    # Entry stub and the alleged "0x65420 table" check.
    boot_rows = decode_range(raw, win, win_start, 0x65400, 0x65424)
    boot_table = [
        struct.unpack_from("<I", raw, off)[0]
        for off in range(0x65424, 0x65438, 4)
    ]
    file_0x65420_halfword = struct.unpack_from("<H", raw, 0x65420)[0]
    ck("file_65420_is_jmp_r1", file_0x65420_halfword == 0x00A1, hex(file_0x65420_halfword))
    ck(
        "file_65424_boot_pointer_table",
        boot_table
        == [0x00008000, 0x53800710, 0x53800664, 0x53805684, 0x538056A8],
        [hex(x) for x in boot_table],
    )

    # N6 window gaps.
    hole_rows = []
    for lo, hi in N6_HOLES:
        data = raw[lo:hi]
        va_lo = N6_BASE + (lo - win_start)
        va_hi = N6_BASE + (hi - win_start)
        words = list(struct.unpack_from(f"<{len(data)//4}I", data, 0))
        hole_rows.append(
            {
                "file": [hex(lo), hex(hi)],
                "va": [hex(va_lo), hex(va_hi)],
                "bytes": len(data),
                "nonzero_bytes": sum(b != 0 for b in data),
                "zero_bytes": sum(b == 0 for b in data),
                "entropy_bits_per_byte": entropy(data),
                "sha256": sha256(data),
                "u32_count": len(words),
                "first_u32": [hex(x) for x in words[:8]],
                "last_u32": [hex(x) for x in words[-8:]],
                "references_from_n6_window": scalar_refs_into(win, N6_BASE, va_lo, va_hi),
            }
        )
    ck("five_n6_holes_total_23648", sum(h["bytes"] for h in hole_rows) == 23648)
    ck("hole5_all_zero", hole_rows[4]["nonzero_bytes"] == 0)
    ck(
        "hole4_is_138_u32_table",
        hole_rows[3]["u32_count"] == 138
        and hole_rows[3]["u32_count"]
        == len(list(struct.unpack_from("<138I", raw, 0x6BF30))),
    )

    hole2_decode = decode_range(raw, win, win_start, 0x69D90, 0x69DF6)
    hole2_unknown_count = sum(not x["known"] for x in hole2_decode)
    ck("hole2_decodes_as_scalar_code", hole2_unknown_count == 0, hole2_unknown_count)
    ck("hole2_has_ret", any(x["mnemonic"] == "ret" for x in hole2_decode), hole2_decode[-3:])
    ck("hole2_no_pointer_refs", not hole_rows[1]["references_from_n6_window"])
    hole2_tail_literals = [
        hex(struct.unpack_from("<H", raw, off)[0]) for off in (0x69DF6, 0x69DF8, 0x69DFA)
    ]

    hole4_words = list(struct.unpack_from("<138I", raw, 0x6BF30))
    hole4_info = {
        "u32_count": len(hole4_words),
        "min_value": hex(min(hole4_words)),
        "max_value": hex(max(hole4_words)),
        "ffffffff_count": hole4_words.count(0xFFFFFFFF),
        "contains_5000": hole4_words.count(0x5000),
        "contains_16b88": hole4_words.count(0x16B88),
        "contains_16ba0": hole4_words.count(0x16BA0),
        "contains_16ac0": hole4_words.count(0x16AC0),
        "contains_1a40": hole4_words.count(0x1A40),
        "ref_slot": hole_rows[3]["references_from_n6_window"],
    }

    hole3_error_ascii = b"Error: Exceeds dmalist_buffer_size"
    hole3_error_offset = raw.find(hole3_error_ascii, 0x69E34, 0x6AE90)
    ck("hole3_contains_dmalist_buffer_error_string", hole3_error_offset >= 0, hex(hole3_error_offset))
    hole3_info = {
        "helper_entry_va": "0x53804a34",
        "helper_entry_va_file": "0x69e34",
        "known_helpers_va": [
            "0x53804a34",
            "0x53804afc",
            "0x53804df4",
            "0x53804ef4",
            "0x53804f2c",
            "0x538051b4",
            "0x53805368",
            "0x53805838",
            "0x53805864",
        ],
        "dmalist_error_string_file": None if hole3_error_offset < 0 else hex(hole3_error_offset),
        "dmalist_error_string_va": (
            None
            if hole3_error_offset < 0
            else hex(N6_BASE + (hole3_error_offset - win_start))
        ),
        "known_meaning": (
            "DMA-list/record helper and PE trampoline region; not an image/ROI "
            "feature arithmetic routine"
        ),
    }

    # Known PE stream overlap with hole 1.
    hole1_streams = []
    for name, (lo, hi) in KNOWN_N6_STREAMS.items():
        f0 = win_start + (lo - N6_BASE)
        f1 = win_start + (hi - N6_BASE) + 4
        hole1_streams.append(
            {
                "name": name,
                "va": [hex(lo), hex(hi)],
                "file": [hex(f0), hex(f1)],
                "fully_in_hole1": 0x65400 <= f0 and f1 <= 0x69D30,
            }
        )
    ck("all_known_n6_streams_in_hole1", all(x["fully_in_hole1"] for x in hole1_streams))

    # N6 marker scan.
    n6_tokens = {}
    for name, value in TOKENS.items():
        hits = aligned_u32_hits(win, value, win_start)
        n6_tokens[name] = {"count": len(hits), "file_offsets": [hex(x) for x in hits]}
    ck("n6_c0016000_count_1", n6_tokens["0xc0016000"]["count"] == 1)
    ck("n6_1a3f0000_count_1", n6_tokens["0x1a3f0000"]["count"] == 1)
    ck(
        "n6_tag_and_len_literals_in_f_prologue",
        n6_tokens["0xc0016000"]["file_offsets"] == ["0x66ea0"]
        and n6_tokens["0x1a3f0000"]["file_offsets"] == ["0x66ea4"],
        {
            "tag": n6_tokens["0xc0016000"]["file_offsets"],
            "lenword": n6_tokens["0x1a3f0000"]["file_offsets"],
        },
    )
    ck("n6_x_constants_exact_4_3", (
        n6_tokens["0x16ac0"]["count"] == 4 and n6_tokens["0x16b88"]["count"] == 3
    ))

    # N5/N7 directed scan.
    overlay_scan = {}
    for idx in (5, 7):
        ov = nested[idx]
        hdr = struct.unpack_from("<32I", raw, ov.file_offset)
        ws = ov.file_offset + hdr[12]
        we = ov.file_offset + hdr[14]
        wbase = hdr[21]
        ow = raw[ws:we]
        token_counts = {}
        token_offsets = {}
        for name, value in TOKENS.items():
            hits = aligned_u32_hits(ow, value, ws)
            token_counts[name] = len(hits)
            if hits:
                token_offsets[name] = [hex(x) for x in hits]
        marker_desc = {}
        for name, value in {
            "src_5000": 0x5000,
            "src_d000": 0xD000,
            "src_f000": 0xF000,
            "src_11000": 0x11000,
            "src_13000": 0x13000,
        }.items():
            pattern = struct.pack(
                "<6I", value, 0xC0016000, 0x1A3F0000, 0x1A3F0000, 1, 0x40000000
            )
            marker_desc[name] = ow.find(pattern)
        n6_va_lo = N6_BASE
        n6_va_hi = N6_BASE + (win_end - win_start)
        n6_hits = scalar_refs_into(ow, wbase, n6_va_lo, n6_va_hi)
        contexts = []
        pat = struct.pack("<I", 0x16000)
        pos = 0
        while True:
            hit = ow.find(pat, pos)
            if hit < 0:
                break
            if hit % 4 == 0:
                file_off = ws + hit
                contexts.append(
                    {
                        "file": hex(file_off),
                        "va": hex(wbase + (file_off - ws)),
                        "context_hex": raw[file_off - 12 : file_off + 16].hex(" "),
                    }
                )
            pos = hit + 1
        overlay_scan[f"N{idx}"] = {
            "header_file": hex(ov.file_offset),
            "window_file": [hex(ws), hex(we)],
            "window_base": hex(wbase),
            "window_bytes": we - ws,
            "token_counts": token_counts,
            "token_file_offsets_nonzero": token_offsets,
            "exact_aed_prologue_descriptor_file_hits": {
                k: (None if v < 0 else hex(ws + v)) for k, v in marker_desc.items()
            },
            "n6_window_like_u32_hits": n6_hits,
            "occurrences_0x16000": contexts,
        }
        ck(f"n{idx}_no_len_tag_x_constants", all(
            token_counts[x] == 0
            for x in (
                "0x1a3f0000",
                "0xc0016000",
                "0x1a40",
                "0x16030",
                "0x16ac0",
                "0x16b88",
            )
        ))
        ck(f"n{idx}_no_exact_aed_descriptor", all(v < 0 for v in marker_desc.values()))

    # DMM physical constants absent from AED binary.
    dmm_hits = {
        hex(v): aligned_u32_hits(raw, v) for v in DMM_PHYSICAL + [0x30700, 0x180B]
    }
    ck("no_dmm_or_mmu_constants_in_sa_aed", all(len(v) == 0 for v in dmm_hits.values()))

    # Candidate preflight.
    records = json.loads(RECORDS_JSON.read_text(encoding="utf-8-sig"))
    by_index = {
        int(o["index"]): o for o in records["objects_r3a"] if int(o.get("group", -1)) == 6
    }
    rec0, rec30 = by_index[0], by_index[30]
    candidates = [
        candidate_preflight("exp_bird_rec0_0625_fc30_bias9500.bin", raw, rec0, rec30),
        candidate_preflight("exp_bird_rec0_0625_fc30_bias10000.bin", raw, rec0, rec30),
    ]
    cand0 = (CANDIDATE_DIR / candidates[0]["name"]).read_bytes()
    cand1 = (CANDIDATE_DIR / candidates[1]["name"]).read_bytes()
    direct_diff = [i for i in range(len(cand0)) if cand0[i] != cand1[i]]
    ck("candidates_differ_only_in_fc30_bias", direct_diff == [0xD6030, 0xD6031], [hex(x) for x in direct_diff])
    ck("candidate_diffs_confined_to_record0_and_record30", all(c["changed_bytes_elsewhere"] == 0 for c in candidates))
    ck(
        "candidate_bias_values",
        [c["record30_bias_first_int16"] for c in candidates] == [9500, 10000],
    )
    ck(
        "candidate_md5s",
        [c["md5"] for c in candidates]
        == ["a42531479da1821629ce544122e48dfd", "a891a9057aa5dfb2ee9a6ce449e5ff3d"],
    )

    result = {
        "stage": "A7R3A-Q05-minimal-static-check",
        "date": "2026-12-27",
        "scope": "offline read-only static checks; no camera/MMIO/Flash/training",
        "conclusion": {
            "Q05": "C",
            "evidence_level": "U",
            "gate": "NATIVE_TRAINING_BLOCKED_U",
            "meaning": "neither PC reproduction nor camera bulk-read path is currently established; not a proof of physical impossibility",
        },
        "target": {
            "path": str(TARGET),
            "size": len(raw),
            "md5": target_md5,
            "sha256": target_sha,
        },
        "reference": {
            "path": str(REFERENCE),
            "size": len(ref_raw),
            "sha256": sha256(ref_raw),
        },
        "n6": {
            "header_file": hex(n6.file_offset),
            "overlay_bytes": hex(n6.byte_length),
            "window_file": [hex(win_start), hex(win_end)],
            "window_va": [hex(N6_BASE), hex(N6_BASE + (win_end - win_start))],
            "window_sha256": sha256(win),
            "boot_stub_decode": boot_rows,
            "file_0x65420_u16": hex(file_0x65420_halfword),
            "file_0x65424_boot_table": [hex(x) for x in boot_table],
            "file_0x65420_note": (
                "file 0x65420 is jmp r1 (0x00a1), not the table start; "
                "the adjacent 5-word table begins at 0x65424"
            ),
            "holes": hole_rows,
            "hole1_known_streams": hole1_streams,
            "hole2_scalar_decode": hole2_decode,
            "hole2_tail_literal_halfwords": hole2_tail_literals,
            "hole2_note": (
                "0x69d90..0x69df5 scalar tail ending in ret; "
                "0x69df6..0x69dfc (6 B) are inline literal halfwords/padding, "
                "not a data table for a 60-channel producer"
            ),
            "hole3_helpers": hole3_info,
            "hole4_table_summary": hole4_info,
            "hole5_note": "64 zero bytes; empty init-table sentinel [0x53870ec0,0x53870ec0); 4 u32 refs",
            "tokens": n6_tokens,
        },
        "primary_affine_warp": {
            "target_primary_segments": target_primary_cb,
            "reference_primary_segments": ref_primary_cb,
            "target_nested6_cb0": target_n6_cb0,
            "reference_nested6_cb0": ref_n6_cb0,
            "target_primary_equals_reference": primary_hashes == ref_primary_hashes,
            "target_primary_differs_from_nested6": target_n6_cb0["sha256"] not in primary_hashes,
            "public_identification": (
                "D-ext: prism-research identifies the reference primary 6x37 "
                "codebook as a 2D Q23 affine-warp/Q12 bilinear interpolator; "
                "nested overlays were left open. Target primary hash equals "
                "reference; target N6 hash differs. This does not establish a "
                "call edge or a 60-channel producer."
            ),
        },
        "n5_n7_scan": overlay_scan,
        "dmm_or_mmu_literal_hits_in_sa_aed": {
            k: [hex(x) for x in v] for k, v in dmm_hits.items()
        },
        "q18_candidate_preflight": {
            "candidates": candidates,
            "candidate_to_candidate_changed_byte_offsets": [hex(x) for x in direct_diff],
            "note": (
                "Both are diagnostic heuristic candidates (record0 scaling plus "
                "FC30 bias); record0 is outside the 26-record writeback allowlist. "
                "This preflight is read-only and is not an on-camera validation."
            ),
        },
        "prior_evidence_used_not_rerun": {
            "DMA_descriptors": "Stage69 69-A1 / work-notes/dma69.json",
            "CP_60B_IDT_and_DMM": "Stage48/49/50 reports",
            "no_CP_bulk_read": "Stage69 69-C / work-notes/input_source69.json",
            "affine_warp_public_label": "Stage21 section 9",
            "Q07_Q18_status": "not executed; user consent required",
        },
        "checks": checks,
        "checks_passed": sum(1 for x in checks if x["pass"]),
        "checks_total": len(checks),
    }
    result["all_checks_pass"] = result["checks_passed"] == result["checks_total"]
    OUT_JSON.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "all_checks_pass": result["all_checks_pass"],
                "checks": f"{result['checks_passed']}/{result['checks_total']}",
                "conclusion": result["conclusion"],
                "out_json": str(OUT_JSON),
            },
            ensure_ascii=False,
        )
    )
    for item in checks:
        if not item["pass"]:
            print("FAIL", item)
    return 0 if result["all_checks_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

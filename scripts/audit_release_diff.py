#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Audit encoded outlines and metrics against a baseline or companion font format."""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTCollection, TTFont
from PIL import ImageFont

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
STYLES = ("Regular", "Bold", "Italic", "BoldItalic")
FAMILIES = ("InkRound", "ClearRound", "InkRoundNF", "ClearRoundNF")
EXPECTED_ADDITIONS = {0x238B, 0x21E4, 0x21EA, 0x21B2, 0x2023}
ALLOWED_CHANGES = {0x2713, *range(0x2500, 0x25A0)}


# Samples exclude the five additions and every intentionally redrawn glyph.
SAMPLES = (
    ("“参考《排版规范》（第二版）。”  don’t  O’Reilly  James’ notes  ’90s", []),
    ("第 3 章  交付计划与 Review Notes  2026-12-31", []),
    ("“参考《排版规范》（第二版）。”  don’t  O’Reilly", ["chws"]),
    ("1920×1080   2×3÷6=1   30±5℃", ["ss09"]),
    ("i̋ j̄ j̣ f̄ r̄　H₂O　x²　—— …… ㋿", []),
    ("[x] 事项   [ ] Review -> Merge    <= >= != <=>  0OQD 1Il|", ["dlig", "ss06", "ss08"]),
    ("中文固定，英文倾斜。0O 01 file / flag / join / filter  0123456789", ["ss04", "ss07"]),
)


def compare_samples(left_path: Path, right_path: Path) -> list[str]:
    errors = []
    for size in (12, 14, 16, 18, 24, 64):
        faces = [ImageFont.truetype(str(path), size) for path in (left_path, right_path)]
        for text, features in SAMPLES:
            before, after = [
                (
                    face.getlength(text, features=features),
                    face.getbbox(text, features=features),
                    bytes(face.getmask(text, features=features)),
                )
                for face in faces
            ]
            for key, a, b in zip(("width", "bbox", "mask"), before, after):
                if a != b:
                    errors.append(f"{size}px {key} changed for {text!r} with {features}")
    return errors


def normalize_ops(pen: DecomposingRecordingPen):
    return tuple(
        (
            operator,
            tuple(
                None if point is None else tuple(round(coordinate, 3) for coordinate in point)
                for point in points
            ),
        )
        for operator, points in pen.value
    )


def draw_signature(glyph_set, glyph_name: str):
    pen = DecomposingRecordingPen(glyph_set)
    glyph_set[glyph_name].draw(pen)
    return normalize_ops(pen)


def encoded_differences(left: TTFont, right: TTFont, codepoints):
    """Compare every mapped glyph, expanding components even when their IDs match."""
    left_data, right_data = left.reader["glyf"], right.reader["glyf"]
    left_loca, right_loca = left["loca"].locations, right["loca"].locations
    a, b = left.getBestCmap(), right.getBestCmap()
    left_set, right_set = left.getGlyphSet(), right.getGlyphSet()
    left_metrics, right_metrics = left["hmtx"].metrics, right["hmtx"].metrics
    for cp in codepoints:
        ln, rn = a[cp], b[cp]
        lm, rm = left_metrics[ln], right_metrics[rn]
        i, j = left.getGlyphID(ln), right.getGlyphID(rn)
        raw = left_data[left_loca[i]:left_loca[i + 1]]
        # Static simple glyphs have a nonnegative contour count and no
        # dependencies. A composite can change through an unencoded component.
        if lm == rm and (not raw or raw[0] < 128) and raw == right_data[right_loca[j]:right_loca[j + 1]]:
            continue
        changed = draw_signature(left_set, ln) != draw_signature(right_set, rn)
        if changed or lm != rm:
            yield cp, lm, rm, changed


def compare_font_pair(left_path: Path, right_path: Path, additions=None, allowed=None) -> dict:
    """Compare encoded cmap coverage, metrics and decomposed outlines."""
    additions = set() if additions is None else set(additions)
    allowed = set() if allowed is None else set(allowed)
    result = {
        "left": str(left_path),
        "right": str(right_path),
        "added": [],
        "removed": [],
        "unexpected_added": [],
        "unexpected_removed": [],
        "metric_changes": {"allowed": 0, "unexpected": []},
        "outline_changes": {"allowed": 0, "unexpected": []},
        "common_codepoints": 0,
    }
    with TTFont(left_path, lazy=True) as left, TTFont(right_path, lazy=True) as right:
        left_cmap = left.getBestCmap()
        right_cmap = right.getBestCmap()
        added = sorted(set(right_cmap) - set(left_cmap))
        removed = sorted(set(left_cmap) - set(right_cmap))
        result["added"] = added
        result["removed"] = removed
        result["unexpected_added"] = sorted(set(added) - additions)
        result["unexpected_removed"] = sorted(removed)
        common = sorted(set(left_cmap) & set(right_cmap))
        result["common_codepoints"] = len(common)
        for cp, left_metrics, right_metrics, changed in encoded_differences(left, right, common):
            if left_metrics != right_metrics:
                item = {"codepoint": f"U+{cp:04X}", "left": left_metrics, "right": right_metrics}
                if cp in allowed:
                    result["metric_changes"]["allowed"] += 1
                else:
                    result["metric_changes"]["unexpected"].append(item)
            if changed:
                item = f"U+{cp:04X}"
                if cp in allowed:
                    result["outline_changes"]["allowed"] += 1
                else:
                    result["outline_changes"]["unexpected"].append(item)
    return result


def compare_cmaps_and_encoded(left, right, label: str, *, allow_extra=False) -> list[str]:
    errors = []
    source, target = left.getBestCmap().keys(), right.getBestCmap().keys()
    if source - target or (not allow_extra and target - source):
        return [f"{label}: cmap keys differ"]
    for cp, lm, rm, changed in encoded_differences(left, right, sorted(source)):
        if lm != rm:
            errors.append(f"{label}: U+{cp:04X} metrics differ")
        if changed:
            errors.append(f"{label}: U+{cp:04X} decomposed outline differs")
    return errors


def audit_ttc(job) -> dict:
    family, ttc_path, ttf_paths = job
    errors = []
    collection = TTCollection(ttc_path, lazy=True)
    try:
        if len(collection.fonts) != len(ttf_paths):
            return {"job": f"{family} TTC", "errors": ["face count differs"]}
        faces = []
        ttfs = []
        try:
            faces = collection.fonts
            ttfs = [TTFont(path, lazy=True) for path in ttf_paths]
            for index, (face, ttf) in enumerate(zip(faces, ttfs)):
                errors.extend(compare_cmaps_and_encoded(ttf, face, f"{family} face {index}"))
        finally:
            for ttf in ttfs:
                ttf.close()
    finally:
        collection.close()
    return {"job": f"{family} TTC", "errors": errors}


def audit_nf(job) -> dict:
    base_path, nf_path = job
    label = f"{base_path.stem} vs {nf_path.stem}"
    with TTFont(base_path, lazy=True) as base, TTFont(nf_path, lazy=True) as nf:
        errors = compare_cmaps_and_encoded(base, nf, label, allow_extra=True)
    return {"job": label, "errors": errors}


def summarize_pair(result: dict) -> dict:
    return {
        "added": [f"U+{cp:04X}" for cp in result["added"]],
        "removed": [f"U+{cp:04X}" for cp in result["removed"]],
        "unexpected_added": [f"U+{cp:04X}" for cp in result["unexpected_added"]],
        "unexpected_removed": [f"U+{cp:04X}" for cp in result["unexpected_removed"]],
        "allowed_metric_changes": result["metric_changes"]["allowed"],
        "unexpected_metric_changes": result["metric_changes"]["unexpected"][:30],
        "unexpected_metric_change_count": len(result["metric_changes"]["unexpected"]),
        "allowed_outline_changes": result["outline_changes"]["allowed"],
        "unexpected_outline_changes": result["outline_changes"]["unexpected"][:30],
        "unexpected_outline_change_count": len(result["outline_changes"]["unexpected"]),
        "common_codepoints": result["common_codepoints"],
        "sample_errors": result["sample_errors"],
    }


def pair_job(job):
    family, style, baseline_dir, dist = job
    name = f"{family}-{style}.ttf"
    result = compare_font_pair(
        baseline_dir / name,
        dist / name,
        additions=EXPECTED_ADDITIONS,
        allowed=ALLOWED_CHANGES,
    )
    result["sample_errors"] = compare_samples(baseline_dir / name, dist / name)
    return f"{family}-{style}", result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="directory containing v0.5.0 TTF files")
    parser.add_argument("--dist", type=Path, default=DIST)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()

    pair_jobs = [
        (family, style, args.baseline, args.dist)
        for family in FAMILIES
        for style in STYLES
    ]
    missing = [
        str(args.baseline / f"{family}-{style}.ttf")
        for family, style, _baseline, _dist in pair_jobs
        if not (args.baseline / f"{family}-{style}.ttf").exists()
    ]
    if missing:
        raise SystemExit("missing baseline files: " + ", ".join(missing[:4]))

    report = {"baseline": str(args.baseline), "dist": str(args.dist), "pairs": {}, "ttc": [], "nf": []}
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for label, result in pool.map(pair_job, pair_jobs):
            report["pairs"][label] = summarize_pair(result)

        ttc_jobs = []
        nf_jobs = []
        for family in FAMILIES:
            ttc_jobs.append((
                family,
                args.dist / f"{family}.ttc",
                [args.dist / f"{family}-{style}.ttf" for style in STYLES],
            ))
        for base in ("InkRound", "ClearRound"):
            for style in STYLES:
                nf_jobs.append((
                    args.dist / f"{base}-{style}.ttf",
                    args.dist / f"{base}NF-{style}.ttf",
                ))
        report["ttc"] = list(pool.map(audit_ttc, ttc_jobs))
        report["nf"] = list(pool.map(audit_nf, nf_jobs))

    failures = []
    expected = sorted(f"U+{cp:04X}" for cp in EXPECTED_ADDITIONS)
    for label, pair in report["pairs"].items():
        if pair["unexpected_added"] or pair["unexpected_removed"] or pair["unexpected_metric_change_count"] or pair["unexpected_outline_change_count"]:
            failures.append(f"unexpected baseline difference in {label}")
        if pair["sample_errors"]:
            failures.append(f'{label}: {len(pair["sample_errors"])} sample differences')
        # v0.5.0 has 112 full-width grid glyphs plus the narrow check mark.
        if pair["allowed_metric_changes"] != 113:
            failures.append(f'{label}: expected 113 changed metrics, got {pair["allowed_metric_changes"]}')
        if pair["allowed_outline_changes"] != len(ALLOWED_CHANGES):
            failures.append(f'{label}: expected {len(ALLOWED_CHANGES)} changed outlines, got {pair["allowed_outline_changes"]}')
        if pair["added"] != expected or pair["removed"]:
            failures.append(f"unexpected cmap addition/removal set in {label}")
    for section in ("ttc", "nf"):
        for item in report[section]:
            if item["errors"]:
                failures.append(f"{item['job']}: {len(item['errors'])} encoded differences")
    report["failures"] = failures

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    if failures:
        print("release diff audit failed:", *failures, sep="\n  - ", file=sys.stderr)
        return 1
    print("release diff audit passed", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

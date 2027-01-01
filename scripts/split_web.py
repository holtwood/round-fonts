#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Web packages with shared upright Han subsets."""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import ImageFont

from build import DIST, ROOT, STYLES, VERSION, sha256, subset_font
from families import FAMILIES, HAN_RANGES, Family, ideographs
from package_release import LICENSES, write_archive
from verify import verify_double_lines, verify_ss10

OUT = DIST / "web-split"


def split_face(source: Path, han: bool) -> Path:
    part = "Han" if han else "Text"
    path = OUT / f"{source.stem}-{part}.woff2"
    with TTFont(source, recalcTimestamp=False) as font:
        all_chars = set(font.getBestCmap())
        unified = ideographs(all_chars)
        keep = unified if han else all_chars - unified
        meta = font["meta"]
        del font["meta"]
        subset_font(font, keep, layout_features=["*"])
        if han:
            meta.data = {"dlng": "Hans", "slng": "Hans, Hant, Jpan"}
        font["meta"] = meta
        font.flavor = "woff2"
        font.save(path)
    with TTFont(path, lazy=True) as result:
        if set(result.getBestCmap()) != keep:
            raise ValueError(f"Incorrect coverage in {path.name}")
    return path


def mask_pixels(data: bytes, width: int, height: int, threshold: int) -> set[tuple[int, int]]:
    return {(index % width, index // width) for index, value in enumerate(data) if value >= threshold}


def distant_pixel_count(left: set[tuple[int, int]], right: set[tuple[int, int]]) -> int:
    count = 0
    for x, y in left - right:
        if not any((x + dx, y + dy) in right for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
            count += 1
    return count


def compare_rendered_masks(before: bytes, after: bytes, width: int, height: int, size: int, name: str) -> None:
    if len(before) != len(after):
        raise ValueError(f"{size}px mask dimensions differ in {name}")
    before_sets = {threshold: mask_pixels(before, width, height, threshold) for threshold in (1, 32, 128)}
    after_sets = {threshold: mask_pixels(after, width, height, threshold) for threshold in (1, 32, 128)}
    total_delta = sum(abs(a - b) for a, b in zip(before, after))
    max_delta = max((abs(a - b) for a, b in zip(before, after)), default=0)
    if size == 64:
        for threshold in (1, 32, 128):
            if before_sets[threshold] != after_sets[threshold]:
                raise ValueError(f"64px mask threshold {threshold} footprint differs in {name}")
        if total_delta > sum(before) * 0.00001 or max_delta > 16:
            raise ValueError(f"64px mask gray levels differ in {name}: total={total_delta}, max={max_delta}")
        return
    for threshold, left in before_sets.items():
        right = after_sets[threshold]
        forward = distant_pixel_count(left, right)
        backward = distant_pixel_count(right, left)
        if forward or backward:
            raise ValueError(
                f"{size}px mask threshold {threshold} has distant pixels in {name}: {forward}/{backward}"
            )
    if total_delta > sum(before) * 0.0007:
        raise ValueError(f"{size}px mask total gray difference exceeds 0.07% in {name}")


def css_ranges(han: bool) -> str:
    ranges = HAN_RANGES
    if not han:
        starts = [0] + [end + 1 for _, end in HAN_RANGES]
        ends = [start - 1 for start, _ in HAN_RANGES] + [0x10FFFF]
        ranges = zip(starts, ends)
    return ", ".join(f"U+{a:04X}-{b:04X}" for a, b in ranges)


def package(family: Family, record: dict, paths: dict[tuple[str, bool], Path]) -> None:
    blocks = []
    for style in STYLES:
        source = DIST / f"{family.compact}-{style.file_suffix}.ttf"
        original = ImageFont.truetype(str(source), 64)
        for han in (False, True):
            suffix = ("Bold" if style.bold else "Regular") if han else style.file_suffix
            part = paths[suffix, han]
            subset = ImageFont.truetype(str(part), 64)
            if not han:
                errors = verify_double_lines(subset) + verify_ss10(subset)
                if errors:
                    raise ValueError(f"{part.name}: " + "; ".join(errors))
            sample = "中英混排知识库阅读缓存量馨器赢" if han else "O’Reilly don’t i̋ j̄ —— “《。”（ ㋿ ☐☑ [x] <=> 0 fril 2×3÷6±5 ⎋⇤⇪↲‣ ╭─╮│█░▒▓ James’ notes ’90s 2026’s 2026’x x’90s l’90s ’90"
            features = ["chws", "ss05", "ss08", "ss09", "ss10", "dlig"]
            # At small sizes FreeType may auto-hint punctuation differently
            # when a face no longer contains the Han repertoire.
            for size in (12, 14, 16, 24, 32, 64):
                full_face = original.font_variant(size=size)
                split_face = subset.font_variant(size=size)
                if full_face.getlength(sample, features=features) != split_face.getlength(sample, features=features):
                    raise ValueError(f"Width mismatch at {size}px in {part.name}")
                if size in (32, 64):
                    before_mask = full_face.getmask(sample, features=features)
                    after_mask = split_face.getmask(sample, features=features)
                    if before_mask.size != after_mask.size:
                        raise ValueError(f"{size}px mask dimensions differ in {part.name}")
                    width, height = before_mask.size
                    compare_rendered_masks(bytes(before_mask), bytes(after_mask), width, height, size, part.name)
            blocks.append(
                f'@font-face {{\n  font-family: "{family.name}";\n'
                f'  src: url("./{part.name}") format("woff2");\n'
                f'  font-style: {"italic" if style.italic else "normal"};\n'
                f'  font-weight: {style.weight_class};\n  font-display: swap;\n'
                f'  unicode-range: {css_ranges(han)};\n}}\n'
            )
    css = OUT / family.css
    css.write_text("\n".join(blocks), encoding="utf-8")
    files = [*paths.values(), css]
    full = sum(item["bytes"] for item in record["woff2_outputs"])
    split = sum(path.stat().st_size for path in paths.values())
    if split >= full:
        raise ValueError("Split web fonts exceed the full set")
    manifest = OUT / f"{family.compact}-split.json"
    manifest.write_text(json.dumps({
        "family": family.name, "version": VERSION, "format": "web-split",
        "full_woff2_bytes": full, "split_woff2_bytes": split,
        "sha256": {p.name: sha256(p) for p in files},
    }, indent=2) + "\n", encoding="utf-8")
    licenses = sorted(LICENSES.glob("*.txt"))
    if family.wenyuan_weights:
        licenses.append(LICENSES / "WenYuan-LICENSE.md")
    archive = DIST / f"{family.compact}-v{VERSION}-web-split.zip"
    write_archive(archive, files, licenses, manifest)
    print(f"{archive.relative_to(ROOT)}: {full:,} -> {split:,} bytes ({1 - split / full:.1%} saved)")


def main() -> None:
    manifest = json.loads((DIST / "build-manifest.json").read_text(encoding="utf-8"))
    if manifest["version"] != VERSION:
        raise ValueError("Run make build before splitting fonts")
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=4) as pool:
        jobs = {}
        for family, record in zip(FAMILIES, manifest["families"], strict=True):
            jobs[family] = {}
            for style, output in zip(STYLES, record["outputs"], strict=True):
                source = DIST / f"{family.compact}-{style.file_suffix}.ttf"
                if sha256(source) != output["sha256"]:
                    raise ValueError(f"Stale input: {source}")
                for han in (False, True):
                    if not (style.italic and han):
                        jobs[family][style.file_suffix, han] = pool.submit(split_face, source, han)
        for family, record in zip(FAMILIES, manifest["families"], strict=True):
            package(family, record, {key: job.result() for key, job in jobs[family].items()})


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build Holtwood Rounded Notes static TTF fonts.

The build deliberately emulates ordinary font fallback rather than enforcing a
terminal-style 1:2 Latin:CJK cell ratio. Latin keeps Code New Roman's narrow
monospace advance and CJK keeps Resource Han Rounded's natural full-width advance.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from fontTools.merge import Merger
from fontTools.misc.timeTools import timestampFromString
from fontTools.subset import Options as SubsetOptions
from fontTools.subset import Subsetter
from fontTools.ttLib import TTFont
from fontTools.ttLib.scaleUpem import scale_upem
from fontTools.ttLib.tables._m_e_t_a import table__m_e_t_a

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
DIST = ROOT / "dist"

FAMILY_NAME = "Holtwood Rounded Notes"
FAMILY_COMPACT = "HoltwoodRoundedNotes"
VERSION = "0.1.0"
VENDOR = "HOLT"
FINAL_UPM = 1000
LATIN_TARGET_WIDTH = 550
REPRODUCIBLE_TIMESTAMP = timestampFromString("Thu Jan  1 00:00:00 2026")

# These shared punctuation codepoints are more important to Chinese prose than
# to English prose in this personal notes font, so Resource Han Rounded wins
# them even though Code New Roman also contains them.
CJK_PRIORITY = {
    0x00B7,  # middle dot, often used in Chinese names
    0x2014,  # em dash
    0x2015,  # horizontal bar
    0x2018,
    0x2019,
    0x201C,
    0x201D,
    0x2026,  # ellipsis
}

# This v0.1 build is scoped to horizontal Chinese/English notes. Advanced
# layout and vertical typesetting tables are deliberately omitted instead of
# merged with uncertain semantics.
DROP_TABLES = {
    "BASE",
    "DSIG",
    "GDEF",
    "GPOS",
    "GSUB",
    "cvt ",
    "fpgm",
    "gasp",
    "kern",
    "prep",
    "vhea",
    "vmtx",
}


@dataclass(frozen=True)
class StyleBuild:
    style: str
    latin_file: str
    cjk_file: str
    weight_class: int
    bold: bool = False
    italic: bool = False


STYLES = [
    StyleBuild(
        style="Regular",
        latin_file="CodeNewRoman-Regular.otf",
        cjk_file="ResourceHanRoundedCN-Regular.ttf",
        weight_class=400,
    ),
    StyleBuild(
        style="Bold",
        latin_file="CodeNewRoman-Bold.otf",
        cjk_file="ResourceHanRoundedCN-Bold.ttf",
        weight_class=700,
        bold=True,
    ),
    StyleBuild(
        style="Italic",
        latin_file="CodeNewRoman-Italic.otf",
        cjk_file="ResourceHanRoundedCN-Regular.ttf",
        weight_class=400,
        italic=True,
    ),
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_sources() -> None:
    required = {style.latin_file for style in STYLES} | {style.cjk_file for style in STYLES}
    missing = sorted(name for name in required if not (SOURCES / name).exists())
    if missing:
        raise RuntimeError(
            "missing source fonts: " + ", ".join(missing) + "; run `uv run scripts/download_sources.py` first"
        )


def strip_tables(font: TTFont) -> None:
    for tag in list(font.keys()):
        if tag in DROP_TABLES:
            del font[tag]


def subset_font(font: TTFont, unicodes: set[int]) -> None:
    options = SubsetOptions()
    options.name_IDs = ["*"]
    options.name_legacy = True
    options.name_languages = ["*"]
    options.layout_features = []
    options.hinting = False
    options.retain_gids = False
    options.recalc_bounds = True
    options.recalc_average_width = True
    options.recalc_max_context = True
    options.canonical_order = False

    subsetter = Subsetter(options)
    subsetter.populate(unicodes=set(unicodes))
    subsetter.subset(font)


def cmap_set(path: Path) -> set[int]:
    font = TTFont(path, lazy=True)
    try:
        return set(font.getBestCmap())
    finally:
        font.close()


def compute_unicode_ownership() -> tuple[set[int], set[int], dict[str, int]]:
    latin_path = SOURCES / "CodeNewRoman-Regular.otf"
    cjk_path = SOURCES / "ResourceHanRoundedCN-Regular.ttf"
    latin_cmap = cmap_set(latin_path)
    cjk_cmap = cmap_set(cjk_path)
    overlap = latin_cmap & cjk_cmap
    priority = CJK_PRIORITY & overlap

    latin_keep = latin_cmap - priority
    cjk_keep = cjk_cmap - (overlap - priority)

    if latin_keep & cjk_keep:
        raise AssertionError("Latin and CJK Unicode ownership sets are not disjoint")

    stats = {
        "latin_source_cmap": len(latin_cmap),
        "cjk_source_cmap": len(cjk_cmap),
        "overlap": len(overlap),
        "cjk_priority": len(priority),
        "latin_keep": len(latin_keep),
        "cjk_keep": len(cjk_keep),
    }
    return latin_keep, cjk_keep, stats


def normalize_latin_widths(font: TTFont) -> None:
    cmap = font.getBestCmap()
    for codepoint in range(0x20, 0x7F):
        glyph_name = cmap.get(codepoint)
        if glyph_name is None:
            continue
        _advance, lsb = font["hmtx"].metrics[glyph_name]
        font["hmtx"].metrics[glyph_name] = (LATIN_TARGET_WIDTH, lsb)


def prepare_latin(path: Path, keep: set[int]) -> TTFont:
    font = TTFont(path)
    strip_tables(font)
    if font["head"].unitsPerEm != FINAL_UPM:
        scale_upem(font, FINAL_UPM)
    normalize_latin_widths(font)
    subset_font(font, keep)
    return font


def prepare_cjk(path: Path, keep: set[int]) -> TTFont:
    font = TTFont(path)
    strip_tables(font)
    if font["head"].unitsPerEm != FINAL_UPM:
        raise AssertionError(f"{path.name} has unexpected UPM {font['head'].unitsPerEm}")
    subset_font(font, keep)
    return font


def set_name(font: TTFont, name_id: int, value: str) -> None:
    font["name"].setName(value, name_id, 3, 1, 0x409)
    font["name"].setName(value, name_id, 1, 0, 0)


def update_names(font: TTFont, style: StyleBuild) -> None:
    postscript_name = f"{FAMILY_COMPACT}-{style.style}"
    full_name = f"{FAMILY_NAME} {style.style}"
    copyright_notice = (
        "Copyright 2026 Holtwood Rounded Notes contributors. "
        "Portions copyright 2014 Sam Radian; portions copyright 2018-2019 Cyano Hao; "
        "portions copyright 2014, 2015, 2018 Adobe."
    )
    description = (
        "Personal composite notes font. Latin letters are derived from Code New Roman "
        "(http://fb.com/Code.New.Roman); CJK glyphs are derived from Resource Han Rounded CN. "
        "The build preserves natural fallback-like widths rather than enforcing a terminal "
        "1:2 cell ratio."
    )

    font["name"].names = []
    values = {
        0: copyright_notice,
        1: FAMILY_NAME,
        2: style.style,
        3: f"{VERSION};{VENDOR};{postscript_name}",
        4: full_name,
        5: f"Version {VERSION}",
        6: postscript_name,
        8: "Holtwood",
        10: description,
        13: "SIL Open Font License 1.1; see bundled upstream license notices.",
        14: "https://scripts.sil.org/OFL",
        16: FAMILY_NAME,
        17: style.style,
    }
    for name_id, value in values.items():
        set_name(font, name_id, value)


def update_metrics_and_flags(font: TTFont, style: StyleBuild) -> None:
    # Scaled equivalent of the Nerd Font Mono metrics: 1884/-514 at UPM 2048.
    # This covers ordinary CJK ink while keeping a compact notes-friendly line box.
    ascent = 920
    descent = -251
    line_gap = 0

    hhea = font["hhea"]
    hhea.ascent = ascent
    hhea.descent = descent
    hhea.lineGap = line_gap
    hhea.advanceWidthMax = max(metrics[0] for metrics in font["hmtx"].metrics.values())

    os2 = font["OS/2"]
    os2.sTypoAscender = ascent
    os2.sTypoDescender = descent
    os2.sTypoLineGap = line_gap
    os2.usWinAscent = ascent
    os2.usWinDescent = -descent
    os2.usWeightClass = style.weight_class
    os2.usWidthClass = 5
    os2.fsType = 0
    os2.achVendID = VENDOR
    os2.xAvgCharWidth = LATIN_TARGET_WIDTH

    fs_selection = 0
    if style.italic:
        fs_selection |= 0x01
    if style.bold:
        fs_selection |= 0x20
    if not style.bold and not style.italic:
        fs_selection |= 0x40
    os2.fsSelection = fs_selection

    os2.recalcUnicodeRanges(font)
    os2.recalcCodePageRanges(font)

    head = font["head"]
    head.created = REPRODUCIBLE_TIMESTAMP
    head.modified = REPRODUCIBLE_TIMESTAMP
    head.macStyle = (0x01 if style.bold else 0) | (0x02 if style.italic else 0)

    post = font["post"]
    post.italicAngle = -11.0 if style.italic else 0.0
    post.isFixedPitch = 0

    panose = os2.panose
    panose.bProportion = 0

    meta = table__m_e_t_a("meta")
    meta.data = {
        "dlng": "Latn, Hans",
        "slng": "Latn, Hans",
    }
    font["meta"] = meta


def build_style(
    style: StyleBuild,
    latin_keep: set[int],
    cjk_keep: set[int],
    cjk_cache: dict[str, TTFont],
) -> tuple[Path, dict[str, object]]:
    started = time.monotonic()
    print(f"[{style.style}] prepare latin")
    latin = prepare_latin(SOURCES / style.latin_file, latin_keep)

    if style.cjk_file not in cjk_cache:
        print(f"[{style.style}] prepare cjk {style.cjk_file}")
        cjk_cache[style.cjk_file] = prepare_cjk(SOURCES / style.cjk_file, cjk_keep)
    cjk = cjk_cache[style.cjk_file]

    print(f"[{style.style}] merge")
    merged = Merger().merge([latin, cjk])

    update_names(merged, style)
    update_metrics_and_flags(merged, style)

    output = DIST / f"{FAMILY_COMPACT}-{style.style}.ttf"
    merged.recalcBBoxes = True
    merged.recalcTimestamp = False
    merged.save(output)
    merged.close()

    elapsed = time.monotonic() - started
    print(f"[{style.style}] wrote {output.relative_to(ROOT)} in {elapsed:.1f}s")

    return output, {
        "style": asdict(style),
        "output": str(output.relative_to(ROOT)),
        "sha256": sha256(output),
        "bytes": output.stat().st_size,
    }


def main() -> int:
    require_sources()
    DIST.mkdir(exist_ok=True)

    latin_keep, cjk_keep, ownership_stats = compute_unicode_ownership()
    print("unicode ownership:", ownership_stats)

    cjk_cache: dict[str, TTFont] = {}
    outputs = []
    for style in STYLES:
        output, record = build_style(style, latin_keep, cjk_keep, cjk_cache)
        outputs.append(record)

    for font in cjk_cache.values():
        font.close()

    input_files = sorted({style.latin_file for style in STYLES} | {style.cjk_file for style in STYLES})
    manifest = {
        "family": FAMILY_NAME,
        "version": VERSION,
        "final_upm": FINAL_UPM,
        "latin_target_width": LATIN_TARGET_WIDTH,
        "width_policy": "natural fallback widths; no enforced 1:2 terminal grid",
        "cjk_priority_codepoints": sorted(f"U+{cp:04X}" for cp in CJK_PRIORITY),
        "unicode_ownership": ownership_stats,
        "inputs": {
            name: {
                "sha256": sha256(SOURCES / name),
                "bytes": (SOURCES / name).stat().st_size,
            }
            for name in input_files
        },
        "outputs": outputs,
    }
    manifest_path = DIST / "build-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {manifest_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1)

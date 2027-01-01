#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Build Ink Round and Clear Round for desktop and web.

The build deliberately emulates ordinary font fallback rather than enforcing a
terminal-style 1:2 Latin:CJK cell ratio. Latin keeps Code New Roman's narrow
monospace advance and CJK keeps Resource Han Rounded's natural full-width advance.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.merge import Merger
from fontTools.misc.timeTools import timestampFromString
from fontTools.pens.ttGlyphPen import TTGlyphPen, TTGlyphPointPen
from fontTools.subset import Options as SubsetOptions
from fontTools.subset import Subsetter
from fontTools.ttLib import TTCollection, TTFont, newTable
from fontTools.ttLib.scaleUpem import scale_upem
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
from fontTools.ttLib.tables._m_e_t_a import table__m_e_t_a
from fontTools.unicodedata import combining, script

from families import FAMILIES, NF_VERSION, WENYUAN_FILE, WENYUAN_URL, Family, ideographs
from boxdrawing import install_box_drawing
from notes import (
    COMPACT_MATH, SYMBOLS, VARIANTS, add_ligatures, add_subscript_n,
    add_symbols, center_check_mark, inherit_mark_anchors, read_variants,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
DIST = ROOT / "dist"

VERSION = "0.6.0"
VENDOR = "HOLT"
FINAL_UPM = 1000
LATIN_SCALE = 1.08
LATIN_SCALED_UPM = round(FINAL_UPM * LATIN_SCALE)
LATIN_TARGET_WIDTH = round(550 * LATIN_SCALE)
ITALIC_ANGLE = -11.0
ITALIC_CARET_RISE = 1000
ITALIC_CARET_RUN = 194
REPRODUCIBLE_TIMESTAMP = timestampFromString("Thu Jan  1 00:00:00 2026")


def parse_font_revision(version: str) -> float:
    """Convert SemVer `major.minor.patch` into OpenType 3-decimal fontRevision."""
    major, minor, patch = (int(part) for part in version.split("."))
    if minor >= 10 or patch >= 100:
        raise ValueError(f"cannot encode {version!r} as 3-decimal fontRevision")
    return round(major + (minor * 100 + patch) / 1000.0, 3)


FONT_REVISION = parse_font_revision(VERSION)

# These shared punctuation and symbol codepoints are much better served by
# Resource Han Rounded's fullwidth CJK forms in Chinese/English notes than by
# Code New Roman's narrow 550-unit monospace cells. Box drawing (U+2500-257F)
# and block elements (U+2580-259F) intentionally stay on the Latin side so
# code-block diagrams align with ASCII and span the exact line box.
CJK_PRIORITY = (
    {
        # Prose punctuation & editorial symbols
        0x00A7,  # § section sign
        0x00B1,  # ± plus-minus sign
        0x00B6,  # ¶ pilcrow sign
        0x00B7,  # · middle dot, often used in Chinese names
        0x00D7,  # × multiplication sign
        0x00F7,  # ÷ division sign
        0x2003,  # EM SPACE (must be 1em / 1000 units, not 550)
        0x2014,  # — em dash
        0x2015,  # ― horizontal bar
        0x2016,  # ‖ double vertical line
        0x2018,  # ‘ left single quotation mark
        0x2019,  # ’ right single quotation mark
        0x201C,  # “ left double quotation mark
        0x201D,  # ” right double quotation mark
        0x2020,  # † dagger
        0x2021,  # ‡ double dagger
        0x2022,  # • bullet
        0x2026,  # … horizontal ellipsis
        0x2030,  # ‰ per mille sign
    }
    | set(range(0x2190, 0x2196))  # ←↑→↓↔↕ arrows (consistent with other RHR arrows)
    | set(range(0x2460, 0x2500))  # ①–⑳, ⓪, ⓫–⓴, ⓿ enclosed alphanumerics
    | set(range(0x25A0, 0x2600))  # ■□▪▫▲▼◊○◌●◦ geometric shapes
    | set(range(0x2600, 0x2700))  # ♀♂♠♣♥♦♪♫ misc symbols (consistent with ♡♢♤♧♩♬)
    | set(range(0x2776, 0x2780))  # ❶–❿ dingbat circled numbers
)

# Source tables stripped before merging so upstream layout/hinting tables with
# incompatible semantics are never mixed. Latin keeps `GDEF` and `GPOS`
# (`mark`/`mkmk`) so combining diacritics position cleanly after 1.08x scaling
# and oblique synthesis; CJK strips its source `GPOS`/`GSUB` and receives our
# synthesized GSUB (dashes, dotless bases, apostrophes) and GPOS chws/halt.
STRIP_LATIN_TABLES = {
    "BASE",
    "DSIG",
    "cvt ",
    "fpgm",
    "gasp",
    "kern",
    "prep",
    "vhea",
    "vmtx",
}

STRIP_CJK_TABLES = STRIP_LATIN_TABLES | {"GDEF", "GPOS", "GSUB"}

USE_TYPO_METRICS = 0x80
WIN_ASCENT = 1160
WIN_DESCENT = 340
STRIKEOUT_POSITION = 320


@dataclass(frozen=True)
class StyleBuild:
    style: str
    file_suffix: str
    latin_file: str
    cjk_file: str
    weight_class: int
    bold: bool = False
    italic: bool = False
    synthesize_oblique: bool = False


STYLES = [
    StyleBuild(
        style="Regular",
        file_suffix="Regular",
        latin_file="CodeNewRoman-Regular.otf",
        cjk_file="ResourceHanRoundedCN-Regular.ttf",
        weight_class=400,
    ),
    StyleBuild(
        style="Bold",
        file_suffix="Bold",
        latin_file="CodeNewRoman-Bold.otf",
        cjk_file="ResourceHanRoundedCN-Bold.ttf",
        weight_class=700,
        bold=True,
    ),
    StyleBuild(
        style="Italic",
        file_suffix="Italic",
        latin_file="CodeNewRoman-Italic.otf",
        cjk_file="ResourceHanRoundedCN-Regular.ttf",
        weight_class=400,
        italic=True,
    ),
    StyleBuild(
        style="Bold Italic",
        file_suffix="BoldItalic",
        latin_file="CodeNewRoman-Bold.otf",
        cjk_file="ResourceHanRoundedCN-Bold.ttf",
        weight_class=700,
        bold=True,
        italic=True,
        synthesize_oblique=True,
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
    required.add(WENYUAN_FILE)
    missing = sorted(name for name in required if not (SOURCES / name).exists())
    if missing:
        raise RuntimeError(
            "missing source fonts: " + ", ".join(missing) + "; run `uv run scripts/download_sources.py` first"
        )


def strip_tables(font: TTFont, tables: set[str]) -> None:
    for tag in list(font.keys()):
        if tag in tables:
            del font[tag]


def subset_font(font: TTFont, unicodes: set[int], layout_features: list[str] | None = None) -> None:
    options = SubsetOptions()
    options.name_IDs = ["*"]
    options.name_legacy = True
    options.name_languages = ["*"]
    options.layout_features = list(layout_features) if layout_features else []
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


def compute_unicode_ownership() -> tuple[set[int], set[int], set[int], dict[str, int]]:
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
    return latin_keep, cjk_keep, priority, stats


def shift_glyph_x(font: TTFont, glyph_name: str, dx: int) -> None:
    """Shift a glyph horizontally by dx while keeping referencing composites unchanged."""
    if dx == 0:
        return
    glyf = font["glyf"]
    glyph = glyf[glyph_name]
    if glyph.numberOfContours > 0:
        coords, _end_pts, _flags = glyph.getCoordinates(glyf)
        coords.translate((dx, 0))
        glyph.coordinates = coords
        glyph.recalcBounds(glyf)
    elif glyph.isComposite():
        for component in glyph.components:
            component.x += dx
        glyph.recalcBounds(glyf)

    # Compensate composite glyphs that reference this glyph (e.g., accented i/j/l)
    # so their base letter and diacritics stay aligned.
    for other_name in font.getGlyphOrder():
        if other_name == glyph_name:
            continue
        other = glyf[other_name]
        if other.isComposite():
            changed = False
            for component in other.components:
                if component.glyphName == glyph_name:
                    component.x -= dx
                    changed = True
            if changed:
                other.recalcBounds(glyf)


def shift_gpos_base_anchors_x(font: TTFont, glyph_name: str, dx: int) -> None:
    """Shift GPOS MarkBasePos base anchors for a horizontally shifted base glyph."""
    if dx == 0 or "GPOS" not in font:
        return
    gpos = font["GPOS"].table
    if not gpos.LookupList:
        return
    for lookup in gpos.LookupList.Lookup:
        if lookup.LookupType != 4:  # MarkBasePos
            continue
        for subtable in lookup.SubTable:
            base_glyphs = subtable.BaseCoverage.glyphs
            if glyph_name not in base_glyphs:
                continue
            idx = base_glyphs.index(glyph_name)
            base_record = subtable.BaseArray.BaseRecord[idx]
            for anchor in base_record.BaseAnchor:
                if anchor is not None:
                    anchor.XCoordinate += dx


def normalize_latin_widths(font: TTFont) -> None:
    cmap = font.getBestCmap()
    for codepoint in range(0x20, 0x7F):
        glyph_name = cmap.get(codepoint)
        if glyph_name is None:
            continue
        old_advance, lsb = font["hmtx"].metrics[glyph_name]
        if old_advance == LATIN_TARGET_WIDTH:
            continue
        dx = round((LATIN_TARGET_WIDTH - old_advance) / 2)
        shift_glyph_x(font, glyph_name, dx)
        shift_gpos_base_anchors_x(font, glyph_name, dx)
        font["hmtx"].metrics[glyph_name] = (LATIN_TARGET_WIDTH, lsb + dx)

    # Keep word, figure and punctuation spaces aligned with Latin cells.
    # The remaining typographic spaces are fractions of the final em.
    space_widths = {
        0x2000: 500, 0x2001: 1000, 0x2002: 500,
        0x2004: 333, 0x2005: 250, 0x2006: 167,
        0x2009: 200, 0x200A: 100, 0x200B: 0,
        0x202F: 200, 0x205F: 222,
    }
    for cp, width in space_widths.items():
        font["hmtx"][cmap[cp]] = (width, 0)


def compose_reiwa(font: TTFont) -> None:
    # RHR 0.990 reserves U+32FF with an empty outline. Match the horizontal
    # two-character arrangement of the preceding era symbols U+337B..U+337E.
    cmap = font.getBestCmap()
    pen = TTGlyphPen(font.getGlyphSet())
    pen.addComponent(cmap[ord("令")], (0.49, 0, 0, 0.94, 0, 18))
    pen.addComponent(cmap[ord("和")], (0.49, 0, 0, 0.94, 520, 18))
    name = cmap[0x32FF]
    glyph = pen.glyph()
    font["glyf"][name] = glyph
    glyph.recalcBounds(font["glyf"])
    font["hmtx"][name] = (FINAL_UPM, glyph.xMin)


def promote_cjk_dash_glyphs(font: TTFont) -> None:
    """Point U+2014/U+2E3A/U+2E3B directly to Resource Han Rounded's centered CJK dash glyphs.

    In Resource Han Rounded CN, cmap[0x2014] is a lower Western em-dash (width ~894),
    and the centered fullwidth 1-em / 2-em / 3-em Chinese dashes are reached via
    GSUB `locl` (ZHS). Baking those localized targets into cmap before stripping
    source GSUB keeps dashes vertically centered even in renderers without `locl`.
    """
    cmap = font.getBestCmap()
    gsub = font["GSUB"].table
    locl_map: dict[str, str] = {}
    for feature_record in gsub.FeatureList.FeatureRecord:
        if feature_record.FeatureTag != "locl":
            continue
        for lookup_index in feature_record.Feature.LookupListIndex:
            lookup = gsub.LookupList.Lookup[lookup_index]
            for subtable in lookup.SubTable:
                mapping = getattr(subtable, "mapping", None)
                if isinstance(mapping, dict):
                    locl_map.update(mapping)

    expected_widths = {
        0x2014: 1000,  # — -> fullwidth centered 1-em dash (uni2015)
        0x2E3A: 2000,  # ⸺ -> seamless centered 2-em dash
        0x2E3B: 3000,  # ⸻ -> seamless centered 3-em dash
    }
    replacements: dict[int, str] = {}
    for codepoint, expected_width in expected_widths.items():
        source_glyph = cmap.get(codepoint)
        if source_glyph is None:
            raise RuntimeError(f"missing U+{codepoint:04X} in CJK source font")
        target_glyph = locl_map.get(source_glyph)
        if target_glyph is None:
            raise RuntimeError(f"missing GSUB locl target for U+{codepoint:04X} ({source_glyph})")
        actual_width = font["hmtx"].metrics[target_glyph][0]
        if actual_width != expected_width:
            raise RuntimeError(
                f"unexpected width {actual_width} for U+{codepoint:04X} locl glyph {target_glyph} "
                f"(expected {expected_width})"
            )
        replacements[codepoint] = target_glyph

    for table in font["cmap"].tables:
        if not table.isUnicode():
            continue
        for codepoint, target_glyph in replacements.items():
            if codepoint in table.cmap:
                table.cmap[codepoint] = target_glyph


def extract_rhr_halt_classes(font: TTFont) -> dict[int, tuple[int, int]]:
    """Extract per-codepoint (XPlacement, XAdvance) offsets from RHR's GPOS `halt`."""
    cmap = font.getBestCmap()
    glyph_to_cps: dict[str, list[int]] = {}
    for cp, glyph_name in cmap.items():
        glyph_to_cps.setdefault(glyph_name, []).append(cp)

    gpos = font["GPOS"].table
    lookup_indices = sorted(
        {
            lookup_index
            for feature_record in gpos.FeatureList.FeatureRecord
            if feature_record.FeatureTag == "halt"
            for lookup_index in feature_record.Feature.LookupListIndex
        }
    )
    cp_halt: dict[int, tuple[int, int]] = {}
    for lookup_index in lookup_indices:
        lookup = gpos.LookupList.Lookup[lookup_index]
        for subtable in lookup.SubTable:
            if lookup.LookupType != 1 or not subtable.Coverage:
                continue
            for idx, glyph_name in enumerate(subtable.Coverage.glyphs):
                value = subtable.Value if subtable.Format == 1 else subtable.Value[idx]
                x_placement = getattr(value, "XPlacement", 0) or 0
                x_advance = getattr(value, "XAdvance", 0) or 0
                for cp in glyph_to_cps.get(glyph_name, []):
                    cp_halt[cp] = (x_placement, x_advance)
    if not cp_halt:
        raise RuntimeError("failed to extract GPOS halt rules from CJK source font")
    return cp_halt


def oblique_gpos_anchors(font: TTFont, slope: float, y_pivot: float, slanted_glyphs: set[str]) -> None:
    """Shear GPOS mark/mkmk anchor coordinates to match oblique-slanted outlines."""
    if "GPOS" not in font:
        return
    gpos = font["GPOS"].table
    if not gpos.LookupList:
        return

    def shear_anchor(anchor: object | None) -> None:
        if anchor is None:
            return
        anchor.XCoordinate = round(anchor.XCoordinate + (anchor.YCoordinate - y_pivot) * slope)

    for lookup in gpos.LookupList.Lookup:
        for subtable in lookup.SubTable:
            if lookup.LookupType == 4:  # MarkBasePos
                for gname, mark_rec in zip(subtable.MarkCoverage.glyphs, subtable.MarkArray.MarkRecord):
                    if gname in slanted_glyphs:
                        shear_anchor(mark_rec.MarkAnchor)
                for gname, base_rec in zip(subtable.BaseCoverage.glyphs, subtable.BaseArray.BaseRecord):
                    if gname in slanted_glyphs:
                        for anchor in base_rec.BaseAnchor:
                            shear_anchor(anchor)
            elif lookup.LookupType == 6:  # MarkMarkPos
                for gname, mark_rec in zip(subtable.Mark1Coverage.glyphs, subtable.Mark1Array.MarkRecord):
                    if gname in slanted_glyphs:
                        shear_anchor(mark_rec.MarkAnchor)
                for gname, mark2_rec in zip(subtable.Mark2Coverage.glyphs, subtable.Mark2Array.Mark2Record):
                    if gname in slanted_glyphs:
                        for anchor in mark2_rec.Mark2Anchor:
                            shear_anchor(anchor)


def oblique_latin_font(font: TTFont, angle_degrees: float = abs(ITALIC_ANGLE)) -> None:
    """Slant Latin outlines by +angle_degrees around x-height/2 while keeping box drawing upright."""
    slope = math.tan(math.radians(angle_degrees))
    cmap = font.getBestCmap()
    y_pivot = measure_glyph_ymax(font, "x") / 2.0

    # Match Code New Roman Italic by keeping Box Drawing & Block Elements upright.
    upright_glyphs = {cmap[cp] for cp in range(0x2500, 0x25A0) if cp in cmap}
    upright_glyphs.add(".notdef")

    glyf = font["glyf"]
    hmtx = font["hmtx"].metrics
    slanted_glyphs: set[str] = set()

    # Pass 1: slant all non-upright simple glyphs around (x, y_pivot).
    for glyph_name in font.getGlyphOrder():
        if glyph_name in upright_glyphs:
            continue
        glyph = glyf[glyph_name]
        if glyph.numberOfContours > 0:
            coords, _end_pts, _flags = glyph.getCoordinates(glyf)
            for idx, (x, y) in enumerate(coords):
                coords[idx] = (round(x + (y - y_pivot) * slope), y)
            glyph.coordinates = coords
            glyph.recalcBounds(glyf)
            adv, _lsb = hmtx[glyph_name]
            hmtx[glyph_name] = (adv, glyph.xMin)
            slanted_glyphs.add(glyph_name)

    # Pass 2: slant composite component offsets linearly (dx' = dx + dy * slope)
    # so base letters and diacritics remain aligned.
    for glyph_name in font.getGlyphOrder():
        if glyph_name in upright_glyphs:
            continue
        glyph = glyf[glyph_name]
        if glyph.isComposite():
            changed = False
            for component in glyph.components:
                if hasattr(component, "transform"):
                    raise RuntimeError(f"unexpected transformed composite in oblique synthesis: {glyph_name}")
                if component.glyphName in slanted_glyphs:
                    component.x = round(component.x + component.y * slope)
                    changed = True
            if changed:
                glyph.recalcBounds(glyf)
                adv, _lsb = hmtx[glyph_name]
                hmtx[glyph_name] = (adv, glyph.xMin)
                slanted_glyphs.add(glyph_name)

    oblique_gpos_anchors(font, slope, y_pivot, slanted_glyphs)


def prepare_latin(path: Path, keep: set[int], synthesize_oblique: bool = False) -> tuple[TTFont, dict]:
    font = TTFont(path)
    strip_tables(font, STRIP_LATIN_TABLES)
    # Scale directly from upstream UPM (2048) to FINAL_UPM * LATIN_SCALE in a
    # single rounding pass, then stamp FINAL_UPM so Latin glyphs and GPOS
    # mark/mkmk anchors gain the exact optical scale factor without
    # double-rounding outlines.
    if font["head"].unitsPerEm != LATIN_SCALED_UPM:
        scale_upem(font, LATIN_SCALED_UPM)
    font["head"].unitsPerEm = FINAL_UPM
    normalize_latin_widths(font)
    if synthesize_oblique:
        oblique_latin_font(font)
    # These three simple outlines lose cmap ownership to the full-width forms.
    cmap = font.getBestCmap()
    compact = {ord(ch): font["glyf"][cmap[ord(ch)]] for ch in COMPACT_MATH}
    subset_font(font, keep, layout_features=["mark", "mkmk", *VARIANTS])
    return font, compact


def apply_wenyuan(font: TTFont, weight: int) -> None:
    cmap = font.getBestCmap()
    counts = Counter(cmap.values())
    with TTFont(SOURCES / WENYUAN_FILE) as source:
        src = source.getBestCmap()
        glyphs = source.getGlyphSet(location={"wght": weight, "ital": 0})
        for cp in sorted(ideographs(set(src))):
            pen = TTGlyphPointPen(None)
            glyphs[src[cp]].drawPoints(pen)
            glyph = pen.glyph()
            if glyph.numberOfContours <= 0:
                raise ValueError(f"Expected a simple Han outline at U+{cp:04X}")
            glyph.recalcBounds(None)
            # Split aliases to leave radicals and compatibility forms untouched.
            name = cmap.get(cp)
            if name is None or counts[name] > 1:
                name = f"han{cp:X}"
            font["glyf"][name] = glyph
            font["hmtx"][name] = (FINAL_UPM, glyph.xMin)
            cmap[cp] = name
    font.setGlyphOrder(font["glyf"].glyphOrder)
    rebuild_unicode_cmap(font)


def prepare_cjk(path: Path, keep: set[int], weight: int | None) -> tuple[TTFont, dict[int, tuple[int, int]]]:
    font = TTFont(path)
    cp_halt = extract_rhr_halt_classes(font)
    promote_cjk_dash_glyphs(font)
    strip_tables(font, STRIP_CJK_TABLES)
    if font["head"].unitsPerEm != FINAL_UPM:
        raise AssertionError(f"{path.name} has unexpected UPM {font['head'].unitsPerEm}")
    subset_font(font, keep)
    if weight is not None:
        apply_wenyuan(font, weight)
    compose_reiwa(font)
    return font, cp_halt


def rebuild_unicode_cmap(font: TTFont) -> None:
    """Emit complete Unicode (platform 0) and Windows (platform 3) cmap subtables."""
    best = dict(font.getBestCmap())
    bmp = {cp: glyph for cp, glyph in best.items() if cp <= 0xFFFF}
    has_non_bmp = any(cp > 0xFFFF for cp in best)

    specs: list[tuple[int, int, int, dict[int, str]]] = [
        (4, 0, 3, bmp),
        (4, 3, 1, bmp),
    ]
    if has_non_bmp:
        specs.extend(
            [
                (12, 0, 4, best),
                (12, 3, 10, best),
            ]
        )

    subtables = []
    for fmt, platform_id, plat_enc_id, mapping in sorted(specs, key=lambda item: (item[1], item[2])):
        subtable = CmapSubtable.newSubtable(fmt)
        subtable.platformID = platform_id
        subtable.platEncID = plat_enc_id
        subtable.language = 0
        subtable.cmap = dict(mapping)
        subtables.append(subtable)

    cmap_table = newTable("cmap")
    cmap_table.tableVersion = 0
    cmap_table.tables = subtables
    font["cmap"] = cmap_table


def build_gsub(font: TTFont, variants: dict[str, dict[str, str]], ligatures: dict[str, str]) -> None:
    cmap = font.getBestCmap()
    letters = sorted({
        name for cp, name in cmap.items()
        if cp < 0xFF00 and chr(cp).isalpha() and script(chr(cp)) == "Latn"
    })
    above_marks = sorted({name for cp, name in cmap.items() if combining(chr(cp)) == 230})
    digits = sorted({cmap[cp] for cp in range(ord("0"), ord("9") + 1) if cp in cmap})
    word_or_digits = sorted({
        name
        for cp, name in cmap.items()
        if chr(cp).isalnum() or combining(chr(cp)) or cp == 0x5F
    })
    quote = cmap[0x2019]
    narrow = cmap[0x02BC]
    ascii_s = sorted({cmap[cp] for cp in (ord("s"), ord("S")) if cp in cmap})
    dash1 = cmap[0x2014]
    dash1_alt = cmap[0x2015]
    dash2 = cmap[0x2E3A]
    dash3 = cmap[0x2E3B]

    rules = [
        f"    sub {dash1} {dash1} {dash1} by {dash3};",
        f"    sub {dash1} {dash1} by {dash2};",
    ]
    if dash1_alt != dash1:
        rules.extend(
            [
                f"    sub {dash1_alt} {dash1_alt} {dash1_alt} by {dash3};",
                f"    sub {dash1_alt} {dash1_alt} by {dash2};",
            ]
        )

    optional = []
    for tag in VARIANTS:
        optional.append(f"feature {tag} {{")
        optional.extend(f"    sub {base} by {alt};" for base, alt in variants[tag].items())
        optional.append(f"}} {tag};")
    optional.append("feature dlig {")
    for text, target in ligatures.items():
        sequence = " ".join(cmap[ord(c)] for c in text)
        optional.append(f"    sub {sequence} by {target};")
    optional.append("} dlig;")

    feature_code = "\n".join(
        [
            "languagesystem DFLT dflt;",
            "languagesystem hani dflt;",
            "languagesystem hani ZHS;",
            "languagesystem latn dflt;",
            "",
            f"@LatinLetters = [{' '.join(letters)}];",
            f"@AboveMarks = [{' '.join(above_marks)}];",
            "feature ccmp {",
            *rules,
            f"    sub {cmap[ord('i')]}' @AboveMarks by {cmap[0x0131]};",
            f"    sub {cmap[ord('j')]}' @AboveMarks by {cmap[0x0237]};",
            "} ccmp;",
            # Code New Roman's U+02BC has the same outline as its U+2019.
            "feature calt {",
            f"    sub @LatinLetters {cmap[0x2019]}' @LatinLetters by {cmap[0x02BC]};",
            "} calt;",
            f"@Digits = [{' '.join(digits)}];",
            f"@WordOrDigit = [{' '.join(word_or_digits)}];",
            f"@AsciiS = [{' '.join(ascii_s)}];",
            "feature ss10 {",
            # A word-final apostrophe is indistinguishable from a closing
            # quote locally. Only recognize complete ’90s and 2026’s forms.
            f"    ignore sub @WordOrDigit {quote}' @Digits;",
            f"    ignore sub {quote}' @Digits @Digits @AsciiS @WordOrDigit;",
            f"    sub {quote}' @Digits @Digits @AsciiS by {narrow};",
            f"    ignore sub @WordOrDigit @Digits @Digits @Digits @Digits {quote}' @AsciiS;",
            f"    ignore sub @Digits {quote}' @AsciiS @WordOrDigit;",
            f"    sub @Digits @Digits @Digits @Digits {quote}' @AsciiS by {narrow};",
            "} ss10;",
            *optional,
            "",
        ]
    )
    addOpenTypeFeaturesFromString(font, feature_code, tables=["GSUB"])


def append_gpos_table(target_font: TTFont, extra_gpos: object) -> None:
    """Append extra GPOS lookups/features (chws/halt) onto an existing GPOS table (mark/mkmk)."""
    if "GPOS" not in target_font:
        target_font["GPOS"] = extra_gpos
        return

    base = target_font["GPOS"].table
    extra = extra_gpos.table
    lookup_offset = len(base.LookupList.Lookup)

    # 1. Offset nested LookupListIndex references inside contextual lookups (e.g. chws -> halt).
    for lookup in extra.LookupList.Lookup:
        if lookup.LookupType in (7, 8):  # ContextPos / ChainContextPos
            for subtable in lookup.SubTable:
                for pos_rec in getattr(subtable, "PosLookupRecord", []) or []:
                    pos_rec.LookupListIndex += lookup_offset
                for rule_set in getattr(subtable, "ChainPosRuleSet", []) or []:
                    if not rule_set:
                        continue
                    for rule in rule_set.ChainPosRule:
                        for pos_rec in rule.PosLookupRecord:
                            pos_rec.LookupListIndex += lookup_offset
    base.LookupList.Lookup.extend(extra.LookupList.Lookup)
    base.LookupList.LookupCount = len(base.LookupList.Lookup)

    # 2. Append FeatureRecords with offset lookup indices.
    feature_offset = len(base.FeatureList.FeatureRecord)
    extra_feat_index_map: dict[int, int] = {}
    for old_idx, feat_rec in enumerate(extra.FeatureList.FeatureRecord):
        feat_rec.Feature.LookupListIndex = [
            li + lookup_offset for li in feat_rec.Feature.LookupListIndex
        ]
        new_idx = feature_offset + old_idx
        extra_feat_index_map[old_idx] = new_idx
        base.FeatureList.FeatureRecord.append(feat_rec)
    base.FeatureList.FeatureCount = len(base.FeatureList.FeatureRecord)

    # Identify existing mark/mkmk feature indices on latn default so DFLT also inherits them.
    latn_mark_feats: list[int] = []
    for sr in base.ScriptList.ScriptRecord:
        if sr.ScriptTag == "latn" and sr.Script.DefaultLangSys:
            for fi in sr.Script.DefaultLangSys.FeatureIndex:
                if base.FeatureList.FeatureRecord[fi].FeatureTag in ("mark", "mkmk"):
                    latn_mark_feats.append(fi)

    # 3. Merge ScriptList cleanly.
    base_scripts = {sr.ScriptTag: sr for sr in base.ScriptList.ScriptRecord}
    for extra_sr in extra.ScriptList.ScriptRecord:
        tag = extra_sr.ScriptTag
        if tag in base_scripts:
            target_script = base_scripts[tag].Script
            if extra_sr.Script.DefaultLangSys:
                extra_fidxs = [extra_feat_index_map[fi] for fi in extra_sr.Script.DefaultLangSys.FeatureIndex]
                if target_script.DefaultLangSys:
                    target_script.DefaultLangSys.FeatureIndex = sorted(
                        set(target_script.DefaultLangSys.FeatureIndex) | set(extra_fidxs)
                    )
                    target_script.DefaultLangSys.FeatureCount = len(target_script.DefaultLangSys.FeatureIndex)
                for lsr in target_script.LangSysRecord:
                    lsr.LangSys.FeatureIndex = sorted(set(lsr.LangSys.FeatureIndex) | set(extra_fidxs))
                    lsr.LangSys.FeatureCount = len(lsr.LangSys.FeatureIndex)
        else:
            if extra_sr.Script.DefaultLangSys:
                mapped = [extra_feat_index_map[fi] for fi in extra_sr.Script.DefaultLangSys.FeatureIndex]
                if tag == "DFLT":
                    mapped = sorted(set(mapped) | set(latn_mark_feats))
                extra_sr.Script.DefaultLangSys.FeatureIndex = mapped
                extra_sr.Script.DefaultLangSys.FeatureCount = len(mapped)
            for lsr in extra_sr.Script.LangSysRecord:
                mapped = [extra_feat_index_map[fi] for fi in lsr.LangSys.FeatureIndex]
                lsr.LangSys.FeatureIndex = mapped
                lsr.LangSys.FeatureCount = len(mapped)
            base.ScriptList.ScriptRecord.append(extra_sr)

    base.ScriptList.ScriptRecord.sort(key=lambda sr: sr.ScriptTag)
    base.ScriptList.ScriptCount = len(base.ScriptList.ScriptRecord)


def add_chws_and_halt_gpos(
    font: TTFont,
    cp_halt: dict[int, tuple[int, int]],
    cjk_keep: set[int],
) -> None:
    """Synthesize standard GPOS `chws` (contextual) + `halt` (half-width) features."""
    cmap = font.getBestCmap()
    hmtx = font["hmtx"].metrics

    open_glyphs: list[str] = []
    close_glyphs: list[str] = []
    mid_glyphs: list[str] = []
    seen: set[str] = set()

    for cp in sorted(cp_halt):
        if cp not in cjk_keep or cp not in cmap:
            continue
        glyph_name = cmap[cp]
        if glyph_name in seen:
            continue
        if hmtx[glyph_name][0] != FINAL_UPM:
            continue
        xp, xa = cp_halt[cp]
        if xa != -500:
            continue
        seen.add(glyph_name)
        if xp == -500:
            open_glyphs.append(glyph_name)
        elif xp == 0:
            close_glyphs.append(glyph_name)
        elif xp == -250:
            mid_glyphs.append(glyph_name)

    if not open_glyphs or not close_glyphs:
        raise RuntimeError("incomplete GPOS chws punctuation classes")

    lines = [
        "languagesystem DFLT dflt;",
        "languagesystem hani dflt;",
        "languagesystem hani ZHS;",
        "languagesystem latn dflt;",
        "",
        f"@CHWS_OPEN = [{' '.join(open_glyphs)}];",
        f"@CHWS_CLOSE = [{' '.join(close_glyphs)}];",
    ]
    if mid_glyphs:
        lines.append(f"@CHWS_MID = [{' '.join(mid_glyphs)}];")

    lines.extend(
        [
            "",
            "lookup halt_open {",
            "    pos @CHWS_OPEN <-500 0 -500 0>;",
            "} halt_open;",
            "",
            "lookup halt_close {",
            "    pos @CHWS_CLOSE <0 0 -500 0>;",
            "} halt_close;",
        ]
    )
    if mid_glyphs:
        lines.extend(
            [
                "",
                "lookup halt_mid {",
                "    pos @CHWS_MID <-250 0 -500 0>;",
                "} halt_mid;",
            ]
        )

    lines.extend(
        [
            "",
            "feature halt {",
            "    lookup halt_open;",
            "    lookup halt_close;",
            *(["    lookup halt_mid;"] if mid_glyphs else []),
            "} halt;",
            "",
            "feature chws {",
            "    pos @CHWS_CLOSE' lookup halt_close @CHWS_CLOSE;",
            "    pos @CHWS_CLOSE' lookup halt_close @CHWS_OPEN;",
            "    pos @CHWS_OPEN @CHWS_OPEN' lookup halt_open;",
        ]
    )
    if mid_glyphs:
        lines.extend(
            [
                "    pos @CHWS_CLOSE' lookup halt_close @CHWS_MID;",
                "    pos @CHWS_MID @CHWS_OPEN' lookup halt_open;",
            ]
        )
    lines.extend(["} chws;", ""])

    # Build chws/halt onto a lightweight shell TTFont sharing the exact glyph
    # order, then append cleanly onto the existing GPOS (preserving mark/mkmk).
    shell = TTFont()
    shell.setGlyphOrder(font.getGlyphOrder())
    addOpenTypeFeaturesFromString(shell, "\n".join(lines), tables=["GPOS"])
    append_gpos_table(font, shell["GPOS"])
    shell.close()


def set_name(font: TTFont, name_id: int, value: str) -> None:
    font["name"].setName(value, name_id, 3, 1, 0x409)


def update_names(font: TTFont, style: StyleBuild, family: Family) -> None:
    postscript_name = f"{family.compact}-{style.file_suffix}"
    full_name = family.name if style.style == "Regular" else f"{family.name} {style.style}"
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

    if family.wenyuan_weights:
        weight = family.wenyuan_weights[1] if style.bold else family.wenyuan_weights[0]
        copyright_notice += " Portions copyright 2024-2026 Takushun Wu. See licenses/WenYuan-LICENSE.md."
        description += f" Han ideographs use WenYuan Rounded SC v1.110 (wght {weight}) where available."

    if family.nerd:
        copyright_notice += " Icons: Ryan McIntyre and upstream contributors. See licenses/nerd-fonts/."
        description += f" Selected private-use icons from Nerd Fonts v{NF_VERSION} for desktop use."

    font["name"].names = []
    values = {
        0: copyright_notice,
        1: family.name,
        2: style.style,
        3: f"{FONT_REVISION:.3f};{VENDOR};{postscript_name}",
        4: full_name,
        5: f"Version {FONT_REVISION:.3f}",
        6: postscript_name,
        8: "Holtwood",
        10: description,
        13: "SIL Open Font License 1.1; see bundled upstream license notices.",
        14: "https://scripts.sil.org/OFL",
    }
    for name_id, value in values.items():
        set_name(font, name_id, value)

    zh_style = {"Regular": "常规", "Bold": "粗体", "Italic": "斜体", "Bold Italic": "粗斜体"}[style.style]
    zh_full = family.chinese if style.style == "Regular" else f"{family.chinese} {zh_style}"
    for name_id, text in ((1, family.chinese), (2, zh_style), (4, zh_full)):
        font["name"].setName(text, name_id, 3, 1, 0x0804)


def measure_glyph_ymax(font: TTFont, char: str) -> int:
    glyph_name = font.getBestCmap()[ord(char)]
    glyph = font["glyf"][glyph_name]
    glyph.recalcBounds(font["glyf"])
    return int(glyph.yMax)


def update_metrics_and_flags(font: TTFont, style: StyleBuild) -> None:
    # Scaled equivalent of the Nerd Font Mono metrics: 1884/-514 at UPM 2048.
    # This keeps a compact notes-friendly line box across platforms via
    # USE_TYPO_METRICS while usWinAscent/usWinDescent cover all horizontal glyphs
    # without Windows GDI clipping.
    ascent = 920
    descent = -251
    line_gap = 0

    hhea = font["hhea"]
    hhea.ascent = ascent
    hhea.descent = descent
    hhea.lineGap = line_gap
    hhea.advanceWidthMax = max(metrics[0] for metrics in font["hmtx"].metrics.values())
    if style.italic:
        hhea.caretSlopeRise = ITALIC_CARET_RISE
        hhea.caretSlopeRun = ITALIC_CARET_RUN
        hhea.caretOffset = 0
    else:
        hhea.caretSlopeRise = 1
        hhea.caretSlopeRun = 0
        hhea.caretOffset = 0

    os2 = font["OS/2"]
    os2.version = 4
    os2.sTypoAscender = ascent
    os2.sTypoDescender = descent
    os2.sTypoLineGap = line_gap
    os2.usWinAscent = WIN_ASCENT
    os2.usWinDescent = WIN_DESCENT
    os2.usWeightClass = style.weight_class
    os2.usWidthClass = 5
    os2.fsType = 0
    os2.achVendID = VENDOR
    os2.xAvgCharWidth = LATIN_TARGET_WIDTH
    os2.sxHeight = measure_glyph_ymax(font, "x")
    os2.sCapHeight = measure_glyph_ymax(font, "H")
    os2.yStrikeoutPosition = STRIKEOUT_POSITION

    fs_selection = USE_TYPO_METRICS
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
    head.fontRevision = FONT_REVISION
    head.created = REPRODUCIBLE_TIMESTAMP
    head.modified = REPRODUCIBLE_TIMESTAMP
    head.macStyle = (0x01 if style.bold else 0) | (0x02 if style.italic else 0)

    post = font["post"]
    post.italicAngle = ITALIC_ANGLE if style.italic else 0.0
    post.isFixedPitch = 0

    panose = os2.panose
    panose.bProportion = 0
    panose.bLetterForm = 10 if style.italic else 3

    gasp = newTable("gasp")
    gasp.version = 1
    # Grayscale + ClearType symmetric smoothing, no gridfit (unhinted outlines).
    gasp.gaspRange = {0xFFFF: 0x000A}
    font["gasp"] = gasp

    meta = table__m_e_t_a("meta")
    meta.data = {
        "dlng": "Latn, Hans",
        "slng": "Latn, Hans, Hant, Jpan",
    }
    font["meta"] = meta


def build_style(
    family: Family,
    style: StyleBuild,
    latin_keep: set[int],
    cjk_keep: set[int],
    cjk_cache: dict[str, tuple[TTFont, dict[int, tuple[int, int]]]],
) -> tuple[Path, dict[str, object]]:
    started = time.monotonic()
    print(f"[{style.style}] prepare latin")
    latin, compact = prepare_latin(
        SOURCES / style.latin_file,
        latin_keep,
        synthesize_oblique=style.synthesize_oblique,
    )

    if style.cjk_file not in cjk_cache:
        print(f"[{style.style}] prepare cjk {style.cjk_file}")
        weights = family.wenyuan_weights
        weight = weights[1 if style.bold else 0] if weights else None
        cjk_cache[style.cjk_file] = prepare_cjk(SOURCES / style.cjk_file, cjk_keep, weight)
    cjk, cp_halt = cjk_cache[style.cjk_file]

    print(f"[{style.style}] merge")
    merged = Merger().merge([latin, cjk])

    # Merger serializes its inputs and renames unencoded glyphs.
    variants = read_variants(merged)
    inherit_mark_anchors(merged, variants)
    center_check_mark(merged)
    install_box_drawing(merged, SOURCES / style.cjk_file, SOURCES / "CodeNewRoman-Regular.otf")
    add_symbols(merged, style.bold)
    add_subscript_n(merged)
    rebuild_unicode_cmap(merged)
    cmap = merged.getBestCmap()
    for base, sup, sub in zip("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹", "₀₁₂₃₄₅₆₇₈₉"):
        variants["sups"][cmap[ord(base)]] = cmap[ord(sup)]
        variants["subs"][cmap[ord(base)]] = cmap[ord(sub)]
    for base, sub in zip("aeoxn", "ₐₑₒₓₙ"):
        variants["subs"][cmap[ord(base)]] = cmap[ord(sub)]
    variants["ss09"] = {}
    for cp, glyph in compact.items():
        name = f"math{cp:04X}"
        merged["glyf"][name] = glyph
        merged["hmtx"][name] = (LATIN_TARGET_WIDTH, glyph.xMin)
        variants["ss09"][cmap[cp]] = name
    ligatures = add_ligatures(merged)
    merged.setGlyphOrder(merged["glyf"].glyphOrder)
    build_gsub(merged, variants, ligatures)
    add_chws_and_halt_gpos(merged, cp_halt, cjk_keep)
    update_names(merged, style, family)
    update_metrics_and_flags(merged, style)

    output = DIST / f"{family.compact}-{style.file_suffix}.ttf"
    merged.recalcBBoxes = True
    merged.recalcTimestamp = False
    merged.save(output)
    merged.close()
    latin.close()

    elapsed = time.monotonic() - started
    print(f"[{style.style}] wrote {output.relative_to(ROOT)} in {elapsed:.1f}s")

    return output, {
        "style": asdict(style),
        "output": str(output.relative_to(ROOT)),
        "sha256": sha256(output),
        "bytes": output.stat().st_size,
    }


def remap_gdef_and_gpos_glyphs(font: TTFont, rename_map: dict[str, str]) -> None:
    """Remap glyph names inside GDEF and GPOS for an italic TTC face."""
    if "GDEF" in font and font["GDEF"].table.GlyphClassDef:
        old_defs = font["GDEF"].table.GlyphClassDef.classDefs
        font["GDEF"].table.GlyphClassDef.classDefs = {
            rename_map.get(gn, gn): cls for gn, cls in old_defs.items()
        }

    if "GPOS" not in font or not font["GPOS"].table.LookupList:
        return

    def remap_cov(cov: object | None) -> None:
        if cov is not None and getattr(cov, "glyphs", None) is not None:
            cov.glyphs = [rename_map.get(gn, gn) for gn in cov.glyphs]

    for lookup in font["GPOS"].table.LookupList.Lookup:
        for subtable in lookup.SubTable:
            remap_cov(getattr(subtable, "Coverage", None))
            remap_cov(getattr(subtable, "MarkCoverage", None))
            remap_cov(getattr(subtable, "BaseCoverage", None))
            remap_cov(getattr(subtable, "Mark1Coverage", None))
            remap_cov(getattr(subtable, "Mark2Coverage", None))
            for attr in ("BacktrackCoverage", "InputCoverage", "LookAheadCoverage"):
                for cov in getattr(subtable, attr, None) or []:
                    remap_cov(cov)


def build_shared_ttc_pair(
    upright_path: Path,
    italic_path: Path,
    latin_keep: set[int],
) -> tuple[TTFont, TTFont]:
    """Create an upright + italic TTC face pair sharing one identical CJK `glyf` table."""
    italic_src = TTFont(italic_path)
    ttc_upright = TTFont(upright_path)
    ttc_italic = TTFont(upright_path)

    upright_cmap = ttc_upright.getBestCmap()
    italic_cmap = italic_src.getBestCmap()
    italic_glyf = italic_src["glyf"]

    # Collect all italic Latin glyphs and their composite components recursively.
    italic_latin_glyphs: set[str] = set()
    queue = [italic_cmap[cp] for cp in sorted(latin_keep) if cp in italic_cmap]
    # Unencoded variants and discretionary ligatures also need italic outlines.
    variants = read_variants(italic_src)
    for tag, forms in variants.items():
        if tag != "ss09":  # Full-width math inputs belong to the shared CJK face.
            queue.extend(forms)
        queue.extend(forms.values())
    gsub = italic_src["GSUB"].table
    dlig = next(rec.Feature for rec in gsub.FeatureList.FeatureRecord if rec.FeatureTag == "dlig")
    chars = {name: chr(cp) for cp, name in italic_cmap.items() if cp < 128}
    ligatures = {}
    for index in dlig.LookupListIndex:
        for sub in gsub.LookupList.Lookup[index].SubTable:
            for first, records in sub.ligatures.items():
                for lig in records:
                    text = "".join(chars[g] for g in [first, *lig.Component])
                    ligatures[text] = lig.LigGlyph
                    queue.append(lig.LigGlyph)
    while queue:
        glyph_name = queue.pop()
        if glyph_name in italic_latin_glyphs:
            continue
        italic_latin_glyphs.add(glyph_name)
        glyph = italic_glyf[glyph_name]
        if glyph.isComposite():
            for comp in glyph.components:
                if comp.glyphName not in italic_latin_glyphs:
                    queue.append(comp.glyphName)

    ordered_ital = [gn for gn in italic_src.getGlyphOrder() if gn in italic_latin_glyphs]
    existing_order = list(ttc_upright.getGlyphOrder())
    existing_set = set(existing_order)

    ital_rename: dict[str, str] = {}
    for gn in ordered_ital:
        candidate = f"{gn}.ital"
        if candidate in existing_set:
            raise RuntimeError(f"TTC glyph name collision for {candidate}")
        ital_rename[gn] = candidate

    shared_order = existing_order + [ital_rename[gn] for gn in ordered_ital]
    if len(shared_order) >= 65535:
        raise RuntimeError(f"TTC shared glyph count {len(shared_order)} reaches 65535 limit")

    # Pre-clone renamed italic glyphs and metrics so both faces receive identical copies.
    cloned_glyphs: dict[str, object] = {}
    cloned_metrics: dict[str, tuple[int, int]] = {}
    for gn in ordered_ital:
        new_name = ital_rename[gn]
        glyph_copy = copy.deepcopy(italic_glyf[gn])
        if glyph_copy.isComposite():
            for comp in glyph_copy.components:
                comp.glyphName = ital_rename[comp.glyphName]
        cloned_glyphs[new_name] = glyph_copy
        cloned_metrics[new_name] = italic_src["hmtx"].metrics[gn]

    for face in (ttc_upright, ttc_italic):
        face.setGlyphOrder(shared_order)
        glyf = face["glyf"]
        hmtx = face["hmtx"].metrics
        for new_name in (ital_rename[gn] for gn in ordered_ital):
            glyf[new_name] = copy.deepcopy(cloned_glyphs[new_name])
            hmtx[new_name] = cloned_metrics[new_name]
        face["maxp"].numGlyphs = len(shared_order)

    # Remap only Latin codepoints in the italic face's cmap to the `.ital` glyphs.
    merged_italic_cmap = dict(upright_cmap)
    for cp in latin_keep:
        if cp in italic_cmap:
            merged_italic_cmap[cp] = ital_rename[italic_cmap[cp]]
    for subtable in ttc_italic["cmap"].tables:
        if subtable.isUnicode():
            subtable.cmap = {
                cp: gn for cp, gn in merged_italic_cmap.items() if subtable.format == 12 or cp <= 0xFFFF
            }
    rebuild_unicode_cmap(ttc_italic)
    # The italic face needs its own contextual rules referencing .ital glyph IDs.
    variant_inputs = dict(ital_rename)
    for ch in COMPACT_MATH:
        variant_inputs[italic_cmap[ord(ch)]] = upright_cmap[ord(ch)]
    build_gsub(
        ttc_italic,
        {tag: {variant_inputs[k]: ital_rename[v] for k, v in forms.items()} for tag, forms in variants.items()},
        {text: ital_rename[name] for text, name in ligatures.items()},
    )

    # Map italic_src glyph names (both renamed Latin `.ital` and shared CJK)
    # onto the shared glyph order for italic GDEF/GPOS.
    full_rename = dict(ital_rename)
    for cp, ital_gn in italic_cmap.items():
        if cp not in latin_keep and cp in upright_cmap and ital_gn not in full_rename:
            full_rename[ital_gn] = upright_cmap[cp]

    for tag in ("name", "OS/2", "post", "GDEF", "GPOS"):
        if tag in italic_src:
            ttc_italic[tag] = copy.deepcopy(italic_src[tag])
    remap_gdef_and_gpos_glyphs(ttc_italic, full_rename)

    shared_adv_max = max(m[0] for m in ttc_upright["hmtx"].metrics.values())
    ttc_upright["hhea"].advanceWidthMax = shared_adv_max

    ttc_italic["hhea"] = copy.deepcopy(italic_src["hhea"])
    ttc_italic["hhea"].advanceWidthMax = shared_adv_max

    ttc_italic["head"].fontRevision = FONT_REVISION
    ttc_italic["head"].macStyle = italic_src["head"].macStyle
    ttc_italic["head"].created = REPRODUCIBLE_TIMESTAMP
    ttc_italic["head"].modified = REPRODUCIBLE_TIMESTAMP

    for face in (ttc_upright, ttc_italic):
        face.recalcBBoxes = True
        face.recalcTimestamp = False

    italic_src.close()
    return ttc_upright, ttc_italic


def build_ttc(family: Family, ttf_paths: dict[str, Path], latin_keep: set[int]) -> tuple[Path, dict[str, object]]:
    started = time.monotonic()
    print("[TTC] assemble shared-glyf 4-style collection")
    ttc_regular, ttc_italic = build_shared_ttc_pair(
        ttf_paths["Regular"], ttf_paths["Italic"], latin_keep
    )
    ttc_bold, ttc_bold_italic = build_shared_ttc_pair(
        ttf_paths["Bold"], ttf_paths["BoldItalic"], latin_keep
    )

    collection = TTCollection()
    collection.fonts = [ttc_regular, ttc_bold, ttc_italic, ttc_bold_italic]
    output = DIST / f"{family.compact}.ttc"
    collection.save(output, shareTables=True)
    collection.close()

    elapsed = time.monotonic() - started
    print(f"[TTC] wrote {output.relative_to(ROOT)} in {elapsed:.1f}s ({output.stat().st_size:,} bytes)")
    return output, {
        "output": str(output.relative_to(ROOT)),
        "faces": ["Regular", "Bold", "Italic", "Bold Italic"],
        "sha256": sha256(output),
        "bytes": output.stat().st_size,
    }


def encode_woff2_file(args: tuple[str, str]) -> tuple[str, str, int]:
    ttf_str, woff2_str = args
    ttf_path = Path(ttf_str)
    woff2_path = Path(woff2_str)
    font = TTFont(ttf_path)
    font.flavor = "woff2"
    font.recalcTimestamp = False
    font.save(woff2_path)
    font.close()
    return str(woff2_path), sha256(woff2_path), woff2_path.stat().st_size


def build_woff2_and_css(family: Family, ttf_paths: dict[str, Path]) -> tuple[list[dict[str, object]], dict[str, object]]:
    started = time.monotonic()
    print("[WOFF2] encode 4 web fonts in parallel")
    jobs = [
        (str(ttf_paths[style.file_suffix]), str(DIST / f"{family.compact}-{style.file_suffix}.woff2"))
        for style in STYLES
    ]
    max_workers = min(len(jobs), os.cpu_count() or 1)
    with ProcessPoolExecutor(max_workers=max_workers) as pool:
        results = list(pool.map(encode_woff2_file, jobs))

    woff2_records = []
    for style, (woff2_str, digest, size) in zip(STYLES, results):
        woff2_path = Path(woff2_str)
        woff2_records.append(
            {
                "style": style.style,
                "output": str(woff2_path.relative_to(ROOT)),
                "sha256": digest,
                "bytes": size,
            }
        )
    elapsed = time.monotonic() - started
    total_bytes = sum(rec["bytes"] for rec in woff2_records)
    print(f"[WOFF2] wrote 4 woff2 files in {elapsed:.1f}s (total {total_bytes:,} bytes)")

    css_blocks = [
        f"/* {family.name} · {family.chinese} */",
        "",
    ]
    for style in STYLES:
        font_style = "italic" if style.italic else "normal"
        css_blocks.append(
            "\n".join(
                [
                    "@font-face {",
                    f'  font-family: "{family.name}";',
                    f'  src: url("./{family.compact}-{style.file_suffix}.woff2") format("woff2");',
                    f"  font-weight: {style.weight_class};",
                    f"  font-style: {font_style};",
                    "  font-display: swap;",
                    "}",
                    "",
                ]
            )
        )
    css_blocks.append(
        "\n".join(
            [
                "/* Optional: enable contextual CJK punctuation compression on older Chromium/Electron */",
                "/* body { text-spacing-trim: normal; font-feature-settings: \"chws\"; } */",
                "/* Optional English year apostrophes: font-feature-settings: \"ss10\"; */",
                "",
            ]
        )
    )
    css_path = DIST / family.css
    css_path.write_text("\n".join(css_blocks), encoding="utf-8")
    css_record = {
        "output": str(css_path.relative_to(ROOT)),
        "sha256": sha256(css_path),
        "bytes": css_path.stat().st_size,
    }
    print(f"[CSS] wrote {css_path.relative_to(ROOT)}")
    return woff2_records, css_record


def build_family(family: Family) -> dict:
    print(f"Building {family.name} / {family.chinese}")
    latin_keep, cjk_keep, _, _ = compute_unicode_ownership()

    cjk_cache: dict[str, tuple[TTFont, dict[int, tuple[int, int]]]] = {}
    ttf_paths: dict[str, Path] = {}
    outputs = []
    for style in STYLES:
        output, record = build_style(family, style, latin_keep, cjk_keep, cjk_cache)
        ttf_paths[style.file_suffix] = output
        outputs.append(record)

    for font, _cp_halt in cjk_cache.values():
        font.close()

    cjk_cache.clear()
    _ttc_path, ttc_record = build_ttc(family, ttf_paths, latin_keep | {ord("ₙ")})
    woff2_records, css_record = build_woff2_and_css(family, ttf_paths)

    input_files = sorted({style.latin_file for style in STYLES} | {style.cjk_file for style in STYLES})
    han = ideographs(cjk_keep)
    coverage = {"codepoints": len(latin_keep | cjk_keep), "resource_han": len(han)}
    if family.wenyuan_weights:
        input_files.append(WENYUAN_FILE)
        wy = ideographs(cmap_set(SOURCES / WENYUAN_FILE))
        coverage.update({
            "codepoints": len(latin_keep | cjk_keep | wy),
            "resource_han": len(han - wy),
            "wenyuan_han": len(wy),
            "wenyuan_weights": family.wenyuan_weights,
            "wenyuan_source": WENYUAN_URL,
        })
    coverage["codepoints"] += len(SYMBOLS) + 1
    return {
        "family": family.name,
        "family_zh": family.chinese,
        "coverage": coverage,
        "outputs": outputs,
        "ttc_output": ttc_record,
        "woff2_outputs": woff2_records,
        "css_output": css_record,
        "inputs": input_files,
    }


def main() -> int:
    require_sources()
    DIST.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=len(FAMILIES)) as pool:
        records = list(pool.map(build_family, FAMILIES))
    _, _, active_cjk_priority, ownership_stats = compute_unicode_ownership()
    input_files = sorted({name for record in records for name in record["inputs"]})
    manifest = {
        "families": records,
        "version": VERSION,
        "font_revision": f"{FONT_REVISION:.3f}",
        "final_upm": FINAL_UPM,
        "latin_scale": LATIN_SCALE,
        "latin_target_width": LATIN_TARGET_WIDTH,
        "width_policy": "natural fallback widths with 1.08x Latin optical scaling; no enforced 1:2 terminal grid",
        "opentype_features": {
            "GSUB": ["calt", "ccmp", "dlig", "ss10", *VARIANTS],
            "GPOS": ["chws", "halt", "mark", "mkmk"],
        },
        "cjk_priority_codepoints": sorted(f"U+{cp:04X}" for cp in active_cjk_priority),
        "base_unicode_ownership": ownership_stats,
        "inputs": {
            name: {
                "sha256": sha256(SOURCES / name),
                "bytes": (SOURCES / name).stat().st_size,
            }
            for name in input_files
        },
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

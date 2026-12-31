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

from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.merge import Merger
from fontTools.misc.timeTools import timestampFromString
from fontTools.subset import Options as SubsetOptions
from fontTools.subset import Subsetter
from fontTools.ttLib import TTFont, newTable
from fontTools.ttLib.scaleUpem import scale_upem
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable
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
# incompatible semantics are never mixed. After merging, the build synthesizes
# a clean `gasp` table and a minimal `GSUB` (`ccmp` for connected Chinese
# em-dashes).
STRIP_SOURCE_TABLES = {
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

USE_TYPO_METRICS = 0x80
WIN_ASCENT = 1160
WIN_DESCENT = 320
STRIKEOUT_POSITION = 320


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
        if tag in STRIP_SOURCE_TABLES:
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
        font["hmtx"].metrics[glyph_name] = (LATIN_TARGET_WIDTH, lsb + dx)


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
    promote_cjk_dash_glyphs(font)
    strip_tables(font)
    if font["head"].unitsPerEm != FINAL_UPM:
        raise AssertionError(f"{path.name} has unexpected UPM {font['head'].unitsPerEm}")
    subset_font(font, keep)
    return font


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


def add_dash_ccmp_gsub(font: TTFont) -> None:
    """Add a minimal GSUB `ccmp` feature so `——` and `———` render seamlessly connected."""
    cmap = font.getBestCmap()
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

    feature_code = "\n".join(
        [
            "languagesystem DFLT dflt;",
            "languagesystem hani dflt;",
            "languagesystem hani ZHS;",
            "languagesystem latn dflt;",
            "",
            "feature ccmp {",
            *rules,
            "} ccmp;",
            "",
        ]
    )
    addOpenTypeFeaturesFromString(font, feature_code, tables=["GSUB"])


def set_name(font: TTFont, name_id: int, value: str) -> None:
    font["name"].setName(value, name_id, 3, 1, 0x409)


def update_names(font: TTFont, style: StyleBuild) -> None:
    postscript_name = f"{FAMILY_COMPACT}-{style.style}"
    full_name = FAMILY_NAME if style.style == "Regular" else f"{FAMILY_NAME} {style.style}"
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
    }
    for name_id, value in values.items():
        set_name(font, name_id, value)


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
    head.created = REPRODUCIBLE_TIMESTAMP
    head.modified = REPRODUCIBLE_TIMESTAMP
    head.macStyle = (0x01 if style.bold else 0) | (0x02 if style.italic else 0)

    post = font["post"]
    post.italicAngle = -11.0 if style.italic else 0.0
    post.isFixedPitch = 0

    panose = os2.panose
    panose.bProportion = 0

    gasp = newTable("gasp")
    gasp.version = 1
    # Grayscale + ClearType symmetric smoothing, no gridfit (unhinted outlines).
    gasp.gaspRange = {0xFFFF: 0x000A}
    font["gasp"] = gasp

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

    rebuild_unicode_cmap(merged)
    add_dash_ccmp_gsub(merged)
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

    latin_keep, cjk_keep, active_cjk_priority, ownership_stats = compute_unicode_ownership()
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
        "cjk_priority_codepoints": sorted(f"U+{cp:04X}" for cp in active_cjk_priority),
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

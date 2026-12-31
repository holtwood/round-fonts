#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Structural verification for Holtwood Rounded Notes outputs."""

from __future__ import annotations

import re
import sys
from pathlib import Path

from fontTools.ttLib import TTCollection, TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
FAMILY_NAME = "Holtwood Rounded Notes"
FAMILY_COMPACT = "HoltwoodRoundedNotes"
EXPECTED_UPM = 1000
EXPECTED_LATIN_WIDTH = 594

FORBIDDEN_TABLES = {
    "BASE",
    "DSIG",
    "cvt ",
    "fpgm",
    "kern",
    "prep",
    "vhea",
    "vmtx",
}

USE_TYPO_METRICS = 0x80
EXPECTED_WIN_ASCENT = 1160
EXPECTED_WIN_DESCENT = 340
EXPECTED_STRIKEOUT_POS = 320
VERTICAL_ONLY_CODEPOINTS = {0x3031, 0x3032}

STYLES = [
    {"style": "Regular", "suffix": "Regular", "weight": 400, "bold": False, "italic": False},
    {"style": "Bold", "suffix": "Bold", "weight": 700, "bold": True, "italic": False},
    {"style": "Italic", "suffix": "Italic", "weight": 400, "bold": False, "italic": True},
    {"style": "Bold Italic", "suffix": "BoldItalic", "weight": 700, "bold": True, "italic": True},
]

REQUIRED_TEXT = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "abcdefghijklmnopqrstuvwxyz"
    "0123456789"
    "的一是不了人我在有他这中大来上国个说们为子和你要然没呀好学着啊"
    "中文圆体测试笔记软件思源"
    "，。；：？！、“”‘’（）《》〈〉【】…—·"
    "①②③❶❷→←×÷±■□●○♥♪"
)


def advance(font: TTFont, char: str) -> int | None:
    glyph = font.getBestCmap().get(ord(char))
    if glyph is None:
        return None
    return font["hmtx"].metrics[glyph][0]


def verify_font_obj(font: TTFont, expected: dict[str, object]) -> list[str]:
    errors: list[str] = []
    style = str(expected["style"])
    suffix = str(expected["suffix"])
    cmap = font.getBestCmap()
    os2 = font["OS/2"]
    hhea = font["hhea"]
    head = font["head"]
    post = font["post"]

    if font.sfntVersion != "\x00\x01\x00\x00":
        errors.append(f"sfntVersion is {font.sfntVersion!r}, not TrueType")
    if head.unitsPerEm != EXPECTED_UPM:
        errors.append(f"UPM is {head.unitsPerEm}, expected {EXPECTED_UPM}")
    if "CFF " in font or "CFF2" in font:
        errors.append("unexpected CFF/CFF2 table present")
    for tag in FORBIDDEN_TABLES:
        if tag in font:
            errors.append(f"unexpected table still present: {tag!r}")
    if "gasp" not in font:
        errors.append("gasp table is missing")
    else:
        gasp = font["gasp"]
        if gasp.version != 1 or gasp.gaspRange != {0xFFFF: 0x000A}:
            errors.append(f"unexpected gasp table: version={gasp.version}, range={gasp.gaspRange}")

    if "GSUB" not in font:
        errors.append("GSUB table is missing")
    else:
        gsub = font["GSUB"].table
        features = sorted({record.FeatureTag for record in gsub.FeatureList.FeatureRecord})
        if features != ["ccmp"]:
            errors.append(f"unexpected GSUB features: {features}, expected ['ccmp']")
        dash1 = cmap.get(0x2014)
        dash2 = cmap.get(0x2E3A)
        dash3 = cmap.get(0x2E3B)
        found_ligs: set[tuple[str, tuple[str, ...], str]] = set()
        for lookup in gsub.LookupList.Lookup:
            for subtable in lookup.SubTable:
                ligatures = getattr(subtable, "ligatures", None)
                if not ligatures:
                    continue
                for first, lig_list in ligatures.items():
                    for lig in lig_list:
                        found_ligs.add((first, tuple(lig.Component), lig.LigGlyph))
        if (dash1, (dash1,), dash2) not in found_ligs:
            errors.append("GSUB ccmp missing 2-em dash ligature for U+2014 + U+2014")
        if (dash1, (dash1, dash1), dash3) not in found_ligs:
            errors.append("GSUB ccmp missing 3-em dash ligature for U+2014 x3")

    if "GDEF" not in font:
        errors.append("GDEF table is missing")
    else:
        gdef = font["GDEF"].table
        classes = set(gdef.GlyphClassDef.classDefs.values()) if gdef.GlyphClassDef else set()
        if {1, 3} - classes:
            errors.append(f"GDEF GlyphClassDef missing base/mark classes: {classes}")

    if "GPOS" not in font:
        errors.append("GPOS table is missing")
    else:
        gpos = font["GPOS"].table
        gpos_features = sorted({record.FeatureTag for record in gpos.FeatureList.FeatureRecord})
        if gpos_features != ["chws", "halt", "mark", "mkmk"]:
            errors.append(
                f"unexpected GPOS features: {gpos_features}, expected ['chws', 'halt', 'mark', 'mkmk']"
            )
        # Verify every Coverage table in GPOS is strictly sorted by GID.
        glyph_id = font.getGlyphID
        for lidx, lookup in enumerate(gpos.LookupList.Lookup):
            for subtable in lookup.SubTable:
                covs = [
                    getattr(subtable, attr, None)
                    for attr in ("Coverage", "MarkCoverage", "BaseCoverage", "Mark1Coverage", "Mark2Coverage")
                ]
                for list_attr in ("BacktrackCoverage", "InputCoverage", "LookAheadCoverage"):
                    covs.extend(getattr(subtable, list_attr, None) or [])
                for cov in covs:
                    if cov is None or not getattr(cov, "glyphs", None):
                        continue
                    gids = [glyph_id(gn) for gn in cov.glyphs]
                    if gids != sorted(set(gids)):
                        errors.append(f"GPOS lookup {lidx} has unsorted/duplicate Coverage GIDs")
                        break

        halt_offsets: dict[str, tuple[int, int]] = {}
        chws_lookups: set[int] = set()
        for record in gpos.FeatureList.FeatureRecord:
            if record.FeatureTag == "halt":
                for lidx in record.Feature.LookupListIndex:
                    lookup = gpos.LookupList.Lookup[lidx]
                    for subtable in lookup.SubTable:
                        if lookup.LookupType == 1 and subtable.Coverage:
                            for idx, gname in enumerate(subtable.Coverage.glyphs):
                                val = subtable.Value if subtable.Format == 1 else subtable.Value[idx]
                                halt_offsets[gname] = (
                                    getattr(val, "XPlacement", 0) or 0,
                                    getattr(val, "XAdvance", 0) or 0,
                                )
            elif record.FeatureTag == "chws":
                chws_lookups.update(record.Feature.LookupListIndex)
        expected_halt = {
            "“": (-500, -500),
            "（": (-500, -500),
            "《": (-500, -500),
            "”": (0, -500),
            "）": (0, -500),
            "》": (0, -500),
            "，": (0, -500),
            "。": (0, -500),
            "：": (0, -500),
            "·": (-250, -500),
        }
        for ch, expected_offset in expected_halt.items():
            gname = cmap.get(ord(ch))
            actual_offset = halt_offsets.get(gname)
            if actual_offset != expected_offset:
                errors.append(
                    f"GPOS halt for {ch} ({gname}) is {actual_offset}, expected {expected_offset}"
                )
        if not chws_lookups:
            errors.append("GPOS chws feature has no lookups")

    cmap_keys = {(t.format, t.platformID, t.platEncID) for t in font["cmap"].tables}
    required_cmaps = {(4, 0, 3), (12, 0, 4), (4, 3, 1), (12, 3, 10)}
    missing_cmaps = sorted(required_cmaps - cmap_keys)
    if missing_cmaps:
        errors.append(f"missing required cmap subtables: {missing_cmaps}")

    if len(font.getGlyphOrder()) >= 65535:
        errors.append("glyph count reaches the 65535 OpenType limit")

    for cp in range(0xE000, 0xF8FF + 1):
        if cp in cmap:
            errors.append("Private Use Area icon mappings are present")
            break

    missing = sorted({char for char in REQUIRED_TEXT if ord(char) not in cmap})
    if missing:
        errors.append("missing required characters: " + "".join(missing))

    bad_ascii = []
    for cp in range(0x20, 0x7F):
        width = advance(font, chr(cp))
        if width != EXPECTED_LATIN_WIDTH:
            bad_ascii.append(f"U+{cp:04X}:{width}")
    if bad_ascii:
        errors.append(f"ASCII widths differ from {EXPECTED_LATIN_WIDTH}: " + ", ".join(bad_ascii[:12]))

    if style == "Regular":
        for char in "ijl":
            gname = cmap[ord(char)]
            adv, lsb = font["hmtx"].metrics[gname]
            glyph = font["glyf"][gname]
            rsb = adv - glyph.xMax
            if abs(lsb - rsb) > 35:
                errors.append(f"Regular {char!r} is off-center: lsb={lsb}, rsb={rsb}")

    for char in "中文圆体测试":
        width = advance(font, char)
        if width != 1000:
            errors.append(f"{char} width is {width}, expected 1000")

    expected_priority_widths = {
        "·": 1000,
        "…": 1000,
        "“": 1000,
        "”": 1000,
        "‘": 1000,
        "’": 1000,
        "—": 1000,
        "―": 1000,
        "⸺": 2000,
        "⸻": 3000,
        "\u2003": 1000,
        "×": 1000,
        "÷": 1000,
        "±": 1000,
        "§": 1000,
        "•": 1000,
        "‰": 1000,
        "→": 1000,
        "←": 1000,
        "①": 1000,
        "⑩": 1000,
        "❶": 1000,
        "■": 1000,
        "□": 1000,
        "●": 1000,
        "○": 1000,
        "♥": 1000,
        "♪": 1000,
    }
    for char, expected_width in expected_priority_widths.items():
        width = advance(font, char)
        if width != expected_width:
            errors.append(f"U+{ord(char):04X} ({char}) width is {width}, expected {expected_width} from RHR")

    # Box drawing stays at Latin width for code-block alignment.
    for char in "─│┌┐└┘":
        width = advance(font, char)
        if width != EXPECTED_LATIN_WIDTH:
            errors.append(f"box drawing U+{ord(char):04X} width is {width}, expected {EXPECTED_LATIN_WIDTH}")

    emdash_glyph = font["glyf"][cmap[0x2014]]
    if not (340 <= emdash_glyph.yMin and emdash_glyph.yMax <= 430):
        errors.append(
            f"U+2014 em-dash vertical bounds ({emdash_glyph.yMin}, {emdash_glyph.yMax}) are not CJK-centered"
        )

    expected_full_name = FAMILY_NAME if style == "Regular" else f"{FAMILY_NAME} {style}"
    if font["name"].getDebugName(1) != FAMILY_NAME:
        errors.append(f"name ID 1 is {font['name'].getDebugName(1)!r}")
    if font["name"].getDebugName(2) != style:
        errors.append(f"name ID 2 is {font['name'].getDebugName(2)!r}")
    if font["name"].getDebugName(4) != expected_full_name:
        errors.append(f"name ID 4 is {font['name'].getDebugName(4)!r}, expected {expected_full_name!r}")
    if font["name"].getDebugName(6) != f"{FAMILY_COMPACT}-{suffix}":
        errors.append(f"PostScript name is {font['name'].getDebugName(6)!r}")
    if font["name"].getDebugName(16) is not None or font["name"].getDebugName(17) is not None:
        errors.append("redundant name ID 16/17 present for RIBBI style")
    if any(record.platformID != 3 for record in font["name"].names):
        errors.append("unexpected non-Windows platformID records in name table")

    version_name = font["name"].getDebugName(5) or ""
    match = re.fullmatch(r"Version (\d+\.\d{3})", version_name)
    if not match:
        errors.append(f"name ID 5 ({version_name!r}) does not match 'Version X.YYY'")
    else:
        expected_rev = float(match.group(1))
        if abs(head.fontRevision - expected_rev) >= 0.001:
            errors.append(
                f"head.fontRevision ({head.fontRevision:.4f}) mismatches name ID 5 ({version_name!r})"
            )

    if "meta" not in font:
        errors.append("meta table is missing")
    else:
        meta_data = font["meta"].data
        if meta_data.get("dlng") != "Latn, Hans":
            errors.append(f"meta.dlng is {meta_data.get('dlng')!r}, expected 'Latn, Hans'")
        if meta_data.get("slng") != "Latn, Hans, Hant, Jpan":
            errors.append(f"meta.slng is {meta_data.get('slng')!r}, expected 'Latn, Hans, Hant, Jpan'")

    if os2.version < 4:
        errors.append(f"OS/2 version is {os2.version}, expected >= 4 for USE_TYPO_METRICS")
    if os2.usWeightClass != expected["weight"]:
        errors.append(f"weight class is {os2.usWeightClass}, expected {expected['weight']}")
    italic_bit = bool(os2.fsSelection & 0x01)
    bold_bit = bool(os2.fsSelection & 0x20)
    regular_bit = bool(os2.fsSelection & 0x40)
    use_typo_bit = bool(os2.fsSelection & USE_TYPO_METRICS)
    if italic_bit != expected["italic"] or bold_bit != expected["bold"]:
        errors.append(f"fsSelection bits mismatch: 0x{os2.fsSelection:x}")
    if not expected["bold"] and not expected["italic"] and not regular_bit:
        errors.append("Regular fsSelection bit is missing")
    if not use_typo_bit:
        errors.append("OS/2 USE_TYPO_METRICS (0x80) bit is missing")
    expected_mac_style = (0x01 if expected["bold"] else 0) | (0x02 if expected["italic"] else 0)
    if head.macStyle != expected_mac_style:
        errors.append(f"macStyle is {head.macStyle}, expected {expected_mac_style}")
    expected_angle = -11.0 if expected["italic"] else 0.0
    if float(post.italicAngle) != expected_angle:
        errors.append(f"italicAngle is {post.italicAngle}, expected {expected_angle}")
    expected_caret = (1000, 194, 0) if expected["italic"] else (1, 0, 0)
    if (hhea.caretSlopeRise, hhea.caretSlopeRun, hhea.caretOffset) != expected_caret:
        errors.append(
            f"caretSlope is {(hhea.caretSlopeRise, hhea.caretSlopeRun, hhea.caretOffset)}, expected {expected_caret}"
        )
    expected_letterform = 10 if expected["italic"] else 3
    if os2.panose.bLetterForm != expected_letterform:
        errors.append(f"panose.bLetterForm is {os2.panose.bLetterForm}, expected {expected_letterform}")

    if (hhea.ascent, hhea.descent, hhea.lineGap) != (920, -251, 0):
        errors.append(
            f"hhea metrics are {(hhea.ascent, hhea.descent, hhea.lineGap)}, expected (920, -251, 0)"
        )
    if (os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap) != (920, -251, 0):
        errors.append("OS/2 typo metrics do not match hhea metrics")
    if (os2.usWinAscent, os2.usWinDescent) != (EXPECTED_WIN_ASCENT, EXPECTED_WIN_DESCENT):
        errors.append(
            f"OS/2 win metrics are {(os2.usWinAscent, os2.usWinDescent)}, "
            f"expected {(EXPECTED_WIN_ASCENT, EXPECTED_WIN_DESCENT)}"
        )
    if os2.xAvgCharWidth != EXPECTED_LATIN_WIDTH:
        errors.append(f"xAvgCharWidth is {os2.xAvgCharWidth}, expected {EXPECTED_LATIN_WIDTH}")
    actual_x_height = font["glyf"][cmap[ord("x")]].yMax
    actual_cap_height = font["glyf"][cmap[ord("H")]].yMax
    if os2.sxHeight != actual_x_height:
        errors.append(f"sxHeight is {os2.sxHeight}, expected actual 'x' yMax {actual_x_height}")
    if os2.sCapHeight != actual_cap_height:
        errors.append(f"sCapHeight is {os2.sCapHeight}, expected actual 'H' yMax {actual_cap_height}")
    if not (520 <= os2.sxHeight <= 545):
        errors.append(f"sxHeight {os2.sxHeight} out of expected 1.08x optical range [520, 545]")
    if not (680 <= os2.sCapHeight <= 700):
        errors.append(f"sCapHeight {os2.sCapHeight} out of expected 1.08x optical range [680, 700]")
    if os2.yStrikeoutPosition != EXPECTED_STRIKEOUT_POS:
        errors.append(
            f"yStrikeoutPosition is {os2.yStrikeoutPosition}, expected {EXPECTED_STRIKEOUT_POS}"
        )

    # Ensure all non-vertical glyphs stay inside Windows clipping bounds.
    vertical_only_glyphs = {cmap[cp] for cp in VERTICAL_ONLY_CODEPOINTS if cp in cmap}
    glyf = font["glyf"]
    clipped = []
    for gname in font.getGlyphOrder():
        if gname in vertical_only_glyphs:
            continue
        glyph = glyf[gname]
        if glyph.numberOfContours == 0:
            continue
        if glyph.yMax > EXPECTED_WIN_ASCENT or glyph.yMin < -EXPECTED_WIN_DESCENT:
            clipped.append(f"{gname}({glyph.yMin}..{glyph.yMax})")
    if clipped:
        errors.append("horizontal glyphs exceed usWin clipping bounds: " + ", ".join(clipped[:8]))
    return errors


def verify_combining_mark_shaping(path: Path, index: int = 0) -> list[str]:
    """Verify NFD combining diacritics attach with zero extra advance via HarfBuzz."""
    errors: list[str] = []
    pf = ImageFont.truetype(str(path), 32, index=index)
    draw = ImageDraw.Draw(Image.new("RGB", (200, 80), "white"))
    for base, combined in [
        ("e", "e\u0301"),
        ("q", "q\u0301"),
        ("x", "x\u0304"),
        ("b", "b\u0323"),
        ("q", "q\u0308\u0301"),
        ("x", "x\u0302\u0301"),
        ("k", "k\u0304\u0323"),
    ]:
        w_base = draw.textlength(base, font=pf)
        w_comb = draw.textlength(combined, font=pf)
        if abs(w_comb - w_base) > 0.5:
            errors.append(
                f"NFD combining {combined!r} advance {w_comb:.1f}px differs from base {base!r} {w_base:.1f}px"
            )
    return errors


def verify_font(path: Path, expected: dict[str, object]) -> list[str]:
    font = TTFont(path, lazy=True)
    try:
        errors = verify_font_obj(font, expected)
    finally:
        font.close()
    errors.extend(verify_combining_mark_shaping(path))
    return errors


def verify_bold_italic_slant(bold_path: Path, bold_italic_path: Path) -> list[str]:
    errors: list[str] = []
    bold = TTFont(bold_path)
    bi = TTFont(bold_italic_path)
    try:
        # Latin 'H' must be slanted right at the top relative to upright Bold.
        bh = bold["glyf"][bold.getBestCmap()[ord("H")]]
        bih = bi["glyf"][bi.getBestCmap()[ord("H")]]
        if bih.xMax <= bh.xMax + 40:
            errors.append(f"BoldItalic 'H' does not appear slanted (Bold xMax={bh.xMax}, BoldItalic xMax={bih.xMax})")
        # Box drawing '│' must remain upright and identical to Bold.
        bv = bold["glyf"][bold.getBestCmap()[0x2502]]
        biv = bi["glyf"][bi.getBestCmap()[0x2502]]
        if (bv.xMin, bv.xMax) != (biv.xMin, biv.xMax):
            errors.append("BoldItalic box drawing U+2502 was unexpectedly slanted")
        # CJK '中' must remain upright and identical to Bold.
        bc = bold["glyf"][bold.getBestCmap()[ord("中")]]
        bic = bi["glyf"][bi.getBestCmap()[ord("中")]]
        if (bc.xMin, bc.xMax, bc.yMin, bc.yMax) != (bic.xMin, bic.xMax, bic.yMin, bic.yMax):
            errors.append("BoldItalic CJK glyph '中' differs from upright Bold")
    finally:
        bold.close()
        bi.close()
    return errors


def verify_ttc(ttc_path: Path, ttf_total_bytes: int) -> list[str]:
    errors: list[str] = []
    if not ttc_path.exists():
        return [f"{ttc_path.relative_to(ROOT)} is missing"]

    ttc_bytes = ttc_path.stat().st_size
    if ttc_bytes >= ttf_total_bytes * 0.58:
        errors.append(
            f"TTC size ({ttc_bytes:,}) is not significantly smaller than 4 TTFs ({ttf_total_bytes:,}); "
            "glyf sharing may have failed"
        )

    collection = TTCollection(ttc_path, lazy=True)
    try:
        if len(collection.fonts) != len(STYLES):
            errors.append(f"TTC has {len(collection.fonts)} faces, expected {len(STYLES)}")
            return errors

        # Confirm shared binary table offsets for Regular/Italic (0, 2) and Bold/BoldItalic (1, 3).
        for idx_a, idx_b, label in [(0, 2, "Regular/Italic"), (1, 3, "Bold/BoldItalic")]:
            for tag in ("glyf", "loca", "hmtx", "GSUB", "gasp", "meta"):
                off_a = collection.fonts[idx_a].reader.tables[tag].offset
                off_b = collection.fonts[idx_b].reader.tables[tag].offset
                if off_a != off_b:
                    errors.append(f"TTC {label} do not share {tag} table (offsets {off_a} vs {off_b})")

        for idx, (face, expected) in enumerate(zip(collection.fonts, STYLES)):
            face_errors = verify_font_obj(face, expected)
            face_errors.extend(verify_combining_mark_shaping(ttc_path, index=idx))
            errors.extend(f"face[{idx}] ({expected['style']}): {err}" for err in face_errors)
    finally:
        collection.close()
    return errors


def main() -> int:
    failed = False
    ttf_paths: dict[str, Path] = {}
    ttf_total_bytes = 0

    for expected in STYLES:
        suffix = str(expected["suffix"])
        path = DIST / f"{FAMILY_COMPACT}-{suffix}.ttf"
        ttf_paths[suffix] = path
        if not path.exists():
            print(f"FAIL {path.relative_to(ROOT)}: missing")
            failed = True
            continue
        ttf_total_bytes += path.stat().st_size
        errors = verify_font(path, expected)
        if errors:
            failed = True
            print(f"FAIL {path.relative_to(ROOT)}")
            for error in errors:
                print(f"  - {error}")
        else:
            print(f"PASS {path.relative_to(ROOT)}")

    if ttf_paths["Bold"].exists() and ttf_paths["BoldItalic"].exists():
        slant_errors = verify_bold_italic_slant(ttf_paths["Bold"], ttf_paths["BoldItalic"])
        if slant_errors:
            failed = True
            print("FAIL BoldItalic geometry check")
            for error in slant_errors:
                print(f"  - {error}")
        else:
            print("PASS BoldItalic slant/upright-CJK geometry")

    ttc_path = DIST / f"{FAMILY_COMPACT}.ttc"
    ttc_errors = verify_ttc(ttc_path, ttf_total_bytes)
    if ttc_errors:
        failed = True
        print(f"FAIL {ttc_path.relative_to(ROOT)}")
        for error in ttc_errors:
            print(f"  - {error}")
    else:
        print(f"PASS {ttc_path.relative_to(ROOT)} ({ttc_path.stat().st_size:,} bytes)")

    for expected in STYLES:
        suffix = str(expected["suffix"])
        woff2_path = DIST / f"{FAMILY_COMPACT}-{suffix}.woff2"
        if not woff2_path.exists():
            print(f"FAIL {woff2_path.relative_to(ROOT)}: missing")
            failed = True
            continue
        font = TTFont(woff2_path)
        try:
            errors = []
            if font.flavor != "woff2":
                errors.append(f"unexpected flavor {font.flavor!r}")
            ttf_size = ttf_paths[suffix].stat().st_size
            woff2_size = woff2_path.stat().st_size
            if woff2_size >= ttf_size * 0.45:
                errors.append(f"woff2 size {woff2_size:,} not compressed (<45% of {ttf_size:,})")
            errors.extend(verify_font_obj(font, expected))
        finally:
            font.close()
        if errors:
            failed = True
            print(f"FAIL {woff2_path.relative_to(ROOT)}")
            for error in errors:
                print(f"  - {error}")
        else:
            print(f"PASS {woff2_path.relative_to(ROOT)} ({woff2_path.stat().st_size:,} bytes)")

    css_path = DIST / "holtwood-rounded-notes.css"
    if not css_path.exists():
        print(f"FAIL {css_path.relative_to(ROOT)}: missing")
        failed = True
    else:
        css_text = css_path.read_text(encoding="utf-8")
        missing_refs = [
            f"{FAMILY_COMPACT}-{s['suffix']}.woff2"
            for s in STYLES
            if f"{FAMILY_COMPACT}-{s['suffix']}.woff2" not in css_text
        ]
        if missing_refs:
            failed = True
            print(f"FAIL {css_path.relative_to(ROOT)}: missing refs {missing_refs}")
        else:
            print(f"PASS {css_path.relative_to(ROOT)}")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

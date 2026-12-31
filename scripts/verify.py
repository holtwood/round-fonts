#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Structural verification for Holtwood Rounded Notes outputs."""

from __future__ import annotations

import sys
from pathlib import Path

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
FAMILY_NAME = "Holtwood Rounded Notes"
FAMILY_COMPACT = "HoltwoodRoundedNotes"
EXPECTED_UPM = 1000
EXPECTED_LATIN_WIDTH = 550

FORBIDDEN_TABLES = {
    "BASE",
    "DSIG",
    "GDEF",
    "GPOS",
    "cvt ",
    "fpgm",
    "kern",
    "prep",
    "vhea",
    "vmtx",
}

USE_TYPO_METRICS = 0x80
EXPECTED_WIN_ASCENT = 1160
EXPECTED_WIN_DESCENT = 320
EXPECTED_STRIKEOUT_POS = 320
VERTICAL_ONLY_CODEPOINTS = {0x3031, 0x3032}

STYLES = {
    "Regular": {"weight": 400, "bold": False, "italic": False},
    "Bold": {"weight": 700, "bold": True, "italic": False},
    "Italic": {"weight": 400, "bold": False, "italic": True},
}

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


def verify_font(path: Path, style: str, expected: dict[str, object]) -> list[str]:
    errors: list[str] = []
    font = TTFont(path, lazy=True)
    try:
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
            errors.append("ASCII widths differ from 550: " + ", ".join(bad_ascii[:12]))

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
        if font["name"].getDebugName(6) != f"{FAMILY_COMPACT}-{style}":
            errors.append(f"PostScript name is {font['name'].getDebugName(6)!r}")
        if font["name"].getDebugName(16) is not None or font["name"].getDebugName(17) is not None:
            errors.append("redundant name ID 16/17 present for RIBBI style")
        if any(record.platformID != 3 for record in font["name"].names):
            errors.append("unexpected non-Windows platformID records in name table")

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
    finally:
        font.close()
    return errors


def main() -> int:
    failed = False
    for style, expected in STYLES.items():
        path = DIST / f"{FAMILY_COMPACT}-{style}.ttf"
        if not path.exists():
            print(f"FAIL {path.relative_to(ROOT)}: missing")
            failed = True
            continue
        errors = verify_font(path, style, expected)
        if errors:
            failed = True
            print(f"FAIL {path.relative_to(ROOT)}")
            for error in errors:
                print(f"  - {error}")
        else:
            print(f"PASS {path.relative_to(ROOT)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

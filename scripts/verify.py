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

STYLES = {
    "Regular": {"weight": 400, "bold": False, "italic": False, "emdash_width": 894},
    "Bold": {"weight": 700, "bold": True, "italic": False, "emdash_width": 908},
    "Italic": {"weight": 400, "bold": False, "italic": True, "emdash_width": 894},
}

REQUIRED_TEXT = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "abcdefghijklmnopqrstuvwxyz"
    "0123456789"
    "的一是不了人我在有他这中大来上国个说们为子和你要然没呀好学着啊"
    "中文圆体测试笔记软件思源"
    "，。；：？！、“”‘’（）《》〈〉【】…—·"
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
        for tag in DROP_TABLES:
            if tag in font:
                errors.append(f"dropped table still present: {tag!r}")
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
            "—": expected["emdash_width"],
        }
        for char, expected_width in expected_priority_widths.items():
            width = advance(font, char)
            if width != expected_width:
                errors.append(f"{char} width is {width}, expected {expected_width} from RHR")

        if font["name"].getDebugName(1) != FAMILY_NAME:
            errors.append(f"name ID 1 is {font['name'].getDebugName(1)!r}")
        if font["name"].getDebugName(2) != style:
            errors.append(f"name ID 2 is {font['name'].getDebugName(2)!r}")
        if font["name"].getDebugName(6) != f"{FAMILY_COMPACT}-{style}":
            errors.append(f"PostScript name is {font['name'].getDebugName(6)!r}")
        if font["name"].getDebugName(16) != FAMILY_NAME:
            errors.append(f"name ID 16 is {font['name'].getDebugName(16)!r}")
        if font["name"].getDebugName(17) != style:
            errors.append(f"name ID 17 is {font['name'].getDebugName(17)!r}")

        if os2.usWeightClass != expected["weight"]:
            errors.append(f"weight class is {os2.usWeightClass}, expected {expected['weight']}")
        italic_bit = bool(os2.fsSelection & 0x01)
        bold_bit = bool(os2.fsSelection & 0x20)
        regular_bit = bool(os2.fsSelection & 0x40)
        if italic_bit != expected["italic"] or bold_bit != expected["bold"]:
            errors.append(f"fsSelection bits mismatch: 0x{os2.fsSelection:x}")
        if not expected["bold"] and not expected["italic"] and not regular_bit:
            errors.append("Regular fsSelection bit is missing")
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
        if os2.xAvgCharWidth != EXPECTED_LATIN_WIDTH:
            errors.append(f"xAvgCharWidth is {os2.xAvgCharWidth}, expected {EXPECTED_LATIN_WIDTH}")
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

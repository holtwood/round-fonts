#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verify desktop and web families, their localized names and their desktop/web outputs."""

from __future__ import annotations

import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from fontTools.ttLib import TTCollection, TTFont
from PIL import ImageFont

from build_nf import SEPARATORS, icon_codepoints, private_use
from families import CLEAR, FAMILIES, INK, NF_FAMILIES, Family, ideographs
from notes import COMPACT_MATH, LIGATURES, SYMBOLS, VARIANTS

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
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
    "中文圆体测试笔记软件思源㋿令和"
    "，。；：？！、“”‘’（）《》〈〉【】…—·"
    "①②③❶❷→←×÷±■□●○♥♪"
)


def advance(font: TTFont, char: str) -> int | None:
    glyph = font.getBestCmap().get(ord(char))
    if glyph is None:
        return None
    return font["hmtx"].metrics[glyph][0]


def verify_font_obj(font: TTFont, expected: dict[str, object], family: Family) -> list[str]:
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
        if features != ["calt", "ccmp", "dlig", *VARIANTS]:
            errors.append(f"unexpected GSUB features: {features}, expected common and optional features")
        dash1 = cmap.get(0x2014)
        dash2 = cmap.get(0x2E3A)
        dash3 = cmap.get(0x2E3B)
        found_ligs = {}
        for lookup in gsub.LookupList.Lookup:
            if lookup.LookupType != 4:
                continue
            for subtable in lookup.SubTable:
                for first, lig_list in subtable.ligatures.items():
                    for lig in lig_list:
                        found_ligs[first, *lig.Component] = lig.LigGlyph
        for text, target in LIGATURES.items():
            sequence = tuple(cmap[ord(char)] for char in text)
            name = found_ligs.get(sequence)
            if name is None:
                errors.append(f"Missing dlig for {text!r}")
                continue
            glyf = font["glyf"]
            lig = glyf[name]
            # The italic collection may contain a renamed copy of the symbol.
            symbol = glyf[cmap[ord(target)]]
            if (not lig.isComposite() or len(lig.components) != 1 or
                    glyf[lig.components[0].glyphName].getCoordinates(glyf) != symbol.getCoordinates(glyf)):
                errors.append(f"{text!r} should display {target}")
        if found_ligs.get((dash1, dash1)) != dash2:
            errors.append("GSUB ccmp missing 2-em dash ligature for U+2014 + U+2014")
        if found_ligs.get((dash1, dash1, dash1)) != dash3:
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

    icons = {cp for cp in cmap if private_use(cp)}
    if family.nerd:
        if icons != icon_codepoints() or len(icons) != 10053:
            errors.append(f"Unexpected Nerd Fonts coverage: {len(icons)} icons")
        for cp in icons:
            name = cmap[cp]
            glyph = font["glyf"][name]
            width = font["hmtx"][name][0]
            if cp in SEPARATORS:
                if (width, glyph.xMin, glyph.xMax, glyph.yMin, glyph.yMax) != (594, 0, 594, -251, 920):
                    errors.append(f"Powerline U+{cp:04X} does not fill the line box")
                    break
            elif width != 1000 or not glyph.numberOfContours or glyph.xMin < 0 or glyph.xMax > width:
                errors.append(f"Bad desktop icon U+{cp:04X}")
                break
    elif icons:
        errors.append("Private Use Area icons are present in a standard family")

    missing = sorted({char for char in REQUIRED_TEXT if ord(char) not in cmap})
    if missing:
        errors.append("missing required characters: " + "".join(missing))

    for char in SYMBOLS + "ₙ":
        width = EXPECTED_LATIN_WIDTH if char == "ₙ" else 1000
        if advance(font, char) != width or not font["glyf"][cmap[ord(char)]].numberOfContours:
            errors.append(f"Missing, empty or mis-sized notebook symbol {char}")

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

    space_widths = {
        0x00A0: 594, 0x2000: 500, 0x2001: 1000, 0x2002: 500, 0x2003: 1000,
        0x2004: 333, 0x2005: 250, 0x2006: 167, 0x2007: 594, 0x2008: 594,
        0x2009: 200, 0x200A: 100, 0x200B: 0, 0x202F: 200, 0x205F: 222, 0x3000: 1000,
    }
    for cp, expected_width in space_widths.items():
        width = advance(font, chr(cp))
        if width != expected_width:
            errors.append(f"U+{cp:04X} width is {width}, expected {expected_width}")

    if all(ord(c) in cmap for c in "㋿令和"):
        reiwa = font["glyf"][cmap[0x32FF]]
        components = [cmap[ord(c)] for c in "令和"]
        if not reiwa.isComposite() or [c.glyphName for c in reiwa.components] != components:
            errors.append("U+32FF must combine 令 and 和 in order")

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
        "㋿": 1000,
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

    zh_style = {"Regular": "常规", "Bold": "粗体", "Italic": "斜体", "Bold Italic": "粗斜体"}[style]
    for lang, name, subfamily in [(0x0409, family.name, style), (0x0804, family.chinese, zh_style)]:
        full_name = name if style == "Regular" else f"{name} {subfamily}"
        for name_id, value in [(1, name), (2, subfamily), (4, full_name)]:
            record = font["name"].getName(name_id, 3, 1, lang)
            if record is None or record.toUnicode() != value:
                errors.append(f"name ID {name_id} language {lang:#06x} should be {value!r}")
    if font["name"].getDebugName(6) != f"{family.compact}-{suffix}":
        errors.append(f"PostScript name is {font['name'].getDebugName(6)!r}")
    expected_count = (35386 if family.wenyuan_weights else 32490) + (10053 if family.nerd else 0)
    if len(cmap) != expected_count:
        errors.append(f"{family.name} covers {len(cmap)} codepoints, expected {expected_count}")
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


def verify_options(face: ImageFont.FreeTypeFont, reference: ImageFont.FreeTypeFont) -> list[str]:
    errors = []
    samples = {
        "onum": "0123456789", "ss04": "frilj", "ss05": "frilj", "ss06": "frilj",
        "ss07": "0", "ss08": "0", "subs": "0123456789n", "sups": "0123456789",
    }
    for tag, text in [*samples.items(), *(("dlig", seq) for seq in LIGATURES)]:
        normal = bytes(face.getmask(text))
        changed = bytes(face.getmask(text, features=[tag]))
        if normal != bytes(face.getmask(text, features=["-" + tag])) or normal == changed:
            errors.append(f"{tag} must change {text!r} only when enabled")
        if abs(face.getlength(text) - face.getlength(text, features=[tag])) > 0.05:
            errors.append(f"{tag} changed the advance of {text!r}")
        if changed != bytes(reference.getmask(text, features=[tag])):
            errors.append(f"{tag} differs from reference for {text!r}")
    for tag in ("ss04", "ss05", "ss06"):
        for combined in ("i̋", "j̄", "j̣", "f̄", "r̄"):
            right = face.getbbox(combined, features=[tag])[2]
            if right > face.getbbox(combined)[2] + 2:
                errors.append(f"{tag} displaced a combining mark in {combined!r}")
    for char in COMPACT_MATH:
        if face.getlength(char) != face.size or face.getlength(char, features=["ss09"]) != face.getlength("+"):
            errors.append(f"Unexpected normal or compact math advance for {char}")
    for sample in ("1920×1080", "2×3÷6=1", "30±5℃"):
        compact = bytes(face.getmask(sample, features=["ss09"]))
        if compact == bytes(face.getmask(sample)) or compact != bytes(reference.getmask(sample, features=["ss09"])):
            errors.append(f"Incorrect compact math in {sample!r}")
    if bytes(face.getmask("0", features=["ss07"])) == bytes(face.getmask("0", features=["ss08"])):
        errors.append("Plain and dotted zeros must differ")
    for tag, target in (("sups", "⁰¹²³⁴⁵⁶⁷⁸⁹"), ("subs", "₀₁₂₃₄₅₆₇₈₉ₙ")):
        if bytes(face.getmask(samples[tag], features=[tag])) != bytes(face.getmask(target)):
            errors.append(f"{tag} does not match {target}")
    return errors


def verify_shaping(path: Path, reference_path: Path, index: int = 0) -> list[str]:
    errors: list[str] = []
    pf = ImageFont.truetype(str(path), 64, index=index)
    errors.extend(verify_options(pf, ImageFont.truetype(str(reference_path), 64)))
    for base, combined in [
        ("e", "e\u0301"),
        ("q", "q\u0301"),
        ("x", "x\u0304"),
        ("b", "b\u0323"),
        ("q", "q\u0308\u0301"),
        ("x", "x\u0302\u0301"),
        ("k", "k\u0304\u0323"),
    ]:
        w_base = pf.getlength(base)
        w_comb = pf.getlength(combined)
        if abs(w_comb - w_base) > 0.5:
            errors.append(
                f"NFD combining {combined!r} advance {w_comb:.1f}px differs from base {base!r} {w_base:.1f}px"
            )
    # Equal advances alone cannot detect a retained dot or a wrong italic glyph.
    for text, reference in [
        ("don’t", "don\u02bct"),
        ("O’Reilly", "O\u02bcReilly"),
        ("l’été", "l\u02bcété"),
        ("i\u030b", "ı\u030b"),
        ("j\u0304", "ȷ\u0304"),
        ("j\u0301", "ȷ\u0301"),
        ("——", "⸺"),
        ("———", "⸻"),
    ]:
        if (
            pf.getlength(text) != pf.getlength(reference)
            or pf.getbbox(text) != pf.getbbox(reference)
            or bytes(pf.getmask(text)) != bytes(pf.getmask(reference))
        ):
            errors.append(f"{text!r} does not render like {reference!r}")

    below = "j\u0323"
    if bytes(pf.getmask(below)) != bytes(pf.getmask(below, features=["-ccmp"])):
        errors.append("a below mark must leave the dot on j")

    for text in ("‘中文’", "‘A’", "A’中", "中’A", "don’t"):
        full_width = pf.getlength(text, features=["-calt"])
        reduction = full_width - pf.getlength(text)
        expected = pf.getlength("’") - pf.getlength("'") if text == "don’t" else 0
        if abs(reduction - expected) > 0.05:
            errors.append(f"unexpected apostrophe width adjustment in {text!r}: {reduction}px")

    if not pf.getmask("㋿").getbbox():
        errors.append("U+32FF renders blank")
    for text, ems in [("。", 1), ("“《", 1.5), ("。”（", 2)]:
        if pf.getlength(text, features=["chws"]) != pf.size * ems:
            errors.append(f"incorrect chws spacing for {text!r}")
    return errors


def verify_font(path: Path, expected: dict[str, object], family: Family) -> list[str]:
    if not path.exists():
        return ["missing file"]
    with TTFont(path, lazy=True) as font:
        errors = verify_font_obj(font, expected, family)
        if path.suffix == ".woff2":
            if font.flavor != "woff2":
                errors.append(f"unexpected flavor {font.flavor!r}")
            ttf = path.with_suffix(".ttf")
            if ttf.exists() and path.stat().st_size >= ttf.stat().st_size * 0.45:
                errors.append("WOFF2 size exceeds 45% of TTF size")
    errors.extend(verify_shaping(path, path.with_suffix(".ttf")))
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


def verify_ttc(ttc_path: Path, ttf_total_bytes: int, family: Family) -> list[str]:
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
            for tag in ("glyf", "loca", "hmtx", "gasp", "meta"):
                off_a = collection.fonts[idx_a].reader.tables[tag].offset
                off_b = collection.fonts[idx_b].reader.tables[tag].offset
                if off_a != off_b:
                    errors.append(f"TTC {label} do not share {tag} table (offsets {off_a} vs {off_b})")

        for idx, (face, expected) in enumerate(zip(collection.fonts, STYLES)):
            face_errors = verify_font_obj(face, expected, family)
            reference = DIST / f"{family.compact}-{expected['suffix']}.ttf"
            face_errors.extend(verify_shaping(ttc_path, reference, index=idx))
            errors.extend(f"face[{idx}] ({expected['style']}): {err}" for err in face_errors)
    finally:
        collection.close()
    return errors


def verify_families() -> list[str]:
    errors = []
    # GSUB ligatures follow the Han repertoire and have family-specific IDs.
    for style in STYLES:
        suffix = style["suffix"]
        with TTFont(DIST / f"{INK.compact}-{suffix}.ttf", lazy=True) as a, TTFont(
            DIST / f"{CLEAR.compact}-{suffix}.ttf", lazy=True
        ) as b:
            left, right = a.getBestCmap(), b.getBestCmap()
            if not left.keys() <= right.keys():
                errors.append(f"{suffix}: Clear Round lost shared codepoints")
                continue
            extra = right.keys() - left.keys()
            if extra != ideographs(extra):
                errors.append(f"{suffix}: unexpected non-Han codepoints in Clear Round")
            first, second = a["hmtx"], b["hmtx"]
            if any(first[name][0] != second[right[cp]][0] for cp, name in left.items()):
                errors.append(f"{suffix}: widths differ for shared codepoints")
            errors.extend(verify_options(
                ImageFont.truetype(str(DIST / f"{INK.compact}-{suffix}.ttf"), 64),
                ImageFont.truetype(str(DIST / f"{CLEAR.compact}-{suffix}.ttf"), 64),
            ))
            for table in ("GPOS", "GDEF"):
                if a.reader[table] != b.reader[table]:
                    errors.append(f"{suffix}: {table} differs between families")
        for base, nf in zip(FAMILIES, NF_FAMILIES):
            with TTFont(DIST / f"{base.compact}-{suffix}.ttf", lazy=True) as a, TTFont(
                DIST / f"{nf.compact}-{suffix}.ttf", lazy=True
            ) as b:
                source, patched = a.getBestCmap(), b.getBestCmap()
                if {cp: name for cp, name in patched.items() if not private_use(cp)} != source:
                    errors.append(f"{nf.name} {suffix}: changed base cmap")
                if any(a["hmtx"][name] != b["hmtx"][name] for name in source.values()):
                    errors.append(f"{nf.name} {suffix}: changed base metrics")
                for tag in ("GSUB", "GPOS", "GDEF"):
                    if a.reader[tag] != b.reader[tag]:
                        errors.append(f"{nf.name} {suffix}: {tag} changed while adding icons")
    return errors


def main() -> int:
    results = {}
    with ProcessPoolExecutor(max_workers=6) as pool:
        jobs = {}
        for family in (*FAMILIES, *NF_FAMILIES):
            ttfs = {}
            for expected in STYLES:
                suffix = expected["suffix"]
                path = DIST / f"{family.compact}-{suffix}.ttf"
                ttfs[suffix] = path
                jobs[path.name] = pool.submit(verify_font, path, expected, family)
            if all(p.exists() for p in ttfs.values()):
                results[f"{family.name} slant"] = verify_bold_italic_slant(ttfs["Bold"], ttfs["BoldItalic"])
                ttc = DIST / f"{family.compact}.ttc"
                total = sum(p.stat().st_size for p in ttfs.values())
                jobs[ttc.name] = pool.submit(verify_ttc, ttc, total, family)
            if family.nerd:
                continue
            css_path = DIST / family.css
            css = css_path.read_text(encoding="utf-8") if css_path.exists() else ""
            results[family.css] = []
            if css.count(f'font-family: "{family.name}"') != len(STYLES):
                results[family.css].append("missing or incorrect CSS font family")
            for path, expected in zip(ttfs.values(), STYLES):
                web = path.with_suffix(".woff2")
                if web.name not in css:
                    results[family.css].append(f"missing reference to {web.name}")
                jobs[web.name] = pool.submit(verify_font, web, expected, family)
        for name, job in jobs.items():
            results[name] = job.result()
            print(f"{'FAIL' if results[name] else 'PASS'} {name}", flush=True)
    if not any(results.values()):
        results["shared metrics and layout"] = verify_families()
    for name, errors in results.items():
        if name not in jobs or errors:
            print(f"{'FAIL' if errors else 'PASS'} {name}", *errors, sep="\n  - ")
    return int(any(results.values()))


if __name__ == "__main__":
    sys.exit(main())

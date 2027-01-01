# SPDX-License-Identifier: MIT
"""Optional Latin forms and notebook symbols for both families."""

from math import cos, hypot, pi, sin

from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import flagOverlapSimple

VARIANTS = ("onum", "ss04", "ss05", "ss06", "ss07", "ss08", "ss09", "subs", "sups")
COMPACT_MATH = "×÷±"
SYMBOLS = "☐☑☒✔✗✘↳↪↩➜⌥⌃⌫⌦⇥↵⚙✎✉✦✧⎋⇤⇪↲‣"
LIGATURES = {
    "<=>": "⇔", "->": "→", "<-": "←", "=>": "⇒",
    "!=": "≠", ">=": "≥", "<=": "≤", "[ ]": "☐", "[x]": "☑", "[X]": "☑",
}


def read_variants(font: TTFont) -> dict[str, dict[str, str]]:
    gsub = font["GSUB"].table
    variants = {}
    for rec in gsub.FeatureList.FeatureRecord:
        if rec.FeatureTag not in VARIANTS:
            continue
        forms = variants.setdefault(rec.FeatureTag, {})
        for index in rec.Feature.LookupListIndex:
            lookup = gsub.LookupList.Lookup[index]
            for sub in lookup.SubTable:
                if lookup.LookupType == 3:
                    # Code New Roman ss06 repeats some identical alternatives.
                    for base, choices in sub.alternates.items():
                        forms[base], = set(choices)
                else:
                    forms.update(sub.mapping)
    return variants


def inherit_mark_anchors(font: TTFont, variants: dict[str, dict[str, str]]) -> None:
    # Code New Roman supplies no mark anchors on its stylistic alternates.
    # The variants share their base glyph's origin, scale and advance.
    alternates = {alt: base for tag in ("ss04", "ss05", "ss06") for base, alt in variants[tag].items()}
    classes = font["GDEF"].table.GlyphClassDef.classDefs
    for alt, base in alternates.items():
        if base in classes:
            classes.setdefault(alt, classes[base])
    for lookup in font["GPOS"].table.LookupList.Lookup:
        if lookup.LookupType != 4:
            continue
        for sub in lookup.SubTable:
            records = dict(zip(sub.BaseCoverage.glyphs, sub.BaseArray.BaseRecord, strict=True))
            for alt, base in alternates.items():
                if base in records:
                    records.setdefault(alt, records[base])
            names = sorted(records, key=font.getGlyphID)
            sub.BaseCoverage.glyphs = names
            sub.BaseArray.BaseRecord = [records[name] for name in names]
            sub.BaseArray.BaseCount = len(names)


def add_subscript_n(font: TTFont) -> None:
    cmap = font.getBestCmap()
    pen = TTGlyphPen(font["glyf"])
    # Match the baseline of the existing subscript x.
    base = cmap[ord("ⁿ")]
    dy = font["glyf"][cmap[ord("ₓ")]].yMin - font["glyf"][base].yMin
    pen.addComponent(base, (1, 0, 0, 1, 0, dy))
    font["glyf"]["uni2099"] = pen.glyph()
    font["hmtx"]["uni2099"] = font["hmtx"][base]
    cmap[ord("ₙ")] = "uni2099"


def center_check_mark(font: TTFont) -> None:
    cmap = font.getBestCmap()
    glyph_name = cmap.get(0x2713)
    if glyph_name is None:
        raise RuntimeError("missing U+2713 before task symbol alignment")
    aliases = [cp for cp, name in cmap.items() if name == glyph_name]
    if aliases != [0x2713]:
        raise RuntimeError(f"U+2713 unexpectedly shares {glyph_name} with {aliases}")
    references = []
    for other_name in font.getGlyphOrder():
        other = font["glyf"][other_name]
        if other.isComposite() and any(component.glyphName == glyph_name for component in other.components):
            references.append(other_name)
    if references:
        raise RuntimeError(f"U+2713 has unexpected composite references: {references}")

    glyph = font["glyf"][glyph_name]
    glyph.recalcBounds(font["glyf"])
    dx = round((1000 - glyph.xMin - glyph.xMax) / 2)
    if glyph.numberOfContours > 0 and dx:
        coords, _end_pts, _flags = glyph.getCoordinates(font["glyf"])
        coords.translate((dx, 0))
        glyph.coordinates = coords
        glyph.recalcBounds(font["glyf"])
    font["hmtx"].metrics[glyph_name] = (1000, glyph.xMin)


def symbol_outline(char: str, bold: bool):
    # Coordinates in a 1000-unit cell, centred on the CJK punctuation axis.
    pen = TTGlyphPen(None)
    weight = 90 if bold else 62

    def polygon(points, hole=False):
        area = sum(x * v - y * u for (x, y), (u, v) in zip(points, points[1:] + points[:1]))
        if (area > 0) != hole:
            points = points[::-1]
        pen.moveTo(points[0])
        for point in points[1:]:
            pen.lineTo(point)
        pen.closePath()

    def circle(x, y, radius, hole=False):
        polygon([(x + radius * cos(i * pi / 16), y + radius * sin(i * pi / 16)) for i in range(32)], hole)

    def stroke(*points, width=weight):
        r = width / 2
        for x, y in points:
            circle(x, y, r)
        for (x, y), (u, v) in zip(points, points[1:]):
            scale = r / hypot(u - x, v - y)
            dx, dy = (v - y) * scale, (x - u) * scale
            polygon([(x + dx, y + dy), (u + dx, v + dy), (u - dx, v - dy), (x - dx, y - dy)])

    def path(*points):
        stroke(*[(1000 - x if char in "↩⌦" else x, y) for x, y in points])

    if char in "☐☑☒":
        stroke((145, 20), (855, 20), (855, 730), (145, 730), (145, 20))
        if char == "☑":
            stroke((290, 375), (448, 208), (715, 564))
        if char == "☒":
            stroke((320, 195), (680, 555))
            stroke((320, 555), (680, 195))
    elif char == "✔":
        stroke((145, 390), (400, 105), (857, 684), width=weight + 60)
    elif char in "✗✘":
        width = weight + (60 if char == "✘" else 10)
        stroke((227, 75), (773, 675), width=width)
        stroke((227, 675), (773, 75), width=width)
    elif char in "↪↩↳":
        if char == "↳":
            path((140, 713), (140, 270), (860, 270))
        else:
            path((340, 640), (270, 640), (197, 625), (138, 586), (100, 526),
                 (86, 455), (100, 384), (138, 324), (197, 285), (270, 270), (860, 270))
        path((650, 480), (860, 270), (650, 60))
    elif char == "➜":
        stroke((138, 375), (838, 375), width=weight + 50)
        stroke((580, 635), (840, 375), (580, 115), width=weight + 50)
    elif char == "⌥":
        stroke((95, 645), (340, 645), (650, 105), (905, 105))
        stroke((630, 645), (905, 645))
    elif char == "⌃":
        stroke((175, 222), (500, 547), (825, 222))
    elif char in "⌫⌦":
        path((76, 375), (350, 670), (920, 670), (920, 80), (350, 80), (76, 375))
        path((450, 239), (722, 511))
        path((450, 511), (722, 239))
    elif char == "⇥":
        stroke((100, 375), (720, 375))
        stroke((510, 585), (720, 375), (510, 165))
        stroke((881, 692), (881, 58))
    elif char == "↵":
        stroke((859, 700), (859, 270), (140, 270))
        stroke((350, 480), (140, 270), (350, 60))
    elif char == "⚙":
        polygon([(500 + r * cos(i*pi/16), 375 + r * sin(i*pi/16))
                 for i in range(32) for r in [400 if i % 4 in (0, 1) else 306]])
        circle(500, 375, 230 - weight, hole=True)
    elif char == "✎":
        stroke((147, 22), (215, 242), (702, 729), (854, 577), (367, 90), (147, 22))
        stroke((603, 630), (755, 478))
        stroke((215, 242), (367, 90))
    elif char == "✉":
        stroke((92, 93), (908, 93), (908, 657), (92, 657), (92, 93))
        stroke((103, 646), (500, 327), (897, 646))
    elif char == "⎋":
        arc = []
        for step in range(31):
            angle = (165 + step * 10) * pi / 180
            arc.append((500 + 235 * cos(angle), 350 + 235 * sin(angle)))
        stroke(*arc)
        stroke((392, 548), (255, 685))
        stroke((238, 574), (255, 685), (365, 680))
    elif char == "⇤":
        stroke((160, 650), (160, 100), width=weight + 10)
        stroke((850, 375), (300, 375), width=weight + 20)
        stroke((520, 585), (290, 375), (520, 165), width=weight + 20)
    elif char == "⇪":
        stroke((230, 120), (770, 120), width=weight + 20)
        stroke((500, 230), (500, 650), width=weight + 20)
        stroke((310, 450), (500, 660), (690, 450), width=weight + 20)
    elif char == "↲":
        stroke((760, 700), (760, 300), (270, 300), width=weight + 20)
        stroke((480, 500), (270, 300), (480, 100), width=weight + 20)
    elif char == "‣":
        inset = 0 if bold else 20
        polygon([(300 + inset, 145 + inset), (300 + inset, 605 - inset), (700 - inset, 375)])
    elif char in "✦✧":
        polygon([(500, 800), (630, 505), (925, 375), (630, 245),
                 (500, -50), (370, 245), (75, 375), (370, 505)])
        if char == "✧":
            r = 270 - weight
            polygon([(500, 375+r), (500+r, 375), (500, 375-r), (500-r, 375)], hole=True)
    glyph = pen.glyph()
    glyph.flags[0] |= flagOverlapSimple
    glyph.recalcBounds(None)
    return glyph


def add_symbols(font: TTFont, bold: bool) -> None:
    cmap = font.getBestCmap()
    for char in SYMBOLS:
        name = f"uni{ord(char):04X}"
        glyph = symbol_outline(char, bold)
        font["glyf"][name] = glyph
        font["hmtx"][name] = (1000, glyph.xMin)
        cmap[ord(char)] = name


def add_ligatures(font: TTFont) -> dict[str, str]:
    cmap = font.getBestCmap()
    glyf = font["glyf"]
    hmtx = font["hmtx"]
    result = {}
    for text, char in LIGATURES.items():
        base = cmap[ord(char)]
        name = f"notes{ord(char):04X}"
        result[text] = name
        if name in glyf:
            continue
        width = sum(hmtx[cmap[ord(c)]][0] for c in text)
        offset = (width - hmtx[base][0]) // 2
        pen = TTGlyphPen(glyf)
        pen.addComponent(base, (1, 0, 0, 1, offset, 0))
        glyf[name] = pen.glyph()
        hmtx[name] = (width, hmtx[base][1] + offset)
    return result

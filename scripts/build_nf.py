#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Add private-use desktop icons to the two verified base families."""

import json
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from fontTools.ttLib import TTCollection, TTFont

from build import (
    DIST, LATIN_TARGET_WIDTH, ROOT, SOURCES, STYLES, VERSION, StyleBuild,
    rebuild_unicode_cmap, sha256, update_names,
)
from families import FAMILIES, NF_ARCHIVE, NF_FAMILIES, NF_MAP, NF_VERSION, Family

ICON_SETS = ("cod", "custom", "dev", "fa", "md", "oct", "pl", "ple", "seti")
SEPARATORS = range(0xE0B0, 0xE0D8)


def private_use(cp: int) -> bool:
    return 0xE000 <= cp <= 0xF8FF or 0xF0000 <= cp <= 0xFFFFD or 0x100000 <= cp <= 0x10FFFD


def icon_codepoints() -> set[int]:
    entries = json.loads((SOURCES / NF_MAP).read_text(encoding="utf-8"))
    return {
        int(entry["code"], 16) for name, entry in entries.items()
        if name.partition("-")[0] in ICON_SETS and name != "cod-blank"
        and private_use(int(entry["code"], 16))
    }


def load_icons() -> dict:
    with ZipFile(SOURCES / NF_ARCHIVE) as archive:
        source = BytesIO(archive.read("SymbolsNerdFont-Regular.ttf"))
    icons = {}
    with TTFont(source) as font:
        cmap = font.getBestCmap()
        for cp in sorted(icon_codepoints()):
            glyph = font["glyf"][cmap[cp]]
            if glyph.numberOfContours <= 0:
                raise ValueError(f"Expected nonempty simple icon at U+{cp:04X}")
            glyph.removeHinting()
            glyph.recalcBounds(None)
            w, h = glyph.xMax - glyph.xMin, glyph.yMax - glyph.yMin
            if cp in SEPARATORS:
                # Touch consecutive cells and fill the 920/251 line box.
                width = LATIN_TARGET_WIDTH
                sx, sy = width / w, 1171 / h
            else:
                width = 1000
                sx = sy = min(1000 / font["head"].unitsPerEm, 900 / w, 920 / h)
            glyph.coordinates.translate((-glyph.xMin - w / 2, -glyph.yMin - h / 2))
            glyph.coordinates.scale((sx, sy))
            glyph.coordinates.translate((width / 2, 334.5))
            glyph.coordinates.toInt()
            glyph.recalcBounds(None)
            icons[cp] = (glyph, (width, glyph.xMin))
    return icons


def add_icons(font: TTFont, icons: dict, style: StyleBuild, family: Family) -> None:
    cmap = font.getBestCmap()
    if icons.keys() & cmap.keys():
        raise ValueError(f"{family.name} would overwrite existing characters")
    glyf, hmtx = font["glyf"], font["hmtx"]
    for cp, (glyph, metrics) in icons.items():
        name = f"nf{cp:X}"
        glyf[name] = glyph
        hmtx[name] = metrics
        cmap[cp] = name
    font.setGlyphOrder(glyf.glyphOrder)
    rebuild_unicode_cmap(font)
    font["OS/2"].recalcUnicodeRanges(font)
    update_names(font, style, family)
    font.recalcTimestamp = False


def output_record(path: Path, **metadata) -> dict:
    return {**metadata, "output": str(path.relative_to(ROOT)), "sha256": sha256(path), "bytes": path.stat().st_size}


def build_family(base: Family, family: Family, record: dict) -> dict:
    icons = load_icons()
    outputs = []
    print(f"{family.name}: {len(icons)} icons")
    for style, item in zip(STYLES, record["outputs"], strict=True):
        source = DIST / f"{base.compact}-{style.file_suffix}.ttf"
        if sha256(source) != item["sha256"]:
            raise ValueError(f"Stale input: {source}")
        path = DIST / f"{family.compact}-{style.file_suffix}.ttf"
        with TTFont(source) as font:
            add_icons(font, icons, style, family)
            font.save(path)
        outputs.append(output_record(path, style=item["style"]))
        print(f"wrote {path.name}")
    source = DIST / f"{base.compact}.ttc"
    if sha256(source) != record["ttc_output"]["sha256"]:
        raise ValueError(f"Stale input: {source}")
    path = DIST / f"{family.compact}.ttc"
    with TTCollection(source) as ttc:
        for face, style in zip(ttc.fonts, STYLES, strict=True):
            add_icons(face, icons, style, family)
        ttc.save(path, shareTables=True)
    print(f"wrote {path.name}")
    coverage = dict(record["coverage"])
    coverage["codepoints"] += len(icons)
    coverage["icons"] = len(icons)
    return {
        "family": family.name, "family_zh": family.chinese, "base": base.name,
        "coverage": coverage, "outputs": outputs,
        "ttc_output": output_record(path, faces=record["ttc_output"]["faces"]),
        "inputs": [*record["inputs"], NF_ARCHIVE, NF_MAP],
    }


def main() -> None:
    path = DIST / "build-manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest["version"] != VERSION:
        raise ValueError("Rebuild base families before adding icons")
    with ProcessPoolExecutor(max_workers=2) as pool:
        manifest["nf_families"] = list(pool.map(build_family, FAMILIES, NF_FAMILIES, manifest["families"]))
    manifest["nerd_fonts"] = {"version": NF_VERSION, "sets": ICON_SETS}
    for name in (NF_ARCHIVE, NF_MAP):
        manifest["inputs"][name] = {"sha256": sha256(SOURCES / name), "bytes": (SOURCES / name).stat().st_size}
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

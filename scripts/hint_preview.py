#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare temporary auto-hinted Regular faces without installing them."""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

from families import FAMILIES, INK
from render_preview import DIST, PREVIEW, load_font

SAMPLE = "量馨器赢  缓存策略与 API 响应  file 01 ilj  ☐☑☒✗✘"


def render(directory: Path) -> None:
    image = Image.new("RGB", (1180, 640), "#f5f5f0")
    draw = ImageDraw.Draw(image)
    draw.text((36, 22), "小字号对照   /   Regular", font=load_font(INK, 28, 1), fill="#1c302e")
    for i, family in enumerate(FAMILIES):
        source = DIST / f"{family.compact}-Regular.ttf"
        hinted = directory / f"{family.compact}-Hinted.ttf"
        subprocess.run([
            sys.executable, "-m", "ttfautohint", "-G", "24", "-r", "24",
            "-x", "0", "-W", "-F", " Hinted", str(source), str(hinted),
        ], check=True)
        with TTFont(source, lazy=True) as a, TTFont(hinted, lazy=True) as b:
            if a.getBestCmap().keys() != b.getBestCmap().keys() or "fpgm" not in b:
                raise ValueError(f"Invalid auto-hinted font for {family.name}")
        y = 85 + i * 254
        draw.rounded_rectangle((28, y, 1152, y + 230), radius=12, fill="white")
        for x, path, title in ((48, source, "默认"), (610, hinted, "自动 Hinting")):
            label = f"{family.chinese}    {title}    {path.stat().st_size / 1e6:.2f} MB"
            draw.text((x, y + 16), label, font=load_font(family, 19, 1), fill="#006c58")
        for row, size in enumerate((12, 13, 14, 16)):
            regular, test = [ImageFont.truetype(str(p), size) for p in (source, hinted)]
            if regular.getlength(SAMPLE) != test.getlength(SAMPLE):
                raise ValueError(f"Sample width changed at {size}px for {family.name}")
            for x, face in ((48, regular), (610, test)):
                draw.text((x, y + 60 + 40 * row), f"{size}px   {SAMPLE}", font=face, fill="#111")
            symbols = "☐☑☒✗✘"
            ratio = sum(bytes(test.getmask(symbols))) / sum(bytes(regular.getmask(symbols)))
            print(f"{family.name} {size}px: symbol coverage {ratio - 1:+.1%}")
    draw.text((36, 596), "FreeType 渲染。请按原始尺寸对照密集笔画、英文字母和任务框。", font=load_font(INK, 16), fill="#516460")
    PREVIEW.mkdir(exist_ok=True)
    image.save(PREVIEW / "hinting.png", optimize=True)


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        render(Path(folder))

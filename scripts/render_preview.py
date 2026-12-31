#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render a local PNG and HTML preview for the generated fonts."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
PREVIEW = ROOT / "preview"
FAMILY_COMPACT = "HoltwoodRoundedNotes"

SAMPLES = [
    "Holtwood Rounded Notes 0123456789 == != {}[]() illinois jilt",
    "中文圆体测试：笔记、摘录、待办与知识库。",
    "Mixed line: const note = \"中英混排\"; // fallback inside one font",
    "标点测试：“中文引号” ‘单引号’ —— 破折号 …… 省略号 · 间隔号",
    "全角标点：，。；：？！（）《》〈〉【】、",
    "常用符号：①②③ ❶❷ → ← × ÷ ± ■ □ ● ○ ♥ ♪",
    "Markdown: | 中文列 | English column | 备注 |",
]

HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Holtwood Rounded Notes Preview</title>
<style>
@font-face {
  font-family: "Holtwood Rounded Notes";
  src: url("../dist/HoltwoodRoundedNotes-Regular.ttf") format("truetype");
  font-weight: 400;
  font-style: normal;
}
@font-face {
  font-family: "Holtwood Rounded Notes";
  src: url("../dist/HoltwoodRoundedNotes-Bold.ttf") format("truetype");
  font-weight: 700;
  font-style: normal;
}
@font-face {
  font-family: "Holtwood Rounded Notes";
  src: url("../dist/HoltwoodRoundedNotes-Italic.ttf") format("truetype");
  font-weight: 400;
  font-style: italic;
}
:root { color-scheme: light; }
body {
  margin: 32px auto;
  max-width: 1080px;
  padding: 0 24px;
  color: #17191f;
  background: #f7f7f4;
  font-family: "Holtwood Rounded Notes", sans-serif;
}
section {
  margin: 0 0 24px;
  padding: 22px 24px;
  border: 1px solid #e2e2dc;
  border-radius: 12px;
  background: white;
}
h1 { font-size: 28px; margin: 0 0 20px; }
h2 { font-size: 17px; margin: 0 0 12px; color: #666; }
.sample { margin: 10px 0; font-size: 18px; line-height: normal; }
.fixed-leading .sample { line-height: 1.5; }
.small { font-size: 14px; }
.large { font-size: 24px; }
strong { font-weight: 700; }
em { font-style: italic; }
code { font-family: inherit; }
</style>
</head>
<body>
<h1>Holtwood Rounded Notes Preview</h1>
<section>
<h2>line-height: normal</h2>
<div class="sample">Holtwood Rounded Notes 0123456789 == != {}[]() illinois jilt</div>
<div class="sample">中文圆体测试：笔记、摘录、待办与知识库。</div>
<div class="sample">Mixed line: const note = "中英混排"; // fallback inside one font</div>
<div class="sample">标点测试：“中文引号” ‘单引号’ —— 破折号 …… 省略号 · 间隔号</div>
<div class="sample">全角标点：，。；：？！（）《》〈〉【】、</div>
<div class="sample">常用符号：①②③ ❶❷ → ← × ÷ ± ■ □ ● ○ ♥ ♪</div>
<div class="sample"><del>删除线测试：中文与 English strikeout alignment</del></div>
<div class="sample"><strong>Bold 粗体：中文圆体测试 0123456789</strong></div>
<div class="sample"><em>Italic 斜体：English italic with 中文正体</em></div>
</section>
<section class="fixed-leading">
<h2>line-height: 1.5</h2>
<div class="sample small">14px：这是一条中英混排笔记测试，with English words and 0123456789。</div>
<div class="sample">18px：这是一条中英混排笔记测试，with English words and 0123456789。</div>
<div class="sample large">24px：这是一条中英混排笔记测试，with English words。</div>
</section>
</body>
</html>
"""


def render_png() -> Path:
    regular = DIST / f"{FAMILY_COMPACT}-Regular.ttf"
    bold = DIST / f"{FAMILY_COMPACT}-Bold.ttf"
    italic = DIST / f"{FAMILY_COMPACT}-Italic.ttf"
    for path in (regular, bold, italic):
        if not path.exists():
            raise FileNotFoundError(path)

    size = 30
    margin = 34
    label_width = 120
    line_gap = 16
    width = 1680
    row_count = len(SAMPLES) + 2
    height = margin * 2 + row_count * (size + line_gap)

    image = Image.new("RGB", (width, height), "#fbfbf8")
    draw = ImageDraw.Draw(image)
    fonts = {
        "Regular": ImageFont.truetype(str(regular), size),
        "Bold": ImageFont.truetype(str(bold), size),
        "Italic": ImageFont.truetype(str(italic), size),
    }
    label_font = ImageFont.truetype(str(regular), 18)

    y = margin
    for text in SAMPLES:
        draw.text((margin, y + 5), "Regular", fill="#777", font=label_font)
        draw.text((margin + label_width, y), text, fill="#15171c", font=fonts["Regular"])
        y += size + line_gap

    draw.text((margin, y + 5), "Bold", fill="#777", font=label_font)
    draw.text((margin + label_width, y), "Bold 粗体：中文圆体测试 0123456789 == !=", fill="#15171c", font=fonts["Bold"])
    y += size + line_gap

    draw.text((margin, y + 5), "Italic", fill="#777", font=label_font)
    draw.text((margin + label_width, y), "Italic 斜体：English italic with 中文正体 0123456789", fill="#15171c", font=fonts["Italic"])

    output = PREVIEW / "holtwood-rounded-notes-preview.png"
    image.save(output, optimize=True)
    return output


def render_small_sizes() -> Path:
    font_path = DIST / f"{FAMILY_COMPACT}-Regular.ttf"
    texts = [
        "中英混排笔记测试 with English 0123456789。",
        "标点：“引号”——破折号……省略号·间隔号",
        "const note = \"fallback\"; // 中文注释",
    ]
    sizes = [12, 14, 16, 18, 21, 24]
    margin = 20
    line_gap = 10
    width = 1100
    height = margin * 2 + sum(size + line_gap for size in sizes for _ in texts)

    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    y = margin
    for size in sizes:
        font = ImageFont.truetype(str(font_path), size)
        for text in texts:
            draw.text((margin, y), f"{size}px {text}", fill="#111", font=font)
            y += size + line_gap

    output = PREVIEW / "holtwood-rounded-notes-small-sizes.png"
    image.save(output, optimize=True)
    return output


def main() -> None:
    PREVIEW.mkdir(exist_ok=True)
    html_path = PREVIEW / "index.html"
    html_path.write_text(HTML, encoding="utf-8")
    png_path = render_png()
    small_png_path = render_small_sizes()
    print(f"wrote {html_path.relative_to(ROOT)}")
    print(f"wrote {png_path.relative_to(ROOT)}")
    print(f"wrote {small_png_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

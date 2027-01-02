#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Render side-by-side specimens from the two desktop collections."""

import argparse
from pathlib import Path
from statistics import median

from PIL import Image, ImageDraw, ImageFont

from families import CLEAR, FAMILIES, INK, NF_FAMILIES, Family

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
PREVIEW = ROOT / "preview"
SIZES = (14, 16, 18, 24)
ZH = (
    "今天整理了项目会议的笔记下周需要确认发布时间",
    "中英混排笔记测试今天整理知识库与项目进度下周学习计划包括文档管理任务分配和个人总结",
    "阅读摘录把复杂的问题拆开把重要的事情写清楚",
    "缓存策略与性能优化配置文件请求响应数据库网络服务",
)
EN = (
    "TodayIorganizedtheprojectmeetingnotesandwillconfirmthereleasedatenextweek",
    "Reviewmeetingnotesandupdateprojectplansforthecomingweekwiththeteam",
    "ReadingNotesBreakdowncomplexproblemsandwriteaboutwhatmattersclearly",
    "CachePolicyandPerformanceConfigurationRequestsResponsesDatabaseNetworkServices",
)


def load_font(family: Family, size: int, face: int = 0) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(DIST / f"{family.compact}.ttc"), size, index=face)


def gain(family: Family, size: int, samples: tuple[str, ...]) -> float:
    regular, bold = load_font(family, size), load_font(family, size, 1)
    return 100 * median(
        sum(bytes(bold.getmask(s))) / sum(bytes(regular.getmask(s))) - 1
        for s in samples
    )


def render_comparison() -> Image.Image:
    image = Image.new("RGB", (1360, 838), "#f5f5f0")
    draw = ImageDraw.Draw(image)
    ink, muted = "#1c302e", "#516460"
    colors = {INK: "#324670", CLEAR: "#006c58"}

    def label(x, y, text, size=18, face=0, color=ink, family=INK):
        font = load_font(family, size, face)
        draw.text((x, y), text, font=font, fill=color, features=["chws"], anchor="ls")

    label(44, 62, "墨圆体与清圆体", 34, 1)
    label(1062, 59, "INK ROUND  /  CLEAR ROUND", 17, 1, muted)
    label(44, 103, "两栏使用相同的英文字体、字号和行距。请按原始尺寸查看小字。", color=muted)
    for x, family, source in zip((44, 700), FAMILIES, ("资源圆体", "文渊圆体")):
        draw.rounded_rectangle((x, 132, x + 616, 535), 14, fill="white")
        label(x + 24, 173, f"{family.chinese}  {family.name}", 24, 1, colors[family], family)
        label(x + 516, 171, source, 18, 0, muted, family)
        draw.line((x + 24, 192, x + 592, 192), fill="#dce2da")
        for y, size, face, text in [
            (235, 26, 1, "第 3 章  交付计划与 Review Notes"),
            (278, 18, 0, "在笔记中整理 12 条摘录，标记 OpenAI 与 GitHub 的更新。"),
            (311, 18, 2, "导出 PDF 和 Markdown，检查 don’t、O’Reilly 和 3 kg。"),
            (344, 18, 1, "重要事项  周五前确认缓存策略与 API 响应时间。"),
            (386, 16, 0, "16px   阅读摘录  把复杂的问题拆开，把重要的事情写清楚。"),
            (416, 16, 1, "16px   阅读摘录  把复杂的问题拆开，把重要的事情写清楚。"),
            (450, 14, 0, "14px   文件夹 / 知识库 / 每周复盘   2026-12-31   09:45"),
            (477, 14, 1, "14px   文件夹 / 知识库 / 每周复盘   2026-12-31   09:45"),
            (512, 17, 3, "Bold Italic   中英混排   “参考《排版规范》（第二版）。”"),
        ]:
            label(x + 24, y, text, size, face, family=family)

    label(44, 592, "加粗后墨色增加了多少？", 24, 1)
    for i, size in enumerate(SIZES):
        label(675 + 162 * i, 592, f"{size}px", 17, 1, muted)
    rows = [
        (INK, EN, "共用英文", "Code New Roman", ink),
        (INK, ZH, INK.chinese, "资源圆体   Regular / Bold", colors[INK]),
        (CLEAR, ZH, CLEAR.chinese, "文渊圆体   380 / 570", colors[CLEAR]),
    ]
    for i, (family, samples, name, weights, color) in enumerate(rows):
        y = 646 + i * 48
        draw.line((44, y - 32, 1316, y - 32), fill="#dce2da")
        label(50, y, name, 18, 1, color, family)
        label(240, y, weights, 18, color=muted)
        for j, size in enumerate(SIZES):
            value = gain(family, size, samples)
            label(663 + 162 * j, y, f"{value:+.1f}%", 18, 1, color)
    label(44, 799, "表中为四组样文加粗前后像素覆盖量增幅的中位数。实际阅读效果也取决于笔画、字号与屏幕。", 17, color=muted)
    return image


def render_small_sizes() -> Image.Image:
    texts = [
        "中英混排笔记 English 0123456789。",
        "“引号”——破折号……省略号·间隔号",
        'const note = "text"  // 中文注释',
        "O’Reilly don’t ‘中文’ i̋ j̄ 3 kg ㍻ ㋿",
    ]
    sizes = (12, 14, 16, 18, 21, 24)
    height = 96 + sum((size + 10) * len(texts) + 18 for size in sizes)
    image = Image.new("RGB", (1360, height), "white")
    draw = ImageDraw.Draw(image)
    for x, family in zip((44, 700), FAMILIES):
        draw.text((x, 24), f"{family.chinese}  {family.name}", fill="#1c302e", font=load_font(family, 26, 1))
        y = 80
        for size in sizes:
            draw.line((x, y - 6, x + 616, y - 6), fill="#dce2da")
            font = load_font(family, size)
            for text in texts:
                line = f"{size}px  {text}"
                if font.getbbox(line, features=["chws"])[2] > 616:
                    raise ValueError(f"Sample exceeds column width: {line}")
                draw.text((x, y), line, fill="#111", font=font, features=["chws"])
                y += size + 10
            y += 18
    return image


def render_options() -> Image.Image:
    image = Image.new("RGB", (1260, 716), "#f5f5f0")
    draw = ImageDraw.Draw(image)
    dark, muted = "#1c302e", "#516460"
    draw.text((36, 24), "字形与笔记符号", font=load_font(INK, 32, 1), fill=dark)
    draw.text((925, 36), "INK ROUND / CLEAR ROUND", font=load_font(INK, 20, 1), fill=muted)
    rows = (("", ""), ("ss07", "ss04"), ("ss08", "ss05"), ("onum", "ss06"))
    for x, family, accent in ((36, INK, "#324670"), (641, CLEAR, "#006c58")):
        draw.rounded_rectangle((x, 90, x + 583, 681), 14, fill="white")
        label = load_font(family, 17)
        draw.text((x + 24, 111), f"{family.chinese}  {family.name}", font=load_font(family, 24, 1), fill=accent)
        for i, (tag, letter_tag) in enumerate(rows):
            y = 167 + 50 * i
            draw.text((x + 24, y), tag or "默认", font=label, fill=muted)
            draw.text((x + 88, y - 5), "0O  0123456789", font=load_font(family, 24), fill=dark, features=[tag] if tag else [])
            draw.text((x + 312, y), letter_tag or "默认", font=label, fill=muted)
            draw.text((x + 370, y - 5), "file join fr &", font=load_font(family, 23), fill=dark,
                      features=[letter_tag] if letter_tag else [])
        draw.line((x + 24, 360, x + 559, 360), fill="#dce2da")
        for i, tag in enumerate(("", "dlig")):
            draw.text((x + 24, 384 + 44 * i), tag or "默认", font=label, fill=muted)
            draw.text((x + 88, 379 + 44 * i), "[x] [ ] -> <- => <=> != >= <=", font=load_font(family, 25),
                      fill=dark, features=[tag] if tag else [])
        for i, text in enumerate(("☐ ☑ ☒ ✓ ✔ ✗ ✘   ↳ ↪ ↩ ➜   ✦ ✧", "⌥ ⌃ ⌫ ⌦ ⇥ ↵ ⎋ ⇤ ⇪ ↲ ‣   H₂O x² aₙ")):
            draw.text((x + 24, 490 + 55 * i), text, font=load_font(family, 23), fill=dark)
        for i, tag in enumerate(("", "ss10")):
            draw.text((x + 24, 602 + 34 * i), tag or "默认", font=label, fill=muted)
            draw.text((x + 88, 598 + 34 * i), "‘API’.  the ’90s  2026’s plan", font=load_font(family, 21),
                      fill=dark, features=[tag] if tag else [])
    return image


def render_desktop() -> Image.Image:
    image = Image.new("RGB", (1260, 840), "#f5f5f0")
    draw = ImageDraw.Draw(image)
    dark, muted, line = "#1c302e", "#516460", "#dce2da"
    draw.text((36, 24), "桌面图标、状态栏与数学符号", font=load_font(INK, 32, 1), fill=dark)
    draw.text((884, 35), "Nerd Fonts 3.5.1  /  ss09", font=load_font(INK, 20, 1), fill=muted)

    def section_heading(x: int, y: int, family: Family, title: str, note: str = "") -> None:
        draw.text((x, y), title, font=load_font(family, 19, 1), fill=dark)
        if note:
            draw.text((x, y + 27), note, font=load_font(family, 16), fill=muted)

    for x, family, accent in zip((36, 641), NF_FAMILIES, ("#324670", "#006c58")):
        draw.rounded_rectangle((x, 90, x + 583, 802), 14, fill="white")
        left = x + 26
        right = x + 557
        draw.text((left, 113), f"{family.chinese}  {family.name}", font=load_font(family, 25, 1), fill=accent)

        section_heading(left, 160, family, "文件与开发工具图标", "选自 Nerd Fonts，普通版不包含这些私用区图标")
        items = (
            ("\uea83", "项目笔记"), ("\ue606", "main.py"),
            ("\uf09b", "仓库动态"), ("\ue702", "Git"),
            ("\uea85", "Terminal"), ("\ue7b0", "Docker"),
            ("\ue60b", "config.json"), ("\uf121", "Code Review"),
        )
        icon_font = load_font(family, 21)
        item_font = load_font(family, 19)
        for index, (icon, text) in enumerate(items):
            col, row = index % 2, index // 2
            ix = left + col * 272
            iy = 216 + row * 40
            draw.rounded_rectangle((ix, iy - 4, ix + 34, iy + 28), 8, fill="#eef2ed")
            draw.text((ix + 17, iy + 12), icon, font=icon_font, fill=accent, anchor="mm")
            draw.text((ix + 45, iy), text, font=item_font, fill=dark)

        draw.line((left, 384, right, 384), fill=line)
        section_heading(left, 406, family, "状态栏分隔符", "上：面包屑分隔；下：Powerline 填充相邻色块")

        crumb_y = 468
        draw.rounded_rectangle((left, crumb_y, right, crumb_y + 42), 8, fill=accent)
        draw.text((left + 18, crumb_y + 9), "\ue0a0 main  \ue0b1  \uf07b notes  \ue0b1  \uf00c 12 checks",
                  font=load_font(family, 21), fill="white")

        power_y = 538
        power_font = load_font(family, 22)
        power_h = round(22 * 1.171)
        middle, light = "#263c36", "#d8e2dc"
        widths = (150, 188, right - left - 338)
        x1 = left + widths[0]
        x2 = x1 + widths[1]
        draw.rectangle((left, power_y, x1, power_y + power_h), fill=accent)
        draw.rectangle((x1, power_y, x2, power_y + power_h), fill=middle)
        draw.rectangle((x2, power_y, right, power_y + power_h), fill=light)
        draw.text((left + 12, power_y - 1), "\ue0a0 main", font=power_font, fill="white")
        draw.text((x1, power_y - 1), "\ue0b0", font=power_font, fill=accent)
        draw.text((x1 + 24, power_y - 1), "\uf07b notes", font=power_font, fill="white")
        draw.text((x2, power_y - 1), "\ue0b0", font=power_font, fill=middle)
        draw.text((x2 + 24, power_y - 1), "\uf00c 12 checks", font=power_font, fill=dark)
        draw.text((left, 584), "图标位于 Unicode 私用区；分享笔记时，接收方也需要兼容 NF 的字体。",
                  font=load_font(family, 16), fill=muted)

        draw.line((left, 622, right, 622), fill=line)
        section_heading(left, 644, family, "紧凑数学符号", "ss09 让 ×、÷、± 与数字等宽；默认保留中文全角形式")
        for i, tag in enumerate(("", "ss09")):
            y = 705 + i * 39
            draw.text((left, y + 3), tag or "默认", font=load_font(family, 17), fill=muted)
            draw.text((left + 76, y), "1920×1080   2×3÷6=1   30±5℃", font=load_font(family, 23),
                      fill=dark, features=[tag] if tag else [])
    return image


def render_reading_specimen() -> Image.Image:
    image = Image.new("RGB", (1400, 1160), "#dce2da")
    sizes = (12, 14, 16, 18, 24)
    themes = (
        ("浅色", "#fbfbf7", "#172421", "#5b6c68"),
        ("深色", "#17211f", "#edf4ef", "#9fb1ab"),
    )
    samples = (
        (0, "Regular  0OQD 1Il|! 5S 8B"),
        (1, "Bold  0OQD 1Il|! 5S 8B"),
        (2, "Italic  i̋ j̄ j̣ f̄ r̄  English"),
        (3, "Bold Italic  粗斜体 English 中文直立"),
    )
    for row, (theme_name, background, ink, muted) in enumerate(themes):
        for col, family in enumerate(FAMILIES):
            x0 = 20 + col * 690
            y0 = 20 + row * 570
            x1 = x0 + 660
            y1 = y0 + 540
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((x0, y0, x1, y1), 14, fill=background)
            accent = "#6f88c8" if family is INK and row else "#324670" if family is INK else "#43a98d" if row else "#006c58"
            draw.text((x0 + 24, y0 + 18), f"{family.chinese}  {family.name} · {theme_name}", font=load_font(family, 22, 1), fill=accent)
            y = y0 + 58
            for size in sizes:
                draw.text((x0 + 24, y), f"{size}px", font=load_font(family, 13), fill=muted)
                line_y = y
                for face, text in samples:
                    draw.text((x0 + 82, line_y), text, font=load_font(family, size, face), fill=ink)
                    line_y += max(17, size + 5)
                y = line_y + 7
    return image


def render_grid_specimen() -> Image.Image:
    image = Image.new("RGB", (1400, 1660), "#dce2da")
    draw = ImageDraw.Draw(image)
    sizes = (12, 14, 16, 24, 32)
    themes = (
        ("浅色", "#fbfbf7", "#172421", "#5b6c68"),
        ("深色", "#17211f", "#edf4ef", "#9fb1ab"),
    )
    lines = (
        "╭──────╮  ┏━━━━━━┓  ╔══╦══╗",
        "│      │  ┃      ┃  ╠══╬══╣",
        "╰──────╯  ┗━━━━━━┛  ╚══╩══╝",
        "╒═╤═╕  ╓─╥─╖  ─┼─  ━╋━  ┄┆ ╱╲╳",
        "▏▎▍▌▋▊▉█  ▁▂▃▄▅▆▇█  ░▒▓█  ▌▐▌▐",
    )
    for row, (theme_name, background, ink, muted) in enumerate(themes):
        for col, family in enumerate(FAMILIES):
            x0 = 20 + col * 690
            y0 = 20 + row * 820
            draw.rounded_rectangle((x0, y0, x0 + 660, y0 + 800), 14, fill=background)
            accent = "#6f88c8" if family is INK and row else "#324670" if family is INK else "#43a98d" if row else "#006c58"
            draw.text((x0 + 24, y0 + 18), f"{family.chinese}  {family.name} · {theme_name}", font=load_font(family, 22, 1), fill=accent)
            y = y0 + 58
            for size in sizes:
                draw.text((x0 + 24, y), f"{size}px", font=load_font(family, 13), fill=muted)
                line_y = y
                for index, text in enumerate(lines):
                    draw.text((x0 + 82, line_y), text, font=load_font(family, size), fill=ink)
                    line_height = size * 1.171
                    line_y += line_height
                    if index in (2, 3):
                        line_y += max(4, line_height * 0.35)
                y = line_y + 5
    return image


def render_before_after(baseline: Path) -> Image.Image:
    image = Image.new("RGB", (1240, 754), "#e7ece7")
    draw = ImageDraw.Draw(image)
    ink, muted = "#172421", "#526762"
    title, label = load_font(INK, 26, 1), load_font(INK, 17)
    draw.text((40, 23), "墨圆体  Ink Round Regular   /   符号与排版对比", font=title, fill=ink)
    for col, (folder, version, color) in enumerate((
        (baseline, "v0.5.0", "#43577c"), (DIST, "v0.6.0", "#006c58"),
    )):
        x = 60 + col * 600
        draw.rounded_rectangle((x - 30, 80, x + 550, 724), 16, fill="#fffefa")
        draw.text((x, 100), version, font=title, fill=color)
        draw.line((x, 145, x + 515, 145), fill="#dce2da")
        face = ImageFont.truetype(str(folder / "InkRound-Regular.ttf"), 32)
        for y, heading in (
            (165, "任务列表  /  32px"), (294, "键盘与列表符号  /  32px"),
            (386, "双线与圆角  /  32px"), (565, "进度与阴影  /  24px"),
            (641, "英文撇号  /  26px" + ("  ·  ss10 开启" if col else "  ·  默认")),
        ):
            draw.text((x, y), heading, font=label, fill=muted)
        draw.text((x, 196), "✓ 完成", font=face, fill=ink)
        draw.text((x, 234), "✔ 完成", font=face, fill=ink)
        draw.text((x + 176, 215), "☐ ☑ ☒ ✗ ✘", font=face, fill=ink)
        if col:
            draw.text((x, 326), "⎋  ⇤  ⇪  ↲  ‣", font=face, fill=ink)
        else:
            draw.text((x, 334), "原字体未收录这五个符号", font=label, fill=muted)
        for row, line in enumerate(("╔══╦══╗   ╭──────╮", "╠══╬══╣   │      │", "╚══╩══╝   ╰──────╯")):
            draw.text((x, 422 + row * 32 * 1.171), line, font=face, fill=ink)
        draw.text((x, 596), "▏▎▍▌▋▊▉█  ▁▂▃▄▅▆▇█  ░▒▓█", font=face.font_variant(size=24), fill=ink)
        draw.text((x, 672), "‘API’.  ’90s  2026’s plan", font=face.font_variant(size=26),
                  fill=ink, features=["ss10"] if col else [])
    return image


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, help="v0.5.0 TTF directory for the comparison specimen")
    args = parser.parse_args()
    PREVIEW.mkdir(exist_ok=True)
    if args.baseline:
        render_before_after(args.baseline).save(PREVIEW / "v0.6.0-before-after.png", optimize=True)
    render_comparison().save(PREVIEW / "holtwood-rounded-notes-preview.png", optimize=True)
    render_small_sizes().save(PREVIEW / "holtwood-rounded-notes-small-sizes.png", optimize=True)
    render_options().save(PREVIEW / "features.png", optimize=True)
    render_desktop().save(PREVIEW / "desktop.png", optimize=True)
    render_reading_specimen().save(PREVIEW / "reading.png", optimize=True)
    render_grid_specimen().save(PREVIEW / "grid.png", optimize=True)

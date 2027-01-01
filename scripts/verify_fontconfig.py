#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check Linux family and style selection without installing any fonts."""

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.sax.saxutils import escape

from families import FAMILIES, NF_FAMILIES

DIST = Path(__file__).resolve().parents[1] / "dist"
STYLES = ("Regular", "Bold", "Italic", "Bold Italic")


def check_format(extension: str) -> None:
    with TemporaryDirectory() as directory:
        root = Path(directory)
        fonts = root / "fonts"
        fonts.mkdir()
        families = (*FAMILIES, *NF_FAMILIES)
        filenames = {}
        for family in families:
            for style in STYLES:
                suffix = "-" + style.replace(" ", "") if extension == "ttf" else ""
                filenames[family, style] = f"{family.compact}{suffix}.{extension}"
        for filename in set(filenames.values()):
            (fonts / filename).symlink_to(DIST / filename)
        config = root / "fonts.conf"
        config.write_text(
            f"<fontconfig><dir>{escape(str(fonts))}</dir>"
            f"<cachedir>{escape(str(root / 'cache'))}</cachedir></fontconfig>",
            encoding="utf-8",
        )
        env = dict(os.environ, FONTCONFIG_FILE=str(config))
        for family in families:
            for name in (family.name, family.chinese):
                for index, style in enumerate(STYLES):
                    query = f"{name}:style={style}"
                    match = subprocess.check_output(
                        ["fc-match", "--format", "%{family}|%{style}|%{index}|%{file}", query],
                        env=env, text=True,
                    )
                    names, styles, face, path = match.split("|")
                    expected = index if extension == "ttc" else 0
                    if (
                        name not in names.split(",") or style not in styles.split(",")
                        or int(face) != expected or Path(path).name != filenames[family, style]
                    ):
                        raise ValueError(f"{extension} {query} matched {match}")
            print(f"PASS {extension} {family.name} / {family.chinese}")


if __name__ == "__main__":
    check_format("ttc")
    check_format("ttf")

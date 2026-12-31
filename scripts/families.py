# SPDX-License-Identifier: MIT
from dataclasses import dataclass


@dataclass(frozen=True)
class Family:
    name: str
    chinese: str
    wenyuan_weights: tuple[int, int] | None = None
    nerd: bool = False

    @property
    def compact(self) -> str:
        return self.name.replace(" ", "")

    @property
    def css(self) -> str:
        return self.name.lower().replace(" ", "-") + ".css"


INK = Family("Ink Round", "墨圆体")
CLEAR = Family("Clear Round", "清圆体", (380, 570))
FAMILIES = (INK, CLEAR)
NF_FAMILIES = tuple(Family(f"{f.name} NF", f"{f.chinese} NF", f.wenyuan_weights, True) for f in FAMILIES)
NF_VERSION = "3.5.1"
NF_ARCHIVE = "NerdFontsSymbolsOnly.zip"
NF_MAP = "nerd-glyphnames.json"
WENYUAN_FILE = "WenYuanRoundedSCVF.ttf"
WENYUAN_URL = f"https://github.com/takushun-wu/WenYuanFonts/releases/download/v1.110/{WENYUAN_FILE}"


HAN_RANGES = ((0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0x20000, 0x2EE5F), (0x30000, 0x3347F))


def ideographs(codepoints: set[int]) -> set[int]:
    return {cp for cp in codepoints if any(lo <= cp <= hi for lo, hi in HAN_RANGES)}

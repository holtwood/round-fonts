#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Download and verify pinned upstream font sources."""

from __future__ import annotations

import hashlib
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

import py7zr

from families import NF_ARCHIVE, NF_MAP, NF_VERSION, WENYUAN_FILE, WENYUAN_URL

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "sources"
LICENSES = ROOT / "licenses"

CODEFACE_COMMIT = "40538ae5ffee793c98355b2c03c30130aed51932"
CNR_BASE = (
    "https://raw.githubusercontent.com/chrissimpkins/codeface/"
    f"{CODEFACE_COMMIT}/fonts/code-new-roman"
)

RHR_ARCHIVE_URL = (
    "https://github.com/CyanoHao/Resource-Han-Rounded/releases/download/"
    "v0.990/RHR-CN-0.990.7z"
)
RHR_LICENSE_URL = (
    "https://raw.githubusercontent.com/CyanoHao/Resource-Han-Rounded/"
    "v0.990/LICENSE.txt"
)

CNR_FILES = {
    "CodeNewRoman-Regular.otf": (
        f"{CNR_BASE}/Code%20New%20Roman-Regular.otf",
        "dfa19137778f3af70380f68452dc1c2ab364597cddda80a10819e46e35c1b984",
    ),
    "CodeNewRoman-Bold.otf": (
        f"{CNR_BASE}/Code%20New%20Roman-Bold.otf",
        "42d7dd94691a24bc3aece8489c24c8050250b320a6ec1d250115dafbfa0314f3",
    ),
    "CodeNewRoman-Italic.otf": (
        f"{CNR_BASE}/Code%20New%20Roman-Italic.otf",
        "3d2f971aa1829cca3df46cdf9f4385c57afba9e507b1821ba64d73dc1cc7ec08",
    ),
}

RHR_ARCHIVE_SHA256 = "e7005f7b4a7a0b8352d32c4a1358ff47564eb73be7fdb2db00d9f792755e9dc7"
RHR_FILES = {
    "ResourceHanRoundedCN-Regular.ttf": "1c5c623f008eabef10c45135a48b01b46311f9369c28857355872cfe05f48dc0",
    "ResourceHanRoundedCN-Bold.ttf": "f713907a21a10701cd68a7ce3e345ccdce46c789e1809d65ace54e095d7107c3",
}

LICENSE_FILES = {
    "WenYuan-LICENSE.md": (
        "https://raw.githubusercontent.com/takushun-wu/WenYuanFonts/v1.110/LICENSE.md",
        "c149e69d2e578e94e3fb8dd96e0f687757fbd00a63603d0a8979ec49237cf8be",
    ),
    "CodeNewRoman-license.txt": (
        f"{CNR_BASE}/license.txt",
        "bd5d5113498de3036d9d5c9c11d0f744cd79d31146f27ef6f7bcf8877acfdd94",
    ),
    "ResourceHanRounded-OFL.txt": (
        RHR_LICENSE_URL,
        "7abe5f490780cd2fd5a67502b993e244ef87d631fb7b98244e9819ff590da4af",
    ),
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, destination: Path, expected_sha256: str) -> None:
    if destination.exists() and sha256(destination) == expected_sha256:
        print(f"ok       {destination.relative_to(ROOT)}")
        return

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    print(f"download {destination.relative_to(ROOT)}")
    request = urllib.request.Request(url, headers={"User-Agent": "holtwood-fonts/0.1"})
    with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as output:
        shutil.copyfileobj(response, output)

    actual = sha256(temporary)
    if actual != expected_sha256:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(
            f"SHA-256 mismatch for {destination.name}: expected {expected_sha256}, got {actual}"
        )
    temporary.replace(destination)


def extract_rhr_archive() -> None:
    missing = [
        name
        for name, expected in RHR_FILES.items()
        if not (SOURCES / name).exists() or sha256(SOURCES / name) != expected
    ]
    if not missing:
        for name in RHR_FILES:
            print(f"ok       sources/{name}")
        return

    archive = SOURCES / "RHR-CN-0.990.7z"
    download(RHR_ARCHIVE_URL, archive, RHR_ARCHIVE_SHA256)

    with tempfile.TemporaryDirectory(prefix="rhr-extract-") as temporary_dir:
        with py7zr.SevenZipFile(archive, "r") as seven_zip:
            seven_zip.extract(path=temporary_dir, targets=list(RHR_FILES))
        for name, expected in RHR_FILES.items():
            extracted = Path(temporary_dir) / name
            if not extracted.exists():
                raise RuntimeError(f"{name} was not found in {archive.name}")
            if sha256(extracted) != expected:
                raise RuntimeError(f"SHA-256 mismatch for extracted {name}")
            shutil.copy2(extracted, SOURCES / name)
            print(f"extract  sources/{name}")


def main() -> int:
    SOURCES.mkdir(exist_ok=True)
    LICENSES.mkdir(exist_ok=True)

    for filename, (url, expected) in CNR_FILES.items():
        download(url, SOURCES / filename, expected)

    extract_rhr_archive()
    download(
        WENYUAN_URL, SOURCES / WENYUAN_FILE,
        "00d2089b6c51b8e0ed0fb237b1a525d0b42acd1513bbca2433e40d277f70a631",
    )

    download(
        f"https://github.com/ryanoasis/nerd-fonts/releases/download/v{NF_VERSION}/{NF_ARCHIVE}",
        SOURCES / NF_ARCHIVE,
        "fdca3682534f6f65e1ccb2345b0362ccf67d9b8eca7c8025330946e93e2473bc",
    )
    download(
        f"https://raw.githubusercontent.com/ryanoasis/nerd-fonts/v{NF_VERSION}/glyphnames.json",
        SOURCES / NF_MAP,
        "d2fa6615a38eb527462cb71ff17aa44b1d6453d437ed263ab8d5b458393669e8",
    )
    for filename, (url, expected) in LICENSE_FILES.items():
        download(url, LICENSES / filename, expected)

    print("source fonts are ready")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1)

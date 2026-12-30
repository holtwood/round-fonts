#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Package generated fonts and license notices as a release zip."""

from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
LICENSES = ROOT / "licenses"
FAMILY_COMPACT = "HoltwoodRoundedNotes"
STYLES = ["Regular", "Bold", "Italic"]
FIXED_ZIP_DATE = (2026, 1, 1, 0, 0, 0)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def add_file(archive: zipfile.ZipFile, source: Path, arcname: str) -> None:
    info = zipfile.ZipInfo(arcname, FIXED_ZIP_DATE)
    info.external_attr = 0o644 << 16
    archive.writestr(info, source.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def main() -> int:
    manifest_path = DIST / "build-manifest.json"
    if not manifest_path.exists():
        raise RuntimeError("dist/build-manifest.json is missing; run `make build` first")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    version = manifest["version"]

    fonts = [DIST / f"{FAMILY_COMPACT}-{style}.ttf" for style in STYLES]
    license_files = sorted(LICENSES.glob("*.txt"))
    missing = [str(path.relative_to(ROOT)) for path in fonts if not path.exists()]
    if missing:
        raise RuntimeError("missing font outputs: " + ", ".join(missing))
    if not license_files:
        raise RuntimeError("no license text files found")

    zip_path = DIST / f"{FAMILY_COMPACT}-v{version}.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        for font in fonts:
            add_file(archive, font, font.name)
        add_file(archive, ROOT / "LICENSE", "LICENSE")
        for license_file in license_files:
            add_file(archive, license_file, f"licenses/{license_file.name}")
        add_file(archive, manifest_path, "build-manifest.json")

    checksums_path = DIST / "SHA256SUMS.txt"
    checksum_targets = sorted(fonts, key=lambda path: path.name) + [zip_path]
    checksums_path.write_text(
        "".join(f"{sha256(path)}  {path.name}\n" for path in checksum_targets),
        encoding="utf-8",
    )

    print(f"wrote {zip_path.relative_to(ROOT)}")
    print(f"wrote {checksums_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1)

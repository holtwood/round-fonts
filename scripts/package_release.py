#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Package generated fonts and license notices for each family and format."""

from __future__ import annotations

import hashlib
import json
import sys
import zipfile
from pathlib import Path

from families import FAMILIES, NF_FAMILIES

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
LICENSES = ROOT / "licenses"
STYLES = ["Regular", "Bold", "Italic", "BoldItalic"]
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


def write_archive(
    zip_path: Path,
    payloads: list[Path],
    license_files: list[Path],
    manifest_path: Path,
) -> None:
    with zipfile.ZipFile(zip_path, "w") as archive:
        for item in payloads:
            add_file(archive, item, item.name)
        add_file(archive, ROOT / "LICENSE", "LICENSE")
        add_file(archive, ROOT / "docs" / "usage.md", "USAGE.md")
        for license_file in license_files:
            add_file(archive, license_file, str(license_file.relative_to(ROOT)))
        add_file(archive, manifest_path, manifest_path.name)


def main() -> int:
    manifest_path = DIST / "build-manifest.json"
    if not manifest_path.exists():
        raise RuntimeError("dist/build-manifest.json is missing; run `make build` first")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    version = manifest["version"]

    records = {entry["family"]: entry for entry in manifest["families"] + manifest["nf_families"]}
    checksum_targets = []
    for family in (*FAMILIES, *NF_FAMILIES):
        record = records[family.name]
        outputs = record["outputs"] + [record["ttc_output"]]
        payloads = {
            "desktop-ttc": [DIST / f"{family.compact}.ttc"],
            "ttf": [DIST / f"{family.compact}-{style}.ttf" for style in STYLES],
        }
        license_files = sorted(LICENSES.glob("*.txt"))
        if family.wenyuan_weights:
            license_files.append(LICENSES / "WenYuan-LICENSE.md")
        if family.nerd:
            license_files.extend(sorted((LICENSES / "nerd-fonts").iterdir()))
        else:
            outputs.extend(record["woff2_outputs"] + [record["css_output"]])
            payloads["woff2"] = [DIST / f"{family.compact}-{s}.woff2" for s in STYLES] + [DIST / family.css]
            split = DIST / f"{family.compact}-v{version}-web-split.zip"
            checksum_targets.append(split)
        hashes = {ROOT / item["output"]: item["sha256"] for item in outputs}
        for kind, files in payloads.items():
            for path in files:
                if sha256(path) != hashes[path]:
                    raise RuntimeError(f"{path.name} differs from build-manifest.json")
            archive = DIST / f"{family.compact}-v{version}-{kind}.zip"
            write_archive(archive, files, license_files, manifest_path)
            checksum_targets.append(archive)
            print(f"wrote {archive.relative_to(ROOT)}")

    checksums_path = DIST / "SHA256SUMS.txt"
    checksums_path.write_text(
        "".join(f"{sha256(path)}  {path.relative_to(DIST)}\n" for path in sorted(checksum_targets)),
        encoding="utf-8",
    )
    print(f"wrote {checksums_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1)

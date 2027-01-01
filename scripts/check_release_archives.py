#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate the current release ZIP set against dist/build-manifest.json."""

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


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def license_names(wenyuan: bool, nerd: bool) -> list[str]:
    files = sorted(LICENSES.glob("*.txt"))
    if wenyuan:
        files.append(LICENSES / "WenYuan-LICENSE.md")
    if nerd:
        files.extend(sorted((LICENSES / "nerd-fonts").iterdir()))
    return [str(path.relative_to(ROOT)) for path in files]


def manifest_hashes(manifest: dict) -> dict[str, str]:
    if manifest.get("format") == "web-split":
        return manifest["sha256"]
    hashes = {}
    for family in manifest["families"] + manifest["nf_families"]:
        outputs = [*family["outputs"], family["ttc_output"]]
        if "woff2_outputs" in family:
            outputs.extend([*family["woff2_outputs"], family["css_output"]])
        for item in outputs:
            hashes[item["output"]] = item["sha256"]
    return hashes


def check_archive(path: Path, payloads: list[Path], license_paths: list[str], manifest_path: Path, version: str, errors: list[str]) -> None:
    if not path.exists():
        errors.append(f"missing archive {path.name}")
        return
    manifest_name = manifest_path.name
    payload_names = [item.name for item in payloads]
    expected = payload_names + ["LICENSE", "USAGE.md", *license_paths, manifest_name]
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            errors.append(f"{path.name}: duplicate entries")
        if names != expected:
            errors.append(f"{path.name}: entries differ from expected payload order/list")
        broken = archive.testzip()
        if broken is not None:
            errors.append(f"{path.name}: CRC failure in {broken}")
        present = set(names)
        if manifest_name not in present:
            return
        archived_manifest = archive.read(manifest_name)
        if archived_manifest != manifest_path.read_bytes():
            errors.append(f"{path.name}: content mismatch in {manifest_name}")
        manifest = json.loads(archived_manifest)
        if manifest["version"] != version:
            errors.append(f"{path.name}: manifest version mismatch")
        declared = manifest_hashes(manifest)
        split = manifest_path.parent != DIST
        if split and set(declared) != set(payload_names):
            errors.append(f"{path.name}: split manifest payload set differs")
        sources = {item.name: item for item in payloads}
        sources["LICENSE"] = ROOT / "LICENSE"
        sources["USAGE.md"] = ROOT / "docs" / "usage.md"
        for license_path in license_paths:
            sources[license_path] = ROOT / license_path
        for name, source in sources.items():
            if name not in present:
                continue
            actual = sha256_bytes(archive.read(name))
            if actual != sha256_file(source):
                errors.append(f"{path.name}: content mismatch in {name}")
            if name in payload_names:
                key = name if split else str(source.relative_to(ROOT))
                if declared.get(key) != actual:
                    errors.append(f"{path.name}: manifest SHA256 mismatch for {name}")


def main() -> int:
    build_manifest_path = DIST / "build-manifest.json"
    if not build_manifest_path.exists():
        raise RuntimeError("dist/build-manifest.json is missing")
    build_manifest = json.loads(build_manifest_path.read_text(encoding="utf-8"))
    version = build_manifest["version"]
    errors: list[str] = []
    expected_archives: list[Path] = []

    for family in (*FAMILIES, *NF_FAMILIES):
        compact = family.compact
        ttc = DIST / f"{compact}.ttc"
        ttfs = [DIST / f"{compact}-{style}.ttf" for style in STYLES]
        licenses = license_names(bool(family.wenyuan_weights), family.nerd)
        jobs = [
            (DIST / f"{compact}-v{version}-desktop-ttc.zip", [ttc], licenses, build_manifest_path),
            (DIST / f"{compact}-v{version}-ttf.zip", ttfs, licenses, build_manifest_path),
        ]
        if not family.nerd:
            woff2 = [DIST / f"{compact}-{style}.woff2" for style in STYLES] + [DIST / family.css]
            split_dir = DIST / "web-split"
            split_files = []
            for style in STYLES:
                split_files.append(split_dir / f"{compact}-{style}-Text.woff2")
                if style in ("Regular", "Bold"):
                    split_files.append(split_dir / f"{compact}-{style}-Han.woff2")
            split_files.append(split_dir / family.css)
            jobs.extend([
                (DIST / f"{compact}-v{version}-woff2.zip", woff2, licenses, build_manifest_path),
                (DIST / f"{compact}-v{version}-web-split.zip", split_files, licenses, split_dir / f"{compact}-split.json"),
            ])
        expected_archives.extend(job[0] for job in jobs)
        for archive, payloads, archive_licenses, manifest_path in jobs:
            check_archive(archive, payloads, archive_licenses, manifest_path, version, errors)

    if len(expected_archives) != 12:
        errors.append(f"expected release set should contain 12 archives, got {len(expected_archives)}")
    sums_path = DIST / "SHA256SUMS.txt"
    if not sums_path.exists():
        errors.append("missing SHA256SUMS.txt")
    else:
        rows = []
        for line in sums_path.read_text(encoding="utf-8").splitlines():
            parts = line.split("  ", 1)
            if len(parts) == 2:
                rows.append(parts)
            else:
                errors.append(f"malformed SHA256SUMS row: {line}")
        expected_names = sorted(path.name for path in expected_archives)
        actual_names = sorted(name for _, name in rows)
        if actual_names != expected_names:
            errors.append("SHA256SUMS.txt does not cover exactly the 12 current release archives")
        checksums = {name: digest for digest, name in rows}
        for archive in expected_archives:
            if archive.exists() and checksums.get(archive.name) != sha256_file(archive):
                errors.append(f"SHA256SUMS mismatch for {archive.name}")

    if errors:
        for error in errors:
            print(f"FAIL {error}")
        return 1
    for archive in expected_archives:
        print(f"PASS {archive.name}")
    print("PASS SHA256SUMS.txt")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1)

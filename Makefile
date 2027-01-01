.PHONY: setup sources build verify preview check package web-split archive-check hint-preview clean

setup:
	uv sync

sources:
	uv run scripts/download_sources.py

build: sources
	uv run scripts/build.py
	uv run scripts/build_nf.py

verify:
	uv run scripts/verify.py

preview:
	uv run scripts/render_preview.py

check: verify preview

package: check web-split
	uv run scripts/package_release.py
	uv run scripts/check_release_archives.py

archive-check:
	uv run scripts/check_release_archives.py

web-split:
	uv run scripts/split_web.py

hint-preview:
	uv run --with ttfautohint-py==0.6.1 scripts/hint_preview.py

clean:
	rm -f dist/InkRound*.tt[fc] dist/ClearRound*.tt[fc] dist/InkRound-*.woff2 dist/ClearRound-*.woff2
	rm -f dist/ink-round.css dist/clear-round.css dist/SHA256SUMS.txt dist/build-manifest.json
	rm -f preview/holtwood-rounded-notes-*.png preview/features.png preview/hinting.png preview/desktop.png preview/reading.png preview/grid.png
	rm -f dist/web-split/*.woff2 dist/web-split/*.css dist/web-split/*.json

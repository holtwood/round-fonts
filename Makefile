.PHONY: setup sources build verify preview check package clean

setup:
	uv sync

sources:
	uv run scripts/download_sources.py

build: sources
	uv run scripts/build.py

verify:
	uv run scripts/verify.py

preview:
	uv run scripts/render_preview.py

check: verify preview

package: check
	uv run scripts/package_release.py

clean:
	rm -f dist/*.ttf dist/*.ttc dist/*.woff2 dist/*.css dist/*.zip dist/SHA256SUMS.txt dist/build-manifest.json preview/holtwood-rounded-notes-*.png

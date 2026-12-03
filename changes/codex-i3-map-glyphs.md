---
pr: pending
branch: codex/i3-map-glyphs
---
The offline street map can now draw place names with no network: the image build fetches the pinned Noto Sans glyphs and sprites with a sha256 check and the box serves them at /map-assets/, the street style gains a place-label layer, and the full OpenMapTiles Bright style is committed with its BSD-3 and CC-BY 4.0 notices and no remote URLs.

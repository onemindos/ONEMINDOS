# The docs site

OneMind's docs are a site, and the site is also the map of the build (Guide, Feature map, Build notes, Roadmap).

## Why MkDocs with Material

Both are packages in Debian 13 (trixie): `mkdocs` 1.6.1 and `mkdocs-material` 9.6.4 (checked on packages.debian.org). So the box can build its own docs from Debian packages alone, with no Node and no outside download. The config turns off web fonts and uses the built-in search, so the output works with no internet.

## Build it

```
make docs
```

This runs `scripts/featuremap.py` (turns `docs/map/features.json` into the Feature map tables) and then `mkdocs build --strict` into `out/docs-site/`. On a Mac, `make docs` uses `uv` to fetch mkdocs; on a Debian box, install `mkdocs` and `mkdocs-material` with apt and run `mkdocs build --strict`. Open `out/docs-site/index.html` directly or serve the folder with any static server.

## Add a feature to the map

Edit `docs/map/features.json` (fields: area, feature, what, status, reach, proof, refs, gap), then run `make docs`. Status is works, partly, planned or missing. Only record a row you checked in the code, and name the test that proves it.

## Where it is hosted

- On the box, as the Guide app (planned).
- Privately on Cloudflare Pages behind Cloudflare Access (planned).
- Public later, only by founder decision.

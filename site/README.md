<!-- SPDX-License-Identifier: Apache-2.0 -->
# Onemind OS website (`site/`)

The public website: landing page, docs, blog, apps catalog and community page. Built with **Astro 7.4.11 + Starlight 0.42.10** (both MIT), pinned exactly in `package.json` and `package-lock.json`.

**Serves:** W-1, W-3, W-5, W-8 and A-6 (`docs/REQUIREMENTS.md`); REC-W13-09/10 (`research-output/14-…`). Research behind the design: [RESEARCH.md](RESEARCH.md). Forum plan: [FORUM.md](FORUM.md).

## Build
```sh
cd site
npm ci          # reproducible: exact versions from package-lock.json
npm run check   # Astro and TypeScript diagnostics
npm run build   # static output in site/dist/
npm test        # checks on the built pages (run after the build)
npm run dev     # local preview at http://localhost:4321
```
Node 22.23.4 or newer (Astro 7.4 requires it). CI: `.github/workflows/site.yml` builds on every pull request that touches `site/` or `apps/`. It does **not** deploy.

## What is where

| Path | What |
|---|---|
| `src/brand.mjs` | Product spelling, tagline and home description. Keep the shared generated brand, code samples and paths intact. In Markdown prose, titles and descriptions, use `PRODUCT_NAME`. |
| `src/pages/index.astro`, `src/pages/os.astro` | The homepage links to the OS overview, approval exercise and status board. The local control section compares selected severity rankings from the 2026 Global Risks Report. |
| `src/components/Navigation.astro`, `Footer.astro`, `Social.astro` | Shared navigation, footer, metadata and social card. The same components serve Starlight pages. |
| `src/components/Screen.astro`, `Illustration.astro` | Approved cropped captures under `public/screens` and labeled demos under `src/assets/screens`. The illustrations under `src/assets/photography` generate responsive WebP variants. The original film, scenes, storyboard and retired presentation code are kept outside the build in `review/original`. |
| `src/pages/hardware.astro` | Proposed independent build. Marker coordinates are percentages on the uncropped [Framework Desktop teardown](https://github.com/FrameworkComputer/Framework-Desktop), © 2025 Framework Computer Inc., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The page credits the source and identifies the WebP conversion, resizing and numbered overlays. |
| `src/data/experience.mjs` | Personal field label, redirect source, cross-site links and optional embeds. Keep closed forms empty. A field video can replace a hero by slug with an approved HTTPS `src` and optional `captions`. |
| `src/data/fields.ts`, `features.ts`, `status.ts` | Examples, links and status labels. Redirects are excluded from the sitemap. |
| `src/pages/apps/`, `src/pages/learn.astro` | Catalog and lessons generated from repository manifests, scan results and numbered learning notes. |
| `src/content/docs/`, `src/pages/rss.xml.ts` | Starlight docs and blog, with a dated blog feed and Pagefind search. |
| `src/pages/downloads.astro` | Signed stable releases only. Build updates and developer instructions remain available while the stable download is pending. |
| `test/site.test.mjs` | Offline tests of built pages, metadata, media, links, catalog and public status. |

For a paired local review, run `PRIVATE_ZEUS_ORIGIN=http://127.0.0.1:4659 npm run build` and `npm run preview -- --host 127.0.0.1 --port 4658` in this directory. The previous loopback pair on 4651 and 4650 is also supported. Leave the variable unset for public links. Canonicals, social tags and the feed use the site's public URL in either case. Keep review builds local.

## Rules for content
- **Honest status.** Every docs page sets `status: works-today | in-review | planned | mixed`. "Works today" means on `main`. When a pull request changes what works, it updates `src/content/docs/docs/index.md` **and** the rows in `src/data/status.ts` in the same PR.
- **The contract wins.** Reference pages summarise `sdk/contracts/poc-v0.md`; when they differ, fix the page.
- **Public repo.** No secrets, private addresses, host paths, emails or tailnet names (the hygiene gate checks).
- **Patterns, not code,** from competitors. Copied code only from MIT/BSD/Apache-2.0 sources, with a NOTICE entry. umbrelOS is PolyForm Noncommercial: never copy from it.

## Static output

The default site origin is `https://onemindos.com`. The build uses `SITE_URL` for a configured canonical origin and `BASE_PATH` for subdirectory hosting. Keep both independent of the local preview server.

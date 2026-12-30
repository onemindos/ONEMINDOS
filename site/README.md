<!-- SPDX-License-Identifier: Apache-2.0 -->
# Onemind OS website (`site/`)

The public website: landing page, docs, blog, apps catalog and community page. Built with **Astro 7.4.11 + Starlight 0.42.10** (both MIT), pinned exactly in `package.json` and `package-lock.json`.

**Serves:** W-1, W-3, W-5, W-8 and A-6 (`docs/REQUIREMENTS.md`); REC-W13-09/10 (`research-output/14-…`). Research behind the design: [RESEARCH.md](RESEARCH.md). Forum plan: [FORUM.md](FORUM.md).

## December 2026 review and recovery

The [December design captures](review/handoff-2026-12-09/README.md) show the original theme, hardware and catalog explorations. The [redesign](https://github.com/onemindos/ONEMINDOS/pull/1729) shipped before the [December 15 navigation and search changes](https://github.com/onemindos/ONEMINDOS/pull/2432). Use the current pages and content rules below for new work.

**Preview the December 15 kit.** Obtain the retained `onemindos.com-2026-12-15.zip` and its outer checksum list from the archive owner. Check the ZIP before extracting it into a clean private directory. From the extracted root, run the following commands. Serve only the static output.

```sh
shasum -a 256 -c SHA256SUMS.txt
python3 -m http.server 8000 --bind 127.0.0.1 --directory Production
```

Open <http://127.0.0.1:8000/>. Check the home page, product tour, app catalog, lessons, search and the link to the founder site. Stop the server with Ctrl-C. The 403 published files can be viewed offline. External links, analytics, production redirects, caching and custom error handling require separate checks.

**Rebuild from source.** Start from a separate complete checkout of [the December 15 revision](https://github.com/onemindos/ONEMINDOS/commit/37c0febce1723f6f15d5e874969efe20744ae7b5). Follow the build commands below from that checkout. The kit includes 112 active files under `site/` and lists 115 excluded review files in `Omissions.txt`. The build also needs the matching `apps/`, `docs/learning/` and `ui/src/` trees. Preserve the original kit, asset credits and demo labels. Compare the result with the saved site before considering a release. Building and previewing do not deploy.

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

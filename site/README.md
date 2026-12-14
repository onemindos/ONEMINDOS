<!-- SPDX-License-Identifier: Apache-2.0 -->
# OneMind website (`site/`)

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
| `src/layouts/Site.astro`, `src/styles/site.css` | Shell and design system of the marketing pages. The founder’s December 12 website palette uses #FF333A and #ED1C24, black #171717 and white #FFFFFF. Primary buttons use black on bright red (4.94:1). Use red sparingly for primary actions, the mark and small highlights. The six light and dark field accents live in `src/data/field-colors.mjs`. `src/brand.mjs` supplies the website spelling via the single `PRODUCT_NAME` constant, also expanded in Markdown prose and descriptions while leaving shared generated files intact. Fonts are self-hosted from the `@fontsource-variable` packages (Inter and JetBrains Mono for code, OFL-1.1) |
| `src/pages/index.astro` | The home story, founder and ways to participate. The expandable OS tour preserves the screens, status board and install links |
| `src/components/ApprovalDemo.astro` | The interactive approval card. A demo: it walks the real action states and hash-chains its audit lines in the browser; nothing is sent or installed |
| `src/components/Box.astro`, `Growth.tsx`, `Village.tsx` | Open and closed WebP stills of the same Three.js model from `src/scripts/box.ts`. It loads on demand on phones and with reduced motion or data saving. The village projects to SVG for low-cost zoom and scale changes. React hydrates on visibility. The Cult UI direction-aware tabs (MIT, adapted via shadcn and `components.json`) use Tailwind v4 utilities scoped to that component. |
| `src/components/WorkWithUs.astro`, `ZohoForm.astro` | Configure public Zoho One embed URLs for `/subscribe/`, `/contact/` and `/book-a-call/` in `src/data/experience.mjs`. Empty slots show the relevant opening status and a working alternative. The same file controls founder media, the forum and booking. The booking page now points to the founder’s site. Clear `bookingUrl` to reinstate the local placeholder. Set `communityUrl` when the forum resolves. Rebuild to switch each placeholder independently. |
| `src/components/Network.astro`, `Menu.astro`, `src/data/fields.ts` | Cross-site switcher, disclosures and full-screen phone drawer. Each example shares its slug with the founder site. The six field models in `src/scripts/miniature.ts` share the palette. On desktop their camera follows scroll and pointer movement. Phone, reduced-motion and no-WebGL visitors see their WebP posters from `public/scenes`. `Signal.astro` shows the path from phone to box to desktop or map with a static fallback. Feature sources appear beside each field in `src/data/fields.ts`. |
| `src/data/experience.mjs` | Set the personal field name in `PERSONAL_FIELD_LABEL`. Record old slugs in `fieldRedirects` so bookmarks keep working and the sitemap lists current pages only. To replace one field’s hero model, add its slug to `fieldVideos` with a public HTTPS `src` and optional `captions` URL, then rebuild. Its existing WebP remains the poster. Recut the [film](STORYBOARD.md#recutting-the-film) when field names change. |
| `src/data/features.ts`, `src/pages/features/` | Shared menu, index and detail pages. Each entry names its evidence, scope and guide and has an example for every field. Use the feature identifiers to link scenarios in `src/data/fields.ts`. Screens are design previews with demo data. |
| `src/data/status.ts` | The "What works today" rows, shown on the home page and on `/os/` |
| `src/pages/os.astro` | Tour of the OS, each part marked with its status. Screens come from `docs/design/screens/` (demo data) and `docs/design/onboarding/built/` |
| `src/pages/learn.astro` | Lessons, **generated at build time** from `../docs/learning/NN-*.md` (`src/lib/lessons.ts`), plus docs entry points and the newest posts |
| `src/pages/about.astro` | About OneMind: the person, the business and the software kept apart |
| `src/pages/apps/` | Apps catalog, **generated at build time** from `../apps/*/onemind.app.yaml` and `scan.json` (`src/lib/apps.ts`) |
| `src/pages/downloads.astro`, `src/pages/community.astro` | Downloads (signed stable releases only, otherwise Coming soon with a subscribe link) and community |
| `src/lib/looks.ts`, `src/components/LookMenu.astro`, `Looks.astro` | The site uses the OS theme patterns and corner shapes from `ui/src/customize/` with the website palette. The build fails if a look's text would not reach WCAG AA. The visitor's choice is saved in their browser (`localStorage`), nothing is sent anywhere |
| `src/pages/wallpapers/[name].svg.ts` | The OS's wallpapers as static SVG files, straight from the generator in `ui/src/customize/wallpapers.ts` |
| `src/components/Terrain.astro`, `src/scripts/terrain.ts` | The Contour wallpaper as a 3D landscape behind the home hero (three.js, MIT, about 130 kB compressed). Loaded after the page is idle on screens at least 1024px wide; not loaded with reduced motion or data saving on; without WebGL the flat wallpaper stays |
| `src/components/FabricMap.astro` | Illustration of machines joined to one hub. Its solid and dashed lines must match the rows in `src/data/status.ts` |
| `src/content/docs/docs/` | Docs (Starlight): Start here, Concepts, Reference |
| `src/content/docs/blog/` | Blog posts (frontmatter `date`, `author`); index at `src/pages/blog/index.astro` |
| `src/components/PageTitle.astro`, `src/components/SiteTitle.astro` | Starlight overrides: the status badge and blog byline; the site links in the docs header |
| `test/site.test.mjs` | Checks on the built pages (`npm run build && npm test`): pages exist, counts match the repository, no download without a signed release |

## Rules for content
- **Honest status.** Every docs page sets `status: works-today | in-review | planned | mixed`. "Works today" means on `main`. When a pull request changes what works, it updates `src/content/docs/docs/index.md` **and** the rows in `src/data/status.ts` in the same PR.
- **The contract wins.** Reference pages summarise `sdk/contracts/poc-v0.md`; when they differ, fix the page.
- **Public repo.** No secrets, private addresses, host paths, emails or tailnet names (the hygiene gate checks).
- **Patterns, not code,** from competitors. Copied code only from MIT/BSD/Apache-2.0 sources, with a NOTICE entry. umbrelOS is PolyForm Noncommercial: never copy from it.

## Hosting (founder decision, not set up)
The build is plain static files, so any static host works. Set `SITE_URL` at build time for canonical links and the sitemap; set `BASE_PATH` if the site is served from a sub-path.

| Option | How | For | Against |
|---|---|---|---|
| **GitHub Pages** | Add a deploy job (`actions/upload-pages-artifact` + `actions/deploy-pages`, pinned in `os/versions.lock.yaml`) | Free; same place as the code; no new account | Project URL is `onemindos.github.io/ONEMINDOS/` (needs `BASE_PATH=/ONEMINDOS/`) unless a custom domain is set |
| **Cloudflare Pages** | Connect the repo, build command `cd site && npm ci && npm run build`, output `site/dist` | Free tier; preview URL per PR; fast global CDN; easy custom domain | A new third-party account with repo access |
| **Self-hosted on OneMind** (later) | A static-site app on a OneMind box | Dogfooding, like the forum (FORUM.md) | Needs public HTTPS exposure first |

Domain and analytics (research suggests self-hosted Umami, MIT) are founder decisions too.

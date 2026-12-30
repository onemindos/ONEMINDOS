<!-- SPDX-License-Identifier: Apache-2.0 -->
# OneMind website design review · December 9, 2026

These nine early screenshots show the design work behind [PR 1729](https://github.com/onemindos/ONEMINDOS/pull/1729). They predate the [December 15 build](../../README.md#december-2026-review-and-recovery). The screens are visual references for W-1 and W-3. Verify feature claims against the current product before reusing copy or imagery.

| Reference | What to compare |
| --- | --- |
| [Desktop](home.png) and [phone](home-mobile.png) | Keep the first action and the approval explanation readable before introducing the catalog. Compare section order and horizontal overflow. |
| [Day](home-clicked-atlas-day.png), [greenhouse](home-greenhouse.png) and [dark](home-onemind.png) | The early prototypes used the OS palette and wallpaper generator. Check the contrast of labels, links and approval cards on each background. |
| [App catalog](apps.png) | Show the effect of installing an app. Source status and permission details from the current catalog. |
| [OS](os.png), [hub](see.png) and [machines](machines.png) | Use a labeled example to explain the relationship between the box, phone and browser. Preserve sample-data labels and keep actual private infrastructure out of captures. |

## Repeat a visual review

Use the repository's Playwright dependency. Run the first two commands from the repository root, then start a built local preview in a separate terminal. Use the address printed by the preview. The commands below assume port 4321.

```sh
npm ci --prefix tests/e2e
(cd tests/e2e && npx playwright install chromium)
cd site
node review/shot.mjs http://127.0.0.1:4321 ./out/review / /apps/ /os/
node review/shot.mjs http://127.0.0.1:4321 ./out/review / --mobile --top
node review/crop.mjs http://127.0.0.1:4321/ ./out/review/first-screen.png 900
```

The same commands work against a static kit served on port 8000. Use a clean preview without credentials. Supply an output directory outside `public/` and `src/`. The full-page tool reports console errors, failed requests, non-success responses and horizontal overflow through its exit status. Inspect the PNGs as well. Use `--click=selector` for a specific interactive state. The optional `--look=name` preference applies only to older prototypes. Set `REVIEW_CHROMIUM` only to use an existing compatible Chromium executable.

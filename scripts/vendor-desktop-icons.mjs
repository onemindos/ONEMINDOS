#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// Writes the box desktop's icons as plain SVG files from the pinned @phosphor-icons/react package (MIT licence,
// compatible with Apache-2.0; see ui/src/icons/LICENSE-ICONS.md). The bar (waybar "image" modules) cannot read
// CSS currentColor, so the ink colour is baked in. Run after changing a glyph or the package pin:
//   cd dashboard && npm ci && cd .. && node scripts/vendor-desktop-icons.mjs
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const pkg = join(root, 'dashboard/node_modules/@phosphor-icons/react');
const out = join(root, 'os/rootfs/layers/desktop-pc/usr/share/onemind/icons');
const INK = '#eaf5f3'; // the bar's text colour (waybar/onemind.css)
// Third-party files keep their own licence: scripts/lint.sh accepts this MIT header only in the vendored folder.
// It sits inside <svg> because the image checks (F68, test_desktop_pc) want each file to start with <svg.
const HEADER = '<!-- SPDX-License-Identifier: MIT (Phosphor Icons, vendored by scripts/vendor-desktop-icons.mjs; licence text in LICENSE) -->';

// file name -> Phosphor glyph (the same ones ui/src/icons/identityGlyphs.ts gives the dashboard).
export const ICONS = {
  dashboard: 'Layout', apps: 'SquaresFour', files: 'Folder', terminal: 'TerminalWindow', browser: 'Browsers',
  alerts: 'Bell', session: 'SignOut',
};

export function svgFor(name) {
  const src = readFileSync(join(pkg, 'dist/defs', `${name}.es.js`), 'utf8');
  const regular = src.slice(src.indexOf('"regular"'), src.indexOf('"thin"'));
  const paths = [...regular.matchAll(/\bd: "([^"]+)"/g)].map((m) => m[1]);
  if (!paths.length) throw new Error(`no regular paths for ${name}`);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="24" height="24" fill="${INK}">${HEADER}${paths.map((d) => `<path d="${d}"/>`).join('')}</svg>\n`;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  mkdirSync(out, { recursive: true });
  for (const [file, glyph] of Object.entries(ICONS)) writeFileSync(join(out, `${file}.svg`), svgFor(glyph));
  writeFileSync(join(out, 'LICENSE'), readFileSync(join(pkg, 'LICENSE')));
  console.log(`wrote ${Object.keys(ICONS).length} icons to ${out}`);
}

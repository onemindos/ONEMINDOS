// SPDX-License-Identifier: Apache-2.0
// Writes the pictures of the box's own bar (Waybar) from the same components as the dashboard's bar, so they are the same
// drawings. Lucide (ISC) draws the symbols, Phosphor (MIT) the marks on the app tiles; both licences are in icons/LICENSE.
// Run after a change of an icon, of an app's tile or of the logo, from the repository root:
//   (cd dashboard && npm ci) && dashboard/node_modules/.bin/esbuild scripts/bar-icons.tsx --bundle --platform=node \
//     --jsx=automatic --alias:react=./dashboard/node_modules/react --alias:react-dom=./dashboard/node_modules/react-dom \
//     --alias:lucide-react=./dashboard/node_modules/lucide-react \
//     --alias:@phosphor-icons/react=./dashboard/node_modules/@phosphor-icons/react/dist/index.es.js | node - os/rootfs/layers/desktop-pc/usr/share/onemind/icons/bar
import { writeFileSync } from 'node:fs';
import { renderToStaticMarkup } from 'react-dom/server';
import { Icon, type IconName } from '../ui/src/components/Icon';
import { IdentityIcon } from '../ui/src/icons/IdentityIcon';
import { APP_IDENTITIES } from '../ui/src/components/appIdentity';
import { appGlyph } from '../ui/src/components/appGlyphs';
import { brand } from '../ui/src/tokens/brand.generated';

const out = process.argv[2]!;
const INK = '#f1f4f3';                                                                     // --preview-bar-ink
const WARN = '#f2b45a', BAD = { dark: '#ff6a6f', light: '#b8141f' };   // --om-color-warn-fg, -bad-fg
const LOGO = { dark: '#ffffff', light: '#ff333a' };                                        // --om-color-logo-circuit
// Inside <svg>: the image checks want each file to start with it.
const put = (name: string, svg: string, from: string) => writeFileSync(`${out}/${name}.svg`,
  `${svg.replace(/^<svg[^>]*>/, start => `${start}<!-- SPDX-License-Identifier: Apache-2.0${from} -->`)}\n`);
const LUCIDE = ' AND ISC (symbol: Lucide)', PHOSPHOR = ' AND MIT (mark: Phosphor Icons)';
const clean = (svg: string, color: string) => svg.replace('<svg', svg.includes('xmlns=') ? '<svg' : '<svg xmlns="http://www.w3.org/2000/svg"')
  .replaceAll('currentColor', color).replace(/ (class|aria-hidden|focusable|role)="[^"]*"/g, '');
const icon = (name: IconName, color = INK) => clean(renderToStaticMarkup(<Icon name={name} size={17} />), color);

for (const name of ['health', 'ethernet', 'wifi', 'wifi-off', 'network', 'sound', 'battery-full', 'battery-medium', 'battery-low', 'battery-charging', 'settings'] as const) put(name, icon(name), LUCIDE);
put('alert-warn', icon('alert', WARN), LUCIDE);          // the same quiet warning in light and dark
for (const look of ['dark', 'light'] as const) {
  put(`alert-bad-${look}`, icon('alert', BAD[look]), LUCIDE);
  put(`battery-warning-${look}`, icon('battery-warning', BAD[look]), LUCIDE);
  put(`logo-${look}`, `<svg xmlns="http://www.w3.org/2000/svg" width="19" height="19" viewBox="${brand.logo.viewBox}"><path fill="${INK}" fill-rule="evenodd" d="${brand.logo.brain}"/><path fill="${LOGO[look]}" fill-rule="evenodd" d="${brand.logo.circuit}"/></svg>`, '');
}
// The app tiles of 18 px: .om-app-icon (ui/src/styles/components.css).
const tile = (a: string, b: string, glyph: string, inner: number) => {
  const at = (18 - inner) / 2;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 18 18"><defs><linearGradient id="g" x1="0.15" y1="0" x2="0.85" y2="1"><stop stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient></defs>`
    + `<rect width="18" height="18" rx="4.86" fill="url(#g)"/><path d="M4.86 0.5H13.14" stroke="#fff" stroke-opacity="0.22"/><g transform="translate(${at} ${at})">${clean(glyph, '#ffffff')}</g></svg>`;
};
for (const app of APP_IDENTITIES) {
  const Glyph = appGlyph(app.icon);
  put(`app-${app.id}`, tile(app.colors[0], app.colors[1], renderToStaticMarkup(<Glyph weight="duotone" size={11} />), 11), PHOSPHOR);
}
for (const [id, color, screen] of [['terminal', '#cc1f2b', 'terminal'], ['box-browser', '#2b5c9e', 'box-browser'], ['box-files', '#2b5c9e', 'box-files']] as const)
  put(`app-${id}`, tile(color, color, renderToStaticMarkup(<IdentityIcon id={screen} size={11} />), 11), PHOSPHOR);

// SPDX-License-Identifier: Apache-2.0
import { render } from '@testing-library/react';
import { contrast, hexToOklch } from '../customize/color';
import { AppIcon, TILE_TEXT } from './AppIcon';
import { isAppGlyph } from './appGlyphs';
import { APP_FAMILIES, APP_IDENTITIES, appCategoryTile, getAppIdentity } from './appIdentity';
import { CATEGORIES } from '../store/taxonomy';

it('assigns each OneMind app a distinct glyph and gradient with 3:1 at both ends', () => {
  const ids = new Set<string>();
  const glyphs = new Set<string>();
  const gradients = new Set<string>();
  for (const app of APP_IDENTITIES) {
    expect(app.name.trim(), app.id).toBeTruthy();
    expect(APP_FAMILIES, app.id).toContain(app.family);
    expect(isAppGlyph(app.icon), app.id).toBe(true);
    expect(ids.has(app.id), app.id).toBe(false);
    expect(glyphs.has(app.icon), app.id).toBe(false);
    expect(gradients.has(app.colors.join(',')), app.id).toBe(false);
    expect(app.colors[0], app.id).not.toBe(app.colors[1]);
    for (const stop of app.colors) {
      expect(contrast(TILE_TEXT, stop), `${app.id} at ${stop}`).toBeGreaterThanOrEqual(3);
    }
    ids.add(app.id);
    glyphs.add(app.icon);
    gradients.add(app.colors.join(','));
  }
  expect(new Set(APP_IDENTITIES.map(app => app.family))).toEqual(new Set(APP_FAMILIES));
});

it('separates neighbouring dock app hues at both gradient stops', () => {
  const neighbours = [
    ['map', 'approvals'], ['backups', 'fabric'], ['backups', 'work'], ['fabric', 'work'],
    ['apps', 'files'], ['apps', 'calendar'], ['files', 'calendar'],
  ] as const;
  for (const [a, b] of neighbours) {
    for (const stop of [0, 1] as const) {
      const distance = Math.abs(hexToOklch(getAppIdentity(a)!.colors[stop]).h - hexToOklch(getAppIdentity(b)!.colors[stop]).h);
      expect(Math.min(distance, 360 - distance), `${a} and ${b} at stop ${stop}`).toBeGreaterThanOrEqual(30);
    }
  }
});

it('keeps both old app IDs on the canonical names and tiles', () => {
  expect(getAppIdentity('onemap')).toBe(getAppIdentity('map'));
  expect(getAppIdentity('projects')).toBe(getAppIdentity('work'));
  const { container } = render(<>
    <AppIcon source="onemind" app={{ id: 'onemap', name: 'Legacy map name', color: '#ffffff' }} />
    <AppIcon source="onemind" app={{ id: 'map', name: 'OneMap' }} />
  </>);
  const [alias, canonical] = Array.from(container.querySelectorAll('.om-app-icon'));
  expect(alias?.outerHTML).toBe(canonical?.outerHTML);
  expect(alias?.querySelector('svg')).toBeInTheDocument();
});

it('renders Spatial diagnostics with its own glyph and both gradient stops', () => {
  const app = getAppIdentity('spatial')!;
  expect(app).toMatchObject({ name: 'Spatial diagnostics', icon: 'Scan' });
  const { container } = render(<AppIcon source="onemind" app={app} />);
  const tile = container.querySelector('.om-app-icon');
  expect(tile?.querySelector('svg')).toBeInTheDocument();
  for (const stop of app.colors) expect(tile?.getAttribute('style')).toContain(stop);
});

it('uses contrast-checked fallbacks per category and preserves a supplied app icon', () => {
  for (const category of [undefined, ...CATEGORIES.map(item => item.slug)]) {
    const tile = appCategoryTile(category);
    expect(isAppGlyph(tile.icon), category).toBe(true);
    for (const stop of tile.colors) expect(contrast(TILE_TEXT, stop), category).toBeGreaterThanOrEqual(3);
  }
  const { container } = render(<>
    <AppIcon source="self-hosted" app={{ id: 'notes', name: 'Example', category: 'notes', icon: '/icons/example.png' }} />
    <AppIcon source="self-hosted" app={{ id: 'notes', name: 'Example', category: 'monitoring' }} />
  </>);
  const [provided, fallback] = Array.from(container.querySelectorAll('.om-app-icon'));
  expect(provided?.querySelector('img')).toHaveAttribute('src', '/icons/example.png');
  expect(fallback?.getAttribute('style')).toContain(appCategoryTile('monitoring').colors[0]);
  expect(fallback?.querySelector('svg')).toBeInTheDocument();
  expect(fallback?.textContent).toBe('');
});

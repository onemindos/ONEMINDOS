// SPDX-License-Identifier: Apache-2.0
import { render } from '@testing-library/react';
import { expect, it } from 'vitest';
import { SETTINGS_SECTIONS } from '../settings/SettingsLayout';
import { IdentityIcon } from './IdentityIcon';
import { DEFAULT_GLYPH, SCREEN_GLYPHS, SETTINGS_GLYPHS, screenGlyph, settingsGlyph } from './identityGlyphs';
import licence from './LICENSE-ICONS.md?raw';
import source from './identityGlyphs.ts?raw';

it('gives every Settings section a glyph of its own, one set, one weight', () => {
  const missing = SETTINGS_SECTIONS.filter((s) => !settingsGlyph(s.id)).map((s) => s.id);
  expect(missing).toEqual([]);
  const used = SETTINGS_SECTIONS.map((s) => settingsGlyph(s.id));
  expect(new Set(used).size).toBe(used.length);
  expect(Object.keys(SETTINGS_GLYPHS).sort()).toEqual(SETTINGS_SECTIONS.map((s) => s.id).sort());
});

it('keeps the dock places apart: no two of them share a glyph', () => {
  const dock = ['home', 'map', 'approvals', 'files', 'market', 'backups', 'machines', 'fabric', 'legacy', 'apps', 'settings', 'trash', 'terminal', 'browser', 'notes'];
  const glyphs = dock.map((id) => screenGlyph(id));
  expect(glyphs.every(Boolean)).toBe(true);
  expect(new Set(glyphs).size).toBe(glyphs.length);
  expect(Object.keys(SCREEN_GLYPHS)).toEqual(expect.arrayContaining(dock));
});

it('draws a decorative svg by default, a named image with a label, and a neutral glyph for an unknown id', () => {
  const { container } = render(<>
    <IdentityIcon id="files" size={30} />
    <IdentityIcon id="backups" kind="settings" label="Backups" />
    <IdentityIcon id="not-a-screen" />
  </>);
  const svgs = Array.from(container.querySelectorAll('svg'));
  expect(svgs[0]).toHaveAttribute('aria-hidden', 'true');
  expect(svgs[0]).toHaveAttribute('width', '30');
  expect(svgs[1]).toHaveAttribute('role', 'img');
  expect(svgs[1]).toHaveAttribute('aria-label', 'Backups');
  expect(svgs[2]!.innerHTML).toBe(render(<DEFAULT_GLYPH />).container.querySelector('svg')!.innerHTML);
});

it('comes from one open-licence set that is stated, and fetches nothing at run time', () => {
  expect(licence).toMatch(/Phosphor Icons/);
  expect(licence).toMatch(/Licence: MIT/);
  expect(licence).toMatch(/Apache-2\.0/);
  expect(source).not.toMatch(/fetch\(|https?:\/\/(?!phosphoricons)/);
  expect(source.match(/from '([^']+)'/g)).toEqual(["from '@phosphor-icons/react'"]);
});

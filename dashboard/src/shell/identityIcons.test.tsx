// SPDX-License-Identifier: Apache-2.0
import { render } from '@testing-library/react';
import { screenGlyph } from '@onemind/ui';
import { expect, it } from 'vitest';
import { SCREENS } from '../screens/registry';
import { ScreenTile } from './tiles';

it('every screen the dock, launcher or sidebar offers has an icon of its own from the one set', () => {
  const offered = SCREENS.filter((s) => !s.hidden && s.id !== 'settings-pages');
  const missing = offered.filter((s) => !screenGlyph(s.id)).map((s) => s.id);
  expect(missing).toEqual([]);
  const glyphs = offered.map((s) => screenGlyph(s.id));
  // A few screens are deliberately one place under two names (Apps, Spaces); everything else is told apart.
  const shared = glyphs.length - new Set(glyphs).size;
  expect(shared).toBeLessThanOrEqual(2);
});

it('the screen tile draws the set glyph, and falls back to the old interface icon for an id with none', () => {
  const { container } = render(<><ScreenTile id="files" icon="apps" /><ScreenTile id="no-such-screen" icon="apps" /></>);
  const [known, unknown] = Array.from(container.querySelectorAll('svg'));
  expect(known!.getAttribute('viewBox')).toBe('0 0 256 256'); // Phosphor's grid
  expect(unknown!.getAttribute('viewBox')).toBe('0 0 24 24'); // Lucide's grid
});

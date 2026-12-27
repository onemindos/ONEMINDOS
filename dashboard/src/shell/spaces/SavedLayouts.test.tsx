// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import type { Space, SpaceWindow } from './model';
import { SavedLayouts } from './SavedLayouts';

const space: Space = { id: 'work', name: 'Work', place_id: null, kind: 'desktop', layout: 'one', split: 0.5, wallpaper: 'default', slots: [] };
const windows = Array.from({ length: 8 }, (_, i): SpaceWindow => ({ path: `/apps/a${i}`, rect: { x: 1, y: 1, width: 50, height: 50 }, minimised: false, maximised: false }));

it.each([
  [12, 'Saved as Big. Here it opens all 12 windows, on another device the 8 used last.'],
  [8, 'Saved as Big.'],
])('says after saving %i windows what another device opens', async (all, message) => {
  const user = userEvent.setup();
  const change = vi.fn();
  render(<SavedLayouts space={space} change={change} captureWindows={() => ({ windows, all })} apply={vi.fn()} />);
  await user.type(screen.getByRole('textbox', { name: 'Layout name' }), 'Big');
  await user.click(screen.getByRole('button', { name: 'Save layout' }));
  expect(screen.getByRole('status')).toHaveTextContent(new RegExp(`^${message.replaceAll('.', '\\.')}$`));
  expect(change.mock.calls[0]![0].saved_layouts[0].windows).toHaveLength(8);
});

// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import { CONTROLS, ControlsContext } from '../shell/bar/controls';
import { SettingsAppearance } from './SettingsAppearance';
import { SoundCard } from './SoundCard';

vi.mock('@onemind/ui', async (real) => ({ ...await real<typeof import('@onemind/ui')>(), AppearanceSettings: () => null }));
vi.mock('./DisplayCard', () => ({ DisplayCard: () => null }));
vi.mock('./KioskCard', () => ({ KioskCard: () => null }));
vi.mock('./LanguagePicker', () => ({ LanguagePicker: () => null }));
vi.mock('./SettingsAppearanceLayout', () => ({ DockOrderSection: () => null, HomeTilesSection: () => null }));
vi.mock('react-router', async (real) => ({ ...await real<typeof import('react-router')>(), Link: () => null }));

test('Appearance says the sound output is not connected, with no output, level or control', () => {
  const asked = vi.spyOn(globalThis, 'fetch');
  render(<SettingsAppearance />);
  const card = screen.getByRole('region', { name: 'Sound output' });
  expect(card).toHaveTextContent('Not connected yet');
  expect(card).not.toHaveTextContent(/\d|%|speakers? (is|are) (on|connected)/i);
  for (const role of ['slider', 'button', 'switch', 'checkbox', 'combobox']) expect(within(card).queryByRole(role)).toBeNull();
  expect(asked).not.toHaveBeenCalled();
  asked.mockRestore();
});

test('the note is gone once the hub offers sound, and it reads nothing itself', () => {
  const connect = vi.fn(() => ({ level: 40, set: () => {} }));
  render(<ControlsContext.Provider value={{ ...CONTROLS, sound: { ...CONTROLS.sound, connect } }}><SoundCard /></ControlsContext.Provider>);
  expect(screen.queryByText('Not connected yet')).toBeNull();
  expect(connect).not.toHaveBeenCalled();
});

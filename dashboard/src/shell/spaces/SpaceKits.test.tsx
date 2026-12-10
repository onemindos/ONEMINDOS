// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { encodeSpaceKit } from './kitFile';
import { NewSpacePicker } from './SpaceKits';

vi.mock('../../session', () => ({ useSignedIn: () => ({ mock: false }) }));

it('offers only kits the current account can open and refuses imports with a restricted panel', async () => {
  const install = vi.fn();
  render(<NewSpacePicker access={{ view: 'simple', role: 'guest' }} install={install} close={vi.fn()} />);
  expect(screen.getByRole('button', { name: /^NATS Fabric/ })).toBeVisible();
  expect(screen.queryByRole('button', { name: /^Health/ })).toBeNull();

  const raw = encodeSpaceKit({
    id: 'updates', name: 'Updates', place_id: null, kind: 'panels', wallpaper: 'default',
    layout: 'one', split: 0.5, slots: [{ tabs: ['updates'], active_tab: 0 }],
  });
  const file = Object.assign(new File([raw], 'updates.json', { type: 'application/json' }), { text: async () => raw });
  await userEvent.setup().upload(screen.getByLabelText('Import kit file'), file);
  expect(await screen.findByRole('alert')).toHaveTextContent('This kit requires an unavailable panel: updates.');
  expect(install).not.toHaveBeenCalled();
});

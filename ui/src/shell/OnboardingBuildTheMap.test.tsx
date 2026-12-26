// SPDX-License-Identifier: Apache-2.0
// Build the map (founder decision 2026-12-02): the "Drawing your map" beat, the optional Spaces step whose
// place is the saved site, the optional "A few new things" step, and the install practice.
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { Onboarding, type OnboardingProps } from './Onboarding';
import { emptyDraft } from './firstRun';

const KITS = [
  { id: 'family', name: 'Family', description: 'Calendar, notes and rooms' },
  { id: 'desk-work', name: 'Desk work', description: 'Notes, files and browser' },
];
const network = vi.fn(() => Promise.reject(new Error('no network in this test')));
beforeEach(() => { network.mockClear(); vi.stubGlobal('fetch', network); });
afterEach(() => { vi.unstubAllGlobals(); delete (HTMLElement.prototype as { animate?: unknown }).animate; });

function wizard(extra: Partial<OnboardingProps> = {}) {
  return render(<Onboarding apps={[]} ownerConfigured initial={{ ...emptyDraft('UTC'), boxName: 'home-hub', placeName: 'Rivera Home' }}
    onSaveSettings={vi.fn()} onFinish={vi.fn()} {...extra} />);
}

it('reports the accent picked on the Look step to the host', async () => {
  const onAccentChange = vi.fn();
  wizard({ initialStep: 'appearance', onAccentChange });
  const copper = screen.getByRole('radio', { name: 'Copper' });
  await userEvent.setup().click(copper);
  expect(copper).toBeChecked();
  expect(onAccentChange).toHaveBeenCalledExactlyOnceWith('copper');
});

it('the place saved on the map becomes the first Space’s place, saved once, and shows on the map', async () => {
  const user = userEvent.setup();
  const saveSpace = vi.fn().mockResolvedValue({ name: 'Family', placed: true });
  const { container } = wizard({
    initialStep: 'address', spaceKits: KITS, onSaveSpace: saveSpace, deviceLocation: undefined,
    onSaveLocation: async (d) => ({ status: 'saved', id: 'rivera-home', name: d.placeName, address: null, location: d.location }),
  });
  await user.type(screen.getByLabelText('Coordinates'), '51.50809, -0.12804');
  await user.click(screen.getByRole('button', { name: /Move my map here/ }));
  await user.click(screen.getByRole('button', { name: /Save my place/ }));

  expect(await screen.findByRole('heading', { level: 2, name: 'Make your first Space' })).toHaveFocus();
  expect(screen.getByText(/Its place will be/)).toHaveTextContent('Rivera Home');
  await user.click(screen.getByRole('radio', { name: /Family/ }));
  await user.click(screen.getByRole('button', { name: /Create this Space/ }));
  expect(saveSpace).toHaveBeenCalledExactlyOnceWith('family', expect.objectContaining({ id: 'rivera-home', status: 'saved' }));
  expect(await screen.findByRole('heading', { level: 2, name: 'Make it yours' })).toHaveFocus();
  expect(container.querySelector('.oms-setup-map-space')).not.toBeNull();
  expect(screen.getByText('Family, your first Space, covers this place')).toBeInTheDocument();

  await user.click(screen.getByRole('button', { name: 'Back' }));
  expect(await screen.findByText(/is your first Space/)).toHaveTextContent('Family');
  await user.click(screen.getByRole('button', { name: /Continue/ }));
  expect(saveSpace).toHaveBeenCalledTimes(1);
  expect(network).not.toHaveBeenCalled();
});

it('Spaces is optional: Skip saves nothing, and a refusal keeps the person on the step with the reason', async () => {
  const user = userEvent.setup();
  const saveSpace = vi.fn().mockRejectedValueOnce(new Error('Spaces changed elsewhere; read them again'));
  wizard({ initialStep: 'spaces', spaceKits: KITS, onSaveSpace: saveSpace });
  expect(screen.getByText(/no position yet/)).toBeInTheDocument();
  await user.click(screen.getByRole('radio', { name: /Desk work/ }));
  await user.click(screen.getByRole('button', { name: /Create this Space/ }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Spaces changed elsewhere');
  expect(screen.getByRole('heading', { level: 2, name: 'Make your first Space' })).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Skip' }));
  expect(await screen.findByRole('heading', { level: 2, name: 'Make it yours' })).toBeInTheDocument();
  expect(saveSpace).toHaveBeenCalledTimes(1);
});

it('new things: a real pairing QR with its code, the brief switch and the theme are saved on Continue', async () => {
  const user = userEvent.setup();
  const pair = vi.fn().mockResolvedValue({ payload: 'onemind://pair?v=2&code=ABCD-1234', code: 'ABCD-1234', expiresAt: new Date(Date.now() + 600_000).toISOString() });
  const saveFeatures = vi.fn().mockResolvedValue(undefined);
  const theme = vi.fn();
  wizard({ initialStep: 'features', onPairPhone: pair, onSaveFeatures: saveFeatures, networkHref: '/network', onThemeChange: theme });
  expect(screen.getByRole('link', { name: 'Open Network in a new tab' })).toHaveAttribute('href', '/network');
  await user.click(screen.getByRole('button', { name: /Show the pairing code/ }));
  expect(await screen.findByRole('img', { name: 'Phone pairing QR code' })).toBeInTheDocument();
  expect(screen.getByText('ABCD-1234')).toBeInTheDocument();
  expect(screen.getByText(/Nothing joins until you approve it/).closest('.oms-feature-result')).toHaveFocus();
  expect(pair).toHaveBeenCalledTimes(1);

  const brief = screen.getByRole('switch', { name: 'Show the brief' });
  expect(brief).toBeChecked();
  await user.click(brief);
  await user.click(screen.getByRole('button', { name: 'Dark' }));
  expect(theme).toHaveBeenCalledWith('dark');
  await user.click(screen.getByRole('button', { name: /Continue/ }));
  expect(saveFeatures).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ brief: false, theme: 'dark' }));
  expect(await screen.findByRole('heading', { level: 2, name: 'Protect your data' })).toBeInTheDocument();
});

it('new things: an unpaired hub says so honestly, and Skip saves nothing', async () => {
  const user = userEvent.setup();
  const saveFeatures = vi.fn();
  wizard({ initialStep: 'features', onPairPhone: async () => undefined, onSaveFeatures: saveFeatures });
  await user.click(screen.getByRole('button', { name: /Show the pairing code/ }));
  expect(await screen.findByText(/Phone pairing is not connected yet on this hub/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Skip' }));
  expect(await screen.findByRole('heading', { level: 2, name: 'Protect your data' })).toBeInTheDocument();
  expect(saveFeatures).not.toHaveBeenCalled();
});

it('the install practice uses a normal button and moves focus to the result; nothing is called', async () => {
  const user = userEvent.setup();
  render(<Onboarding apps={[{ id: 'immich', name: 'Immich', tagline: 'Photos', category: 'files', deployClass: 'market-verified', minMemoryMb: 256 }]}
    initialStep="decide" initial={{ ...emptyDraft('UTC'), boxName: 'home-hub', starterApps: ['immich'] }} onFinish={vi.fn()} />);
  await user.click(screen.getByRole('button', { name: /Approve the practice install/ }));
  expect(screen.getByText(/In real use your passkey is asked next/).closest('p')).toHaveFocus();
  expect(screen.getByRole('button', { name: 'Hold to approve the practice request' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Use confirmation instead' })).toBeInTheDocument();
  expect(network).not.toHaveBeenCalled();
});

it('the signature beat is its own focused card, and "Skip animation" goes straight to the next step', async () => {
  const user = userEvent.setup();
  Object.defineProperty(HTMLElement.prototype, 'animate', {
    configurable: true,
    value: vi.fn(() => ({ finished: Promise.resolve(), finish: vi.fn(), cancel: vi.fn() })),
  });
  wizard({ initialStep: 'box' });
  await user.click(screen.getByRole('button', { name: 'Draw my map' }));
  await waitFor(() => expect(screen.getByRole('heading', { level: 2, name: 'Drawing your map' })).toHaveFocus());
  expect(screen.getByText(/Rivera Home and this box as the first pin/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Skip animation' }));
  expect(await screen.findByRole('heading', { level: 2, name: 'Where is your place?' })).toHaveFocus();
});

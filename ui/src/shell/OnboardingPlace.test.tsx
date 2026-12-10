// SPDX-License-Identifier: Apache-2.0
// Build the map (founder decision 2026-12-02): Your place, the address step (offline first, the gateway
// saves the first site) and the Approvals practice (calls no API).
import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { Onboarding } from './Onboarding';
import { emptyDraft } from './firstRun';

const network = vi.fn(() => Promise.reject(new Error('no network in this test')));
beforeEach(() => { network.mockClear(); vi.stubGlobal('fetch', network); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.useRealTimers(); });

function connected(extra: Partial<Parameters<typeof Onboarding>[0]> = {}) {
  const save = vi.fn().mockImplementation(async (d: { placeName: string; address: string; location?: { lat: number; lon: number } }) => (
    { status: 'saved' as const, name: d.placeName, address: d.address, location: d.location }));
  render(<Onboarding apps={[]} initial={{ ...emptyDraft('UTC'), boxName: 'home-hub' }} onSaveSettings={vi.fn()} onSaveLocation={save} onFinish={vi.fn()} {...extra} />);
  return save;
}

it('names the place, finds no street address offline without sending it anywhere, then saves the position the owner gave', async () => {
  const user = userEvent.setup();
  const ask = vi.fn().mockResolvedValue({ lat: 40.71281234, lon: -74.00601234 });
  const save = connected({ deviceLocation: ask, initialStep: 'box' });
  await user.type(screen.getByLabelText('Place name'), 'Rivera Home');
  await user.click(screen.getByRole('button', { name: 'Draw my map' }));
  expect(screen.getByRole('heading', { level: 2, name: 'Where is your place?' })).toHaveFocus();

  await user.type(screen.getByLabelText('Your address'), '12 Orchard Lane, Springfield');
  await user.click(screen.getByRole('button', { name: /Find it on this box/ }));
  expect(screen.getByText(/no address index yet/)).toHaveTextContent('Nothing was sent anywhere.');
  expect(network).not.toHaveBeenCalled();

  const device = screen.getByRole('button', { name: /Use this device’s location/ });
  expect(device).toHaveAccessibleDescription(/send nearby Wi-Fi networks and your IP address to an online location service \(Google, Apple or Microsoft\).*OneMind does not\./);
  await user.click(device);
  expect(await screen.findByText(/Your map moved to 40\.71281° N, 74\.00601° W/)).toBeInTheDocument();
  expect(screen.getByText(/from this device’s location/)).toBeInTheDocument();

  await user.click(screen.getByRole('button', { name: /Save my place/ }));
  expect(save).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
    placeName: 'Rivera Home', address: '12 Orchard Lane, Springfield', location: { lat: 40.712812, lon: -74.006012, source: 'device' },
  }));
  expect(await screen.findByRole('heading', { level: 2, name: 'Become the owner' })).toHaveFocus();
  await user.click(screen.getByRole('button', { name: 'Back' }));
  expect(await screen.findByText(/Saved on this box as your first place/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Skip' })).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Continue' }));
  expect(save).toHaveBeenCalledTimes(1);
  expect(network).not.toHaveBeenCalled();
});

it('keeps the owner on the step with the reason when the gateway refuses the place, and Skip saves nothing', async () => {
  const user = userEvent.setup();
  const save = vi.fn().mockRejectedValueOnce(new Error('Only an owner can write map records'));
  render(<Onboarding apps={[]} initialStep="address" initial={{ ...emptyDraft('UTC'), boxName: 'home-hub' }} onSaveSettings={vi.fn()} onSaveLocation={save} deviceLocation={undefined} onFinish={vi.fn()} />);
  await user.type(screen.getByLabelText('Coordinates'), 'https://www.openstreetmap.org/#map=17/41.8902/12.4922');
  await user.click(screen.getByRole('button', { name: /Move my map here/ }));
  expect(screen.getByText(/from a map link you pasted/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: /Save my place/ }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Only an owner can write map records');
  expect(screen.getByRole('heading', { level: 2, name: 'Where is your place?' })).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Skip' }));
  expect(await screen.findByRole('heading', { level: 2, name: 'Become the owner' })).toBeInTheDocument();
  expect(save).toHaveBeenCalledTimes(1);
});

it('refuses coordinates the gateway would refuse, with the reason in the card', async () => {
  const user = userEvent.setup();
  connected({ initialStep: 'address', deviceLocation: undefined });
  expect(screen.queryByRole('button', { name: /Use this device’s location/ })).toBeNull();
  await user.type(screen.getByLabelText('Coordinates'), '0, 0');
  await user.click(screen.getByRole('button', { name: /Move my map here/ }));
  expect(screen.getByText(/almost always a missing position/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Continue' })).toBeInTheDocument();
});

it('the practice is optional, calls no API, and moves focus to the result after an answer', async () => {
  const user = userEvent.setup();
  connected({ initialStep: 'decide' });
  expect(screen.getByText('Practice · simulated · nothing real moves')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Skip' })).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Say no' }));
  expect(screen.getByText(/Practice done: you said no/).closest('p')).toHaveFocus();
  expect(screen.queryByRole('button', { name: 'Skip' })).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Try again' }));
  expect(screen.getByRole('button', { name: 'Hold to approve the practice request' })).toHaveFocus();
  expect(network).not.toHaveBeenCalled();
});

it('cannot hold? tap, wait, then confirm approves the practice', () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'performance'] });
  connected({ initialStep: 'decide' });
  fireEvent.click(screen.getByRole('button', { name: 'Use confirmation instead' }));
  act(() => vi.advanceTimersByTime(2000));
  fireEvent.click(screen.getByRole('button', { name: 'Confirm approval' }));
  expect(screen.getByText(/Practice done: you approved it/)).toBeInTheDocument();
  expect(network).not.toHaveBeenCalled();
});

it('after a 409 it shows the place that is actually saved, not what was typed, and strips control characters', async () => {
  const user = userEvent.setup();
  const save = vi.fn().mockResolvedValue({ status: 'exists', name: 'Rivera Home', address: 'Old Mill Road', location: { lat: 10.5, lon: 20.25 } });
  render(<Onboarding apps={[]} initialStep="address" initial={{ ...emptyDraft('UTC'), boxName: 'home-hub', placeName: 'Rivera Home' }} onSaveSettings={vi.fn()} onSaveLocation={save} deviceLocation={undefined} onFinish={vi.fn()} />);
  fireEvent.change(screen.getByLabelText('Your address'), { target: { value: 'New\u202eStreet\u0000 1' } });
  expect(screen.getByLabelText('Your address')).toHaveValue('NewStreet  1');
  await user.type(screen.getByLabelText('Coordinates'), '40.7128, -74.0060');
  await user.click(screen.getByRole('button', { name: /Move my map here/ }));
  await user.click(screen.getByRole('button', { name: /Save my place/ }));
  await user.click(await screen.findByRole('button', { name: 'Back' }));
  const note = await screen.findByText(/already saved on this box; it was kept as it is/);
  expect(note).toHaveTextContent('Old Mill Road · 10.50000° N, 20.25000° E');
  expect(note).not.toHaveTextContent('40.71280');
});

it('finds a typed town on the box, offline, places the map at its centre, and lets the owner pick another match', async () => {
  const user = userEvent.setup();
  const places = [
    { name: 'Springfield', admin1: 'Illinois', country: 'US', lat: 39.80172, lon: -89.64371, label: 'Springfield, Illinois, US' },
    { name: 'Springfield', admin1: 'Missouri', country: 'US', lat: 37.21533, lon: -93.29824, label: 'Springfield, Missouri, US' },
  ];
  const lookup = vi.fn().mockResolvedValue({ state: 'ready', places, attribution: 'Places: GeoNames (geonames.org), CC BY 4.0' });
  const save = connected({ initialStep: 'address', onLookupPlace: lookup });
  await user.type(screen.getByLabelText('Your address'), '12 Orchard Lane, Springfield');
  await user.click(screen.getByRole('button', { name: /Find it on this box/ }));
  expect(lookup).toHaveBeenCalledExactlyOnceWith('12 Orchard Lane, Springfield');
  expect(await screen.findByText(/Your map moved to the centre of Springfield, Illinois, US/)).toHaveTextContent('not streets yet');
  expect(screen.getByText('Places: GeoNames (geonames.org), CC BY 4.0')).toBeInTheDocument();
  await user.click(within(screen.getByRole('group', { name: 'Places with this name' })).getByRole('button', { name: 'Springfield, Missouri, US' }));
  expect(screen.getByText(/the town centre, found on this box/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: /Save my place/ }));
  expect(save).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
    location: { lat: 37.21533, lon: -93.29824, source: 'place', label: 'Springfield, Missouri, US' },
  }));
  expect(network).not.toHaveBeenCalled();
});

it('says so plainly when the box knows no such town or has no place list', async () => {
  const user = userEvent.setup();
  const lookup = vi.fn().mockResolvedValueOnce({ state: 'ready', places: [] }).mockResolvedValueOnce({ state: 'not_installed', places: [] });
  const save = connected({ initialStep: 'address', onLookupPlace: lookup });
  await user.type(screen.getByLabelText('Your address'), 'Atlantis');
  await user.click(screen.getByRole('button', { name: /Find it on this box/ }));
  expect(await screen.findByText(/No town or city by that name on this box/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: /Find it on this box/ }));
  expect(await screen.findByText(/no place list installed/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Save my place/ })).toBeNull();
  await user.click(screen.getByRole('button', { name: 'Skip' }));
  expect(await screen.findByRole('heading', { level: 2, name: 'Become the owner' })).toBeInTheDocument();
  expect(save).not.toHaveBeenCalled();
});

it.each(['region error', 'no matches'])('offers a town search after an address lookup returns %s', async (failure) => {
  const user = userEvent.setup();
  const lookup = vi.fn();
  if (failure === 'region error') lookup.mockRejectedValueOnce(new Error('Region not downloaded'));
  else lookup.mockResolvedValueOnce({ state: 'ready', places: [] });
  lookup.mockResolvedValueOnce({
    state: 'ready', places: [{ name: 'Perth', admin1: 'Western Australia', country: 'AU', lat: -31.95224, lon: 115.8614, label: 'Perth, Western Australia, AU' }],
  });
  const save = connected({ initialStep: 'address', onLookupPlace: lookup });
  const address = '12 Example Street, WA 6000';
  await user.type(screen.getByLabelText('Your address'), address);
  await user.click(screen.getByRole('button', { name: /Find it on this box/ }));
  await user.type(await screen.findByLabelText('Town or city'), 'Perth, WA, AU');
  await user.click(screen.getByRole('button', { name: 'Find town or city' }));
  expect(lookup.mock.calls).toEqual([[address], ['Perth, WA, AU']]);
  expect(screen.getByLabelText('Your address')).toHaveValue(address);
  expect(screen.getByLabelText('Coordinates')).toHaveValue('');
  await user.click(await screen.findByRole('button', { name: 'Perth, Western Australia, AU' }));
  await user.click(screen.getByRole('button', { name: /Save my place/ }));
  expect(save).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
    address, location: { lat: -31.95224, lon: 115.8614, source: 'place', label: 'Perth, Western Australia, AU' },
  }));
  expect(network).not.toHaveBeenCalled();
});

const oldPlace = { name: 'Rome', country: 'IT', lat: 41.89, lon: 12.49, label: 'Rome, IT' };

it.each(['Find it on this box', 'Use this device’s location'])('keeps manual coordinates when %s returns late', async (action) => {
  const user = userEvent.setup();
  let complete!: (place: typeof oldPlace) => void;
  const stale = new Promise<typeof oldPlace>((resolve) => { complete = resolve; });
  const save = connected({
    initialStep: 'address',
    onLookupPlace: async () => ({ state: 'ready', places: [await stale] }),
    deviceLocation: () => stale,
  });
  await user.type(screen.getByLabelText('Your address'), 'Rome');
  await user.click(screen.getByRole('button', { name: action }));
  await user.type(screen.getByLabelText('Coordinates'), '40.7128, -74.0060');
  await user.click(screen.getByRole('button', { name: /Move my map here/ }));
  await act(async () => { complete(oldPlace); });
  await user.click(screen.getByRole('button', { name: /Save my place/ }));
  expect(save).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
    location: expect.objectContaining({ lat: 40.7128, lon: -74.0060 }),
  }));
});

it('uses the edited address when an earlier town search has not returned', async () => {
  const user = userEvent.setup();
  let complete!: (place: typeof oldPlace) => void;
  const oldSearch = new Promise<typeof oldPlace>((resolve) => { complete = resolve; });
  const newPlace = { name: 'Paris', country: 'FR', lat: 48.86, lon: 2.35, label: 'Paris, FR' };
  const lookup = vi.fn(async (address: string) => ({ state: 'ready' as const, places: [address === 'Rome' ? await oldSearch : newPlace] }));
  const save = connected({ initialStep: 'address', onLookupPlace: lookup });
  const address = screen.getByLabelText('Your address');
  await user.type(address, 'Rome{Enter}');
  await user.clear(address);
  await user.type(address, 'Paris');
  await user.click(screen.getByRole('button', { name: 'Find it on this box' }));
  expect(await screen.findByText(/Your map moved to the centre of Paris/)).toBeVisible();
  await act(async () => { complete(oldPlace); });
  await user.click(screen.getByRole('button', { name: 'Save my place' }));
  expect(lookup.mock.calls).toEqual([['Rome'], ['Paris']]);
  expect(save).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
    address: 'Paris', location: expect.objectContaining({ lat: 48.86, lon: 2.35 }),
  }));
});

it('ignores a town result that arrives after the owner skips the address step', async () => {
  const user = userEvent.setup();
  let complete!: (place: typeof oldPlace) => void;
  const oldSearch = new Promise<typeof oldPlace>((resolve) => { complete = resolve; });
  const save = connected({ initialStep: 'address', onLookupPlace: async () => ({ state: 'ready', places: [await oldSearch] }) });
  await user.type(screen.getByLabelText('Your address'), 'Rome{Enter}');
  await user.click(screen.getByRole('button', { name: 'Skip' }));
  expect(await screen.findByRole('heading', { name: 'Become the owner' })).toBeVisible();
  await act(async () => { complete(oldPlace); });
  await user.click(screen.getByRole('button', { name: 'Back' }));
  expect(await screen.findByLabelText('Coordinates')).toHaveValue('');
  expect(screen.queryByRole('button', { name: 'Save my place' })).toBeNull();
  expect(save).not.toHaveBeenCalled();
});

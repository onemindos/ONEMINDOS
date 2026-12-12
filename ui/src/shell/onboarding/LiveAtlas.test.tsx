// SPDX-License-Identifier: Apache-2.0
// Atlas v1: the real map slot with its honest fallback, live things that appear only from real answers
// (a phone the box saw pair, reach from the box), and the desktop that assembles step by step.
import { useEffect, type ReactNode } from 'react';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { Onboarding } from '../Onboarding';
import { emptyDraft, type StarterApp } from '../firstRun';
import { FeaturesStep } from './FeaturesStep';
import { SetupDesktop } from './SetupDesktop';
import { PHONE_AT_BOX, SetupMap } from './SetupMap';
import type { BasemapPin, SetupBasemap } from './live';

/** A host basemap reports its status from an effect, as the dashboard's does. */
function Report({ status, onStatus, children }: { status: 'real' | 'stand-in'; onStatus: (s: 'real' | 'stand-in') => void; children: ReactNode }) {
  useEffect(() => onStatus(status), [status, onStatus]);
  return <>{children}</>;
}

type Call = { el: Element; frames: Keyframe[]; timing: KeyframeAnimationOptions };
const calls: Call[] = [];
function fakeAnimate() {
  Object.defineProperty(Element.prototype, 'animate', {
    configurable: true,
    value: vi.fn(function (this: Element, frames: Keyframe[], timing: KeyframeAnimationOptions) {
      calls.push({ el: this, frames, timing });
      return { finished: Promise.resolve(), finish: vi.fn(), cancel: vi.fn() };
    }),
  });
}
afterEach(() => { calls.length = 0; delete (Element.prototype as { animate?: unknown }).animate; vi.unstubAllGlobals(); vi.useRealTimers(); });
const reduce = () => vi.stubGlobal('matchMedia', () => ({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
const app = (id: string, name: string): StarterApp => ({ id, name, tagline: name, category: 'files', deployClass: 'market-verified', minMemoryMb: 256 });
const where = { lat: 51.5, lon: -0.12, source: 'typed' as const };

it('hands the real map the place and the pins, and when the tiles cannot be read shows an "Add map data" card, never a faint drawing', () => {
  const seen: Array<{ location?: unknown; pins: string[] }> = [];
  const standIn: SetupBasemap = (p) => { seen.push({ location: p.location, pins: p.pins.map((x) => x.kind) }); return <Report status="stand-in" onStatus={p.onStatus}>{p.fallback}</Report>; };
  const { container } = render(<SetupMap boxName="hill-hub" timeZone="UTC" drawn location={where} space="Family" phone basemap={standIn} mapDataHref="/map?data=1" />);
  expect(screen.getByText('No map: this box could not read its map tiles')).toBeInTheDocument();
  expect(screen.getByText('The map could not load')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Add map data' })).toHaveAttribute('href', '/map?data=1');
  // The drawn grid and contours are gone: nothing on screen pretends to be a map.
  expect(container.querySelector('svg [data-map-grid]')).toBeNull();
  expect(seen.at(-1)).toMatchObject({ location: { lat: 51.5, lon: -0.12 }, pins: ['box', 'space', 'phone'] });
  expect(screen.getByRole('list', { name: 'On your map' })).toHaveTextContent('Your phone paired with this box');
});

it('puts the phone where it shared its position, else at the box with a label that says so', () => {
  const seen: BasemapPin[][] = [];
  const real: SetupBasemap = (p) => { seen.push(p.pins); return <Report status="real" onStatus={p.onStatus}><div /></Report>; };
  const { rerender } = render(<SetupMap boxName="hill-hub" timeZone="UTC" drawn location={where} phone basemap={real} />);
  expect(seen.at(-1)!.find((p) => p.kind === 'phone')).toEqual({ id: 'phone', kind: 'phone', label: PHONE_AT_BOX });
  expect(screen.getByRole('list', { name: 'On your map' })).toHaveTextContent('It has not shared its position, so it is shown at the box');
  rerender(<SetupMap boxName="hill-hub" timeZone="UTC" drawn location={where} phone phoneAt={{ lat: 51.52, lon: -0.1 }} basemap={real} />);
  expect(seen.at(-1)!.find((p) => p.kind === 'phone')).toMatchObject({ at: { lat: 51.52, lon: -0.1 } });
  expect(screen.getByRole('list', { name: 'On your map' })).toHaveTextContent('the position it shared');
  // A phone that shared its position shows even before the owner gave the place one.
  rerender(<SetupMap boxName="hill-hub" timeZone="UTC" drawn phone phoneAt={{ lat: 51.52, lon: -0.1 }} basemap={real} />);
  expect(seen.at(-1)!.map((p) => p.kind)).toEqual(['phone']);
});

it('shows the real map when the host reports tiles, and no pin before a place is given', () => {
  const real: SetupBasemap = (p) => <Report status="real" onStatus={p.onStatus}><div data-testid="real-map">{p.pins.length} pins</div></Report>;
  const { rerender } = render(<SetupMap boxName="hill-hub" timeZone="UTC" drawn basemap={real} />);
  expect(screen.getByText('Your map, from the offline tiles on this box')).toBeInTheDocument();
  expect(screen.getByTestId('real-map')).toHaveTextContent('0 pins');
  rerender(<SetupMap boxName="hill-hub" timeZone="UTC" drawn location={where} basemap={real} />);
  expect(screen.getByTestId('real-map')).toHaveTextContent('1 pins');
});

it('a phone appears only when the box says its code was used, and the box is asked again until then', async () => {
  const pairing = { payload: 'onemind://pair', code: 'ABCD-1234', expiresAt: new Date(Date.now() + 600_000).toISOString(), ticketId: 't1' };
  const check = vi.fn().mockResolvedValueOnce(false).mockRejectedValueOnce(new Error('hub busy')).mockResolvedValue(true);
  // The wizard's own onPaired does work (map, dock); a slow one lets the next poll tick come due before React re-renders.
  const paired = vi.fn(() => { const t0 = Date.now(); while (Date.now() - t0 < 25) { /* the host is busy */ } });
  render(<FeaturesStep theme="system" brief canSaveBrief={false} onPairPhone={async () => pairing} onCheckPhone={check} onPaired={paired}
    onTheme={vi.fn()} onBrief={vi.fn()} pollMs={5} />);
  await userEvent.setup().click(screen.getByRole('button', { name: /Show the pairing code/ }));
  expect(await screen.findByText('ABCD-1234')).toBeInTheDocument();
  await waitFor(() => expect(paired).toHaveBeenCalledTimes(1));
  expect(check).toHaveBeenCalledTimes(3);
  // Once the box said yes it is not asked again, and the phone is reported once, however many poll periods pass.
  await new Promise((r) => setTimeout(r, 60));
  expect(check).toHaveBeenCalledTimes(3);
  expect(paired).toHaveBeenCalledTimes(1);
  expect(check).toHaveBeenCalledWith(pairing);
  expect(screen.getByText(/Your phone paired with this box/)).toBeInTheDocument();
});

it('shows reach from anywhere as the box reports it, and nothing when it is unknown', () => {
  const { rerender } = render(<FeaturesStep theme="system" brief canSaveBrief={false} onTheme={vi.fn()} onBrief={vi.fn()} />);
  expect(screen.queryByText(/Reach from anywhere is/)).toBeNull();
  rerender(<FeaturesStep theme="system" brief canSaveBrief={false} onTheme={vi.fn()} onBrief={vi.fn()} reach={{ mode: 'relay', control: 'down' }} />);
  expect(screen.getByText(/switched on, but the box reports its mesh is not up yet/)).toBeInTheDocument();
  rerender(<FeaturesStep theme="system" brief canSaveBrief={false} onTheme={vi.fn()} onBrief={vi.fn()} reach={{ mode: 'off', control: 'off' }} />);
  expect(screen.getByText(/is off on this box/)).toBeInTheDocument();
});

it('keeps a paired phone on the map and in the dock and keeps its paired status when returning', async () => {
  const user = userEvent.setup();
  const pairing = { payload: 'onemind://pair', code: 'WXYZ-9876', expiresAt: new Date(Date.now() + 600_000).toISOString() };
  const requestPairing = vi.fn().mockResolvedValue(pairing);
  const claimed = { now: false };
  const reachState = vi.fn().mockResolvedValue({ mode: 'relay', control: 'up' });
  const { container } = render(<Onboarding apps={[]} ownerConfigured initialStep="features" initial={{ ...emptyDraft('UTC'), boxName: 'hill-hub', placeName: 'Home', location: where }}
    onSaveSettings={vi.fn()} onFinish={vi.fn()} onPairPhone={requestPairing} onCheckPhone={async () => claimed.now} onReachState={reachState} />);
  expect(container.querySelector('[data-dock-phone]')).toBeNull();
  expect((await screen.findAllByText(/the box reports its mesh is up/)).length).toBeGreaterThan(0);
  await user.click(screen.getByRole('button', { name: /Show the pairing code/ }));
  await screen.findByText('WXYZ-9876');
  expect(container.querySelector('[data-map-phone]')).toBeNull();
  claimed.now = true;
  await waitFor(() => expect(container.querySelector('[data-dock-phone]')).not.toBeNull(), { timeout: 5000 });
  expect(container.querySelector('[data-map-phone]')).not.toBeNull();

  await user.click(screen.getByRole('button', { name: 'Continue' }));
  expect(await screen.findByRole('heading', { name: 'Protect your data' })).toBeVisible();
  await user.click(screen.getByRole('button', { name: 'Back' }));
  const phone = within(await screen.findByRole('region', { name: 'Pair your phone' }));
  expect(phone.getByRole('status')).toHaveTextContent('Your phone paired with this box.');
  expect(phone.queryByRole('button', { name: 'Show the pairing code' })).toBeNull();
  expect(requestPairing).toHaveBeenCalledOnce();
}, 10_000);

it('the desktop assembles as steps complete: Spaces bar, then the place widget, then approvals and the dock', () => {
  const base = { apps: [], boxName: 'hill-hub' };
  const stage = { spaces: false, place: false, approvals: false, dock: false };
  const { container, rerender } = render(<SetupDesktop {...base} stage={stage}><i /></SetupDesktop>);
  const has = (c: string) => container.querySelector(c) !== null;
  expect([has('.oms-desk-spaces'), has('.oms-desk-widget'), has('.oms-setup-dock')]).toEqual([false, false, false]);
  rerender(<SetupDesktop {...base} stage={{ ...stage, spaces: true }}><i /></SetupDesktop>);
  expect(container.querySelector('.oms-desk-spaces')).toHaveTextContent('hill-hubNo Space yet');
  rerender(<SetupDesktop {...base} placeName="Rivera Home" location={where} space="Family" stage={{ ...stage, spaces: true, place: true }}><i /></SetupDesktop>);
  expect(container.querySelector('.oms-desk-spaces')).toHaveTextContent('Family');
  expect(container.querySelector('.oms-desk-widget')).toHaveTextContent('Rivera Home');
  expect(has('.oms-setup-dock')).toBe(false);
  rerender(<SetupDesktop {...base} apps={[{ id: 'immich', name: 'Immich', category: 'files' }]} placeName="Rivera Home" location={where}
    stage={{ spaces: true, place: true, approvals: true, dock: true }}><i /></SetupDesktop>);
  expect(container.querySelectorAll('.oms-desk-widget')).toHaveLength(2);
  expect(screen.getByText('1 install request waiting for you')).toBeInTheDocument();
  expect(container.querySelector('[data-dock-app="immich"]')).not.toBeNull();
});

it('in the wizard the desktop builds per step from the owner’s own answers', () => {
  const draft = { ...emptyDraft('UTC'), boxName: 'hill-hub', placeName: 'Home', location: where, starterApps: ['immich'] };
  const props = { apps: [app('immich', 'Immich')], ownerConfigured: true, initial: draft, onSaveSettings: vi.fn(), onFinish: vi.fn() };
  const welcome = render(<Onboarding {...props} initialStep="welcome" />);
  expect(welcome.container.querySelector('.oms-desk-spaces')).toBeNull();
  welcome.unmount();
  const early = render(<Onboarding {...props} initialStep="address" />);
  expect(early.container.querySelector('.oms-desk-spaces')).not.toBeNull();
  expect(early.container.querySelector('.oms-desk-widget')).not.toBeNull();
  expect(early.container.querySelector('.oms-setup-dock')).toBeNull();
  early.unmount();
  const apps = render(<Onboarding {...props} initialStep="apps" />);
  expect(apps.container.querySelectorAll('.oms-desk-widget')).toHaveLength(2);
  expect(apps.container.querySelector('[data-dock-app="immich"]')).not.toBeNull();
});

it('with reduced motion a piece of the desktop arrives as a fade, and the step slide is a fade too', async () => {
  reduce();
  fakeAnimate();
  const stage = { spaces: false, place: false, approvals: false, dock: false };
  const { rerender } = render(<SetupDesktop apps={[]} boxName="b" stage={stage}><i /></SetupDesktop>);
  rerender(<SetupDesktop apps={[]} boxName="b" stage={{ ...stage, spaces: true }}><i /></SetupDesktop>);
  const arrival = calls.find((c) => c.el.classList.contains('oms-desk-spaces'))!;
  expect(arrival.timing).toEqual({ duration: 160, delay: 0 });
  expect(arrival.frames.every((f) => Object.keys(f).join() === 'opacity')).toBe(true);

  calls.length = 0;
  const user = userEvent.setup();
  render(<Onboarding apps={[]} ownerConfigured initialStep="welcome" initial={emptyDraft('UTC')} onSaveSettings={vi.fn()} onFinish={vi.fn()} />);
  await user.click(screen.getByRole('button', { name: 'Start' }));
  const heading = await screen.findByRole('heading', { level: 2, name: /place|box/i });
  expect(heading).toHaveFocus();
  expect(calls.every((c) => c.frames.every((f) => Object.keys(f).every((k) => k === 'opacity' || k === 'offset')))).toBe(true);
  await act(async () => {});
});

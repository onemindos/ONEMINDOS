// SPDX-License-Identifier: Apache-2.0
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import axe from 'axe-core';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { useGateway } from '../../lib/gateway';
import { PauseApps } from './PauseApps';
import { app, pauseHub, refuse, stop, target } from '../../test/fixtures/pauseApps';

const { getPasskey, signOut } = vi.hoisted(() => ({ getPasskey: vi.fn(), signOut: vi.fn() }));
vi.mock('../../lib/webauthn', async original => ({ ...(await original<typeof import('../../lib/webauthn')>()), getPasskey }));
vi.mock('../../session', () => ({
  useSignedIn: () => ({ token: 't', principal: { id: 'owner', kind: 'person', role: 'owner' }, signOut }),
  useSession: () => ({ signOut }),
}));

const openLogs = vi.fn();
function Mounted() { return <PauseApps client={useGateway('t')} onOpenLogs={openLogs} />; }
function mount() {
  const user = userEvent.setup();
  render(<MemoryRouter><Mounted /></MemoryRouter>);
  return user;
}
const pauseButton = () => screen.findByRole('button', { name: 'Pause installed apps' });
const resumeButton = () => screen.findByRole('button', { name: /^Resume the group pause/ });
const confirm = async (user: ReturnType<typeof userEvent.setup>, name: string) =>
  user.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name }));

// In braces: vitest calls what a beforeEach returns after the test, and that would be the mock itself.
beforeEach(() => { getPasskey.mockResolvedValue({ id: 'fixture-passkey' }); });
afterEach(() => { vi.unstubAllGlobals(); vi.resetAllMocks(); });

it('pauses only after a review and shows what the hub confirmed', async () => {
  const hub = pauseHub();
  const user = mount();
  await user.click(await pauseButton());
  const dialog = await screen.findByRole('alertdialog', { name: 'Pause these apps?' });
  expect(within(dialog).getAllByRole('listitem').map(item => item.textContent)).toEqual(['Example alpha', 'Example beta']);
  expect(hub.changes()).toEqual([]);
  await confirm(user, 'Pause apps');
  expect(await screen.findByText('Pause active. The hub confirmed 2 of 2 apps as switched off.')).toBeVisible();
  expect(hub.changes()).toHaveLength(1);
  expect(hub.changes()[0]).toMatchObject({ body: { scope: { kind: 'category', id: 'apps' }, level: 'pause', duration: 'until_resumed' } });
  expect(hub.changes()[0]!.key).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Pause installed apps' })).toBeNull();
});

it('sends nothing when the review is cancelled with the keyboard', async () => {
  const hub = pauseHub();
  const user = mount();
  const button = await pauseButton();
  button.focus();
  await user.keyboard('{Enter}');
  expect(await screen.findByRole('alertdialog')).toBeVisible();
  await user.keyboard('{Escape}');
  expect(screen.queryByRole('alertdialog')).toBeNull();
  expect(button).toHaveFocus();
  expect(hub.changes()).toEqual([]);
});

it('never stops a failed app: it links to its own Stop and blocks the group pause', async () => {
  const hub = pauseHub({ apps: [app('alpha'), app('broken', 'failed')] });
  mount();
  expect(await screen.findByRole('link', { name: 'Review Stop for Example broken' })).toHaveAttribute('href', '/installed/broken');
  expect(await pauseButton()).toBeDisabled();
  expect(await pauseButton()).toHaveAccessibleDescription(/needs its own approved Stop first/);
  expect(hub.changes()).toEqual([]);
});

it('says that an active hold keeps the approval of a failed app waiting', async () => {
  pauseHub({ apps: [app('alpha'), app('broken', 'failed')], stops: [stop('stop_a')] });
  mount();
  expect(await screen.findByText(/An active Stop holds its approval/)).toBeVisible();
});

it('names every app it leaves out, with the reason', async () => {
  pauseHub({ apps: [app('alpha'), app('off', 'stopped'), app('moving', 'updating'), app('odd', 'unknown'), app('gone', 'not_installed'), { ...app('torn'), installed: false }] });
  mount();
  const left = within(await screen.findByRole('region', { name: 'Apps left out' }));
  expect(left.getByText(/Example off: already stopped/)).toBeVisible();
  expect(left.getByText(/Example moving: busy \(updating\)/)).toBeVisible();
  expect(left.getByText(/Example odd: state unknown/)).toBeVisible();
  expect(left.getByText(/Example torn: state unknown/)).toBeVisible();
  expect(screen.queryByText(/Example gone/)).toBeNull();
  expect(screen.getByText('1 installed app can be paused.')).toBeVisible();
});

it('shows a partial hold, its open targets and an installed app that is not in it', async () => {
  pauseHub({ apps: [app('alpha'), app('beta'), app('late')], stops: [stop('stop_a', undefined, { targets: [target('alpha'), target('beta', 'unconfirmed')] })] });
  mount();
  expect(await screen.findByText('1 of 2 apps confirmed off')).toBeVisible();
  expect(screen.getByText('Example beta: fixture detail for beta')).toBeVisible();
  expect(screen.getByText('Installed, but not part of this pause: Example late.')).toBeVisible();
});

it('does not call a hold without app targets confirmed', async () => {
  pauseHub({ stops: [stop('stop_a', undefined, { targets: [target('stop_a', 'unconfirmed', 'scope')] })] });
  mount();
  expect(await screen.findByText('No app confirmed')).toBeVisible();
});

it('resumes exactly the reviewed hold with a fresh identity check and keeps the named hold', async () => {
  const hub = pauseHub({ stops: [stop('stop_a'), stop('stop_named', { kind: 'app', id: 'beta' }, { targets: [target('beta')] })] });
  const user = mount();
  await user.click(await resumeButton());
  expect(await screen.findByRole('alertdialog')).toHaveTextContent('Other Stops stay active and keep their apps off: Example beta.');
  await confirm(user, 'Verify and resume');
  expect(await screen.findByText(/^This pause ended\./)).toBeVisible();
  expect(getPasskey).toHaveBeenCalledOnce();
  expect(hub.changes().map(({ call, grant }) => [call, grant])).toEqual([['DELETE /v1/stop/stop_a', null], ['DELETE /v1/stop/stop_a', 'fixture-grant']]);
  expect(hub.sent.find(one => one.call === 'POST /v1/auth/step-up/options')?.body).toMatchObject({ op: 'stop.resume', target: 'stop_a' });
  expect(hub.stops.map(one => one.id)).toEqual(['stop_named']);
  expect(screen.getByText(/Stopped by name: Example beta/)).toBeVisible();
});

it.each([
  ['replaced', () => [stop('stop_b')]],
  ['ended', () => []],
  ['changed', () => [stop('stop_a', undefined, { level: 'freeze' })]],
  ['given another scope', () => [stop('stop_a', { kind: 'category', id: 'machines' })]],
  ['joined by a named hold', () => [stop('stop_a'), stop('stop_named', { kind: 'app', id: 'alpha' })]],
  ['invalid', () => [{ ...stop('stop_a'), targets: 'none' }]],
])('sends no Resume when the hold was %s after the review', async (_what, later) => {
  const hub = pauseHub({ stops: [stop('stop_a')] });
  const user = mount();
  await user.click(await resumeButton());
  hub.stops = later();
  await confirm(user, 'Verify and resume');
  expect(await screen.findByText(/^Nothing was sent\./)).toBeVisible();
  expect(hub.changes()).toEqual([]);
  expect(getPasskey).not.toHaveBeenCalled();
});

it.each([
  ['Pause apps', { id: 'someone', kind: 'person', role: 'owner' }, /Another account is signed in now\. Review/],
  ['Verify and resume', { id: 'someone', kind: 'person', role: 'owner' }, /Another account is signed in now\. Review/],
  ['Verify and resume', { id: 'owner', kind: 'person', role: 'adult' }, /Nothing was sent\. Only the owner/],
])('sends nothing on "%s" when the account or its role changed', async (button, me, said) => {
  const hub = pauseHub({ stops: button === 'Pause apps' ? [] : [stop('stop_a')] });
  const user = mount();
  await user.click(await (button === 'Pause apps' ? pauseButton() : resumeButton()));
  hub.me = me;
  await confirm(user, button);
  expect(await screen.findByText(said)).toBeVisible();
  expect(hub.changes()).toEqual([]);
});

it('sends no pause when the list of apps changed after the review', async () => {
  const hub = pauseHub();
  const user = mount();
  await user.click(await pauseButton());
  hub.apps = [app('alpha'), app('beta', 'updating')];
  await confirm(user, 'Pause apps');
  expect(await screen.findByText('Nothing was sent. The list of apps changed. Review it again.')).toBeVisible();
  expect(hub.changes()).toEqual([]);
});

it('starts no second pause while one is active or a Stop of everything covers the apps', async () => {
  const hub = pauseHub();
  const user = mount();
  await user.click(await pauseButton());
  hub.stops = [stop('stop_other')];
  await confirm(user, 'Pause apps');
  expect(await screen.findByText(/^Nothing was sent\. The installed apps already have a group pause/)).toBeVisible();
  hub.stops = [stop('stop_wide', { kind: 'everything' }, { level: 'freeze' })];
  await user.click(screen.getByRole('button', { name: 'Check app state again' }));
  await waitFor(async () => expect(await pauseButton()).toBeDisabled());
  expect(hub.changes()).toEqual([]);
});

it('waits for the hub with every change switched off, and sends one request', async () => {
  const hub = pauseHub();
  let go!: () => void;
  hub.answer = call => call === 'POST /v1/stop' ? new Promise(resolve => { go = () => resolve(undefined as never); }) : undefined;
  const user = mount();
  await user.click(await pauseButton());
  const send = within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Pause apps' });
  await user.dblClick(send);
  expect(await screen.findByText('Waiting for the hub…')).toBeVisible();
  expect(await pauseButton()).toBeDisabled();
  await waitFor(() => expect(hub.changes()).toHaveLength(1));
  await act(async () => go());
  expect(await screen.findByText(/^Pause active\./)).toBeVisible();
  expect(hub.changes()).toHaveLength(1);
});

it('uses the same key again after a pause the hub never answered', async () => {
  const hub = pauseHub();
  let lost = true;
  hub.answer = call => { if (call === 'POST /v1/stop' && lost) throw new TypeError('fixture: no answer'); return undefined; };
  const user = mount();
  await user.click(await pauseButton());
  await confirm(user, 'Pause apps');
  expect(await screen.findByText(/^Not confirmed: .*may still take effect/)).toBeVisible();
  lost = false;
  await user.click(await pauseButton());
  await confirm(user, 'Pause apps');
  expect(await screen.findByText(/^Pause active\./)).toBeVisible();
  const keys = hub.changes().map(one => one.key);
  expect(keys).toHaveLength(2);
  expect(keys[0]).toBe(keys[1]);
});

it('keeps the pause when the identity check is cancelled', async () => {
  const hub = pauseHub({ stops: [stop('stop_a')] });
  getPasskey.mockRejectedValue(Object.assign(new Error('fixture'), { name: 'NotAllowedError' }));
  const user = mount();
  await user.click(await resumeButton());
  await confirm(user, 'Verify and resume');
  expect(await screen.findByText('Resume cancelled. The pause is still active.')).toBeVisible();
  expect(hub.stops).toHaveLength(1);
});

it('says so when the hub cannot restore an app and keeps the hold', async () => {
  const hub = pauseHub({ stops: [stop('stop_a')] });
  hub.answer = call => call.startsWith('DELETE') ? refuse(409, 'conflict', 'Kubernetes did not confirm app recovery. This Stop remains active.') : undefined;
  const user = mount();
  await user.click(await resumeButton());
  await confirm(user, 'Verify and resume');
  expect(await screen.findByText(/^Resume not confirmed: .*The pause is still active\. Some apps may already run again\./)).toBeVisible();
  expect(await resumeButton()).toBeEnabled();
});

it.each([
  ['offline', () => { throw new TypeError('fixture: offline'); }, /The hub does not answer\..*may be out of date/],
  ['unknown', () => Response.json({ surprise: true }), /The state of the apps is unknown\..*may be out of date/],
  ['cut off', () => new Response('[{"id":"stop_a","act'), /The state of the apps is unknown\..*may be out of date/],
])('keeps the last answer marked and offers no change when the hub is %s', async (_what, answer, said) => {
  const hub = pauseHub();
  const user = mount();
  expect(await pauseButton()).toBeEnabled();
  hub.answer = call => call === 'GET /v1/stop' ? answer() : undefined;
  await user.click(screen.getByRole('button', { name: 'Check app state again' }));
  expect(await screen.findByText(said)).toBeVisible();
  expect(await pauseButton()).toBeDisabled();
});

it('says when the hub lists only its latest Stops', async () => {
  const past = (count: number) => Array.from({ length: count }, (_, n) => stop(`stop_${n}`, undefined, { active: false }));
  const hub = pauseHub({ stops: past(99) });
  const user = mount();
  await pauseButton();
  expect(screen.queryByText(/latest 100 Stops/)).toBeNull();
  hub.stops = past(100);
  await user.click(screen.getByRole('button', { name: 'Check app state again' }));
  expect(await screen.findByText(/latest 100 Stops\. An older one that is still active may be missing/)).toBeVisible();
});

it('changes nothing when the hub takes the right away at the last moment', async () => {
  const hub = pauseHub({ stops: [stop('stop_a')] });
  hub.answer = call => /^(POST|DELETE) \/v1\/stop/.test(call) ? refuse(403, 'permission_denied', 'Only the owner can use Stop') : undefined;
  const user = mount();
  await user.click(await resumeButton());
  await confirm(user, 'Verify and resume');
  expect(await screen.findByText('Resume not confirmed: Only the owner can use Stop. The pause is still active.')).toBeVisible();
  hub.stops = [];
  await user.click(screen.getByRole('button', { name: 'Check app state again' }));
  await user.click(await pauseButton());
  await confirm(user, 'Pause apps');
  expect(await screen.findByText('Not paused: Only the owner can use Stop.')).toBeVisible();
  expect(hub.changes()).toHaveLength(2);
  expect(getPasskey).not.toHaveBeenCalled();
});

it('sends no pause when an app failed after the review', async () => {
  const hub = pauseHub();
  const user = mount();
  await user.click(await pauseButton());
  hub.apps = [app('alpha'), app('beta', 'failed')];
  await confirm(user, 'Pause apps');
  expect(await screen.findByText(/^Nothing was sent\. Failed: Example beta\. Each failed app needs its own approved Stop first/)).toBeVisible();
  expect(hub.changes()).toEqual([]);
});

it('shows no app to an account the hub denies', async () => {
  const hub = pauseHub();
  hub.answer = call => call === 'GET /v1/stop' ? refuse(403, 'permission_denied', 'Only the owner can use Stop') : undefined;
  mount();
  expect(await screen.findByText(/The hub refused: only the owner/)).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Pause installed apps' })).toBeNull();
});

it('stops offering changes when another account is signed in', async () => {
  pauseHub({ me: { id: 'someone', kind: 'person', role: 'owner' } });
  mount();
  expect(await screen.findByText('Another account is signed in now. Reload this page.')).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Pause installed apps' })).toBeNull();
});

it('opens the masked logs, links to no raw export and passes axe', async () => {
  pauseHub({ apps: [app('alpha'), app('broken', 'failed'), app('off', 'stopped')], stops: [stop('stop_a')] });
  const user = mount();
  await resumeButton();
  const card = screen.getByRole('region', { name: 'Pause installed apps' });
  expect(within(card).getAllByRole('link').map(link => link.getAttribute('href'))).toEqual(['/approvals', '/installed/broken']);
  expect((await axe.run(card, { rules: { 'color-contrast': { enabled: false } } })).violations).toEqual([]);
  await user.click(screen.getByRole('button', { name: 'Open masked system logs' }));
  expect(openLogs).toHaveBeenCalledOnce();
});

/** A pause the hub makes while its answer and every read after it get lost. */
async function losePause(hub: ReturnType<typeof pauseHub>, user: ReturnType<typeof userEvent.setup>) {
  hub.loseAnswer = true;
  hub.answer = call => { if (call === 'GET /v1/stop' && hub.changes().length) throw new TypeError('fixture: offline'); return undefined; };
  await user.click(await pauseButton());
  await confirm(user, 'Pause apps');
  expect(await screen.findByText(/^Not confirmed: .*may still take effect/)).toBeVisible();
  hub.loseAnswer = false;
  hub.answer = undefined;
}
const pauseKeys = (hub: ReturnType<typeof pauseHub>) => hub.changes().filter(one => one.call === 'POST /v1/stop').map(one => one.key);

it('uses a new key for a new pause once the lost one showed up and was resumed', async () => {
  const hub = pauseHub();
  const user = mount();
  await losePause(hub, user);
  await user.click(screen.getByRole('button', { name: 'Check app state again' }));
  await user.click(await resumeButton());
  await confirm(user, 'Verify and resume');
  expect(await screen.findByText(/^This pause ended\./)).toBeVisible();
  await user.click(await pauseButton());
  await confirm(user, 'Pause apps');
  expect(await screen.findByText('Pause active. The hub confirmed 2 of 2 apps as switched off.')).toBeVisible();
  const keys = pauseKeys(hub);
  expect(keys).toHaveLength(2);
  expect(keys[1]).not.toBe(keys[0]);
  expect(hub.stops.map(one => [one.id, one.active])).toEqual([['stop_new_2', true]]);
});

it('says that the lost pause already ended when it was resumed elsewhere, and then pauses with a new key', async () => {
  const hub = pauseHub();
  const user = mount();
  await losePause(hub, user);
  hub.resumed('stop_new');
  await user.click(screen.getByRole('button', { name: 'Check app state again' }));
  await waitFor(async () => expect(await pauseButton()).toBeEnabled());
  await user.click(await pauseButton());
  await confirm(user, 'Pause apps');
  expect(await screen.findByText(/^Not paused: .*earlier pause.*already ended/)).toBeVisible();
  expect(screen.queryByText(/may still take effect/)).toBeNull();
  expect(hub.stops).toEqual([]);
  await user.click(await pauseButton());
  await confirm(user, 'Pause apps');
  expect(await screen.findByText(/^Pause active\./)).toBeVisible();
  const keys = pauseKeys(hub);
  expect(keys).toHaveLength(3);
  expect(keys[1]).toBe(keys[0]); // still unanswered then
  expect(keys[2]).not.toBe(keys[0]);
  expect(hub.stops.map(one => one.id)).toEqual(['stop_new_2']);
});

it('keeps the key after an answer it cannot read', async () => {
  const hub = pauseHub();
  hub.answer = call => call === 'POST /v1/stop' ? Response.json({ surprise: true }) : undefined;
  const user = mount();
  await user.click(await pauseButton());
  await confirm(user, 'Pause apps');
  expect(await screen.findByText(/^Not confirmed: .*may still take effect/)).toBeVisible();
  hub.answer = undefined;
  await user.click(await pauseButton());
  await confirm(user, 'Pause apps');
  expect(await screen.findByText(/^Pause active\./)).toBeVisible();
  const keys = pauseKeys(hub);
  expect(keys).toHaveLength(2);
  expect(keys[1]).toBe(keys[0]);
});

it('warns before the change that open windows of an installed browser app can close for everyone', async () => {
  const hub = pauseHub({ apps: [{ ...app('firefox'), name: 'Firefox', browser: true }] });
  const user = mount();
  const button = await pauseButton();
  const card = screen.getByRole('region', { name: 'Pause installed apps' });
  expect(card).toHaveTextContent(/installed browser app.*can close its open windows for everyone.*may be lost/);
  expect(card).toHaveTextContent(/separate browser that AI agents use/);
  expect(card).toHaveTextContent(/AI agent installed as an app is paused/);
  expect(card).not.toHaveTextContent(/does not touch[^.]*(browser sessions|virtual machines, AI agents)/);
  await user.click(button);
  expect(await screen.findByRole('alertdialog')).toHaveTextContent(/browser app.*windows.*close for everyone.*may be lost/);
  expect(hub.changes()).toEqual([]);
});

it('links to no Stop page outside the Spaces desktop and says where to review it', async () => {
  pauseHub({ stops: [stop('stop_wide', { kind: 'everything' }, { level: 'freeze' }), stop('stop_named', { kind: 'app', id: 'beta' })] });
  mount();
  expect(await screen.findByText(/A Stop of everything is active\. .*Switch to the Spaces desktop/)).toBeVisible();
  expect(screen.getByText(/Stopped by name: Example beta\..*Switch to the Spaces desktop/)).toBeVisible();
  expect(screen.queryAllByRole('link').filter(link => link.getAttribute('href') === '/stop')).toEqual([]);
});

it('sends an app in an unknown state to its own Stop before the group pause', async () => {
  const hub = pauseHub({ apps: [app('alpha'), app('odd', 'unknown')] });
  const user = mount();
  const left = within(await screen.findByRole('region', { name: 'Apps left out' }));
  expect(left.getByRole('link', { name: 'Review Stop for Example odd' })).toHaveAttribute('href', '/installed/odd');
  expect(left.getByRole('link', { name: 'Approvals' })).toHaveAttribute('href', '/approvals');
  expect(left.getByText(/before the group pause/)).toBeVisible();
  expect(left.getByText(/If that Stop fails/)).toBeVisible();
  await user.click(await pauseButton());
  expect(await screen.findByRole('alertdialog')).toHaveTextContent(/State unknown, so not paused: Example odd\./);
  await confirm(user, 'Cancel');
  hub.stops = [stop('stop_a')];
  await user.click(screen.getByRole('button', { name: 'Check app state again' }));
  expect(await left.findByText(/An active Stop holds its approval\. Resume that Stop first\./)).toBeVisible();
  expect(hub.changes()).toEqual([]);
});

it('says how to go on when the Stop of a failed app fails too', async () => {
  pauseHub({ apps: [app('alpha'), app('broken', 'failed')] });
  mount();
  expect(within(await screen.findByRole('region', { name: 'Failed apps' })).getByText(/If that Stop fails, the app stays failed: .*again.*remove/)).toBeVisible();
});

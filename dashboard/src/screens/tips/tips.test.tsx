// SPDX-License-Identifier: Apache-2.0
// #670: the Tips screens over /v1/tips (#669). The fixture is the real gateway's answer for an owner, served
// from the repo's own tips/ pack (test/fixtures/tips.json). Acceptance: Open goes to the tip's named route, no
// request leaves the box, captions load, the / key starts an offline search.
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { App } from '../../App';
import { DEMO_TOKENS } from '../../api/fixtures';
import { MockApi } from '../../api/mock';
import { SessionProvider } from '../../session';
import { SCREENS, navIdFor, navItems } from '../registry';
import { clipSources } from './Tips';

type Tip = { id: string; title: string; collection: string; body: string; opens: { dashboard: string; phone: string }; clip: { release: string; caption: string } | null; state: string };
interface Fixture { list: { pack: unknown; tips: Tip[] }; collections: { collections: Array<{ id: string; title: string; count: number }>; checklist: string[] } }
const FIXTURE = Object.values(import.meta.glob('../../test/fixtures/tips.json', { eager: true, import: 'default' }))[0] as Fixture;
// The authored clip format from tips/README.md ("Silent clips").
const CLIP = { release: 'tips-v1', caption: 'Read the plan and check who requested the change.' };

function response(value: unknown, status = 200) { return new Response(JSON.stringify(value), { status, headers: { 'content-type': 'application/json' } }); }

function mount(route: string, opts: { disabled?: boolean; reduceMotion?: boolean } = {}) {
  const calls: string[] = [];
  const tips = FIXTURE.list.tips.map((t) => (t.id === 'inspect-request' ? { ...t, clip: CLIP } : t));
  const fetch = vi.fn(async (url: string | URL | Request) => {
    const u = new URL(String(url));
    calls.push(u.href);
    if (opts.disabled && u.pathname.startsWith('/v1/tips')) return response({ error: 'stale_precondition', message: 'Tips is switched off; switch it on first (app.enable)', reason: 'app_disabled' }, 409);
    if (u.pathname === '/v1/tips') return response({ ...FIXTURE.list, tips });
    if (u.pathname === '/v1/tips/collections') return response(FIXTURE.collections);
    const one = /^\/v1\/tips\/([a-z0-9-]+)$/.exec(u.pathname);
    const tip = one && tips.find((t) => t.id === one[1]);
    if (tip) return response(tip);
    if (u.pathname === '/v1/instance') return response({ name: 'test-box', version: '0.0.0' });
    return response({ error: 'not_found', message: 'not found' }, 404);
  });
  vi.stubGlobal('fetch', fetch);
  vi.stubGlobal('matchMedia', (q: string) => ({ matches: q.includes('prefers-reduced-motion: reduce') ? !!opts.reduceMotion : false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {}, onchange: null, dispatchEvent: () => false }));
  const token = 'owner-demo';
  window.sessionStorage.setItem('onemind.token', token);
  render(<MemoryRouter initialEntries={[route]}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return calls;
}
afterEach(() => vi.unstubAllGlobals());

const onBox = (calls: string[]) => calls.every((c) => new URL(c).origin === window.location.origin);

describe('Tips screens (#670)', () => {
  it('the fixture is the real gateway answer for the repo pack: four collections, the checklist and twelve tips', () => {
    expect(FIXTURE.collections.collections.map((c) => c.id)).toEqual(['getting-started', 'requests', 'box-health', 'apps']);
    expect(FIXTURE.collections.checklist).toEqual(['start-on-home', 'inspect-request', 'read-heartbeat', 'inspect-backup']);
    expect(FIXTURE.list.tips).toHaveLength(12);
  });

  it('is a screen everyone gets: /tips in Your box, with /tips/<id> for one tip', () => {
    expect(SCREENS.find((s) => s.id === 'tips')).toMatchObject({ path: '/tips', section: 'Your box' });
    expect(SCREENS.find((s) => s.id === 'tips')?.pro).toBeFalsy();
    expect(navItems(0).find((n) => n.id === 'tips')).toMatchObject({ href: '/tips', label: 'Tips' });
    expect(navIdFor('/tips/find-an-app')).toBe('tips');
  });

  it('lists the collections with their counts and the getting-started checklist', async () => {
    const calls = mount('/tips');
    const cols = await screen.findByRole('navigation', { name: 'Tip collections' });
    expect(within(cols).getByRole('button', { name: 'Requests and activity (4)' })).toBeInTheDocument();
    const list = screen.getByRole('list', { name: 'Getting started checklist' });
    expect(within(list).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(FIXTURE.collections.checklist.map((id) => `/tips/${id}`));
    await userEvent.click(within(cols).getByRole('button', { name: 'Box health (2)' }));
    const tips = screen.getByRole('list', { name: 'Tips in Box health' });
    expect(within(tips).getAllByRole('link').map((a) => a.textContent)).toEqual(['Check a backup', 'Read the heartbeat'].map((t) => expect.stringContaining(t)));
    expect(onBox(calls)).toBe(true);
  });

  it('the / key starts a search that runs on the box: typing sends no request', async () => {
    const calls = mount('/tips');
    await screen.findByRole('navigation', { name: 'Tip collections' });
    const box = screen.getByRole('searchbox', { name: 'Search tips' });
    act(() => { fireEvent.keyDown(document.body, { key: '/' }); });
    expect(box).toHaveFocus();
    const before = calls.length;
    await userEvent.type(box, 'backup');
    const hits = screen.getByRole('list', { name: 'Search results' });
    expect(within(hits).getAllByRole('link').map((a) => a.getAttribute('href'))).toEqual(['/tips/inspect-backup']);
    await userEvent.clear(box);
    await userEvent.type(box, 'zzzz-nothing');
    expect(screen.getByText('No tip matches "zzzz-nothing".')).toBeInTheDocument();
    expect(calls.length).toBe(before);
  });

  it('a tip shows its text; Open goes to the route the tip names', async () => {
    const calls = mount('/tips/find-an-app');
    expect(await screen.findByRole('heading', { name: 'Find an app in the Market', level: 1 })).toBeInTheDocument();
    expect(screen.getByText(/search for an app by name/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Open Market' }));
    expect(await screen.findByRole('heading', { name: 'Market', level: 1 })).toBeInTheDocument();
    expect(onBox(calls)).toBe(true);
  });

  it('Copy link copies the tip\'s own address on this box', async () => {
    mount('/tips/find-an-app');
    await screen.findByRole('heading', { name: 'Find an app in the Market', level: 1 });
    const writeText = vi.fn(async () => {});
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    fireEvent.click(screen.getByRole('button', { name: 'Copy link' }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/tips/find-an-app`));
  });

  it('a clip shows its poster first with captions on, from the box only, and never autoplays under Reduce motion', async () => {
    const calls = mount('/tips/inspect-request', { reduceMotion: true });
    const video = (await screen.findByLabelText('Clip: Read the plan and check who requested the change.')) as HTMLVideoElement;
    expect(video.tagName).toBe('VIDEO');
    expect(video.getAttribute('poster')).toBe('/tips-media/tips-v1/inspect-request.jpg');
    expect(video.getAttribute('preload')).toBe('none');
    expect(video.muted).toBe(true);
    expect(video.autoplay).toBe(false);
    const track = video.querySelector('track')!;
    expect(track).toHaveAttribute('kind', 'captions');
    expect(track.hasAttribute('default')).toBe(true);
    expect(decodeURIComponent(track.getAttribute('src')!)).toContain('Read the plan and check who requested the change.');
    expect(track.getAttribute('src')!.startsWith('data:text/vtt')).toBe(true);
    expect([...video.querySelectorAll('source')].map((s) => s.getAttribute('src'))).toEqual(['/tips-media/tips-v1/inspect-request.webm', '/tips-media/tips-v1/inspect-request.mp4']);
    expect(screen.getByText('Read the plan and check who requested the change.', { selector: 'figcaption' })).toBeInTheDocument();
    expect(onBox(calls)).toBe(true);
  });

  it('with motion allowed the silent clip may play by itself', async () => {
    mount('/tips/inspect-request');
    const video = (await screen.findByLabelText(/^Clip:/)) as HTMLVideoElement;
    expect(video.autoplay).toBe(true);
  });

  it('clip files are same-box paths, even for an odd release name', () => {
    expect(clipSources('inspect-request', { release: 'tips-v1', caption: 'x' })).toEqual({
      poster: '/tips-media/tips-v1/inspect-request.jpg', webm: '/tips-media/tips-v1/inspect-request.webm', mp4: '/tips-media/tips-v1/inspect-request.mp4',
    });
    expect(clipSources('a', { release: '../evil', caption: 'x' }).poster).toBe('/tips-media/..%2Fevil/a.jpg');
  });

  it('says so when the owner has switched Tips off', async () => {
    mount('/tips', { disabled: true });
    expect(await screen.findByText(/Tips is switched off/)).toBeInTheDocument();
  });
});

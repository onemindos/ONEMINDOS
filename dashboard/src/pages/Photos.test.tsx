// SPDX-License-Identifier: Apache-2.0
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { dayOf } from './Photos';
import { withClassicDesktop } from '../test/spacesHub';

const page1 = { items: [
  { id: 'ast_1', file_name: 'IMG_1.JPG', taken_at: '2026-05-02T12:00:00Z', size: 2_500_000, level: 'in_verified_backup' },
  { id: 'ast_2', file_name: 'IMG_2.JPG', taken_at: '2026-05-02T13:00:00Z', size: 900, level: 'on_box' },
  { id: 'ast_3', file_name: 'IMG_3.HEIC', taken_at: '2026-03-01T12:00:00Z', size: 500_000, level: 'in_backup' },
], next_cursor: 'cur1' };
const page2 = { items: [{ id: 'ast_4', file_name: 'OLD.JPG', taken_at: '2025-01-01T12:00:00Z', size: 100_000, level: 'on_box' }], next_cursor: null };
const json = (v: unknown, status = 200, headers: Record<string, string> = {}) => new Response(JSON.stringify(v), { status, headers: { 'content-type': 'application/json', ...headers } });

function mount(over?: (url: URL, init?: RequestInit) => Response | undefined, who = 'owner-demo') {
  const fetch = vi.fn(async (input: string | URL | Request, init?: RequestInit) => {
    const url = new URL(String(input), 'http://hub.test');
    const custom = over?.(url, init);
    if (custom) return custom;
    if (url.pathname === '/v1/photos/library') return json(url.searchParams.get('cursor') === 'cur1' ? page2 : page1);
    if (url.pathname.endsWith('/content')) return new Response('x', { headers: { 'content-type': url.pathname.includes('ast_3') ? 'application/octet-stream' : 'image/jpeg' } });
    return json({});
  });
  vi.stubGlobal('fetch', withClassicDesktop(fetch));
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:photo', revokeObjectURL: () => undefined }));
  window.sessionStorage.setItem('onemind.token', who);
  render(<MemoryRouter initialEntries={['/photos']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(who), knownPrincipal: () => DEMO_TOKENS[who] }}><App mock={false} /></SessionProvider></MemoryRouter>);
  return fetch;
}
afterEach(() => vi.unstubAllGlobals());

it('shows the real library by day and says which photos are safe in a checked backup', async () => {
  const fetch = mount();
  expect(await screen.findByRole('heading', { level: 1, name: 'Photos' })).toBeInTheDocument();
  const day = await screen.findByRole('region', { name: dayOf(page1.items[0]!.taken_at) });
  expect(within(day).getAllByRole('button')).toHaveLength(2);
  expect(screen.getByRole('button', { name: 'Open IMG_3.HEIC' })).toBeInTheDocument();
  expect(fetch.mock.calls.map(([u]) => new URL(String(u), 'http://hub.test').pathname).every((path) => path.startsWith('/v1/photos/') || path === '/v1/me/spaces')).toBe(true);
  expect(screen.queryByRole('button', { name: /delete|remove|trash/i })).not.toBeInTheDocument();
});

it('opens a photo large with its safety, and falls back honestly for a file the browser cannot draw', async () => {
  mount();
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Open IMG_1.JPG' }));
  const dialog = await screen.findByRole('dialog', { name: 'IMG_1.JPG' });
  expect(await within(dialog).findByRole('img', { name: 'IMG_1.JPG' })).toBeInTheDocument();
  expect(within(dialog).getByText('Safe in a checked backup')).toBeInTheDocument();
  await user.keyboard('{Escape}');
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  await user.click(screen.getByRole('button', { name: 'Open IMG_3.HEIC' }));
  const heic = await screen.findByRole('dialog', { name: 'IMG_3.HEIC' });
  expect(await within(heic).findByText(/cannot show this file/)).toBeInTheDocument();
  expect(within(heic).getByText('In a backup, not checked yet')).toBeInTheDocument();
});

it('pages older photos with the cursor the hub gave', async () => {
  const fetch = mount();
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Show older photos' }));
  expect(await screen.findByRole('button', { name: 'Open OLD.JPG' })).toBeInTheDocument();
  expect(fetch.mock.calls.some(([u]) => String(u).includes('cursor=cur1'))).toBe(true);
  expect(screen.queryByRole('button', { name: 'Show older photos' })).not.toBeInTheDocument();
});

it('says why when Photos is off or the account has no library, and when the library is empty', async () => {
  mount(() => json({ error: 'not_found', message: 'off' }, 404));
  expect(await screen.findByText('Photos is not turned on on this box.')).toBeInTheDocument();
});

it('invites a backup when the library is empty', async () => {
  mount((u) => (u.pathname === '/v1/photos/library' ? json({ items: [], next_cursor: null }) : undefined));
  await waitFor(() => expect(screen.getByText(/No photos yet/)).toBeInTheDocument());
});

// #1232: Photos is in every person's dock and shows their own library (the hub scopes it to the caller).
it.each(['adult-demo', 'teen-demo', 'child-demo'])('shows %s their own library and reads only photo routes', async (who) => {
  const fetch = mount(undefined, who);
  expect(await screen.findByRole('button', { name: 'Open IMG_1.JPG' })).toBeInTheDocument();
  expect(screen.queryByText(/does not have a photo library/)).not.toBeInTheDocument();
  expect(fetch.mock.calls.map(([u]) => new URL(String(u), 'http://hub.test').pathname).every((path) => path.startsWith('/v1/photos/') || path === '/v1/me/spaces')).toBe(true);
});

it('tells a guest plainly that they have no photo library when the hub says so', async () => {
  mount((url) => url.pathname === '/v1/photos/library' ? json({ error: 'permission_denied', message: 'no' }, 403) : undefined, 'guest-demo');
  expect(await screen.findByText(/Your account does not have a photo library/)).toBeInTheDocument();
});

// Synthetic EXIF APP1 envelope: original camera date plus two GPS rationals. No actual photo or location.
const EXIF = 'ffd8ffe100ba45786966000049492a0008000000020069870400010000002600000025880400010000003800000000000000010003900200140000006e00000000000000040001000200020000004e00000002000500030000008200000003000200020000005700000004000500030000009a00000000000000323032363a30353a30322031323a33343a35360001000000010000001e00000001000000000000000100000002000000010000000f000000010000000000000001000000ffd9';
const image = { name: 'Photo.jpg', path: '/Trip/Photo.jpg', type: 'file', mime: 'image/jpeg', size: 192, mtime: '2026-05-02T12:00:00Z' };

it('opens a Files folder as an album, reads image metadata and uses recoverable Files Trash', async () => {
  let trashed = false;
  const fetch = mount((url, init) => {
    if (url.pathname === '/v1/files/roots') return json([{ root: 'home:owner', name: 'My files', path: '/', writable: true }]);
    if (url.pathname === '/v1/files/list') {
      if (url.searchParams.get('path') === '/') return json([{ name: 'Trip', path: '/Trip', type: 'dir' }]);
      return json(trashed ? [] : [image, { ...image, name: 'Script.svg', mime: 'image/svg+xml' }]);
    }
    if (url.pathname === '/v1/files/download') {
      const bytes = Uint8Array.from(EXIF.match(/../g)!, (byte) => Number.parseInt(byte, 16));
      return new Response(bytes, { headers: { 'content-type': 'image/jpeg' } });
    }
    if (url.pathname === '/v1/files/ops' && init?.method === 'POST') {
      trashed = true;
      return json({ id: 'trash-test' });
    }
    return undefined;
  });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'From Files' }));
  await user.click(await screen.findByRole('button', { name: 'Trip' }));
  expect(screen.queryByRole('button', { name: 'Script.svg' })).toBeNull();
  await user.click(await screen.findByRole('button', { name: 'Photo.jpg' }));
  const dialog = await screen.findByRole('dialog', { name: 'Photo.jpg' });
  expect(await within(dialog).findByText('1.50000, -2.25000')).toBeInTheDocument();
  expect(within(dialog).getByText('Camera date')).toBeInTheDocument();
  expect(within(dialog).getByText(new Date(2026, 4, 2, 12, 34, 56).toLocaleString())).toBeInTheDocument();
  await user.click(within(dialog).getByRole('button', { name: 'Move to Trash' }));
  expect(trashed).toBe(false);
  await user.click(within(dialog).getByRole('button', { name: 'Confirm move to Trash' }));
  expect(await screen.findByText(/Photo.jpg moved to Trash/)).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Photo.jpg' })).toBeNull());
  const operation = fetch.mock.calls.find(([url]) => String(url).endsWith('/v1/files/ops'))?.[1];
  expect(JSON.parse(String(operation?.body))).toEqual({ op: 'trash', root: 'home:owner', path: image.path });
});

it('pages granted Albums and offers no Trash action for a read-only File space', async () => {
  const fetch = mount((url) => {
    if (url.pathname === '/v1/files/roots') return json([{ root: 'shared', name: 'Shared photos', path: '/Trip', writable: false }]);
    if (url.pathname === '/v1/files/list') {
      if (url.searchParams.get('cursor') === 'next') return json([image]);
      return new Response('[]', { headers: {
        'content-type': 'application/json', Link: '</v1/files/list?root=shared&path=%2FTrip&cursor=next>; rel="next"',
      } });
    }
    if (url.pathname === '/v1/files/download') return new Response('x', { headers: { 'content-type': 'image/jpeg' } });
    return undefined;
  }, 'teen-demo');
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'From Files' }));
  await user.click(await screen.findByRole('button', { name: 'Next page' }));
  await user.click(await screen.findByRole('button', { name: 'Photo.jpg' }));
  const dialog = await screen.findByRole('dialog', { name: 'Photo.jpg' });
  expect(within(dialog).queryByRole('button', { name: /Trash/ })).toBeNull();
  expect(fetch.mock.calls.some(([url]) => String(url).includes('cursor=next'))).toBe(true);
});

const paths = (fetch: ReturnType<typeof mount>) => fetch.mock.calls.map(([u]) => { const url = new URL(String(u), 'http://hub.test'); return url.pathname + url.search; });

it('draws grid tiles from the box thumbnails and falls back to the original when the box made none', async () => {
  const fetch = mount((url) => {
    if (url.pathname === '/v1/photos/assets/ast_1/thumbnail') return new Response('t', { headers: { 'content-type': 'image/jpeg' } });
    if (url.pathname === '/v1/photos/assets/ast_2/thumbnail') return json({ error: 'conflict', message: 'no' }, 415);
    return undefined;
  });
  await screen.findByRole('button', { name: 'Open IMG_1.JPG' });
  await waitFor(() => expect(paths(fetch)).toContain('/v1/photos/assets/ast_2/content'));
  expect(paths(fetch)).toContain('/v1/photos/assets/ast_1/thumbnail?size=256');
  expect(paths(fetch)).not.toContain('/v1/photos/assets/ast_1/content');
});

it("shows the box's own reading of a photo in the viewer", async () => {
  const fetch = mount((url) => url.pathname === '/v1/photos/assets/ast_1/details'
    ? json({ id: 'ast_1', name: 'IMG_1.JPG', kind: 'image', media: null, exif: { taken_at: '2026-05-02T12:34:56', camera: { make: 'Acme', model: 'Cam 3' }, width: 4000, height: 3000, orientation: 1, gps: { lat: 1.5, lon: -2.25, alt: null } } })
    : undefined);
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Open IMG_1.JPG' }));
  const dialog = await screen.findByRole('dialog', { name: 'IMG_1.JPG' });
  expect(await within(dialog).findByText('Acme Cam 3')).toBeInTheDocument();
  expect(within(dialog).getByText('4000 × 3000')).toBeInTheDocument();
  expect(within(dialog).getByText('1.50000, -2.25000')).toBeInTheDocument();
  expect(paths(fetch)).toContain('/v1/photos/assets/ast_1/details');
});

it("says so when the box cannot read a video's details and shows a video's length when it can", async () => {
  mount((url) => url.pathname === '/v1/photos/assets/ast_1/details'
    ? json({ id: 'ast_1', name: 'IMG_1.JPG', kind: 'video', exif: null, media: { format: 'MPEG-4', duration_s: 75, width: 1920, height: 1080, fps: 30, video_codec: 'AVC', audio_codec: null } })
    : undefined);
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Open IMG_1.JPG' }));
  const dialog = await screen.findByRole('dialog', { name: 'IMG_1.JPG' });
  expect(await within(dialog).findByText('1:15')).toBeInTheDocument();
  expect(within(dialog).getByText('AVC')).toBeInTheDocument();
  expect(within(dialog).getByText('None')).toBeInTheDocument();
});

it('lists the photos that carry a location, follows the cursor, and has honest empty and error states', async () => {
  const pin = (id: string, lat: number) => ({ id, file_name: `${id}.JPG`, taken_at: '2026-05-02T12:00:00Z', lat, lon: 4.5 });
  const fetch = mount((url) => {
    if (url.pathname !== '/v1/photos/pins') return undefined;
    return url.searchParams.get('cursor') === 'p2' ? json([pin('b', 7.25)])
      : json([pin('a', 6.5)], 200, { Link: '</v1/photos/pins?limit=100&cursor=p2>; rel="next"' });
  });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'Places' }));
  const list = await screen.findByRole('list', { name: 'Photos with a location' });
  expect(within(list).getByText(/a\.JPG .* 6\.50000, 4\.50000/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Look further back' }));
  expect(await within(list).findByText(/b\.JPG .* 7\.25000, 4\.50000/)).toBeInTheDocument();
  expect(paths(fetch)).toContain('/v1/photos/pins?limit=100&cursor=p2');
  expect(screen.queryByRole('button', { name: 'Look further back' })).not.toBeInTheDocument();
});

it('says none of your photos carry a location when the box finds none, and why when the sandbox is off', async () => {
  mount((url) => (url.pathname === '/v1/photos/pins' ? json([]) : undefined));
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Places' }));
  expect(await screen.findByText('None of your photos carry a location.')).toBeInTheDocument();
});

it('explains a missing media sandbox on Places', async () => {
  mount((url) => (url.pathname === '/v1/photos/pins' ? json({ error: 'unavailable', message: 'x' }, 503) : undefined));
  await userEvent.setup().click(await screen.findByRole('button', { name: 'Places' }));
  expect(await screen.findByText(/Photo details are not running on this box/)).toBeInTheDocument();
});

it('shows Files album thumbnails and details made on the box', async () => {
  const fetch = mount((url) => {
    if (url.pathname === '/v1/files/roots') return json([{ root: 'home:owner', name: 'My files', path: '/Trip', writable: false }]);
    if (url.pathname === '/v1/files/list') return json([image]);
    if (url.pathname === '/v1/files/thumbnail') return new Response('t', { headers: { 'content-type': 'image/jpeg' } });
    if (url.pathname === '/v1/files/download') return new Response('x', { headers: { 'content-type': 'image/jpeg' } });
    if (url.pathname === '/v1/files/details') return json({ root: 'home:owner', path: image.path, name: image.name, kind: 'image', media: null, exif: { taken_at: null, camera: { model: 'Pocket' }, gps: null } });
    return undefined;
  });
  const user = userEvent.setup();
  await user.click(await screen.findByRole('button', { name: 'From Files' }));
  const open = await screen.findByRole('button', { name: 'Photo.jpg' });
  await waitFor(() => expect(open.querySelector('img.dash-photo-thumb')).not.toBeNull());
  await user.click(open);
  const dialog = await screen.findByRole('dialog', { name: 'Photo.jpg' });
  expect(await within(dialog).findByText('Pocket')).toBeInTheDocument();
  expect(paths(fetch).some((p) => p.startsWith('/v1/files/thumbnail?root=home%3Aowner&path=%2FTrip%2FPhoto.jpg&size=256'))).toBe(true);
});

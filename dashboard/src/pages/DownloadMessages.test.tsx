// SPDX-License-Identifier: Apache-2.0
// WO-98 in the whole app: a line arrives in the Inbox, the message shows, and its button leads to the file or its card.
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../App';
import { MockApi } from '../api/mock';
import type { NotificationItem } from '../api/wiring';
import type { DownloadPlace } from '../files/api';
import { SessionProvider } from '../session';
import { seriousViolations } from '../test/helpers';
import { newSpacesDocument, spacesResponse } from '../test/spacesHub';

const ID = 'dl_aaaaaaaaaaaaaaaaaaaaaaaa';
const OLD = 'dl_000000000000000000000000'; // the line that is in the Inbox when the page loads
const json = (v: unknown, status = 200) => new Response(JSON.stringify(v), { status, headers: { 'content-type': 'application/json' } });
const entry = (name: string) => ({ name, path: `/Downloads/${name}`, type: 'file', size: 12, mtime: '2026-12-25T10:00:00Z', mime: 'application/pdf' });
const base = { id: ID, name: 'report.pdf', display_name: 'report.pdf', size: 2048, sha256: 'x', verdict: 'clean', reason: '', received_at: '2026-12-25T10:00:00Z', person_id: null, root: null, path: null };
const heldAs = (verdict: string, name: string, message: string, more: object = {}): DownloadPlace => ({ ...base, name, display_name: name, state: 'held', verdict, message, reason: 'why', ...more });
const arrived = (who: string): DownloadPlace => ({ ...base, state: 'in_files', message: 'report.pdf is in your Files, under Downloads.', root: `home:${who}`, path: '/Downloads/report.pdf' });

// Both desktops: the one made of Spaces, and the classic one a person can choose in Settings.
let classic = false;

function mount({ who = 'adult-demo', place, route = '/files', held = place && place.state !== 'in_files' ? [place] : [], stat = true, older, listed = ['another.pdf', 'report.pdf'], further }: {
  who?: string; place?: DownloadPlace; route?: string; held?: DownloadPlace[]; stat?: boolean; older?: DownloadPlace; listed?: string[]; further?: string[];
}) {
  const me = who === 'owner-demo' ? 'owner' : 'alex';
  const calls: string[] = [];
  let rows = held;
  vi.stubGlobal('fetch', vi.fn(async (url: string | URL | Request, init?: RequestInit) => {
    const u = new URL(String(url), 'http://hub.test');
    const method = init?.method ?? 'GET';
    calls.push(`${method} ${u.pathname}`);
    if (u.pathname === '/v1/files/roots') return json([{ root: `home:${me}`, kind: 'home', name: 'My files', path: '/', access: 'read-write', writable: true, used_bytes: 1, quota_bytes: null, free_bytes: 5 }]);
    if (u.pathname === '/v1/me/spaces') return spacesResponse(newSpacesDocument({ classic_desktop: classic }));
    if (u.pathname === '/v1/files/list') {
      if (u.searchParams.get('path') !== '/Downloads') return json([]);
      if (u.searchParams.get('cursor') === 'second') return json(further!.map(entry));
      const page = json(listed.map(entry));
      if (further) page.headers.set('Link', '</v1/files/list?cursor=second>; rel="next"');
      return page;
    }
    if (u.pathname === '/v1/files/stat' && stat) return json(u.searchParams.get('path') === '/Downloads' ? { ...entry('x'), name: 'Downloads', path: '/Downloads', type: 'dir', root: `home:${me}` } : { ...entry('report.pdf'), root: `home:${me}` });
    if (u.pathname === '/v1/files/preview') return json({ mime: 'application/pdf', kind: 'pdf', size: 12, inline_safe: false });
    if (u.pathname === '/v1/files/downloads') return json({ items: rows });
    if (method === 'DELETE') { rows = []; return json({ id: ID, state: 'discarded' }); }
    if (u.pathname === `/v1/files/downloads/${ID}` && place) return json(place);
    if (u.pathname === `/v1/files/downloads/${OLD}` && older) return json(older);
    return json({ error: 'not_found', message: 'no such download' }, 404);
  }));
  window.sessionStorage.setItem('onemind.token', who);
  const api = new MockApi(who);
  const old: NotificationItem = { id: 'ntf_old', severity: 'info', topic: 'storage', title: 'Downloaded: old.pdf', body: '', link: `/files/downloads/${OLD}`, source: 'gateway', action_id: null, alert_id: null, created_at: '2026-12-25T09:00:00Z', read_at: null };
  let lines = [old];
  vi.spyOn(api, 'notifications').mockImplementation(async () => lines);
  Object.assign(api, { notificationSummary: undefined });
  let event: ((type: string) => void) | undefined;
  Object.assign(api, { watchEvents: (on: (type: string) => void, signal: AbortSignal) => { event = on; return new Promise<void>((done) => signal.addEventListener('abort', () => done())); } });
  const view = render(<MemoryRouter initialEntries={[route]}><SessionProvider deps={{ mock: false, makeApi: () => api }}><App mock={false} /></SessionProvider></MemoryRouter>);
  const line = async (over: Partial<NotificationItem> = {}) => {
    await waitFor(() => expect(api.notifications).toHaveBeenCalled());
    await waitFor(() => expect(event).toBeDefined());
    lines = [{ ...old, id: `ntf_${lines.length}`, link: `/files/downloads/${ID}`, ...over }, ...lines];
    act(() => event!('notification.created'));
  };
  return { ...view, calls, line };
}
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

/** The folder that Files shows, once its window is there. */
const folder = async () => within(await screen.findByRole('region', { name: 'Folder contents' }));
const preview = () => screen.findByRole('dialog', { name: 'Preview: report.pdf' });

describe.each([['Spaces', false], ['classic', true]])('on the %s desktop', (_desktop, chosen) => {
  beforeEach(() => { classic = chosen; });

  it('"Open" goes to the file', async () => {
    const { line } = mount({ place: arrived('alex') });
    const u = userEvent.setup();
    await folder();
    await line();
    expect(await screen.findByText('report.pdf is in your Files, under Downloads.')).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'Open report.pdf' }));
    expect(await preview()).toBeVisible();
    expect(document.querySelectorAll('[data-window-id]')).toHaveLength(1); // the Files window that was open already
    expect(screen.queryByText('report.pdf is in your Files, under Downloads.')).not.toBeInTheDocument();
  });

  it('"Show" opens the folder with the file marked, in view and focused, by keyboard alone', async () => {
    const into = vi.fn();
    Element.prototype.scrollIntoView = into;
    const { line } = mount({ place: arrived('alex') });
    const u = userEvent.setup();
    await folder();
    await line();
    const open = await screen.findByRole('button', { name: 'Open report.pdf' });
    act(() => open.focus());
    await u.tab();
    expect(screen.getByRole('button', { name: 'Show report.pdf in its folder' })).toHaveFocus();
    await u.keyboard('{Enter}');
    const file = await (await folder()).findByRole('button', { name: 'Open report.pdf' });
    expect(file).toHaveAttribute('aria-pressed', 'true');
    expect((await folder()).getByRole('button', { name: 'Open another.pdf' })).toHaveAttribute('aria-pressed', 'false');
    await waitFor(() => expect(file).toHaveFocus());
    expect(into.mock.contexts).toContain(file.closest('[data-file-path]'));
    expect(screen.queryByRole('dialog', { name: 'Preview: report.pdf' })).not.toBeInTheDocument();
  });

  it('says that a file moved since is no longer there, and offers the Downloads folder', async () => {
    mount({ stat: false, route: '/files?root=home%3Aalex&path=%2FDownloads%2Freport.pdf' });
    expect(await screen.findByText(/This file is no longer there\./)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open the Downloads folder' })).toHaveAttribute('href', '/files?root=home%3Aalex&path=%2FDownloads');
  });

  it.each([
    ['a download that is gone', { ...base, state: 'gone', message: 'This file is no longer there.' } as DownloadPlace],
    ['one the hub refuses or no longer knows', undefined],
  ])('an Inbox line of %s shows no name', async (_what, place) => {
    mount({ place, held: [], route: `/files/downloads/${ID}` });
    expect(await screen.findByText(/This file is no longer there\./)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open the Downloads folder' })).toBeInTheDocument();
    expect(screen.queryByText(/report\.pdf/)).not.toBeInTheDocument();
  });

  it('an Inbox line leads to the file itself', async () => {
    mount({ place: arrived('alex'), route: `/files/downloads/${ID}` });
    expect(await preview()).toBeVisible();
  });

  it('asks again when the next Inbox line is opened after one whose file is gone', async () => {
    mount({ place: { ...base, state: 'gone', message: 'This file is no longer there.' }, held: [], older: { ...arrived('alex'), id: OLD }, route: `/files/downloads/${ID}` });
    const u = userEvent.setup();
    expect(await screen.findByText(/This file is no longer there\./)).toBeInTheDocument();
    await u.click(await screen.findByRole('button', { name: /(^|\. )Notifications/ })); // the bell, or the clock on the Spaces desktop
    await u.click(await screen.findByText('Downloaded: old.pdf'));
    expect(await preview()).toBeVisible();
    expect(screen.queryByText(/This file is no longer there\./)).not.toBeInTheDocument();
  });

  it('"What now?" about a file that has arrived since says so, with a link to the file', async () => {
    mount({ place: arrived('alex'), held: [], route: `/files?download=${ID}` });
    expect(await screen.findByText(/report\.pdf is in your Files, under Downloads\./)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open report.pdf' })).toHaveAttribute('href', '/files?root=home%3Aalex&path=%2FDownloads%2Freport.pdf');
    expect(screen.queryByText(/This file is no longer there\./)).not.toBeInTheDocument();
  });

  it.each([['gone', { ...base, state: 'gone', message: 'This file is no longer there.' } as DownloadPlace], ['refused', undefined]])(
    '"What now?" about a file that is %s says that it is no longer there', async (_what, place) => {
      mount({ place, held: [], route: `/files?download=${ID}` });
      expect(await screen.findByText(/This file is no longer there\./)).toBeInTheDocument();
      expect(screen.getByRole('link', { name: 'Open the Downloads folder' })).toBeInTheDocument();
    });

  it('offers a guest no Downloads folder, because a guest has none', async () => {
    mount({ who: 'guest-demo', held: [], route: `/files/downloads/${ID}` });
    expect(await screen.findByText(/This file is no longer there\./)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Open the Downloads folder' })).not.toBeInTheDocument();
  });

  it('keeps an owner out of another person\'s home: the line of their file only says where it is', async () => {
    const message = 'report.pdf is in their Files, under Downloads.';
    const { calls } = mount({ who: 'owner-demo', place: { ...arrived('alex'), person_id: 'alex', message }, route: `/files/downloads/${ID}` });
    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: 'Download' })).toBeInTheDocument();
    expect(calls).not.toContain('GET /v1/files/stat');
  });

  it('"Show" finds the file too when the first part of the folder\'s list does not reach it', async () => {
    mount({ listed: ['another.pdf', 'more.pdf'], further: ['report.pdf'], route: '/files?root=home%3Aalex&path=%2FDownloads%2Freport.pdf&show=1' });
    const file = await (await folder()).findByRole('button', { name: 'Open report.pdf' });
    expect(file).toHaveAttribute('aria-pressed', 'true');
    await waitFor(() => expect(file).toHaveFocus());
  });

  const SENTENCES: [string, string, string, string][] = [
    ['executable', 'setup.exe', 'setup.exe is a program from the web. OneMind does not run it. It is held.', 'A program from the web'],
    ['archive', 'photos.zip', 'photos.zip is a packed file. OneMind cannot see whether a program is in it. It is held.', 'A packed file'],
    ['infected', 'report.pdf', 'report.pdf carries a virus. It is held.', 'A file with a virus'],
    ['unscanned', 'report.pdf', 'The virus check of report.pdf did not finish. It is held.', 'A file'],
    ['name', 'download-1a2b3c4d', 'The name of this file is not allowed in Files. It is held.', 'A file with a name Files does not allow'],
  ];
  it.each(SENTENCES)('held as %s: the message says why and "What now?" opens the card', async (verdict, name, sentence, kind) => {
    const { line, container } = mount({ place: heldAs(verdict, name, sentence) });
    const u = userEvent.setup();
    await folder();
    await line({ severity: 'warning' });
    expect(await screen.findByText(sentence)).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: `What now? ${name}` }));
    const card = await screen.findByRole('listitem', { name });
    await waitFor(() => expect(card).toHaveFocus());
    expect(card).toHaveTextContent(sentence);
    expect(within(card).getByText(kind)).toBeInTheDocument();
    expect(card).toHaveTextContent('2.0 KB');
    expect(within(card).getByText('An owner can move it to your Files.')).toBeInTheDocument();
    expect(within(card).queryByRole('button', { name: /Ask to release/ })).not.toBeInTheDocument();
    // Nothing here says that a program from the web may be installed or run.
    expect(within(card).getAllByRole('button').map((b) => b.getAttribute('aria-label'))).toEqual([`Delete it: ${name}`, `Keep it held: ${name}`]);
    const market = within(card).queryByRole('link', { name: `Look in the Market for ${name}` });
    if (verdict === 'executable') {
      expect(market).toHaveAttribute('href', '/market?q=setup');
      expect(within(card).getByRole('link', { name: 'Desktop apps' })).toHaveAttribute('href', '/desktop-apps');
    } else expect(market).not.toBeInTheDocument();
    expect(await seriousViolations(container)).toEqual([]);
  });

  it('says that Files is full, in the message and on the card', async () => {
    const full = 'Files is full. report.pdf waits until there is room.';
    const { line } = mount({ place: heldAs('clean', 'report.pdf', full, { state: 'waiting_for_space', reason: 'home:alex would use 10 of its 5 byte quota' }) });
    const u = userEvent.setup();
    await folder();
    await line();
    expect(await screen.findByText(full)).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'What now? report.pdf' }));
    const card = await screen.findByRole('listitem', { name: 'report.pdf' });
    expect(card).toHaveTextContent(full);
    expect(card).not.toHaveTextContent('home:alex');
    expect(card).not.toHaveTextContent('An owner can move it');
  });

  it('shows a hidden mark in a name as a sign, on the message and on the card', async () => {
    const shown = 'report[mark]fdp.exe';
    const sentence = `${shown} is a program from the web. OneMind does not run it. It is held.`;
    const { line, container } = mount({ place: heldAs('executable', 'report\u202efdp.exe', sentence, { display_name: shown }) });
    const u = userEvent.setup();
    await folder();
    await line();
    await u.click(await screen.findByRole('button', { name: `What now? ${shown}` }));
    expect(await screen.findByRole('listitem', { name: shown })).toHaveTextContent(sentence);
    expect(container.innerHTML).not.toContain('\u202e');
  });

  it('gives an owner names instead of ids, and one message for their own file only', async () => {
    const own = heldAs('executable', 'setup.exe', 'setup.exe is a program from the web. OneMind does not run it. It is held.', { person_id: 'owner' });
    const kids = { ...own, id: 'dl_bbbbbbbbbbbbbbbbbbbbbbbb', person_id: 'alex', name: 'game.exe', display_name: 'game.exe', message: 'game.exe is a program from the web. OneMind does not run it. It is held.' };
    const lost = { ...kids, id: 'dl_cccccccccccccccccccccccc', person_id: 'usr_9f2', name: 'x.exe', display_name: 'x.exe', message: 'x.exe is held.' };
    const { line } = mount({ who: 'owner-demo', place: own, held: [own, kids, lost] });
    const u = userEvent.setup();
    await folder();
    await line({ topic: 'security', title: 'Download held: setup.exe', alert_id: 'alrt_1' });
    await u.click(await screen.findByRole('button', { name: 'What now? setup.exe' }));
    const list = await screen.findByRole('list', { name: 'Held downloads' });
    expect(await within(list).findByText('Alex')).toBeInTheDocument();
    expect(within(within(list).getByRole('listitem', { name: 'setup.exe' })).getByText('you')).toBeInTheDocument();
    expect(within(list).getByText('somebody whose name is not known here')).toBeInTheDocument();
    expect(list).not.toHaveTextContent('usr_9f2');
    expect(within(list).getAllByRole('button', { name: /^Ask to release/ })).toHaveLength(3);
    expect(within(list).queryByText('An owner can move it to your Files.')).not.toBeInTheDocument();
  });

  it('"Keep it held" folds the card and "Delete it" asks first, both with the keyboard', async () => {
    const place = heldAs('archive', 'photos.zip', SENTENCES[1]![2]);
    const { calls } = mount({ place, route: `/files?download=${ID}` });
    const u = userEvent.setup();
    const card = await screen.findByRole('listitem', { name: 'photos.zip' });
    await waitFor(() => expect(card).toHaveFocus());
    await u.tab();
    expect(screen.getByRole('button', { name: 'Delete it: photos.zip' })).toHaveFocus();
    await u.tab();
    await u.keyboard('{Enter}'); // Keep it held
    expect(within(card).getByRole('status')).toHaveTextContent('It stays held.');
    expect(within(card).getByRole('button', { name: 'What now? photos.zip' })).toHaveFocus();
    await u.keyboard('{Enter}');
    await u.click(within(card).getByRole('button', { name: 'Delete it: photos.zip' }));
    expect(calls.some((c) => c.startsWith('DELETE'))).toBe(false);
    await u.click(await screen.findByRole('button', { name: 'Delete for good' }));
    await waitFor(() => expect(screen.queryByRole('listitem', { name: 'photos.zip' })).not.toBeInTheDocument());
    expect(calls).toContain(`DELETE /v1/files/downloads/${ID}`);
  });

  it('"Look in the Market" arrives with the program\'s name in the search', async () => {
    mount({ route: '/market?q=vlc' });
    expect(await screen.findByRole('searchbox', { name: /search/i })).toHaveValue('vlc');
  });

  it('lets a guest read the card of their own held file', async () => {
    const sentence = 'report.pdf is held. A guest has no Files of their own. An owner decides about this file.';
    mount({ who: 'guest-demo', place: heldAs('no_home', 'report.pdf', sentence), route: `/files?download=${ID}` });
    const card = await screen.findByRole('listitem', { name: 'report.pdf' });
    expect(card).toHaveTextContent(sentence);
    expect(card).not.toHaveTextContent('An owner can move it to your Files.');
  });
});

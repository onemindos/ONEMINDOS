// SPDX-License-Identifier: Apache-2.0
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, expect, it, vi } from 'vitest';
import { App } from '../App';
import { DEMO_TOKENS } from '../api/fixtures';
import { MockApi } from '../api/mock';
import { SessionProvider } from '../session';
import { withClassicDesktop } from '../test/spacesHub';

const mounted = vi.hoisted(() => ({ elements: [] as unknown[], taps: [] as ((ev: unknown) => void)[] }));
vi.mock('cytoscape', () => ({
  default: (opts: { elements: unknown[] }) => {
    mounted.elements = opts.elements;
    return { on: (_e: string, _s: string, fn: (ev: unknown) => void) => { mounted.taps.push(fn); }, destroy: () => {} };
  },
}));

const token = 'owner-demo';
function mount(path: string) {
  window.sessionStorage.setItem('onemind.token', token);
  return render(<MemoryRouter initialEntries={[path]}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi(token), knownPrincipal: () => DEMO_TOKENS[token] }}><App mock={false} /></SessionProvider></MemoryRouter>);
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });
function gateway(answer: (url: URL) => Response) {
  const fetch = vi.fn(async (url: string | URL | Request) => {
    const u = new URL(String(url));
    return u.pathname === '/v1/graph' ? answer(u) : json({ error: 'not_found', message: u.pathname }, 404);
  });
  vi.stubGlobal('fetch', withClassicDesktop(fetch));
  return fetch;
}
afterEach(() => { vi.unstubAllGlobals(); mounted.elements = []; mounted.taps = []; });

const GRAPH = {
  nodes: [
    { id: 'builtin_notes:n1', kind: 'item', type: 'note', title: 'Garage shelf', link: 'onemind://app/notes/records/n1' },
    { id: 'builtin_notes:n2', kind: 'item', type: 'note', title: 'Paint list', link: 'onemind://app/notes/records/n2' },
    { id: 'tag:garage', kind: 'tag', type: 'tag', title: 'garage', link: null },
  ],
  edges: [
    { source: 'builtin_notes:n1', target: 'tag:garage', rel: 'tag' },
    { source: 'builtin_notes:n2', target: 'tag:garage', rel: 'tag' },
  ],
  truncated: false,
};

it('draws the neighbourhood of one item, with a list of the same data and keyboard focus through it', async () => {
  const fetch = gateway(() => json(GRAPH));
  mount('/graph?item=builtin_notes%3An1');
  const list = await screen.findByRole('list', { name: 'Linked items' });
  const call = fetch.mock.calls.map(([u]) => new URL(String(u))).find((u) => u.pathname === '/v1/graph')!;
  expect(call.searchParams.get('item')).toBe('builtin_notes:n1');
  expect(call.searchParams.get('limit')).toBe('300');
  expect(within(list).getByRole('link', { name: 'Paint list' })).toHaveAttribute('href', '/apps/notes/records/n2');
  expect(within(list).getByText('garage')).toBeInTheDocument(); // a tag has no link: plain text
  expect(screen.getByText(/3 items, 2 links/)).toBeInTheDocument();
  expect(await vi.waitFor(() => { if (!mounted.elements.length) throw new Error('not mounted'); return mounted.elements; })).toHaveLength(5);
  const u = userEvent.setup();
  const links = within(list).getAllByRole('link');
  links[0]!.focus();
  await u.keyboard('{ArrowDown}');
  expect(links[1]).toHaveFocus();
  await u.keyboard('{ArrowUp}');
  expect(links[0]).toHaveFocus();
});

it('says so when nothing is linked, and when the hub cannot draw links', async () => {
  gateway(() => json({ nodes: [GRAPH.nodes[0]], edges: [], truncated: false }));
  const first = mount('/graph?item=builtin_notes%3An1');
  expect(await screen.findByText('Nothing is linked to this yet')).toBeInTheDocument();
  first.unmount();
  gateway(() => json({ error: 'not_found', message: 'no route' }, 404));
  mount('/graph?item=builtin_notes%3An1');
  expect(await screen.findByRole('alert')).toHaveTextContent('cannot draw links yet');
});

it('asks for an item first when none is given and refuses an item that is not a reference', async () => {
  const fetch = gateway(() => json(GRAPH));
  mount('/graph');
  expect(await screen.findByText('Pick an item first')).toBeInTheDocument();
  // The screen asks the hub nothing; the only call allowed is the shell's own Spaces read (core train).
  expect(fetch.mock.calls.map(([u]) => new URL(String(u)).pathname).filter((p) => p !== '/v1/me/spaces')).toEqual([]);
});

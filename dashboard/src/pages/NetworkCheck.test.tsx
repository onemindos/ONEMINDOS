// SPDX-License-Identifier: Apache-2.0
import { afterEach, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { OneMind } from '@onemind/sdk';
import { ConnectionCheck, verdict } from './NetworkCheck';

// What POST /v1/network/check answers (core/tests/test_network_check.py): documentation addresses only.
const hop = (n: number, host: string, loss_pct: number, avg_ms: number | null) => ({ n, host, loss_pct, sent: 10, last_ms: avg_ms, avg_ms, best_ms: avg_ms, worst_ms: avg_ms });
const good = { target: '1.1.1.1', ok: true, problem: null, message: null, dropped: 0, hops: [hop(1, '192.0.2.1', 0, 1.1), hop(2, '???', 100, 0), hop(3, '198.51.100.7', 10, 9.9)] };
const noNet = { target: '1.1.1.1', ok: false, problem: 'no_network', message: 'The box has no network route right now. Check the cable or Wi-Fi, then try again.', dropped: 0, hops: [] };

function client(answer: () => Response) {
  const fetch = vi.fn<typeof globalThis.fetch>(async () => answer());
  vi.stubGlobal('fetch', fetch);
  return { fetch, c: new OneMind({ baseUrl: 'http://hub.test', token: 't', retries: 0 }) };
}
const json = (v: unknown, code = 200) => new Response(JSON.stringify(v), { status: code, headers: { 'content-type': 'application/json' } });
afterEach(() => vi.unstubAllGlobals());

it('runs nothing until the button is pressed, then shows each hop and the loss', async () => {
  const { fetch, c } = client(() => json(good));
  render(<ConnectionCheck client={c} />);
  expect(fetch).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole('button', { name: 'Run the check' }));
  const table = within(await screen.findByRole('table', { name: 'Connection hops' }));
  expect(table.getByText('192.0.2.1')).toBeInTheDocument();
  expect(table.getByText('No answer')).toBeInTheDocument();
  expect(table.getByText('10%')).toBeInTheDocument();
  expect(screen.getByText(/10% of the probes to 1\.1\.1\.1 were lost/)).toBeInTheDocument();
  const [url, init] = fetch.mock.calls[0]!;
  expect(String(url)).toBe('http://hub.test/v1/network/check');
  expect(init?.method).toBe('POST');
});

it('sends the named target', async () => {
  const { fetch, c } = client(() => json(good));
  render(<ConnectionCheck client={c} />);
  await userEvent.type(screen.getByLabelText(/Check to/), ' example.com ');
  await userEvent.click(screen.getByRole('button', { name: 'Run the check' }));
  await screen.findByRole('table', { name: 'Connection hops' });
  expect(JSON.parse(String(fetch.mock.calls[0]![1]?.body))).toEqual({ target: 'example.com' });
});

it('says plainly when the box has no network, with no table', async () => {
  const { c } = client(() => json(noNet));
  render(<ConnectionCheck client={c} />);
  await userEvent.click(screen.getByRole('button', { name: 'Run the check' }));
  expect(await screen.findByText(/no network route right now/)).toBeInTheDocument();
  expect(screen.queryByRole('table')).not.toBeInTheDocument();
});

it('shows a refusal from the gateway instead of nothing', async () => {
  const { c } = client(() => json({ error: 'conflict', reason: 'invalid_target', message: 'the target must be an IP address or a host name' }, 422));
  render(<ConnectionCheck client={c} />);
  await userEvent.click(screen.getByRole('button', { name: 'Run the check' }));
  expect(await screen.findByText(/must be an IP address or a host name/)).toBeInTheDocument();
});

it('verdict names where the connection breaks or that it is clean', () => {
  expect(verdict({ ...good, hops: [hop(1, '192.0.2.1', 0, 1)] } as never)).toMatch(/All probes to 1\.1\.1\.1 came back/);
  expect(verdict({ ...good, hops: [hop(1, '192.0.2.1', 0, 1), hop(2, '???', 100, 0)] } as never)).toMatch(/did not answer/);
});

// SPDX-License-Identifier: Apache-2.0
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { renderApp } from '../test/helpers';
import { spacesResponse } from '../test/spacesHub';

function hub({ accept = true } = {}) {
  let stopped = false;
  let ruleEnabled = true;
  let agentCancelled = false;
  const sent: string[] = [];
  const agent = () => ({ id: 'agent:fixture', budget_per_day: 20, used_24h: 1, pending_approvals: 0, cancelled: agentCancelled });
  const rule = () => ({ id: 'rul_fixture', name: 'Night backup', enabled: ruleEnabled });
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    const path = new URL(String(url), window.location.origin).pathname;
    const method = options?.method ?? 'GET';
    sent.push(`${method} ${path}`);
    if (path === '/v1/me/spaces') return spacesResponse();
    if (path === '/v1/agents/kill-switch') {
      if (method === 'PUT') {
        const requested = JSON.parse(String(options?.body)).on;
        if (accept) stopped = requested;
        return Response.json({ on: requested });
      }
      return Response.json({ on: stopped });
    }
    if (path === '/v1/agents') return Response.json([agent()]);
    if (path === '/v1/agents/agent%3Afixture/cancel') { agentCancelled = true; return Response.json(agent()); }
    if (path === '/v1/agents/agent%3Afixture') return Response.json(agent());
    if (path === '/v1/automation/rules') return Response.json([rule()]);
    if (path === '/v1/automation/rules/rul_fixture/disable') { ruleEnabled = false; return Response.json(rule()); }
    if (path === '/v1/automation/rules/rul_fixture') return Response.json(rule());
    if (path === '/v1/sites') return Response.json([{ id: 'lab', name: 'Lab', anchors: [] }]);
    if (path === '/v1/machines') return Response.json([{ name: 'test-guest' }]);
    if (path === '/v1/auth/sessions' || path === '/v1/tokens') return Response.json([]);
    if (path === '/v1/network') return Response.json({ available: true, interfaces: [{ name: 'eth-test' }] });
    return Response.json({ error: 'not_found', message: 'Not in test fixture' }, { status: 404 });
  }));
  return sent;
}

afterEach(() => vi.unstubAllGlobals());

async function openStop(user: ReturnType<typeof userEvent.setup>, token = 'owner-demo') {
  renderApp({ token, mock: false, knownRole: false, route: '/settings/desktop' });
  await user.click(await screen.findByRole('link', { name: 'Open Stop' }));
  return within(await screen.findByRole('region', { name: 'Stop' }));
}

async function openStopSheet(user: ReturnType<typeof userEvent.setup>, token = 'owner-demo') {
  renderApp({ token, mock: false, knownRole: false, route: '/settings/desktop' });
  const header = within(await screen.findByRole('banner'));
  const trigger = await header.findByRole('button', { name: 'STOP' });
  await user.click(trigger);
  return { trigger, dialog: await screen.findByRole('dialog', { name: 'Stop' }) };
}

async function confirm(user: ReturnType<typeof userEvent.setup>, accessibleName: string) {
  const dialog = await screen.findByRole('alertdialog');
  await user.click(within(dialog).getByRole('button', { name: accessibleName }));
}

it('reviews and resumes in place and returns focus through nested confirmations', async () => {
  const user = userEvent.setup();
  const sent = hub();
  const { trigger, dialog } = await openStopSheet(user);
  const settings = await screen.findByRole('button', { name: 'Close Settings' });
  const panel = within(dialog);
  expect(dialog).toHaveAccessibleDescription(/certified hardware emergency stops/);
  const close = panel.getByRole('button', { name: 'Close', exact: true });
  expect(close).toHaveFocus();
  const all = await panel.findByRole('button', { name: 'Stop AI agent requests' });
  await waitFor(() => expect(all).toBeEnabled());
  expect(panel.queryByRole('combobox', { name: 'Duration' })).not.toBeInTheDocument();
  expect(panel.queryByRole('combobox', { name: 'Hold for' })).not.toBeInTheDocument();
  expect(panel.getByText('Hub state unconfirmed for scoped Stops.')).toBeVisible();
  await user.click(all);
  const confirmation = within(await screen.findByRole('alertdialog', { name: 'Stop AI agent requests?' }));
  expect(dialog).toHaveAttribute('inert');
  await user.keyboard('{Shift>}{Tab}{/Shift}');
  expect(confirmation.getByRole('button', { name: 'Stop AI agent requests' })).toHaveFocus();
  await user.keyboard('{Escape}');
  expect(dialog).not.toHaveAttribute('inert');
  expect(all).toHaveFocus();
  await user.click(all);
  expect(sent).not.toContain('PUT /v1/agents/kill-switch');
  await confirm(user, 'Stop AI agent requests');
  expect(await panel.findByText('AI agent requests blocked · confirmed')).toBeVisible();
  await user.keyboard('{Escape}');
  expect(trigger).toHaveFocus();
  expect(settings).toBeInTheDocument();
  const notice = within(await screen.findByRole('complementary', { name: 'Stop status' }));
  expect(notice.getByRole('status')).toHaveTextContent('Confirmed: AI agent requests blocked');
  expect(notice.getByRole('button', { name: 'Resume AI agents' })).toBeEnabled();
  await user.click(notice.getByRole('button', { name: 'Review' }));
  const review = within(await screen.findByRole('dialog', { name: 'Stop' }));
  await user.click(await review.findByRole('button', { name: 'Resume AI agents' }));
  await confirm(user, 'Resume AI agents');
  expect(await review.findByText('AI agent requests available · confirmed')).toBeVisible();
  await waitFor(() => expect(screen.queryByRole('complementary', { name: 'Stop status' })).not.toBeInTheDocument());
  await user.keyboard('{Escape}');
  expect(trigger).toHaveFocus();
  expect(settings).toBeInTheDocument();
  expect(sent.filter(call => call === 'PUT /v1/agents/kill-switch')).toHaveLength(2);
});

it('does not show a stopped state when hub readback contradicts the write', async () => {
  const user = userEvent.setup();
  hub({ accept: false });
  const { dialog } = await openStopSheet(user);
  const panel = within(dialog);
  const all = await panel.findByRole('button', { name: 'Stop AI agent requests' });
  await waitFor(() => expect(all).toBeEnabled());
  await user.click(all);
  await confirm(user, 'Stop AI agent requests');
  expect(await panel.findByRole('alert')).toHaveTextContent('Stop change unconfirmed');
  expect(panel.queryByText('AI agent requests blocked · confirmed')).not.toBeInTheDocument();
  await user.keyboard('{Escape}');
  const notice = await screen.findByRole('complementary', { name: 'Stop status' });
  expect(notice).toHaveTextContent('A Stop state is unconfirmed');
  expect(notice).not.toHaveAttribute('data-confirmed');
});

it('filters verified items and confirms supported per-item controls', async () => {
  const user = userEvent.setup();
  const sent = hub();
  const panel = await openStop(user);
  const groups = panel.getByRole('combobox', { name: 'Group' });
  const places = panel.getByRole('combobox', { name: 'Place' });
  await panel.findByRole('option', { name: 'Lab' });
  await user.selectOptions(places, 'Lab');
  expect(panel.getByText(/No Stop items have a confirmed association/)).toBeVisible();
  expect(panel.queryByText('Night backup')).not.toBeInTheDocument();
  await user.selectOptions(places, 'All places');
  const legacy = panel.getByRole('checkbox', { name: 'Started by Legacy' });
  await user.click(legacy);
  expect(panel.getByText('No items are confirmed as started by Legacy.')).toBeVisible();
  await user.click(legacy);
  await user.selectOptions(groups, 'Machines');
  expect(panel.getByText('test-guest')).toBeVisible();
  expect(panel.getByText('Stop not available yet')).toBeVisible();
  await user.selectOptions(groups, 'Automations');
  await user.click(await panel.findByRole('button', { name: 'Pause Night backup' }));
  await confirm(user, 'Pause Night backup');
  expect(await panel.findByText('Paused · confirmed')).toBeVisible();
  expect(sent).toContain('GET /v1/automation/rules/rul_fixture');
  await user.selectOptions(groups, 'AI agents');
  await user.click(await panel.findByRole('button', { name: 'Cancel agent:fixture' }));
  const dialog = await screen.findByRole('alertdialog');
  expect(dialog).toHaveTextContent('revokes the agent’s credentials');
  await confirm(user, 'Cancel agent:fixture');
  expect(await panel.findByText('Cancelled · confirmed')).toBeVisible();
  expect(sent).toContain('GET /v1/agents/agent%3Afixture');
});

it('shows readback but offers no stop or resume commands to a non-owner', async () => {
  const user = userEvent.setup();
  const sent = hub();
  const { dialog } = await openStopSheet(user, 'adult-demo');
  const panel = within(dialog);
  expect(await panel.findByText('AI agent requests available · confirmed')).toBeVisible();
  expect(panel.queryByRole('button', { name: 'Stop AI agent requests' })).not.toBeInTheDocument();
  // The Overview on the Spaces desktop reads agents for its own count; the Stop panel must not list
  // them, nor read the automation rules, for someone who is not the owner.
  expect(panel.queryByText('agent:fixture')).not.toBeInTheDocument();
  expect(panel.queryByRole('button', { name: /^Cancel agent/ })).not.toBeInTheDocument();
  expect(sent).not.toContain('GET /v1/automation/rules');
});

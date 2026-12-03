// SPDX-License-Identifier: Apache-2.0
import type { Action, AlertRecord, NodeRecord, OsUpdateStatus, StatusView } from '../api/types';
import {
  activitySummary, approvalsSummary, backupsSummary, filesSummary, healthSummary, inboxSummary, nodesSummary, sitesSummary, updatesSummary,
} from './summaries';

const NOW = Date.parse('2026-12-02T12:00:00Z');

it('never shows an unread source as ok', () => {
  expect(healthSummary(undefined).tone).toBe('neutral');
  const status = { state: 'attention', alerts: { state: 'ok' }, backups: { state: 'unknown' } } as unknown as StatusView;
  const s = healthSummary(status);
  expect(s.tone).toBe('warn');
  expect(s.detail).toMatch(/source/);
});

it('counts approvals from the box, and says so when it cannot', () => {
  expect(approvalsSummary(undefined, 0).headline).toBe('Unavailable');
  expect(approvalsSummary([] as Action[], 0)).toMatchObject({ headline: '0 awaiting a decision', tone: 'ok' });
  expect(approvalsSummary([] as Action[], 3)).toMatchObject({ headline: '3 awaiting a decision', tone: 'warn' });
});

it('counts open alerts and unread notices', () => {
  const alerts = [{ state: 'open' }, { state: 'resolved' }] as AlertRecord[];
  expect(inboxSummary(2, alerts)).toMatchObject({ headline: '1 open alert', detail: '2 unread notices', tone: 'warn' });
  expect(inboxSummary(0, [])).toMatchObject({ headline: 'No open alerts', tone: 'ok' });
  expect(inboxSummary(1, undefined).headline).toBe('1 unread notice');
});

it('has honest empty states with the next step', () => {
  expect(nodesSummary([])).toMatchObject({ headline: 'No machines yet' });
  expect(nodesSummary(undefined).headline).toBe('Unavailable');
  expect(nodesSummary([{ status: 'online' }, { status: 'offline' }] as NodeRecord[])).toMatchObject({ headline: '1 of 2 online', tone: 'warn' });
  expect(sitesSummary([])).toMatchObject({ headline: 'No sites yet' });
  expect(filesSummary([])).toMatchObject({ headline: 'No places yet' });
  expect(activitySummary([])).toMatchObject({ headline: 'Nothing yet' });
});

it('reads backups from real timestamps', () => {
  expect(backupsSummary({ health: 'not_configured' }, NOW)).toMatchObject({ headline: 'Not set up', tone: 'warn' });
  expect(backupsSummary({ health: 'ok', last_success_at: '2026-12-02T09:00:00Z' }, NOW)).toMatchObject({ headline: 'Backed up', detail: 'Last good copy 3h ago', tone: 'ok' });
  expect(backupsSummary({ health: 'failing' }, NOW)).toMatchObject({ tone: 'bad', detail: 'No successful copy yet' });
});

it('counts only machines whose available version differs', () => {
  const u = { nodes: [
    { current_version: '1', available_version: '2' }, { current_version: '2', available_version: '2' }, { current_version: '2', available_version: null },
  ] } as unknown as OsUpdateStatus;
  expect(updatesSummary(u)).toMatchObject({ headline: '1 update waiting', tone: 'warn' });
  expect(updatesSummary({ nodes: [] } as unknown as OsUpdateStatus).headline).toBe('No machines reporting');
});

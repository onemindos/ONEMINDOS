// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import { NodeBackupDetails } from './AppNodeBackup';

const base = { app_id: 'immich', registered_at: null, last_job_sent_at: null, last_run_at: null, last_result: null, reason: null };

it('says a hub app is covered by the hub and invents no machine facts', () => {
  render(<NodeBackupDetails card={{ ...base, where: 'hub', node_id: null, hostname: null, machine: null, state: 'hub', reason: 'This app runs on the hub, so the hub’s own backup covers it.' }} />);
  expect(screen.getByText('Backed up from the hub')).toBeVisible();
  expect(screen.queryByText('Machine')).toBeNull();
  expect(screen.getByRole('status')).toHaveTextContent('hub’s own backup covers it');
});

it('shows the worker machine, what it reported and when the hub last asked it', () => {
  render(<NodeBackupDetails card={{ ...base, where: 'machine', node_id: 'pi5', hostname: 'Pi-Garage', machine: 'online', state: 'ok',
    last_run_at: '2026-12-02T10:00:00Z', last_result: 'succeeded', last_job_sent_at: '2026-12-02T09:59:00Z' }} />);
  expect(screen.getByText('Backed up')).toBeVisible();
  expect(screen.getByText('Pi-Garage')).toBeVisible();
  expect(screen.getByText('2026-12-02T10:00:00Z')).toBeVisible();
  expect(screen.getByText('2026-12-02T09:59:00Z')).toBeVisible();
});

it('is honest when the machine reports nothing', () => {
  render(<NodeBackupDetails card={{ ...base, where: 'machine', node_id: 'pi5', hostname: null, machine: 'online', state: 'no_agent',
    reason: 'Machine pi5 reports no backup agent, so nothing is backed up yet.' }} />);
  expect(screen.getByText('Nothing backed up yet')).toBeVisible();
  expect(screen.getAllByText('Not reported').length).toBe(2);
  expect(screen.getByText('Not yet')).toBeVisible();
});

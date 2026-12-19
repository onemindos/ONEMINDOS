// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { Onboarding, PlanLine } from './Onboarding';
import { emptyDraft, type StarterApp } from './firstRun';

it('asks for each app plan once, even when the parent re-renders with a new function every time', async () => {
  const calls: string[] = [];
  // A fresh closure on every render is exactly what the first-run page used to hand down (187 requests in 54 s).
  const make = () => vi.fn(async (id: string) => { calls.push(id); return `Install ${id}`; });
  const { rerender } = render(<PlanLine appId="grafana" name="Grafana" previewPlan={make()} />);
  expect(await screen.findByText(/Install grafana/)).toBeInTheDocument();
  for (let i = 0; i < 6; i++) rerender(<PlanLine appId="grafana" name="Grafana" previewPlan={make()} />);
  await Promise.resolve();
  expect(calls).toEqual(['grafana']);
});

it('asks again when the app itself changes', async () => {
  const preview = vi.fn(async (id: string) => `Install ${id}`);
  const { rerender } = render(<PlanLine appId="grafana" name="Grafana" previewPlan={preview} />);
  await screen.findByText(/Install grafana/);
  rerender(<PlanLine appId="bentopdf" name="BentoPDF" previewPlan={preview} />);
  await screen.findByText(/Install bentopdf/);
  expect(preview).toHaveBeenCalledTimes(2);
});

it('waits for every selected plan before finishing, including a refused plan', async () => {
  const apps: StarterApp[] = [
    { id: 'grafana', name: 'Grafana', tagline: '', category: 'monitoring', deployClass: 'market-verified', minMemoryMb: 0 },
    { id: 'bentopdf', name: 'BentoPDF', tagline: '', category: 'files', deployClass: 'market-verified', minMemoryMb: 0 },
  ];
  let resolveGrafana!: (plan: string) => void;
  let rejectBentoPdf!: (error: Error) => void;
  const grafana = new Promise<string>((resolve) => { resolveGrafana = resolve; });
  const bentopdf = new Promise<string>((_resolve, reject) => { rejectBentoPdf = reject; });
  const preview = vi.fn((id: string) => id === 'grafana' ? grafana : bentopdf);
  const onFinish = vi.fn();
  const user = userEvent.setup();
  render(<Onboarding apps={apps} ownerConfigured initialStep="done"
    initial={{ ...emptyDraft('UTC'), boxName: 'home-hub', starterApps: apps.map((app) => app.id) }}
    previewPlan={preview} finishLabel="Open my map" onFinish={onFinish} />);

  const finish = screen.getByRole('button', { name: 'Open my map' });
  expect(finish).toBeDisabled();
  fireEvent.submit(finish.closest('form')!);
  expect(onFinish).not.toHaveBeenCalled();
  await act(async () => { resolveGrafana('Install Grafana'); });
  expect(screen.getByText(/Install Grafana/)).toBeVisible();
  expect(finish).toBeDisabled();
  await act(async () => { rejectBentoPdf(new Error('Plan unavailable')); });
  expect(screen.getByText(/no plan \(Plan unavailable\)/)).toBeVisible();
  expect(finish).toBeEnabled();
  await user.click(finish);
  expect(onFinish).toHaveBeenCalledExactlyOnceWith(expect.anything(), [
    expect.objectContaining({ params: { app_id: 'grafana' } }),
  ]);
});

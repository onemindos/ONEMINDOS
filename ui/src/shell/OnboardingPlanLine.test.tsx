// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { PlanLine } from './Onboarding';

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

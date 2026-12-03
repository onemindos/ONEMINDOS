// SPDX-License-Identifier: Apache-2.0
import { render, screen, cleanup } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

const call = vi.fn();
let role = 'owner';
vi.mock('../../session', () => ({ useSignedIn: () => ({ token: 'tok', mock: false, account: { role }, principal: undefined }) }));
vi.mock('../../lib/gateway', () => ({ useGateway: () => ({ call }), viaSdk: (f: () => unknown) => f() }));

import { MenuBarWeather, clearMenuWeatherCache } from './MenuBarWeather';

const view = (over: object = {}) => ({ sensor_configured: true, forecast_configured: false, forecast: null,
  observation: { temp_c: 12.4, observed_at: '2026-12-02T10:00:00Z' }, ...over });
beforeEach(() => { call.mockReset(); clearMenuWeatherCache(); role = 'owner'; });
afterEach(cleanup);

it('shows a real reading and reads once across remounts', async () => {
  call.mockResolvedValue(view());
  const first = render(<MenuBarWeather />);
  expect(await screen.findByLabelText(/Weather, 12 degrees/)).toBeInTheDocument();
  first.unmount();
  render(<MenuBarWeather />);
  expect(await screen.findByLabelText(/Weather, 12 degrees/)).toBeInTheDocument();
  expect(call).toHaveBeenCalledTimes(1);
});

it('draws nothing when weather is not set up or the read fails', async () => {
  call.mockResolvedValue(view({ sensor_configured: false, observation: null }));
  const { container } = render(<MenuBarWeather />);
  await vi.waitFor(() => expect(call).toHaveBeenCalled());
  expect(container).toBeEmptyDOMElement();
});

it('sends no request for a teen', () => {
  role = 'teen';
  const { container } = render(<MenuBarWeather />);
  expect(call).not.toHaveBeenCalled();
  expect(container).toBeEmptyDOMElement();
});

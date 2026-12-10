// SPDX-License-Identifier: Apache-2.0
import { useContext, useState } from 'react';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it, vi } from 'vitest';
import { clearMenuWeatherCache } from '../apps/weather/MenuBarWeather';
import { QuickExtraContext } from './quick/quickExtra';
import { PreviewMenuBar } from './PreviewMenuBar';

const now = Date.parse('2026-12-10T11:00:00Z');
const api = { meshView: vi.fn(), ups: vi.fn() };
const gateway = { call: vi.fn() };
const signOut = vi.fn();
vi.mock('../session', () => ({
  useSignedIn: () => ({ api, token: 'test-session', account: { role: 'owner' } }),
  useSession: () => ({ signOut }),
}));
vi.mock('../data/hub', () => ({ useHub: () => ({ freshness: 'live', now }) }));
vi.mock('../lib/gateway', () => ({ useGateway: () => gateway, viaSdk: (call: () => unknown) => call() }));

function ControlCentre() {
  const [open, setOpen] = useState(false);
  const extra = useContext(QuickExtraContext);
  return <><button onClick={() => setOpen(!open)}>Control centre</button>{open && extra}</>;
}

const bar = (weatherInstalled = true) => <PreviewMenuBar workspace={0} onSwitchWorkspace={() => {}}
  clock={null} controlCentre={<ControlCentre />} notifications={null} account={null}
  onSearch={() => {}} onAsk={() => {}} onVoice={() => {}} weatherInstalled={weatherInstalled} />;

function reading(hoursAgo: number) {
  gateway.call.mockResolvedValue({
    sensor_configured: true, forecast_configured: false, forecast: null,
    observation: { temp_c: 12.4, observed_at: new Date(now - hoursAgo * 3600_000).toISOString() },
  });
}

beforeEach(() => {
  vi.resetAllMocks();
  clearMenuWeatherCache();
});

it('shows current box status and preserves a UPS charge of zero without duplicate reads', async () => {
  reading(0);
  api.ups.mockResolvedValue({ present: true, state: 'low_battery', battery_percent: 0 });
  api.meshView.mockResolvedValue({ control: { state: 'up' } });
  render(bar());
  const place = within(screen.getByRole('group', { name: 'Your place' }));
  expect(await place.findByRole('img', { name: 'Outdoor sensor: 12 °C · just now' })).toBeVisible();
  expect(place.getByRole('img', { name: 'Mesh controller reachable' })).toBeVisible();
  expect(place.getByRole('img', { name: 'Battery low, 0%' })).toBeVisible();
  expect(place.getByText('Hub responding')).toBeVisible();

  await userEvent.click(screen.getByRole('button', { name: 'Control centre' }));
  const details = within(screen.getByRole('list', { name: 'Box status' }));
  expect(details.getByText('Battery low, 0%')).toBeVisible();
  expect(gateway.call).toHaveBeenCalledExactlyOnceWith({ method: 'GET', path: '/v1/weather' });
  expect(api.meshView).toHaveBeenCalledTimes(1);
  expect(api.ups).toHaveBeenCalledTimes(1);
});

it('puts stale weather and missing UPS details in Control Centre and identifies an unreachable mesh controller', async () => {
  reading(2);
  api.ups.mockRejectedValue(new Error('UPS read failed'));
  api.meshView.mockResolvedValue({ control: { state: 'down' } });
  render(bar());
  const place = within(screen.getByRole('group', { name: 'Your place' }));
  expect(await place.findByRole('img', { name: 'Mesh controller unreachable' })).toBeVisible();
  expect(place.queryByText('12 °C')).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', { name: 'Control centre' }));
  const details = within(screen.getByRole('list', { name: 'Box status' }));
  expect(await details.findByText('Outdoor sensor: 12 °C · stale, 2 h ago')).toBeVisible();
  expect(details.getByText('UPS status unavailable')).toBeVisible();
});

it('does not fetch weather when the app is absent and distinguishes unavailable mesh from mesh off', async () => {
  api.ups.mockResolvedValue({ present: false, state: 'none' });
  api.meshView.mockRejectedValue(new Error('Mesh read failed'));
  render(bar(false));
  await userEvent.click(screen.getByRole('button', { name: 'Control centre' }));
  const details = within(screen.getByRole('list', { name: 'Box status' }));
  expect(await details.findByText('Mesh status unavailable')).toBeVisible();
  expect(details.getByText('No UPS')).toBeVisible();
  expect(details.getByText('Outdoor weather unavailable')).toBeVisible();
  expect(gateway.call).not.toHaveBeenCalled();
});

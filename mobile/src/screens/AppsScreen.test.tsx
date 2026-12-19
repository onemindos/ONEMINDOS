// SPDX-License-Identifier: Apache-2.0
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import type { BuiltinApp } from '../api/client';
import { useHubData } from '../data';
import { setThemeChoice } from '../ui/theme';
import { tokens } from '../ui/tokens.generated';
import { AppsScreen } from './AppsScreen';

const mockNavigate = jest.fn();
jest.mock('@react-navigation/native', () => ({ useNavigation: () => ({ navigate: mockNavigate }) }));
jest.mock('../session', () => ({ useSignedIn: () => ({ principal: { role: 'owner' }, connection: { mode: 'live', hubUrl: 'https://hub.example' } }) }));
jest.mock('../data', () => ({ useHubData: jest.fn() }));

const entry = (id: string, name: string, over: Partial<BuiltinApp> = {}): BuiltinApp => ({
  id, name, description: null, icon: 'NotePencil', color: '#6D55C0', route: `/apps/${id}`, panels: [], cli_group: id, state: 'records',
  kinds: [], roles: ['owner'], mcp_tools: [], nats_subjects: [], ...over,
} as BuiltinApp);
const registry = [
  entry('notes', 'Notes', { description: 'Write things down' }),
  entry('calendar', 'Calendar', { icon: 'CalendarDots' }),
  entry('photos', 'Photos', { state: 'existing' }),
  entry('backups', 'Backups', { state: 'existing' }),
  entry('approvals', 'Approvals', { state: 'existing' }),
  entry('terminal', 'Terminal', { state: 'unavailable' }),
  entry('market', 'Market', { state: 'existing' }),
];
const kuma = { id: 'kuma', name: 'Uptime Kuma', version: '1', description: 'Watches things', installed: true, status: 'running', web_port: 3001, license: 'MIT', tier: 'verified' };
const avail = { ...kuma, id: 'jelly', name: 'Jellyfin', installed: false, status: 'not_installed' };

function hub(over: Record<string, unknown> = {}) {
  jest.mocked(useHubData).mockReturnValue({ loading: false, builtinApps: registry, apps: [kuma, avail], pendingCount: 0, ...over } as unknown as ReturnType<typeof useHubData>);
}
beforeEach(() => mockNavigate.mockClear());

it('shows the box registry as an icon grid in groups, with Market apart', async () => {
  hub();
  await render(<AppsScreen />);
  expect(screen.getByText('Daily (2)')).toBeTruthy();
  expect(screen.getByText('Media (1)')).toBeTruthy();
  expect(screen.getByText('Your box (2)')).toBeTruthy();
  expect(screen.getByText('Tools (1)')).toBeTruthy();
  expect(screen.getByTestId('builtin-app-notes')).toBeTruthy();
  // Market is its own screen, not a tile; the catalog's not-yet-installed apps are not on the launcher.
  expect(screen.queryByTestId('builtin-app-market')).toBeNull();
  expect(screen.queryByText('Jellyfin')).toBeNull();
  // Installed Market apps sit in their own section.
  expect(screen.getByText('From Market (1)')).toBeTruthy();
  expect(screen.getByTestId('open-kuma')).toBeTruthy();
  await fireEvent.press(screen.getByTestId('open-market'));
  expect(mockNavigate).toHaveBeenCalledWith('Market');
});

it('opens an app through the same launcher rules as before', async () => {
  hub();
  await render(<AppsScreen />);
  await fireEvent.press(screen.getByRole('button', { name: 'Backups' }));
  expect(mockNavigate).toHaveBeenCalledWith('Backups');
  await fireEvent.press(screen.getByRole('button', { name: 'Notes' }));
  expect(mockNavigate).toHaveBeenLastCalledWith('BuiltinApp', { id: 'notes' });
});

it('filters by group chip', async () => {
  hub();
  await render(<AppsScreen />);
  await fireEvent.press(screen.getByRole('button', { name: 'Media' }));
  expect(screen.getByTestId('builtin-app-photos')).toBeTruthy();
  expect(screen.queryByTestId('builtin-app-notes')).toBeNull();
  expect(screen.queryByText('From Market (1)')).toBeNull();
  expect(screen.getByRole('button', { name: 'Media' }).props.accessibilityState.selected).toBe(true);
});

it.each(['light', 'dark'] as const)('keeps the selected category label readable in %s mode', async (mode) => {
  hub();
  setThemeChoice(mode);
  try {
    await render(<AppsScreen />);
    await fireEvent.press(screen.getByRole('button', { name: 'Media' }));
    const palette = tokens[mode];
    const selected = screen.getByRole('button', { name: 'Media', selected: true });
    expect(selected).toHaveStyle({ backgroundColor: palette['accent-soft'], borderColor: palette.accent });
    expect(screen.getByText('Media')).toHaveStyle({ color: palette.text });
  } finally {
    await act(() => setThemeChoice('system'));
  }
});

it('searches across the launcher and installed Market apps, and says so when nothing matches', async () => {
  hub();
  await render(<AppsScreen />);
  const box = screen.getByLabelText('Search apps');
  await fireEvent.changeText(box, 'write');
  expect(screen.getByTestId('builtin-app-notes')).toBeTruthy();
  expect(screen.queryByTestId('builtin-app-photos')).toBeNull();
  await fireEvent.changeText(box, 'kuma');
  expect(screen.getByTestId('open-kuma')).toBeTruthy();
  expect(screen.queryByTestId('builtin-app-notes')).toBeNull();
  await fireEvent.changeText(box, 'zzzz');
  expect(screen.getByText('No app matches "zzzz".')).toBeTruthy();
});

it('tags an unavailable app, waiting approvals and a backup that is not set up', async () => {
  hub({
    pendingCount: 2,
    status: { state: 'attention', backups: { state: 'attention', summary: 'backups are not set up', observed_at: 'x' } },
  });
  await render(<AppsScreen />);
  expect(screen.getByText('Unavailable')).toBeTruthy();
  expect(screen.getByText('2')).toBeTruthy();
  expect(screen.getByText('Set up')).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Backups' }).props.accessibilityHint).toMatch(/needs set-up/);
});

it('is honest when the box lists no apps or could not be read', async () => {
  hub({ builtinApps: [], apps: [] });
  const view = await render(<AppsScreen />);
  expect(screen.getByText('No apps in this group on your box.')).toBeTruthy();
  view.unmount();
  hub({ builtinApps: undefined, builtinAppsFailed: true });
  await render(<AppsScreen />);
  expect(screen.getByText(/Could not load built-in apps/)).toBeTruthy();
});

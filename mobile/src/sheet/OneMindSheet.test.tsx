// SPDX-License-Identifier: Apache-2.0
// The OneMind sheet, opened by the disc, on a signed-in app with a fake gateway. Real routes, honest empty states.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react-native';
import { AppRoot } from '../../App';
import { Features, OP, type BuiltinApp } from '../api/client';
import { makeActions } from '../api/fixtures';
import type { Action, Me } from '../api/types';
import { resetDiscBus, getDiscBus } from '../disc/discBus';
import type { Connection } from '../storage';
import { v0Api } from '../test/fakes';

// eslint-disable-next-line @typescript-eslint/no-require-imports
jest.mock('react-native-safe-area-context', () => require('react-native-safe-area-context/jest/mock').default);
jest.mock('expo-sharing', () => ({ getSharedPayloads: () => [], getResolvedSharedPayloadsAsync: async () => [], clearSharedPayloads: jest.fn() }));

const box: Connection = { mode: 'live', hubUrl: 'https://hub.example', token: 'test' };
const me = (role: Me['principal']['role']): Me => ({
  principal: { id: role, kind: 'person', role }, token: { id: 't', scopes: ['*'], expires_at: null }, session: null, passkeys: 0, capabilities: ['can_approve', 'can_request'],
});
const builtin = (id: string, name: string): BuiltinApp => ({
  id, name, state: 'records', color: '#12ab34', icon: 'circle', route: `/apps/${id}`, description: null, panels: [],
  mcp_tools: [], cli_group: id, nats_subjects: [], kinds: [], roles: ['owner'], moments: [],
});
const agentRun = (state: Action['state']): Action => ({ ...makeActions(Date.now())[0]!, id: 'run1', state, requested_by: { id: 'helper', kind: 'agent' }, created_at: new Date(Date.now() - 90_000).toISOString() });

async function openSheet(over: Parameters<typeof v0Api>[0] = {}, ops: string[] = [], role: Me['principal']['role'] = 'owner') {
  const api = v0Api({ features: async () => new Features(ops, 'openapi'), me: async () => me(role), ...over });
  await render(<AppRoot deps={{ load: async () => box, save: async () => undefined, clear: async () => undefined, makeApi: () => api }} />);
  await fireEvent.press(await screen.findByTestId('tab-ask'));
  return screen.findByTestId('onemind-sheet');
}

afterEach(() => {
  jest.restoreAllMocks();
  resetDiscBus();
});

describe('the OneMind sheet', () => {
  it('opens from the disc and closes with a second tap or Close', async () => {
    await openSheet({ actions: async () => [] });
    expect(getDiscBus().sheetOpen).toBe(true);
    await fireEvent.press(screen.getByTestId('sheet-close'));
    expect(getDiscBus().sheetOpen).toBe(false);
    await fireEvent.press(screen.getByTestId('tab-ask'));
    expect(getDiscBus().sheetOpen).toBe(true);
    await fireEvent.press(screen.getByTestId('tab-ask'));
    expect(getDiscBus().sheetOpen).toBe(false);
  });

  it('hides every layer that has nothing real: an empty box shows the Ask box and quick actions only', async () => {
    await openSheet({ actions: async () => [] });
    expect(screen.getByTestId('sheet-ask-input')).toBeTruthy();
    for (const gone of ['sheet-now', 'sheet-needs', 'sheet-ai', 'sheet-continue', 'sheet-moments', 'sheet-places']) expect(screen.queryByTestId(gone)).toBeNull();
  });

  it('shows what needs you with Review only: nothing in the sheet can approve or deny', async () => {
    const sheet = await openSheet({});
    const needs = await within(sheet).findByTestId('sheet-needs');
    expect(within(needs).getByText('What needs you')).toBeTruthy();
    expect(within(needs).getByTestId('sheet-review-act-0001')).toBeTruthy();
    expect(within(sheet).queryByRole('button', { name: /approve|deny|allow/i })).toBeNull();
    await fireEvent.press(within(needs).getByTestId('sheet-review-act-0001'));
    expect(await screen.findByTestId('pending-act-0001')).toBeTruthy();
    expect(getDiscBus().sheetOpen).toBe(false);
  });

  it('shows what AI is doing from real agent work, and says so when none runs', async () => {
    const sheet = await openSheet({ actions: async () => [agentRun('dispatched')] });
    const ai = await within(sheet).findByTestId('sheet-ai');
    expect(within(ai).getByTestId('sheet-ai-run1')).toBeTruthy();
    expect(within(ai).getByText(/helper/)).toBeTruthy();
    expect(within(ai).queryByText('No AI tasks running.')).toBeNull();
  });

  it('says "No AI tasks running" only once an agent has asked for something', async () => {
    const sheet = await openSheet({ actions: async () => [agentRun('succeeded')] });
    expect(await within(sheet).findByText('No AI tasks running.')).toBeTruthy();
  });

  it('has no Pause for an agent: the gateway cancel also revokes its tokens', async () => {
    const sheet = await openSheet({ actions: async () => [agentRun('accepted')] });
    await within(sheet).findByTestId('sheet-ai');
    expect(within(sheet).queryByText(/pause/i)).toBeNull();
  });

  it('reads the brief line from the box when the sheet opens, and not before', async () => {
    const legacyBriefing = jest.fn(async () => ({ text: 'Good morning. 1 approval.' }));
    const api = v0Api({ features: async () => new Features(['GET /v1/legacy/briefing'], 'openapi'), actions: async () => [], ...({ legacyBriefing } as object) });
    await render(<AppRoot deps={{ load: async () => box, save: async () => undefined, clear: async () => undefined, makeApi: () => api }} />);
    await screen.findByTestId('tab-ask');
    expect(legacyBriefing).not.toHaveBeenCalled();
    await fireEvent.press(screen.getByTestId('tab-ask'));
    expect(await screen.findByText('Good morning. 1 approval.')).toBeTruthy();
    expect(legacyBriefing).toHaveBeenCalledTimes(1);
  });

  it('says nothing about a brief the box cannot write', async () => {
    await openSheet({ actions: async () => [] });
    expect(screen.queryByTestId('sheet-brief')).toBeNull();
  });

  it('opens an app from the Ask box, and says plainly when nothing matches (no Legacy on this box)', async () => {
    const sheet = await openSheet({ actions: async () => [], features: async () => new Features([OP.builtinApps], 'openapi'), builtinApps: async () => [builtin('notes', 'Notes')] });
    await fireEvent.changeText(within(sheet).getByTestId('sheet-ask-input'), 'not');
    expect(await within(sheet).findByTestId('sheet-result-b:notes')).toBeTruthy();
    await fireEvent.changeText(within(sheet).getByTestId('sheet-ask-input'), 'zzzz');
    expect(await within(sheet).findByText('Nothing on this box matches that.')).toBeTruthy();
    expect(within(sheet).queryByTestId('sheet-ask-legacy')).toBeNull();
  });

  it('turns a sentence into "Ask Legacy" at the top when the box has Legacy, and carries the words to the Ask tab', async () => {
    const sheet = await openSheet({ actions: async () => [] }, ['POST /v1/legacy/turns']);
    await fireEvent.changeText(within(sheet).getByTestId('sheet-ask-input'), 'why is the camera offline');
    const row = await within(sheet).findByTestId('sheet-ask-legacy');
    expect(within(row).getByText('Ask Legacy: why is the camera offline')).toBeTruthy();
    await fireEvent.press(row);
    expect(getDiscBus().askDraft).toBe('why is the camera offline');
    expect(await screen.findByTestId('ask')).toBeTruthy();
  });

  it('searches the box with the same text, and opens a hit', async () => {
    const search = jest.fn(async () => [{ title: 'Holiday album', subtitle: 'Photos', link: 'onemind://app/photos/albums/1' }]);
    const sheet = await openSheet({ actions: async () => [], ...({ search } as object) }, ['GET /v1/search']);
    await fireEvent.changeText(within(sheet).getByTestId('sheet-ask-input'), 'holiday');
    expect(await within(sheet).findByText('Holiday album', {}, { timeout: 2000 })).toBeTruthy();
    expect(search).toHaveBeenCalledWith('holiday');
  });

  it('lists the box places, and nothing when the box has none', async () => {
    const sites = [{ id: 'home', name: 'Home', areas: [{ id: 'a', name: 'Garage' }] }];
    const sheet = await openSheet({ actions: async () => [], sites: async () => sites as never }, [OP.sites]);
    const places = await within(sheet).findByTestId('sheet-places');
    expect(within(places).getByText('Home')).toBeTruthy();
    expect(within(places).getByText('1 area')).toBeTruthy();
  });

  it('shows moments and Pick up only when handed real items (the box serves none yet)', async () => {
    const sheet = await openSheet({ actions: async () => [] });
    expect(within(sheet).queryByTestId('sheet-moments')).toBeNull();
    expect(within(sheet).queryByTestId('sheet-continue')).toBeNull();
  });
});

describe('quick actions in the sheet', () => {
  it('shows a guest only chips a guest may use, and no Backups or STOP', async () => {
    const sheet = await openSheet({ actions: async () => [] }, ['POST /v1/legacy/turns', 'GET /v1/backups/status'], 'guest');
    expect(await within(sheet).findByTestId('chip-talk')).toBeTruthy();
    expect(within(sheet).queryByTestId('chip-backups')).toBeNull();
    expect(within(sheet).queryByTestId('chip-stop')).toBeNull();
  });

  it('holds to say why, and Pin keeps the chip first, Hide removes it', async () => {
    const sheet = await openSheet({ actions: async () => [] }, ['GET /v1/files/roots']);
    await fireEvent(await within(sheet).findByTestId('chip-files'), 'longPress');
    const why = await within(sheet).findByTestId('chip-why');
    expect(within(why).getByText(/^Shown because/)).toBeTruthy();
    await fireEvent.press(within(why).getByTestId('chip-pin'));
    await waitFor(() => expect(within(sheet).getByTestId('chip-files').props.accessibilityLabel).toBe('Files'));
    await fireEvent(within(sheet).getByTestId('chip-files'), 'longPress');
    expect(await within(sheet).findByText('Shown because you pinned it.')).toBeTruthy();
    await fireEvent.press(within(sheet).getByTestId('chip-hide'));
    await waitFor(() => expect(within(sheet).queryByTestId('chip-files')).toBeNull());
  });

  it('draws no Mode or STOP chip until the phone has those sheets (their chips are covered in logic.test.ts)', async () => {
    const sheet = await openSheet({ actions: async () => [] });
    expect(within(sheet).queryByTestId('chip-mode')).toBeNull();
    expect(within(sheet).queryByTestId('chip-stop')).toBeNull();
    expect(within(sheet).getByTestId('chip-spaces')).toBeTruthy();
  });
});

// SPDX-License-Identifier: Apache-2.0
// N3: Needs you on a tablet or an unfolded foldable shows the waiting requests beside the one being reviewed. The
// cards and the rules (hold to approve, passkey, biometric) are the phone's; only the arrangement changes.
import { act, fireEvent, render, screen } from '@testing-library/react-native';
import { Dimensions } from 'react-native';
import type { ReactNode } from 'react';
import { makeActions } from '../api/fixtures';
import { v0Api } from '../test/fakes';
import { mockConnection } from '../test/mockHub';
import { HubDataProvider } from '../data';
import { SessionProvider, useSession, type SessionDeps } from '../session';
import { ApprovalsScreen } from './ApprovalsScreen';
import { useWindowClass } from '../ui/layout';
import { Text } from 'react-native';

const setWindow = (width: number, height = 900) => act(() => Dimensions.set({ window: { width, height, scale: 2, fontScale: 1 }, screen: { width, height, scale: 2, fontScale: 1 } }));

const first = { ...makeActions(Date.now())[0]!, expires_at: new Date(Date.now() + 570_000).toISOString() };
const second = { ...first, id: 'act-0002', type: 'app.install', params: { app_id: 'jellyfin' }, risk: 'sensitive' as const };

function Gate({ children }: { children: ReactNode }) {
  return useSession().session ? children : null;
}

async function renderApprovals() {
  const deps: SessionDeps = {
    load: async () => mockConnection('owner-demo'), save: async () => undefined, clear: async () => undefined,
    makeApi: () => v0Api({ actions: async () => [first, second] }),
  };
  await render(
    <SessionProvider deps={deps}>
      <Gate><HubDataProvider intervalMs={0}><ApprovalsScreen /></HubDataProvider></Gate>
    </SessionProvider>,
  );
  await screen.findByTestId('pending-act-0001');
}

it('keeps the phone layout on a phone: one column, other requests collapsed, no list rows', async () => {
  await renderApprovals();
  expect(screen.queryByTestId('approvals-panes')).toBeNull();
  expect(screen.queryByTestId('row-act-0001')).toBeNull();
  expect(screen.getByTestId('expand-act-0002')).toBeTruthy();
});

it('on a wide window lists the waiting requests and shows the chosen one beside them', async () => {
  await setWindow(900);
  await renderApprovals();
  expect(screen.getByTestId('approvals-panes-list')).toBeTruthy();
  expect(screen.getByTestId('row-act-0001').props.accessibilityState).toMatchObject({ selected: true });
  expect(screen.getByTestId('row-act-0002').props.accessibilityState).toMatchObject({ selected: false });
  expect(screen.getByTestId('pending-act-0001')).toBeTruthy();
  expect(screen.queryByTestId('pending-act-0002')).toBeNull();

  await fireEvent.press(screen.getByTestId('row-act-0002'));
  expect(await screen.findByTestId('pending-act-0002')).toBeTruthy();
  expect(screen.queryByTestId('pending-act-0001')).toBeNull();
  expect(screen.getByTestId('row-act-0002').props.accessibilityState).toMatchObject({ selected: true });
});

it('list rows only select a request: Approve and Refuse live in the detail pane', async () => {
  await setWindow(900);
  await renderApprovals();
  const detail = screen.getByTestId('approvals-panes-detail');
  expect(detail).toContainElement(screen.getByTestId('approve-act-0001'));
  expect(screen.getByTestId('approvals-panes-list')).not.toContainElement(screen.getByTestId('approve-act-0001'));
  expect(screen.getByTestId('deny-act-0001')).toBeTruthy();
});

it('follows the window as it changes (a fold opening, split screen)', async () => {
  function Probe() { return <Text testID="class">{useWindowClass()}</Text>; }
  await render(<Probe />);
  expect(screen.getByTestId('class')).toHaveTextContent('compact');
  await setWindow(673);
  expect(screen.getByTestId('class')).toHaveTextContent('medium');
  await setWindow(1024);
  expect(screen.getByTestId('class')).toHaveTextContent('expanded');
  await setWindow(390, 844);
  expect(screen.getByTestId('class')).toHaveTextContent('compact');
});

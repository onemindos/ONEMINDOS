// SPDX-License-Identifier: Apache-2.0
import { NavigationContainer } from '@react-navigation/native';
import { createNativeStackNavigator, type NativeStackScreenProps } from '@react-navigation/native-stack';
import { fireEvent, render, screen, waitFor } from '@testing-library/react-native';
import type { ReactNode } from 'react';
import { Text } from 'react-native';
import { Features, OP } from '../api/client';
import { makeAlerts } from '../api/fixtures';
import { HubDataProvider } from '../data';
import type { TabParams } from '../nav';
import { SessionProvider, useSession, type SessionDeps } from '../session';
import type { Connection } from '../storage';
import { v0Api } from '../test/fakes';
import { mockApi, mockConnection } from '../test/mockHub';
import { InboxTab } from './InboxTab';

type TestStack = { Inbox: TabParams['Inbox']; Tabs: TabParams | undefined; Approvals: TabParams['Approvals'] };
const Stack = createNativeStackNavigator<TestStack>();

function deps(c: Connection, makeApi?: SessionDeps['makeApi']): SessionDeps {
  return { load: async () => c, save: async () => undefined, clear: async () => undefined, ...(makeApi ? { makeApi } : {}) };
}

/** Screens mount once the session has its features (as in the app after the first read). */
function Gate({ children }: { children: ReactNode }) {
  const s = useSession().session;
  return s && s.features.source !== 'unknown' ? children : null;
}

/** Stands in for the review: both the Alerts rows (via Tabs) and the Needs you rows (direct) land here with the request id. */
function Approvals({ route }: NativeStackScreenProps<TestStack, 'Tabs'> | NativeStackScreenProps<TestStack, 'Approvals'>) {
  const p = route.params as { screen?: string; params?: { id?: string }; id?: string } | undefined;
  return <Text testID="approvals-tab">{p?.screen === 'Approvals' ? p.params?.id : p?.id}</Text>;
}

async function renderInbox(d: SessionDeps, gate = true, initial: TabParams['Inbox'] = { segment: 'alerts' }) {
  await render(
    <SessionProvider deps={d}>
      {gate ? (
        <Gate>
          <HubDataProvider intervalMs={0}>
            <NavigationContainer>
              <Stack.Navigator>
                <Stack.Screen name="Inbox" component={InboxTab} initialParams={initial} />
                <Stack.Screen name="Tabs" component={Approvals} />
                <Stack.Screen name="Approvals" component={Approvals} />
              </Stack.Navigator>
            </NavigationContainer>
          </HubDataProvider>
        </Gate>
      ) : null}
    </SessionProvider>,
  );
}

describe('Inbox tab', () => {
  it('shows open alerts and the owner\'s notifications, unread first-class, and marks all read', async () => {
    await renderInbox(deps(mockConnection('owner-demo'), mockApi));
    expect(await screen.findByTestId('alert-alrt_demo_01')).toBeTruthy();
    expect(screen.getByTestId('ntf-ntf_demo_03')).toBeTruthy();
    expect(screen.getByTestId('unread-ntf_demo_01')).toBeTruthy();
    expect(screen.queryByTestId('unread-ntf_demo_03')).toBeNull();
    await fireEvent.press(screen.getByTestId('read-all'));
    await waitFor(() => expect(screen.queryByTestId('unread-ntf_demo_01')).toBeNull());
  });

  it('a fix is filed as a request for the owner to approve, never applied directly', async () => {
    await renderInbox(deps(mockConnection('owner-demo'), mockApi));
    await fireEvent.press(await screen.findByTestId('fix-alrt_demo_02'));
    expect(await screen.findByText('Asked to fix: catalog.refresh. Review it in Needs you.')).toBeTruthy();
  });

  it('tapping a notification opens the matching request in Needs you', async () => {
    await renderInbox(deps(mockConnection('owner-demo'), mockApi));
    await fireEvent.press(await screen.findByTestId('ntf-ntf_demo_01'));
    expect(await screen.findByTestId('approvals-tab')).toHaveTextContent('act-0001');
  });

  it('an adult sees only their own inbox and no fix button', async () => {
    await renderInbox(deps(mockConnection('adult-demo'), mockApi));
    expect(await screen.findByTestId('ntf-ntf_demo_11')).toBeTruthy();
    expect(screen.queryByTestId('alert-alrt_demo_01')).toBeNull();
  });

  it('an adult who may request other things still gets no "Ask to fix" (§12.14: owner or agent), but may acknowledge', async () => {
    const api = v0Api({
      features: async () => new Features([OP.me, OP.alerts], 'openapi'),
      me: async () => ({
        principal: { id: 'person:adult1', kind: 'person', role: 'adult' },
        token: null,
        session: { id: 'ses_1', expires_at: '2030-01-01T00:00:00Z' },
        passkeys: 1,
        capabilities: ['can_request'],
      }),
      alerts: async () => makeAlerts(Date.now()),
    });
    await renderInbox(deps({ mode: 'live', hubUrl: 'https://hub.example', token: 't' }, () => api));
    expect(await screen.findByTestId('alert-alrt_demo_02')).toBeTruthy();
    expect(screen.queryByTestId('fix-alrt_demo_02')).toBeNull();
    expect(screen.getByTestId('ack-alrt_demo_02')).toBeTruthy();
  });

  it('says plainly when the hub has no inbox yet', async () => {
    const api = v0Api({ features: async () => new Features([], 'openapi') });
    await renderInbox(deps({ mode: 'live', hubUrl: 'https://hub.example', token: 't' }, () => api));
    expect(await screen.findByText(/This hub has no inbox yet/)).toBeTruthy();
  });
});

describe('Inbox tab segments', () => {
  it('shows what needs a decision first, and a row opens its review', async () => {
    await renderInbox(deps(mockConnection('owner-demo'), mockApi), true, {});
    expect(await screen.findByTestId('inbox-needs-act-0001')).toBeTruthy();
    expect(screen.queryByTestId('alert-alrt_demo_01')).toBeNull();
    await fireEvent.press(screen.getByTestId('inbox-needs-act-0001'));
    expect(await screen.findByTestId('approvals-tab')).toHaveTextContent('act-0001');
  });

  it('switches between Needs you, Alerts and Activity', async () => {
    await renderInbox(deps(mockConnection('owner-demo'), mockApi), true, {});
    await screen.findByTestId('inbox-needs-act-0001');
    await fireEvent.press(screen.getByTestId('inbox-seg-alerts'));
    expect(await screen.findByTestId('alert-alrt_demo_01')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('inbox-seg-activity'));
    expect(await screen.findByTestId('activity-act-0001')).toBeTruthy();
    expect(screen.getByTestId('inbox-seg-activity').props.accessibilityState.selected).toBe(true);
  });

  it('opens the segment a link names', async () => {
    await renderInbox(deps(mockConnection('owner-demo'), mockApi), true, { segment: 'activity' });
    expect(await screen.findByTestId('activity-act-0001')).toBeTruthy();
  });

  it('says plainly when nothing waits', async () => {
    const api = v0Api({ features: async () => new Features([OP.me], 'openapi'), actions: async () => [] });
    await renderInbox(deps({ mode: 'live', hubUrl: 'https://hub.example', token: 't' }, () => api), true, {});
    expect(await screen.findByText('Nothing is waiting for you.')).toBeTruthy();
  });
});

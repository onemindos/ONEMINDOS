// SPDX-License-Identifier: Apache-2.0
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import {
  createNavigationContainerRef,
  DarkTheme,
  DefaultTheme,
  NavigationContainer,
  useNavigation,
  type LinkingOptions,
  type NavigationProp,
  type Theme as NavTheme,
} from '@react-navigation/native';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { Notifications } from './src/device/notifications';
import { StatusBar } from 'expo-status-bar';
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { View } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { BuiltinAppScreen } from './src/apps/BuiltinAppScreen';
import { HubDataProvider, useHubData } from './src/data';
import { LaunchHandoff } from './src/ui/LaunchHandoff';
import { SyncProvider } from './src/sync/SyncProvider';
import { SyncScreen } from './src/screens/SyncScreen';
import type { Alert } from './src/lib/alerts';
import { deviceInfo, forgetDevice, renewWithDevice } from './src/lib/device';
import { useThisPhone } from './src/lib/install';
import { disablePush, installField, loadPushRecord, parsePing, platformTransport } from './src/lib/push';
import type { RootParams, TabParams } from './src/nav';
import { setBadge, setupNotifications, showAlert } from './src/notify';
import { PhotoBackupProvider } from './src/photos/controller';
import { PhotoAlbumsScreen } from './src/photos/PhotoAlbumsScreen';
import { PhotoBackupScreen } from './src/photos/PhotoBackupScreen';
import { usePushPings } from './src/pushPings';
import { clearWidgets, saveNeedsYou, type Target } from './src/lib/homeScreen';
import { useHomeShortcuts } from './src/lib/useHomeShortcuts';
import { requestStopSheet } from './src/lib/stopIntent';
import { publishStatus, statusFor } from './src/lib/statusSurface';
import { useStopActive } from './src/lib/stopState';
import { IncomingFiles } from './src/files/IncomingFiles';
import { allowNavigationLink, isRequestId } from './src/lock/actions';
import { DeepGateProvider } from './src/lock/deepAction';
import { LockProvider } from './src/lock/LockProvider';
import { NotificationActions } from './src/lock/NotificationActions';
import { ActivityScreen } from './src/screens/ActivityScreen';
import { BriefScreen } from './src/screens/BriefScreen';
import { useBriefNotifications } from './src/brief/schedule';
import { AppDetailScreen } from './src/screens/AppDetailScreen';
import { AgentsScreen } from './src/screens/AgentsScreen';
import { PeopleScreen } from './src/screens/PeopleScreen';
import { AutomationScreen } from './src/screens/AutomationScreen';
import { BackupsScreen } from './src/screens/BackupsScreen';
import { NotificationsSettingsScreen, RecoverySettingsScreen, SecuritySettingsScreen } from './src/screens/settings/SettingsPages';
import { StandingApprovalsScreen } from './src/screens/settings/StandingApprovalsScreen';
import { TerminalScreen } from './src/screens/TerminalScreen';
import { FilesScreen } from './src/screens/FilesScreen';
import { FilesManageScreen } from './src/screens/files/FilesManageScreen';
import { PhotoLibraryScreen } from './src/photos/PhotoLibraryScreen';
import { MigrateScreen } from './src/screens/MigrateScreen';
import { MoveScreen } from './src/move/MoveScreen';
import { AppsScreen } from './src/screens/AppsScreen';
import { MarketScreen } from './src/screens/MarketScreen';
import { ApprovalsScreen } from './src/screens/ApprovalsScreen';
import { ConnectScreen } from './src/screens/ConnectScreen';
import { AskScreen } from './src/screens/AskScreen';
import { TopBar } from './src/shell/TopBar';
import { HomeScreen } from './src/screens/HomeScreen';
import { SpacesScreen } from './src/screens/SpacesScreen';
import { InboxTab } from './src/screens/InboxTab';
import { YouScreen } from './src/screens/YouScreen';
import { MapScreen } from './src/screens/MapScreen';
import { NodesScreen } from './src/screens/NodesScreen';
import { PhoneNodeScreen } from './src/screens/PhoneNodeScreen';
import { usePhoneNodeSync } from './src/lib/usePhoneNode';
import { DeviceInfoScreen, LiveUsageScreen, NetworkScreen, OsUpdatesScreen, SystemControlsScreen } from './src/screens/SystemScreens';
import { TipsScreen } from './src/screens/TipsScreen';
import { SettingsScreen } from './src/screens/SettingsScreen';
import { DictationModelsScreen } from './src/screens/DictationModelsScreen';
import { PermissionsScreen } from './src/screens/PermissionsScreen';
import { useUpdateNeeded } from './src/lib/protocol';
import { UpdateNeededScreen } from './src/screens/UpdateNeededScreen';
import { onForgetHub, SessionProvider, useSession, useSignedIn, type SessionDeps } from './src/session';
import { PrefsProvider } from './src/prefs';
import { DiscTabButton } from './src/disc/DiscTabButton';
import { TabIcon } from './src/ui/TabIcon';
import { useIsDark, useTheme } from './src/ui/theme';

const Tab = createBottomTabNavigator<TabParams>();
const Stack = createNativeStackNavigator<RootParams>();

/** Sessions renew with this phone's device key when the box has registered it (lib/device). */
const SESSION_DEPS: SessionDeps = { renewWithDevice };

// Forgetting a hub also turns push off there and drops this phone's device key and link.
onForgetHub(async (api, hubUrl) => {
  await disablePush(api, platformTransport(), await loadPushRecord(hubUrl));
  await forgetDevice();
  clearWidgets(); // the home-screen widgets hold this box's numbers: forget them with it
});

const linking: LinkingOptions<RootParams> = {
  prefixes: ['onemind://'],
  filter: allowNavigationLink,
  config: {
    initialRouteName: 'Tabs',
    screens: {
      Tabs: {
        initialRouteName: 'Home',
        screens: {
          Home: 'home',
          Spaces: { path: 'spaces', parse: { space: String } },
          Map: 'map',
          Ask: 'ask',
          Approvals: 'approvals',
          Apps: 'apps',
          Inbox: { path: 'inbox', parse: { segment: String, id: String } },
        },
      },
      You: { path: 'me', alias: ['more', 'you'] },
      Activity: 'activity',
      Market: 'market',
      Brief: 'brief',
      AppDetail: 'apps/:id',
      BuiltinApp: 'builtins/:id/:recordId?',
      Tips: 'tips/:id?',
      Settings: 'settings',
      DictationModels: 'settings/dictation',
      PhotoBackup: 'photos',
      PhotoAlbums: 'photos/albums',
      PhotoLibrary: 'photos/library',
      Nodes: 'nodes',
      PhoneNode: 'phone-node',
      Backups: 'backups',
      Terminal: 'terminal',
      OsUpdates: 'os-updates',
      SystemControls: 'system-controls',
      DeviceInfo: 'device-info',
      LiveUsage: 'live-usage',
      Network: 'network',
      Automation: 'automation',
      Files: 'files',
      FilesManage: 'files/manage',
      Migrate: 'migrate',
      MoveIn: 'move-in',
      People: 'people',
      Agents: 'agents',
    },
  },
};

function Tabs() {
  const t = useTheme();
  const navigation = useNavigation<NavigationProp<RootParams>>();
  const { pendingCount, actions } = useHubData();
  const stopActive = useStopActive();
  useBriefNotifications();
  useEffect(() => {
    void setBadge(pendingCount);
    // The Needs you widget shows this same count, but never a zero the app has not read yet.
    if (actions !== undefined) saveNeedsYou(pendingCount);
    // The status notification and the Quick Settings tiles say the same thing in the same words as the disc.
    publishStatus(statusFor({ signedIn: true, stopActive, pending: actions === undefined ? undefined : pendingCount }));
  }, [pendingCount, actions, stopActive]);
  const hiddenTab = { tabBarButton: () => null, tabBarItemStyle: { display: 'none' } } as const;
  return (
    <View style={{ flex: 1 }}>
      <TopBar>
        <DiscTabButton onTalk={() => navigation.navigate('Tabs', { screen: 'Ask', params: { talk: Date.now() } })} />
      </TopBar>
      <Tab.Navigator
        backBehavior="history"
        screenOptions={({ route }) => ({
          headerShown: false,
          tabBarActiveTintColor: t.accent,
          tabBarInactiveTintColor: t.muted,
          tabBarLabelStyle: { fontSize: 12 },
          tabBarItemStyle: { minHeight: 48, paddingVertical: 3 },
          tabBarStyle: { backgroundColor: t.card, borderTopColor: t.border },
          tabBarBadgeStyle: { backgroundColor: t.action, color: t.actionText, fontSize: 12 },
          tabBarIcon: ({ color }) => <TabIcon name={route.name} color={color} />,
        })}
      >
        <Tab.Screen name="Home" component={HomeScreen} options={{ tabBarButtonTestID: 'tab-home' }} />
        <Tab.Screen name="Map" component={MapScreen} options={{ tabBarButtonTestID: 'tab-map' }} />
        <Tab.Screen name="Approvals" component={ApprovalsScreen} options={{
          tabBarButtonTestID: 'tab-approvals',
          tabBarBadge: pendingCount || undefined,
          tabBarAccessibilityLabel: pendingCount ? `Approvals, ${pendingCount} waiting` : 'Approvals',
        }} />
        <Tab.Screen name="Apps" component={AppsScreen} options={{ tabBarButtonTestID: 'tab-apps' }} />
        <Tab.Screen name="Me" component={YouScreen} options={{ tabBarButtonTestID: 'tab-me' }} />
        <Tab.Screen name="Spaces" component={SpacesScreen} options={hiddenTab} getId={({ params }) => params?.space} />
        <Tab.Screen name="Ask" component={AskScreen} options={hiddenTab} />
        <Tab.Screen name="Inbox" component={InboxTab} options={hiddenTab} />
      </Tab.Navigator>
    </View>
  );
}

/** Pings from the box while the app runs (mobile/docs/push.md §5). */
function PushPings() {
  const { api, connection, features } = useSignedIn();
  const { reload } = useHubData();
  // The same name and install id as this phone's sign-in and passkey, so a rotated endpoint stays on its device (#715).
  const phone = useThisPhone();
  const install = useMemo(() => installField(features, phone?.installId), [features, phone?.installId]);
  usePushPings({ api, hubUrl: connection.hubUrl, label: phone?.name ?? deviceInfo('').name, install, reload });
  usePhoneNodeSync({ api, features, label: phone?.name ?? deviceInfo('').name });
  return null;
}

function SignedInLaunch({ children }: { children: ReactNode }) {
  const { loading } = useHubData();
  return <LaunchHandoff waiting={loading}>{children}</LaunchHandoff>;
}

function SignedIn() {
  const [navRef] = useState(() => createNavigationContainerRef<RootParams>());
  const pendingOpen = useRef<Record<string, unknown> | undefined>(undefined);
  const reviewKey = useRef(0);

  const open = useCallback((data: Record<string, unknown> | undefined) => {
    if (!data) return;
    if (!navRef.isReady()) {
      pendingOpen.current = data;
      return;
    }
    if (data.route === 'approvals') {
      const id = isRequestId(data.action_id) ? data.action_id : undefined;
      navRef.navigate('Tabs', { screen: 'Approvals', params: { id, reviewKey: ++reviewKey.current } });
    } else if (data.route === 'activity') navRef.navigate('Tabs', { screen: 'Inbox', params: { segment: 'activity' } });
    else if (data.route === 'nodes') navRef.navigate('Nodes');
    else if (data.route === 'inbox' || parsePing(data)) {
      const id = isRequestId(data.notification_id) ? data.notification_id : undefined;
      navRef.navigate('Tabs', { screen: 'Inbox', params: { segment: 'alerts', id } });
    }
  }, [navRef]);
  // A tapped app shortcut (long-press the icon, or an iPhone quick action) opens one fixed place.
  const pendingTarget = useRef<Target | undefined>(undefined);
  const openTarget = useCallback((t: Target) => {
    // The hold sheet does not need the navigator: the request waits for the sheet's owner.
    if (t.name === 'StopSheet') {
      requestStopSheet();
      return;
    }
    if (!navRef.isReady()) {
      pendingTarget.current = t;
      return;
    }
    if (t.name === 'Tabs') navRef.navigate('Tabs', t.params);
    else navRef.navigate(t.name, t.params);
  }, [navRef]);
  useHomeShortcuts(openTarget);
  const onNavReady = useCallback(() => {
    const target = pendingOpen.current;
    pendingOpen.current = undefined;
    open(target);
    const shortcut = pendingTarget.current;
    pendingTarget.current = undefined;
    if (shortcut) openTarget(shortcut);
  }, [open, openTarget]);

  const dark = useIsDark();
  const t = useTheme();
  const navTheme = useMemo<NavTheme>(() => {
    const base = dark ? DarkTheme : DefaultTheme;
    return { ...base, colors: { ...base.colors, primary: t.accent, background: t.bg, card: t.card, text: t.text, border: t.border, notification: t.danger } };
  }, [dark, t]);
  const onAlerts = useCallback((alerts: Alert[]) => {
    for (const a of alerts) void showAlert(a).catch(() => undefined);
  }, []);

  useEffect(() => {
    void setupNotifications().catch(() => false);
  }, []);

  return (
    <HubDataProvider onAlerts={onAlerts}>
    <SignedInLaunch>
    <LockProvider>
    <DeepGateProvider>
      <NotificationActions open={open} />
      <PushPings />
      <IncomingFiles />
      <SyncProvider>
      <PrefsProvider>
      <PhotoBackupProvider>
        <NavigationContainer ref={navRef} linking={linking} theme={navTheme} onReady={onNavReady}>
          <Stack.Navigator screenOptions={{ headerBackTitle: 'Back', headerStyle: { backgroundColor: t.card }, headerTintColor: t.text }}>
            <Stack.Screen name="Tabs" component={Tabs} options={{ headerShown: false }} />
            <Stack.Screen name="Activity" component={ActivityScreen} />
            <Stack.Screen name="Brief" component={BriefScreen} options={{ title: 'Your brief' }} />
            <Stack.Screen name="BuiltinApp" component={BuiltinAppScreen} options={{ title: 'Built-in app' }} />
            <Stack.Screen name="Market" component={MarketScreen} />
            <Stack.Screen name="AppDetail" component={AppDetailScreen} options={{ title: 'App' }} />
            <Stack.Screen name="Tips" component={TipsScreen} />
            <Stack.Screen name="Settings" component={SettingsScreen} />
            <Stack.Screen name="NotificationsSettings" component={NotificationsSettingsScreen} options={{ title: 'Notifications' }} />
            <Stack.Screen name="SecuritySettings" component={SecuritySettingsScreen} options={{ title: 'Security' }} />
            <Stack.Screen name="RecoverySettings" component={RecoverySettingsScreen} options={{ title: 'Recovery' }} />
            <Stack.Screen name="StandingApprovals" component={StandingApprovalsScreen} options={{ title: 'Standing approvals' }} />
            <Stack.Screen name="DictationModels" component={DictationModelsScreen} options={{ title: 'Dictation' }} />
            <Stack.Screen name="Permissions" component={PermissionsScreen} />
            <Stack.Screen name="You" component={YouScreen} options={{ title: 'You and your box' }} />
            <Stack.Screen name="Nodes" component={NodesScreen} options={{ title: 'Machines' }} />
            <Stack.Screen name="PhoneNode" component={PhoneNodeScreen} options={{ title: 'This phone as a node' }} />
            <Stack.Screen name="Backups" component={BackupsScreen} />
            <Stack.Screen name="Sync" component={SyncScreen} />
            <Stack.Screen name="Terminal" component={TerminalScreen} />
            <Stack.Screen name="OsUpdates" component={OsUpdatesScreen} options={{ title: 'Updates' }} />
            <Stack.Screen name="SystemControls" component={SystemControlsScreen} options={{ title: 'System controls' }} />
            <Stack.Screen name="DeviceInfo" component={DeviceInfoScreen} options={{ title: 'About this box' }} />
            <Stack.Screen name="LiveUsage" component={LiveUsageScreen} options={{ title: 'Live usage' }} />
            <Stack.Screen name="Network" component={NetworkScreen} />
            <Stack.Screen name="Automation" component={AutomationScreen} />
            <Stack.Screen name="Files" component={FilesScreen} />
            <Stack.Screen name="FilesManage" component={FilesManageScreen} options={{ title: 'Manage files' }} />
            <Stack.Screen name="Migrate" component={MigrateScreen} options={{ title: 'Migration' }} />
            <Stack.Screen name="MoveIn" component={MoveScreen} options={{ title: 'Move to OneMind' }} />
            <Stack.Screen name="People" component={PeopleScreen} options={{ title: 'Family' }} />
            <Stack.Screen name="Agents" component={AgentsScreen} />
            <Stack.Screen name="PhotoBackup" component={PhotoBackupScreen} options={{ title: 'Photo backup' }} />
            <Stack.Screen name="PhotoLibrary" component={PhotoLibraryScreen} options={{ title: 'Photos on the box' }} />
            <Stack.Screen name="PhotoAlbums" component={PhotoAlbumsScreen} options={{ title: 'Albums to back up' }} />
          </Stack.Navigator>
        </NavigationContainer>
      </PhotoBackupProvider>
      </PrefsProvider>
      </SyncProvider>
    </DeepGateProvider>
    </LockProvider>
    </SignedInLaunch>
    </HubDataProvider>
  );
}

function Root() {
  const { ready, session, addingBox } = useSession();
  const update = useUpdateNeeded();
  if (!ready) return <LaunchHandoff waiting />;
  if (update) return <LaunchHandoff><UpdateNeededScreen state={update} /></LaunchHandoff>;
  // Keyed by the hub, so switching hubs starts with fresh state and no stale data (a renewed token keeps the screen).
  return session && !addingBox ? <SignedIn key={session.connection.hubUrl} /> : <LaunchHandoff><ConnectScreen /></LaunchHandoff>;
}

/** The whole app. It always talks HTTP to the owner's hub; tests hand in a fake gateway through `deps`. */
export function AppRoot({ deps = SESSION_DEPS }: { deps?: SessionDeps }) {
  return (
    <SafeAreaProvider>
      <SessionProvider deps={deps}>
        <Root />
        <StatusBar style="auto" />
      </SessionProvider>
    </SafeAreaProvider>
  );
}

export default function App() {
  return <AppRoot />;
}

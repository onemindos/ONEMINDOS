// SPDX-License-Identifier: Apache-2.0
import { useRoute, type RouteProp } from '@react-navigation/native';
import { useHubData } from '../data';
import type { RootParams } from '../nav';
import { MarketApps } from '../screens/AppsScreen';
import { WeatherApp } from './weather/WeatherApp';
import { CalculatorApp } from './calculator/CalculatorApp';
import { ClockApp } from './clock/ClockApp';
import { NativeLibrary } from './media/NativeLibrary';
import { Messages } from './messages/Messages';
import { Recorder } from './recorder/Recorder';
import { H1, Loading, P, Screen } from '../ui/bits';
import { FindApp } from './find/FindApp';
import { CallsApp } from './calls/CallsApp';
import { NearbyApp } from './nearby/NearbyApp';
import { useSyncOptional } from '../sync/SyncProvider';
import { SyncedRecords } from '../sync/SyncedRecords';
import { Records } from './records/RecordsApp';
import { CamerasApp } from './cameras/CamerasApp';
import { ProjectsApp } from './projects/ProjectsApp';
import { VaultApp } from './vault/VaultApp';
import { TakApp } from './tak/TakApp';
import { FabricApp } from './fabric/FabricApp';
import { StudioApp } from './studio/StudioApp';

/** The list reads the phone's local copy when there is one (works offline); a single record and the fallback read the box. */
function RecordsOrLocal({ appId, recordId }: { appId: string; recordId?: string }) {
  const sync = useSyncOptional();
  return sync?.ready && !recordId ? <SyncedRecords appId={appId} /> : <Records appId={appId} recordId={recordId} />;
}

export function BuiltinAppScreen() {
  const { params: { id, recordId } } = useRoute<RouteProp<RootParams, 'BuiltinApp'>>();
  const { builtinApps, builtinAppsFailed, loading } = useHubData();
  const app = builtinApps?.find((entry) => entry.id === id);
  return (
    <Screen testID="builtin-app">
      {app ? <H1>{app.name}</H1> : <H1>Built-in app</H1>}
      {app?.description && <P muted>{app.description}</P>}
      {app && (id === 'media' || id === 'news' || id === 'library') ? <NativeLibrary kind={id} />
        : app?.id === 'calculator' ? <CalculatorApp />
        : app?.id === 'clock' && !recordId ? <ClockApp />
        : app?.state === 'existing' && id === 'find' ? <FindApp />
        : app?.state === 'existing' && id === 'calls' ? <CallsApp />
        : app?.state === 'existing' && id === 'nearby' ? <NearbyApp />
        : app?.state === 'records' ? <RecordsOrLocal key={`${id}/${recordId ?? ''}`} appId={id} recordId={recordId} />
        : app?.state === 'existing' && id === 'cameras' ? <CamerasApp />
        : app?.state === 'existing' && id === 'projects' ? <ProjectsApp />
        : app?.state === 'existing' && id === 'vault' ? <VaultApp />
        : app?.state === 'existing' && id === 'tak' ? <TakApp />
        : app?.state === 'existing' && id === 'fabric' ? <FabricApp />
        : app?.state === 'existing' && id === 'studio' ? <StudioApp />
        : app?.state === 'existing' && id === 'weather' ? <WeatherApp />
        : app?.state === 'existing' && id === 'market' ? <MarketApps />
        : app?.state === 'existing' && id === 'messages' ? <Messages />
        : app?.state === 'existing' && id === 'recorder' ? <Recorder key={recordId ?? ''} attachment={recordId} />
        : app?.state === 'existing' ? <P>Open this app from the OneMind dashboard.</P>
        : app ? <P>This app is unavailable on this box.</P>
        : builtinAppsFailed ? <P>Could not load built-in apps. Pull down to retry.</P>
        : loading ? <Loading what="app" /> : <P>This app is unavailable to your account.</P>}
    </Screen>
  );
}

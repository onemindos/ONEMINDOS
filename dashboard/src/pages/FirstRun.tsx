// SPDX-License-Identifier: Apache-2.0
// The first-run wizard of @onemind/ui (Onboarding), wired. The gateway decides when it opens
// (GET /v1/onboarding/state: settings saved and, once a backup destination exists, the kit confirmed),
// so a reload or a second browser lands in the same place. Real effects only:
//  - Owner identity and its recovery kit are handled before opening this settings wizard (D-034).
//  - Each starter app the owner ticks becomes an `app.install` REQUEST in Approvals. Nothing is
//    installed by the wizard (AI and automation never actuate; the owner approves each one).
//  - The recovery kit step claims the owner key after verified approval and confirms two typed-back groups.
//    The key lives only in the step's memory, is never stored, and is never logged or put in a URL.
//  - Each starter install shows its read-only plan first; the request carries that plan's hash, so the
//    approval is bound to exactly what was shown.
//  - The place (name, the owner's address text, a position given offline) is saved as the box's first
//    site through POST /v1/sites, so the desktop Map opens on it. Setup ends on that Map when it exists.
//  - The time zone (pre-filled from the browser) is saved with the settings and, when the box clock runs in
//    another zone, filed as a system.set_timezone request (POST /v1/system/time/zone) for the owner to approve,
//    so the update window and backup hour run at night where the box is (final review 2, C-07).
//  - Build the map (founder decision 2026-12-02): an optional first Space from a starter kit is added to the
//    person's Spaces (PUT /v1/me/spaces) with that site as its place; "A few new things" shows a real phone
//    pairing QR (POST /v1/fabric/join-tickets, role phone), links to Network for reach from anywhere, and
//    saves the brief switch and the theme in the person's Home document (/v1/me/home).
// Software settings persist through §12.41. Backup configuration stays in §12.12.
import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { Onboarding, applyTheme, cleanAddress, siteAnchors, siteIdFor, slugifyBoxName, useToast, type OnboardingDraft, type SavedPlace, type StarterApp, type SetupBasemap, type ReachStatus } from '@onemind/ui';
import type { OneMind, components } from '@onemind/sdk';
import { useOptionalCustomize, type AppearancePreferences } from '@onemind/ui';
import { ApiError, type CatalogApp } from '../api/types';
import type { BackupDestinationRecord, FirstRunSettings, FirstRunSettingsBody, FirstRunState } from '../api/client';
import { categorySlug, deployClass } from '../data/adapters';
import { useHub } from '../data/hub';
import { recoveryKit } from '../data/recoveryKit';
import { useGateway, viaSdk } from '../lib/gateway';
import { SCREENS } from '../screens/registry';
import { useSignedIn } from '../session';
import { RecoverRemoteApprovals } from './SignInKeys';
import { SetupBasemapHost } from './map/SetupBasemap';
import { lookupPlace, phonePosition } from './map/places';
import { placeThing } from './map/twin';
import { saveHomePrefs } from '../data/brief';
import { SPACE_KITS, fromKit, kitId } from '../shell/spaces/kits';
import { MAX_SPACES, standalonePanelScreen, type SpacesDocument } from '../shell/spaces/model';

export function toStarterApp(a: CatalogApp): StarterApp | undefined {
  const category = categorySlug(a.category);
  if (!category || a.installed || a.tier === 'blocked') return undefined;
  return { id: a.id, name: a.name || a.id, tagline: a.description ?? '', category, deployClass: deployClass(a.tier), minMemoryMb: 0 };
}

/** undefined while asking the gateway. A failed or refused answer (a non-owner gets 403) never traps anyone in the wizard. */
export function useWizardPending(): [boolean | undefined, (pending: boolean) => void] {
  const { api } = useSignedIn();
  const [pending, setPending] = useState<boolean>();
  useEffect(() => {
    let live = true;
    api.onboardingState().then((s) => { if (live) setPending(!s.complete); }, () => { if (live) setPending(false); });
    return () => { live = false; };
  }, [api]);
  return [pending, setPending];
}

type GeoSite = components['schemas']['GeoSite'];
type TimeView = components['schemas']['TimeView'];
type SetZoneBody = components['schemas']['SetZoneRequest'];
type ActionView = components['schemas']['Action'];

/** Ask the box to run its clock in the zone chosen in setup. Undefined when it already does; otherwise the
 *  filed system.set_timezone action, which waits in Approvals until the owner approves it. */
export async function requestBoxZone(sdk: OneMind, zone: string): Promise<ActionView | undefined> {
  const time = await viaSdk(() => sdk.call<TimeView>({ method: 'GET', path: '/v1/system/time' }));
  if (time.available && time.zone === zone) return undefined;
  const body: SetZoneBody = { zone, reason: 'Time zone chosen in first-run setup', idempotency_key: `first-run-zone-${zone}` };
  return viaSdk(() => sdk.call<ActionView>({ method: 'POST', path: '/v1/system/time/zone', body }));
}

/** The box's first site from the wizard's place: its name, the owner's address text and three grid points. */
export function firstSite(d: Pick<OnboardingDraft, 'placeName' | 'address' | 'location'>): GeoSite | undefined {
  if (!d.location) return undefined;
  const name = d.placeName.trim() || 'Home';
  const address = cleanAddress(d.address).trim();
  return { id: siteIdFor(name), name, ...(address ? { address } : {}), floors: [], areas: [], anchors: siteAnchors(d.location) };
}

/** What the owner is shown after the save: the site as the gateway holds it. */
export function placeOf(status: SavedPlace['status'], site: GeoSite): SavedPlace {
  const origin = site.anchors.find((a) => a.x === 0 && a.y === 0);
  return { status, id: site.id, name: site.name, address: site.address ?? null, ...(origin ? { location: { lat: origin.lat, lon: origin.lon } } : {}) };
}

const starterKits = SPACE_KITS.filter((kit) => kit.panels?.every((tabs) => tabs.every(standalonePanelScreen)) ?? true);
export const FIRST_RUN_KITS = starterKits.map((kit) => ({ id: kitId(kit), name: kit.name, description: kit.description }));

/** The person's Spaces with the kit added as a new Space (its place the saved site) and made the active one. */
export function withFirstSpace(doc: SpacesDocument, kit: string, placeId: string | null): { doc: SpacesDocument; name: string } {
  const source = starterKits.find((k) => kitId(k) === kit);
  if (!source) throw new Error('That starter Space is not offered on this box.');
  if (doc.spaces.length >= MAX_SPACES) throw new Error(`You already have ${MAX_SPACES} Spaces, the most a person can keep.`);
  const space = { ...fromKit(source), place_id: placeId };
  return { doc: { ...doc, spaces: [...doc.spaces, space], active_space_id: space.id }, name: space.name };
}

/** Setup ends on the desktop Map when this build has it (#1340); Approvals or Home otherwise. */
export function landingAfterSetup(requests: number, screens: ReadonlyArray<{ path: string }> = SCREENS): string {
  if (screens.some((s) => s.path === '/map')) return '/map';
  return requests ? '/approvals' : '/';
}

export function FirstRun({ onDone }: { onDone: () => void }) {
  const appearance = useOptionalCustomize();
  const look = useRef<Partial<Pick<AppearancePreferences, 'theme' | 'accentPreset' | 'accentSource'>> | undefined>(undefined);
  const { api, account, anon, token, mock } = useSignedIn();
  const sdk = useGateway(token);
  const hub = useHub();
  const toast = useToast();
  const navigate = useNavigate();
  const apps = useMemo(() => (hub.apps.data ?? []).map(toStarterApp).filter((a): a is StarterApp => !!a), [hub.apps.data]);
  const [loaded, setLoaded] = useState<{ settings: FirstRunSettings; boxName: string; destinations: BackupDestinationRecord[]; state: FirstRunState }>();
  const previewed = useRef(new Map<string, string>());
  const landingRef = useRef('/');
  const zoneNotice = useRef<Promise<() => void> | undefined>(undefined);
  const [error, setError] = useState<string>();
  const [attempt, setAttempt] = useState(0);
  const [headless, setHeadless] = useState(false);
  const [recover, setRecover] = useState(false);
  useEffect(() => {
    let live = true;
    setError(undefined);
    void Promise.all([api.onboardingSettings(), api.backupDestinations(), api.onboardingState()]).then(async ([settings, destinations, state]) => {
      if (!live) return;
      const instance = settings.box_name === null ? await anon?.instanceName?.().catch(() => undefined) : undefined;
      const boxName = settings.box_name ?? slugifyBoxName(instance?.name ?? '');
      if (live) setLoaded({ settings, boxName, destinations, state });
    }).catch((e: unknown) => { if (live) setError(e instanceof Error ? e.message : 'Could not load settings.'); });
    void anon?.setupStatus?.().then((s) => { if (live) setHeadless(!s.screen); }, () => undefined);
    return () => { live = false; };
  }, [api, anon, attempt]);
  // Stable across renders: the wizard re-runs its plan preview whenever this function changes (187 requests in 54 s).
  const planFn = api.appPlan;
  const appPlan = planFn;
  const previewPlan = useMemo(() => planFn ? async (id: string) => {
    const plan = await planFn.call(api, id);
    if (plan.policy_verdict !== 'needs_approval' || typeof plan.plan?.summary !== 'string') throw new Error(plan.reason || 'the gateway refused this install');
    previewed.current.set(id, plan.plan_sha256);
    return plan.plan.summary;
  } : undefined, [api, planFn]);
  if (error) return <div role="alert">{error} <button onClick={() => setAttempt((x) => x + 1)}>Try again</button></div>;
  if (!loaded) return <p role="status">Loading first-run settings and backup destinations…</p>;
  const { state } = loaded;
  // Offered whenever the gateway can issue one: a kit needs no backup destination (D-028), because it also
  // brings the owner back in at the box.
  const kit = recoveryKit(api, state.kit);
  const landing = landingAfterSetup(0);
  const basemap: SetupBasemap = (p) => <SetupBasemapHost sdk={sdk} {...p} />;
  const reachState = async (): Promise<ReachStatus> => {
    const m = await api.meshView!();
    return { mode: m.mode, control: m.control.state };
  };
  // No mock backend: the demo gateway has no sites, so the place stays on the setup map only.
  const onSaveLocation = mock ? undefined : async (draft: OnboardingDraft): Promise<SavedPlace> => {
    const body = firstSite(draft);
    if (!body) throw new Error('Give the place a position first.');
    let place: SavedPlace;
    try {
      const saved = await viaSdk(() => sdk.call<GeoSite>({ method: 'POST', path: '/v1/sites', body }));
      place = placeOf('saved', saved ?? body);
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 409)) throw e;
      // A site with this ID is already on the box (a reload, a second browser): it is kept as it is, and
      // the owner is shown what is actually saved, not what was just typed.
      const sites = await viaSdk(() => sdk.call<GeoSite[]>({ method: 'GET', path: '/v1/sites' }));
      const existing = sites.find((s) => s.id === body.id);
      if (!existing) throw e;
      place = placeOf('exists', existing);
    }
    if (place.location) {
      const { lat, lon } = place.location;
      try {
        await placeThing(sdk, 'box', lat, lon, { createOnly: true });
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 409 && e.reason === 'map_position_exists')) throw e;
      }
    }
    return place;
  };
  const onSaveSpace = mock ? undefined : async (kit: string, place?: SavedPlace) => {
    const { spaces, etag } = await viaSdk(() => sdk.me.spaces.get());
    const next = withFirstSpace(spaces, kit, place?.id ?? null);
    await viaSdk(() => sdk.me.spaces.save(next.doc, etag));
    return { name: next.name, placed: !!place?.id };
  };
  const onSaveFeatures = mock ? undefined : async (draft: OnboardingDraft) => {
    await viaSdk(() => saveHomePrefs(sdk.me.home, { brief: draft.brief, theme: draft.theme }));
  };
  return (<>
    {recover && <WizardRecovery onBack={() => setRecover(false)} />}
    <div hidden={recover}>
    <Onboarding
      apps={apps}
      ownerConfigured
      onSaveLocation={onSaveLocation}
      spaceKits={FIRST_RUN_KITS}
      onSaveSpace={onSaveSpace}
      onPairPhone={mock ? undefined : api.createPhoneJoinTicket?.bind(api)}
      onCheckPhone={mock ? undefined : api.phonePaired?.bind(api)}
      onReachState={mock || !api.meshView ? undefined : reachState}
      basemap={mock ? undefined : basemap}
      onLookupPlace={mock ? undefined : (q) => lookupPlace(sdk, q)}
      onPhonePosition={mock ? undefined : () => phonePosition(sdk)}
      mapDataHref="/map?data=1"
      networkHref="/network"
      onSaveFeatures={onSaveFeatures}
      finishLabel={landing === '/map' ? 'Open my map' : undefined}
      kit={kit}
      backupRecoveryAction={headless && state.destinations > 0 && state.kit.state !== 'confirmed' &&
        <button type="button" className="om-btn om-btn-secondary" onClick={() => setRecover(true)}>
          Set up a proven key for the backup kit
        </button>}
      previewPlan={previewPlan}
      initial={{ boxName: loaded.boxName, ownerName: account?.display_name ?? '', timeZone: loaded.settings.time_zone ?? Intl.DateTimeFormat().resolvedOptions().timeZone ?? 'UTC',
        backup: { destination: loaded.settings.backup_choice, destinationId: loaded.settings.backup_destination_id ?? undefined, kitSaved: false } }}
      localAddress={window.location.hostname.endsWith('.local') ? window.location.hostname : undefined}
      backupDestinations={loaded.destinations}
      onSaveSettings={async (draft) => {
        const body: FirstRunSettingsBody = { box_name: draft.boxName, time_zone: draft.timeZone,
          backup_choice: draft.backup.destination, backup_destination_id: draft.backup.destinationId ?? null };
        await api.saveOnboardingSettings(body);
        const saved = await api.onboardingSettings();
        if (!saved.saved || (Object.keys(body) as Array<keyof FirstRunSettingsBody>).some((key) => saved[key] !== body[key])) {
          throw new Error('Settings readback did not match. Try saving again.');
        }
        // The settings are saved; the clock request runs on its own so a slow host service never blocks setup.
        // The answer is shown when the owner leaves setup, not mid-wizard: a toast over the bottom-right of the
        // screen covers the Next and Open my map buttons, and hovering one holds it open.
        if (!mock) zoneNotice.current = requestBoxZone(sdk, draft.timeZone).then((action) => () => {
          if (action) toast.show({ tone: 'info', title: `Time zone ${draft.timeZone} waits in Approvals`, body: 'Approve it so automatic updates and backups run at night where your box is.' });
        }, () => () => toast.show({ tone: 'warn', title: 'The box clock still uses its old time zone', body: 'Set it in Settings, Date and time.' }));
      }}
      onThemeChange={(theme) => {
        applyTheme(theme);
        look.current = { ...look.current, theme };
      }}
      onAccentChange={(accentPreset) => {
        look.current = { ...look.current, accentSource: 'preset', accentPreset };
      }}
      onFinish={async (_draft, requests) => {
          let sent = 0;
          for (const r of requests) {
            try {
              const shown = previewed.current.get(r.params.app_id);
              if (appPlan) {
                if (!shown) continue;
                // Bound to what the owner saw: a plan that changed since the preview is not filed.
                const now = await appPlan.call(api, r.params.app_id);
                if (now.plan_sha256 !== shown) continue;
                await hub.request(r.type, r.params.app_id, {}, now.plan_sha256);
              } else await hub.request(r.type, r.params.app_id);
              sent += 1;
            } catch {
              /* reported once below */
            }
          }
          if (requests.length) toast.show({ tone: sent === requests.length ? 'info' : 'warn', title: `${sent} of ${requests.length} install requests sent`, body: 'They wait in Approvals until you decide.' });
          landingRef.current = landingAfterSetup(requests.length);
      }}
      onLeave={() => {
        if (look.current) appearance?.update(look.current);
        void zoneNotice.current?.then((show) => show());
        onDone();
        navigate(landingRef.current);
      }}
    />
    </div>
  </>);
}

function WizardRecovery({ onBack }: { onBack: () => void }) {
  const { token, signOut } = useSignedIn();
  const client = useGateway(token);
  return <main className="dash-page">
    <div className="dash-actions">
      <button type="button" onClick={onBack}>Back to setup</button>
      <button type="button" onClick={signOut}>Sign out</button>
    </div>
    <RecoverRemoteApprovals client={client} onRegistered={async () => onBack()} />
  </main>;
}

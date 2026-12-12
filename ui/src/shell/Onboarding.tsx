// SPDX-License-Identifier: Apache-2.0
// First-run wizard (ONB-P1, PU-05): "Build the map" (founder decision 2026-12-02; the saved concept is in
// docs/design/onboarding/map/). Welcome says what the box does. Naming the place is the signature beat:
// a "Drawing your map" card while the map draws itself (1.6 s, Escape skips, no beat with reduced motion).
// Then where the place is (saved as the box's first site), the owner's passkey, an optional first Space
// whose place is that site, the look, starter apps (each drops into the dock as a waiting install request:
// the small "Desktop assembles" part), the optional approval practice, a few new things (phone pairing QR,
// reach from anywhere, the brief, theme), backups with the emergency kit (cannot be skipped, ONB-B2), and
// a summary that opens the desktop Map. Full-screen, no navigation; each step has one heading that
// receives focus, and each answer adds one honest thing to the map.
import { useCallback, useEffect, useId, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { Check } from 'lucide-react';
import { cx } from '../lib/cx';
import { applyTheme, type ThemeChoice } from '../lib/theme';
import { dark, light } from '../tokens/tokens';
import { BrandMark, BRAND } from '../components/BrandMark';
import { StatusPill } from '../components/StatusPill';
import { ShellIcon, type ShellIconName } from './icons';
import { CATEGORY_ORDER, category, deployClass, deployClassLabel, type CategorySlug } from './taxonomy';
import {
  ACCENT_IDS,
  accentName,
  accentVars,
  categoryCounts,
  emptyDraft,
  finishRequests,
  furthestReachable,
  initCommand,
  offerable,
  ONBOARDING_STEPS,
  visibleSteps,
  selectedMemoryMb,
  slugifyBoxName,
  stepIssues,
  toggleApp,
  validateBoxName,
  type BackupDestination,
  type OnboardingDraft,
  type StepId,
  type StarterApp,
} from './firstRun';
import { RecoveryKit, type OnboardingKit } from './RecoveryKit';
import { animate, useReducedMotion } from '../motion';
import { SetupMap } from './onboarding/SetupMap';
import { AddressStep, browserLocation, type PlaceLookup } from './onboarding/AddressStep';
import { DecideStep } from './onboarding/DecideStep';
import { SetupDesktop } from './onboarding/SetupDesktop';
import type { ReachStatus, SetupBasemap } from './onboarding/live';
import { formatLocation } from './onboarding/location';
import { FeaturesStep } from './onboarding/FeaturesStep';
import { SpacesStep, type SpaceKitChoice } from './onboarding/SpacesStep';
import type { PhonePairing } from '../network/types';
import './shell.css';

/** The place as the gateway holds it after the address step. */
export interface SavedPlace {
  status: 'saved' | 'exists';
  /** The site's ID on the box, so a Space can name it as its place. */
  id?: string;
  name: string;
  address?: string | null;
  location?: { lat: number; lon: number };
}

export interface OnboardingProps {
  apps: StarterApp[];
  initial?: Partial<OnboardingDraft>;
  /** Start on a given step: its ID, or its index among the shown steps (demo and screenshots). */
  initialStep?: number | StepId;
  /** Time zones to offer; defaults to the browser's list. */
  timeZones?: string[];
  /** Hub facts shown honestly while choosing apps and backups. */
  hub?: { freeMemoryMb: number; usbDisk?: string };
  /** WebAuthn registration (SEC-P1). Resolves true when the passkey is saved. */
  onCreatePasskey?: () => Promise<boolean>;
  /** The connected gateway has already completed the owner account and recovery kit setup. */
  ownerConfigured?: boolean;
  onDownloadKit?: () => void;
  onThemeChange?: (t: ThemeChoice) => void;
  onAccentChange?: (accent: OnboardingDraft['accent']) => void;
  onRestore?: () => void;
  /** Software preferences only, not backup enablement or kit issuance. Awaited before summary. */
  onSaveSettings?: (draft: OnboardingDraft) => Promise<void>;
  localAddress?: string;
  backupDestinations?: Array<{ id: string; kind: string; label: string }>;
  /** Connected recovery-kit step: the gateway issues the key once and confirms two typed-back groups. */
  kit?: OnboardingKit;
  backupRecoveryAction?: ReactNode;
  /**
   * Saves the place (name, address, position) as the box's first site, when the owner gave a position.
   * Resolves with what the box now holds: the new site, or ('exists') the one already saved under that ID,
   * which is kept as it is.
   */
  onSaveLocation?: (draft: OnboardingDraft) => Promise<SavedPlace>;
  /** Asks this device for its position; defaults to the browser's, offered only on a secure page. */
  deviceLocation?: () => Promise<{ lat: number; lon: number }>;
  /** Looks a typed town or city up on the box, offline (GET /v1/map/places). */
  onLookupPlace?: (query: string) => Promise<PlaceLookup>;
  /**
   * Where the paired phone says it is, if it shared its position with permission (the Find app, GET /v1/find);
   * undefined when it has not. Asked while the wizard is open once a phone has paired.
   */
  onPhonePosition?: () => Promise<{ lat: number; lon: number } | undefined>;
  /** Where "Add map data" goes when the map tiles cannot be read. */
  mapDataHref?: string;
  /** Starter Spaces and kits offered in the Spaces step; the step shows only with `onSaveSpace`. */
  spaceKits?: SpaceKitChoice[];
  /**
   * Saves the picked kit as the person's first Space (PUT /v1/me/spaces), its place the saved site when
   * there is one. Resolves with what the box now holds.
   */
  onSaveSpace?: (kitId: string, place?: SavedPlace) => Promise<{ name: string; placed: boolean }>;
  /** Makes a one-time phone pairing code (POST /v1/fabric/join-tickets, role phone); undefined when the hub cannot. */
  onPairPhone?: () => Promise<PhonePairing | undefined>;
  /** Asks the box whether a pairing code was used by a phone (the dashboard reads the join tickets). Polled while the QR shows. */
  onCheckPhone?: (pairing: PhonePairing) => Promise<boolean>;
  /** Reads reach from anywhere as the box reports it (GET /v1/mesh). */
  onReachState?: () => Promise<ReachStatus>;
  /** The real map for the setup pane (MapLibre over the box's PMTiles). Without tiles the drawn map is the stand-in. */
  basemap?: SetupBasemap;
  /** Where "Reach from anywhere" is switched on (the Network screen). */
  networkHref?: string;
  /** Saves the brief switch and the theme on the box (the person's Home document). */
  onSaveFeatures?: (draft: OnboardingDraft) => Promise<void>;
  /** The last button's words (the connected wizard ends on the desktop Map). */
  finishLabel?: string;
  /** Read-only plan summary for a starter app, shown before Finish files its install request. */
  previewPlan?: (appId: string) => Promise<string>;
  onFinish: (draft: OnboardingDraft, requests: ReturnType<typeof finishRequests>) => void | Promise<void>;
  /** Called after onFinish succeeded and the hand-off has played: leave the wizard (e.g. open the Map). */
  onLeave?: () => void;
}

function zones(): string[] {
  try {
    const f = (Intl as unknown as { supportedValuesOf?: (k: string) => string[] }).supportedValuesOf;
    if (f) return f('timeZone');
  } catch {
    /* older engines */
  }
  return ['UTC', 'Europe/London', 'Europe/Berlin', 'America/New_York', 'America/Chicago', 'America/Los_Angeles', 'Asia/Tokyo', 'Australia/Sydney'];
}

const mb = (n: number) => (n >= 1024 ? `${(n / 1024).toFixed(1)} GB` : `${n} MB`);

export function AppGlyph({ name, slug, size = 40 }: { name: string; slug: string; size?: number }) {
  const cat = category(slug);
  return (
    <span className={cx('oms-glyph', `oms-glyph-${slug}`)} style={{ width: size, height: size, fontSize: size * 0.42 }} aria-hidden="true">
      {name[0]}
      {cat && (
        <span className="oms-glyph-cat">
          <ShellIcon name={cat.icon} size={12} />
        </span>
      )}
    </span>
  );
}

function Field({ label, hint, error, children, id }: { label: string; hint?: ReactNode; error?: string | null; children: ReactNode; id: string }) {
  return (
    <div className={cx('oms-field', error && 'oms-field-bad')}>
      <label htmlFor={id} className="oms-label">
        {label}
      </label>
      {children}
      {error ? (
        <p id={`${id}-msg`} className="oms-field-msg">
          <ShellIcon name="alert" size={14} /> {error}
        </p>
      ) : (
        hint && (
          <p id={`${id}-msg`} className="oms-field-hint">
            {hint}
          </p>
        )
      )}
    </div>
  );
}

/** One read-only plan preview. Nothing runs; the owner approves the exact plan later in Approvals. */
export function PlanLine({ appId, name, previewPlan, onSettled }: {
  appId: string;
  name: string;
  previewPlan: (appId: string) => Promise<string>;
  onSettled?: (appId: string, ok: boolean) => void;
}) {
  const [text, setText] = useState<{ ok: boolean; value: string }>();
  // Read through a ref so a parent that passes a fresh function each render cannot re-run the request.
  const preview = useRef(previewPlan);
  preview.current = previewPlan;
  useEffect(() => {
    let live = true;
    const show = (ok: boolean, value: string) => {
      if (!live) return;
      setText({ ok, value });
      onSettled?.(appId, ok);
    };
    void preview.current(appId).then((value) => show(true, value),
      (e: unknown) => show(false, e instanceof Error ? e.message : 'No plan available.'));
    return () => { live = false; };
  }, [appId, onSettled]);
  return <p className="om-hint" data-plan={appId}><strong>{name}</strong>: {text ? (text.ok ? text.value : `no plan (${text.value})`) : 'Checking the plan…'}</p>;
}

function ThemeThumb({ t }: { t: ThemeChoice }) {
  const half = (th: typeof light) => (
    <>
      <span className="oms-thumb-bar" style={{ background: th.surface, borderColor: th.border }} />
      <span className="oms-thumb-card" style={{ background: th.surface, borderColor: th.border }}>
        <span style={{ background: th.text }} />
        <span style={{ background: th['text-subtle'] }} />
        <span className="oms-thumb-btn" style={{ background: 'var(--om-color-action)' }} />
      </span>
    </>
  );
  if (t === 'system') {
    return (
      <span className="oms-thumb oms-thumb-split" aria-hidden="true">
        <span className="oms-thumb-half" style={{ background: light.bg }}>
          {half(light)}
        </span>
        <span className="oms-thumb-half" style={{ background: dark.bg }}>
          {half(dark)}
        </span>
      </span>
    );
  }
  const th = t === 'dark' ? dark : light;
  return (
    <span className="oms-thumb" style={{ background: th.bg }} aria-hidden="true">
      {half(th)}
    </span>
  );
}

const DESTS: Array<{ id: BackupDestination; icon: ShellIconName; title: string; body: string }> = [
  { id: 'usb', icon: 'disk', title: 'USB disk', body: 'Plugged into this box. Fast, and works without the internet.' },
  { id: 'peer', icon: 'nodes', title: 'Another OneMind box', body: 'A friend’s or a second box. Encrypted before it leaves.' },
  { id: 's3', icon: 'cloud', title: 'S3-compatible storage', body: 'Any provider that speaks S3. Encrypted before upload.' },
  { id: 'later', icon: 'clock', title: 'Decide later', body: 'Nothing is backed up until you choose a destination.' },
];

export function Onboarding({
  apps,
  initial,
  initialStep = 0,
  timeZones,
  hub,
  onCreatePasskey,
  ownerConfigured,
  onDownloadKit,
  onThemeChange = applyTheme,
  onAccentChange,
  onRestore,
  onSaveSettings,
  backupDestinations = [],
  localAddress,
  kit,
  backupRecoveryAction,
  previewPlan,
  onSaveLocation,
  deviceLocation,
  onLookupPlace,
  onPhonePosition,
  mapDataHref,
  finishLabel = 'Go to Home',
  spaceKits = [],
  onSaveSpace,
  onPairPhone,
  onCheckPhone,
  onReachState,
  basemap,
  networkHref,
  onSaveFeatures,
  onFinish,
  onLeave,
}: OnboardingProps) {
  const [d, setD] = useState<OnboardingDraft>(() => ({ ...emptyDraft(Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'), ...initial }));
  const steps = visibleSteps({ ownerConfigured, spaces: !!onSaveSpace && spaceKits.length > 0 });
  const [step, setStep] = useState(() => (typeof initialStep === 'number' ? initialStep : Math.max(0, steps.findIndex((x) => x.id === initialStep))));
  const [space, setSpace] = useState<{ name: string; placed: boolean }>();
  const [tried, setTried] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string>();
  const savingRef = useRef(false);
  const [kitConfirmed, setKitConfirmed] = useState(kit?.state === 'confirmed');
  const [kitSkipped, setKitSkipped] = useState(false);
  const [kitDownloaded, setKitDownloaded] = useState(!!initial?.backup?.kitSaved);
  const [cat, setCat] = useState<CategorySlug | 'all'>('all');
  const [site, setSite] = useState<SavedPlace>();
  const [phonePaired, setPhonePaired] = useState(false);
  const [phoneAt, setPhoneAt] = useState<{ lat: number; lon: number }>();
  // A paired phone that shares its position (with the owner's permission, in the phone app) moves its pin there.
  const phonePosition = useRef(onPhonePosition);
  phonePosition.current = onPhonePosition;
  const canLocatePhone = !!onPhonePosition;
  useEffect(() => {
    if (!phonePaired || !canLocatePhone) return;
    let live = true;
    const ask = () => phonePosition.current?.().then((p) => { if (live && p) setPhoneAt(p); }, () => undefined);
    void ask();
    const timer = setInterval(ask, 15_000);
    return () => { live = false; clearInterval(timer); };
  }, [phonePaired, canLocatePhone]);
  const [reachNow, setReachNow] = useState<ReachStatus>();
  const [mapPlay, setMapPlay] = useState(0);
  const [drawing, setDrawing] = useState(false);
  // The "drawing" announcement lasts as long as the beat (motion.signature, 1.6 s) or until Escape.
  useEffect(() => {
    if (!mapPlay) return;
    setDrawing(true);
    const done = () => setDrawing(false);
    const timer = setTimeout(done, 1600);
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') done(); };
    document.addEventListener('keydown', esc);
    return () => { clearTimeout(timer); document.removeEventListener('keydown', esc); };
  }, [mapPlay]);
  // The signature beat ("Drawing your map", map concept step 4) shows as its own card only when motion
  // can play: with reduced motion, or where nothing animates, the map simply appears and the step goes on.
  const canAnimate = typeof HTMLElement !== 'undefined' && typeof HTMLElement.prototype.animate === 'function';
  const askDevice = useMemo(() => deviceLocation ?? browserLocation(), [deviceLocation]);
  const heading = useRef<HTMLHeadingElement>(null);
  const stepCard = useRef<HTMLElement>(null);
  const changingStep = useRef(false);
  const reduced = useReducedMotion();
  const beat = drawing && !reduced && canAnimate;
  const first = useRef(true);
  const hadBeat = useRef(false);
  const ids = { name: useId(), place: useId(), tz: useId(), owner: useId(), kit: useId(), issues: useId() };
  const tzList = useMemo(() => timeZones ?? zones(), [timeZones]);
  const offer = useMemo(() => offerable(apps), [apps]);

  const s = steps[step]!;
  const [planResults, setPlanResults] = useState(new Map<string, boolean>());
  const recordPlan = useCallback((appId: string, ok: boolean) => {
    setPlanResults((results) => new Map(results).set(appId, ok));
  }, []);
  const requests = s.id === 'done' ? finishRequests(d) : [];
  const plansPending = !!previewPlan && requests.some((r) => !planResults.has(r.params.app_id));
  // Reach from anywhere is read from the box when the owner gets to "A few new things"; if it cannot be read, nothing is shown.
  const onFeatures = s.id === 'features';
  useEffect(() => {
    if (!onFeatures || !onReachState) return;
    let live = true;
    onReachState().then((r) => { if (live) setReachNow(r); }, () => undefined);
    return () => { live = false; };
  }, [onFeatures, onReachState]);
  const destinationKind = { usb: 'usb', peer: 'box', s3: 's3', later: undefined }[d.backup.destination];
  const matchingDestinations = backupDestinations.filter((destination) => destination.kind === destinationKind);
  const selectedDestination = matchingDestinations.find((destination) => destination.id === d.backup.destinationId);
  const missingDestination = d.backup.destination !== 'later' && !selectedDestination;
  const issues = onSaveSettings && s.id === 'backups'
    ? [
      ...(missingDestination ? ['Choose an existing backup destination or select Decide later.'] : []),
      ...(kit && !kitConfirmed && !kitSkipped ? ['Create and confirm your emergency kit first. Without it nobody can recover this box.'] : []),
    ]
    : stepIssues(s.id, d);
  const reach = onSaveSettings ? Math.min(step, steps.length - 2) : furthestReachable(d, steps);
  const at = (id: StepId) => steps.findIndex((x) => x.id === id);
  const set = (patch: Partial<OnboardingDraft>) => setD((x) => ({ ...x, ...patch }));

  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    heading.current?.focus();
    setTried(false);
  }, [step]);

  // After the beat card, focus moves to the step's own heading (HANDBACK: focus is never dropped).
  useEffect(() => {
    if (beat) hadBeat.current = true;
    else if (hadBeat.current) {
      hadBeat.current = false;
      heading.current?.focus();
    }
  }, [beat]);

  useEffect(() => {
    // The previous card's exit holds at opacity 0 until the next step has rendered, so it never flashes back.
    // During the beat card there is no form yet: the old card is already gone, so the exit waits for the step.
    const card = stepCard.current;
    if (!card) return;
    exiting.current?.cancel();
    exiting.current = undefined;
    // Forward steps arrive from the right, going back from the left (motion.scene), a short 12 px slide.
    const enter = animate(card, [{ opacity: 0, transform: `translate(${direction.current * 12}px, 6px)` }, { opacity: 1, transform: 'none' }],
      { duration: 240, fill: 'backwards', easing: 'ease-out' }, reduced);
    const content = card.querySelector('.oms-onb-body');
    const stagger = content && !reduced ? animate(content, [{ opacity: 0 }, { opacity: 1 }],
      { duration: 240, delay: 50, fill: 'backwards', easing: 'ease-out' }, false) : undefined;
    return () => { enter?.cancel(); stagger?.cancel(); };
  }, [s.id, reduced, beat]);

  const exiting = useRef<Animation | undefined>(undefined);
  const direction = useRef(1);
  const moveTo = async (target: number, arrived?: () => void) => {
    if (target === step || changingStep.current) return;
    direction.current = target > step ? 1 : -1;
    changingStep.current = true;
    const card = stepCard.current;
    const exit = card && animate(card, [{ opacity: 1 }, { opacity: 0 }],
      { duration: 140, fill: 'forwards', easing: 'ease-in' }, reduced);
    try {
      exiting.current = exit || undefined;
      if (exit) await exit.finished;
      if (steps[target]?.id === 'done') setPlanResults(new Map());
      setStep(target);
      arrived?.();
    } catch {
      // The card was removed before completing this transition.
      exit?.cancel();
      exiting.current = undefined;
    } finally {
      changingStep.current = false;
    }
  };

  // The hand-off (HANDBACK O6), played only after the finish work succeeded: the steps column fades out
  // while the map grows a little toward the desktop Map window that opens next. The wizard is inert while
  // it leaves, and the end state is pinned inline so nothing blinks back before it unmounts (reduced
  // motion drops `fill`). Escape finishes it early.
  const root = useRef<HTMLDivElement>(null);
  const handOff = async () => {
    const wizard = root.current;
    if (!wizard) return;
    wizard.inert = true;
    const steps = wizard.querySelector<HTMLElement>('.oms-onb-main');
    const bar = wizard.querySelector<HTMLElement>('.oms-onb-bar');
    const desk = wizard.querySelector<HTMLElement>('.oms-onb-side');
    // The desktop built beside the setup grows to fill the screen, so the real desktop behind it is
    // reached without a cut: transform and opacity only, 480 ms. With reduced motion it is a fade.
    let zoom = 'none';
    if (desk) {
      const r = desk.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) {
        const k = Math.max(window.innerWidth / r.width, window.innerHeight / r.height);
        zoom = `translate(${Math.round(window.innerWidth / 2 - (r.left + r.width / 2))}px, ${Math.round(window.innerHeight / 2 - (r.top + r.height / 2))}px) scale(${k.toFixed(3)})`;
      }
    }
    const run = [
      steps && animate(steps, [{ opacity: 1 }, { opacity: 0 }], { duration: 320, easing: 'linear', fill: 'forwards' }, reduced),
      bar && animate(bar, [{ opacity: 1 }, { opacity: 0 }], { duration: 320, easing: 'linear', fill: 'forwards' }, reduced),
      desk && !reduced ? animate(desk, [{ transform: 'none', opacity: 1 }, { transform: zoom, opacity: 0.0 }], { duration: 480, easing: 'cubic-bezier(.45,0,.2,1)', fill: 'forwards' }, reduced) : undefined,
    ];
    await Promise.all(run.map((a) => a?.finished.catch(() => undefined)));
    if (steps) steps.style.opacity = '0';
    if (bar) bar.style.opacity = '0';
    if (desk && !reduced) { desk.style.transform = zoom; desk.style.opacity = '0'; }
  };

  const next = async (e?: FormEvent, skip = false) => {
    e?.preventDefault();
    if (savingRef.current || changingStep.current || plansPending) return;
    if (issues.length && !skip) {
      setTried(true);
      return;
    }
    savingRef.current = true;
    setSaving(true);
    setSaveError(undefined);
    try {
      if (s.id === 'backups') await onSaveSettings?.(d);
      if (s.id === 'address' && !skip && d.location && onSaveLocation && !site) setSite(await onSaveLocation(d));
      if (s.id === 'spaces' && skip && !space) set({ spaceKit: undefined });
      if (s.id === 'spaces' && !skip && d.spaceKit && onSaveSpace && !space) setSpace(await onSaveSpace(d.spaceKit, site));
      if (s.id === 'features' && !skip) await onSaveFeatures?.(d);
      if (s.id === 'done') {
        // The finish work first, with "Saving…" showing; a failure keeps the owner here with the reason.
        await onFinish(d, previewPlan ? requests.filter((r) => planResults.get(r.params.app_id)) : requests);
        if (onLeave) {
          await handOff();
          onLeave();
        }
      }
      else {
        // Naming the place is what the map was waiting for: it draws itself as its own beat, shown in the
        // same render as the next step so the next step's card never flashes before the beat card.
        await moveTo(Math.min(step + 1, steps.length - 1), s.id === 'box' ? () => { setDrawing(true); setMapPlay((n) => n + 1); } : undefined);
      }
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : 'Settings were not saved. Try again.');
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  };

  const nameErr = d.boxName || tried ? validateBoxName(d.boxName) : null;

  const body = (() => {
    switch (s.id) {
      case 'box':
        return (
          <>
            <Field id={ids.place} label="Place name" hint="Shown on your Map and your phone. For example Rivera Home, the farm, the shop.">
              <input
                id={ids.place}
                className="oms-input"
                value={d.placeName}
                placeholder="Home"
                maxLength={128}
                autoComplete="off"
                aria-describedby={`${ids.place}-msg`}
                onChange={(e) => set({ placeName: e.target.value })}
              />
            </Field>
            <Field id={ids.name} label="Box name" error={nameErr} hint={onSaveSettings ? (localAddress
              ? <>Current local address <strong>{localAddress}</strong>. The display name does not change it.</>
              : 'Software display name only. This does not change the network hostname.') : <>People on your network open it at <strong>{(d.boxName || 'your-name') + '.local'}</strong></>}>
              <div className="oms-input-wrap">
                <ShellIcon name="box" size={18} />
                <input
                  id={ids.name}
                  className="oms-input"
                  value={d.boxName}
                  placeholder="home-hub"
                  autoComplete="off"
                  spellCheck={false}
                  aria-invalid={!!nameErr}
                  aria-describedby={`${ids.name}-msg`}
                  onChange={(e) => set({ boxName: e.target.value.toLowerCase().replace(/\s+/g, '-') })}
                  onBlur={(e) => {
                    if (validateBoxName(e.target.value)) set({ boxName: slugifyBoxName(e.target.value) });
                  }}
                />
                {!onSaveSettings && <span className="oms-input-suffix">.local</span>}
              </div>
            </Field>
            <div className="oms-suggest" role="group" aria-label="Suggestions">
              {['home-hub', 'family-box', 'workshop'].map((n) => (
                <button key={n} type="button" className="oms-chip" aria-pressed={d.boxName === n} onClick={() => set({ boxName: n })}>
                  {n}
                </button>
              ))}
            </div>
            <Field id={ids.tz} label="Time zone" hint={onSaveSettings ? 'The box clock switches to this zone once you approve the request in Approvals; automatic updates and backups then run at night here.' : 'Backups, updates and quiet hours follow this clock.'}>
              <select id={ids.tz} className="oms-input oms-select" value={d.timeZone} aria-describedby={`${ids.tz}-msg`} onChange={(e) => set({ timeZone: e.target.value })}>
                {!tzList.includes(d.timeZone) && <option value={d.timeZone}>{d.timeZone}</option>}
                {tzList.map((z) => (
                  <option key={z} value={z}>
                    {z.replace(/_/g, ' ')}
                  </option>
                ))}
              </select>
            </Field>
          </>
        );
      case 'welcome':
        return (
          <>
            <BrandMark className="oms-onb-welcome-mark" size={56} />
            <p>
              This box runs on your own network{localAddress ? <>, at <strong>{localAddress}</strong></> : ''}. There is no cloud account, and nothing leaves your home unless you say so.
            </p>
            <p>It keeps your files, photos and backups at home, runs apps in containers, links your own devices in a private mesh, and lets AI ask while only you approve.</p>
            <p>About five minutes. Most steps can be skipped and changed later. You end on your own map with this box on it.</p>
            {onRestore && (
              <button type="button" className="oms-linkbtn" onClick={onRestore}>
                <ShellIcon name="backups" size={16} /> Moving from another OneMind? Restore from a backup instead
              </button>
            )}
          </>
        );
      case 'spaces':
        return <SpacesStep kits={spaceKits} value={d.spaceKit} placeName={site?.name ?? (d.location ? d.placeName.trim() || 'Home' : undefined)} placeSaved={!!site} saved={space} onChange={(spaceKit) => set({ spaceKit })} />;
      case 'features':
        return <FeaturesStep theme={d.theme} brief={d.brief} canSaveBrief={!!onSaveFeatures} networkHref={networkHref} onPairPhone={onPairPhone}
          onCheckPhone={onCheckPhone} onPaired={() => setPhonePaired(true)} alreadyPaired={phonePaired} reach={reachNow}
          onTheme={(theme) => { set({ theme }); onThemeChange(theme); }} onBrief={(brief) => set({ brief })} />;
      case 'address':
        return site ? (
          <div className="oms-note om-tone-ok" role="status">
            <ShellIcon name="check" size={16} />
            <span>
              {site.status === 'saved' ? 'Saved on this box as your first place' : 'A place with this name was already saved on this box; it was kept as it is'}:{' '}
              <strong>{site.name}</strong>{site.address && <>, {site.address}</>}{site.location && <> · {formatLocation(site.location)}</>}. The Map opens on it.
            </span>
          </div>
        ) : (
          <AddressStep address={d.address} location={d.location} deviceLocation={askDevice} lookupPlace={onLookupPlace} onChange={(patch) => set(patch)} />
        );
      case 'decide':
        return <DecideStep answer={d.practice} onAnswer={(practice) => set({ practice })} install={d.starterApps.map((id) => offer.find((a) => a.id === id)?.name).find(Boolean)} installDone={d.practiceInstall} onInstall={() => set({ practiceInstall: true })} />;
      case 'owner':
        return (
          <>
            <Field id={ids.owner} label="Your name" error={tried && !d.ownerName.trim() ? 'Enter your name.' : null} hint="Shown on Home and next to every approval you make.">
              <input
                id={ids.owner}
                className="oms-input"
                value={d.ownerName}
                autoComplete="name"
                placeholder="Dana"
                maxLength={64}
                aria-describedby={`${ids.owner}-msg`}
                onChange={(e) => set({ ownerName: e.target.value })}
              />
            </Field>
            <div className={cx('oms-passkey', d.passkey === 'registered' && 'oms-passkey-done', d.passkey === 'failed' && 'oms-passkey-bad')}>
              <span className="oms-passkey-icon">
                <ShellIcon name={d.passkey === 'registered' ? 'check' : 'passkey'} size={28} />
              </span>
              <div className="oms-passkey-text">
                <p className="oms-passkey-title">{d.passkey === 'registered' ? 'Passkey saved' : 'Sign in with a passkey'}</p>
                <p className="om-hint">
                  {d.passkey === 'registered'
                    ? 'You are the owner. Only you can approve changes. Add a second device later in Settings.'
                    : 'Your device unlock (fingerprint, face or PIN) or a security key proves it is you. There is no password to leak or forget.'}
                </p>
                {d.passkey === 'failed' && <p className="oms-field-msg">The passkey was not saved. Try again, or use a security key.</p>}
                {!onCreatePasskey && <p className="oms-field-msg">Use a browser and connection that support passkeys to continue.</p>}
              </div>
              {d.passkey !== 'registered' && (
                <button
                  type="button"
                  className="om-btn om-btn-primary"
                  aria-busy={d.passkey === 'waiting' || undefined}
                  disabled={!onCreatePasskey || d.passkey === 'waiting'}
                  onClick={async () => {
                    if (!onCreatePasskey) return;
                    set({ passkey: 'waiting' });
                    const ok = await onCreatePasskey().catch(() => false);
                    set({ passkey: ok ? 'registered' : 'failed' });
                  }}
                >
                  {d.passkey === 'waiting' ? <span className="om-spinner" aria-hidden="true" /> : <ShellIcon name="passkey" size={18} />}
                  {d.passkey === 'waiting' ? 'Waiting for your device…' : 'Create passkey'}
                </button>
              )}
            </div>
            <ul className="oms-facts-list">
              <li>
                <ShellIcon name="approvals" size={16} /> Agents and family members can ask for changes. Only the owner approves.
              </li>
              <li>
                <ShellIcon name="lock" size={16} /> {onSaveSettings ? 'Recovery keys are managed separately by the secure backup flow, not this settings wizard.' : `Lost every device? The emergency kit you save in step ${at('backups') + 1} recovers the owner.`}
              </li>
            </ul>
          </>
        );
      case 'appearance':
        return (
          <>
            <fieldset className="oms-fieldset">
              <legend className="oms-label">Theme</legend>
              <div className="oms-theme-cards">
                {(['system', 'light', 'dark'] as ThemeChoice[]).map((t) => (
                  <label key={t} className={cx('oms-theme-card', d.theme === t && 'oms-on')}>
                    <input
                      type="radio"
                      name="oms-theme"
                      value={t}
                      checked={d.theme === t}
                      onChange={() => {
                        set({ theme: t });
                        onThemeChange(t);
                      }}
                    />
                    <ThemeThumb t={t} />
                    <span className="oms-theme-name">{t === 'system' ? 'Match device' : t === 'light' ? 'Light' : 'Dark'}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <fieldset className="oms-fieldset">
              <legend className="oms-label">Accent colour</legend>
              <div className="oms-swatches">
                {ACCENT_IDS.map((a) => (
                  <label key={a} className={cx('oms-swatch', d.accent === a && 'oms-on')} style={accentVars(a)}>
                    <input type="radio" name="oms-accent" value={a} checked={d.accent === a} onChange={() => {
                      set({ accent: a });
                      onAccentChange?.(a);
                    }} />
                    <span className="oms-swatch-dot" aria-hidden="true">
                      {d.accent === a && <ShellIcon name="check" size={16} />}
                    </span>
                    <span className="oms-swatch-name">{accentName(a)}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <div className="oms-preview" aria-label="Preview" role="group">
              <div className="oms-preview-head">
                <span className="oms-preview-dot" />
                <strong>{d.boxName || 'home-hub'}</strong>
                <StatusPill tone="ok" label="Online" />
              </div>
              <p className="om-hint">Good evening{d.ownerName.trim() ? `, ${d.ownerName.trim()}` : ''}. Everything is running.</p>
              <div className="oms-preview-row">
                <span className="om-btn om-btn-primary om-btn-sm" aria-hidden="true">
                  Approve
                </span>
                <span className="om-btn om-btn-secondary om-btn-sm" aria-hidden="true">
                  Deny
                </span>
                <a href="#preview" tabIndex={-1} onClick={(e) => e.preventDefault()} aria-hidden="true">
                  See details
                </a>
              </div>
            </div>
            <p className="om-hint">Change these any time in Settings → Appearance. Contrast is checked for every accent in light and dark.</p>
          </>
        );
      case 'apps': {
        const counts = categoryCounts(offer, CATEGORY_ORDER);
        const list = cat === 'all' ? offer : offer.filter((a) => a.category === cat);
        const rec = cat === 'all' ? list.filter((a) => a.recommended) : [];
        const rest = cat === 'all' ? list.filter((a) => !a.recommended) : list;
        const used = selectedMemoryMb(offer, d.starterApps);
        const over = hub ? used > hub.freeMemoryMb : false;
        const card = (a: StarterApp) => {
          const on = d.starterApps.includes(a.id);
          const cls = deployClass(a.deployClass);
          return (
            <li key={a.id}>
              <label className={cx('oms-app', on && 'oms-on')}>
                <input type="checkbox" checked={on} onChange={() => set({ starterApps: toggleApp(d.starterApps, a.id) })} />
                <AppGlyph name={a.name} slug={a.category} />
                <span className="oms-app-text">
                  <span className="oms-app-name">{a.name}</span>
                  <span className="oms-app-tag">{a.tagline}</span>
                  <span className="oms-app-meta">
                    <StatusPill tone={cls.tone} label={deployClassLabel(a.deployClass, a.plugin)} dot={false} />
                    <span>{mb(a.minMemoryMb)}</span>
                  </span>
                </span>
                <span className="oms-check" aria-hidden="true">
                  <ShellIcon name="check" size={16} />
                </span>
              </label>
            </li>
          );
        };
        return (
          <>
            <div className="oms-cats" role="group" aria-label="Categories">
              <button type="button" className="oms-chip" aria-pressed={cat === 'all'} onClick={() => setCat('all')}>
                <ShellIcon name="apps" size={16} /> All <span className="oms-chip-n">{offer.length}</span>
              </button>
              {counts.map(({ slug, count }) => {
                const c = category(slug)!;
                return (
                  <button key={slug} type="button" className="oms-chip" aria-pressed={cat === slug} onClick={() => setCat(slug)}>
                    <ShellIcon name={c.icon} size={16} /> {c.name} <span className="oms-chip-n">{count}</span>
                  </button>
                );
              })}
            </div>
            {rec.length > 0 && (
              <section aria-labelledby={`${ids.issues}-rec`} className="oms-app-sec">
                <h2 id={`${ids.issues}-rec`} className="oms-sec-title">
                  <ShellIcon name="agent" size={16} /> Recommended for this box
                </h2>
                <ul className="oms-apps">{rec.map(card)}</ul>
              </section>
            )}
            <section aria-labelledby={`${ids.issues}-all`} className="oms-app-sec">
              <h2 id={`${ids.issues}-all`} className="oms-sec-title">
                {cat === 'all' ? 'More apps' : category(cat)!.name}
              </h2>
              <ul className="oms-apps">{rest.map(card)}</ul>
            </section>
            <div className={cx('oms-tray', over ? 'om-tone-warn' : 'om-tone-neutral')} role="status">
              <ShellIcon name={over ? 'alert' : 'approvals'} size={18} />
              <span>
                {d.starterApps.length === 0 ? (
                  'None picked yet. You can add apps from the Market any time.'
                ) : (
                  <>
                    <strong>
                      {d.starterApps.length} {d.starterApps.length === 1 ? 'app' : 'apps'}
                    </strong>{' '}
                    · about {mb(used)} memory{hub ? ` of ${mb(hub.freeMemoryMb)} free` : ''}. {over ? 'More than the hub has free: some will wait for another node.' : 'Each becomes an install request you approve on Home.'}
                  </>
                )}
              </span>
            </div>
          </>
        );
      }
      case 'backups':
        return (
          <>
            <fieldset className="oms-fieldset" disabled={saving}>
              <legend className="oms-label">Where should backups go?</legend>
              <div className="oms-dests">
                {DESTS.map((x) => (
                  <label key={x.id} className={cx('oms-dest', d.backup.destination === x.id && 'oms-on', x.id === 'later' && 'oms-dest-later')}>
                    <input type="radio" name="oms-dest" value={x.id} checked={d.backup.destination === x.id} onChange={() => set({ backup: { ...d.backup, destination: x.id, destinationId: undefined } })} />
                    <span className="oms-dest-icon">
                      <ShellIcon name={x.icon} size={20} />
                    </span>
                    <span className="oms-dest-text">
                      <span className="oms-dest-title">{x.title}</span>
                      <span className="oms-dest-body">{onSaveSettings && x.id === 'later' ? 'Save no destination preference. Existing backup settings stay unchanged.' : x.id === 'usb' && hub?.usbDisk ? `Found: ${hub.usbDisk}. ${x.body}` : x.body}</span>
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>
            {onSaveSettings && <>
              <p className="om-hint">Saving a choice does not enable backups. Destinations and recovery keys are managed by the secure backup flow; existing protection and schedules stay unchanged.</p>
              {d.backup.destination !== 'later' && <Field id={`${ids.kit}-destination`} label="Existing backup destination"
                hint={matchingDestinations.length === 0 ? 'Choose Decide later to finish setup and configure a destination from Backups.' : undefined}>
                <select disabled={saving || matchingDestinations.length === 0} id={`${ids.kit}-destination`} className="oms-input"
                  aria-describedby={matchingDestinations.length === 0 ? `${ids.kit}-destination-msg` : undefined}
                  aria-invalid={tried && missingDestination || undefined} value={selectedDestination?.id ?? ''}
                  onChange={(e) => set({ backup: { ...d.backup, destinationId: e.target.value || undefined } })}>
                  <option value="" disabled>Choose a destination</option>
                  {matchingDestinations.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
                </select>
              </Field>}
            </>}
            {!onSaveSettings && d.backup.destination === 'later' && (
              <p className="oms-note om-tone-warn">
                <ShellIcon name="alert" size={16} /> Until you choose, a disk failure loses your data. Home will remind you.
              </p>
            )}
            {onSaveSettings && kit && <RecoveryKit kit={kit} onConfirmed={() => setKitConfirmed(true)} onSkip={() => setKitSkipped(true)} />}
            {backupRecoveryAction}
            {!onSaveSettings && <section className="oms-kit" aria-labelledby={`${ids.kit}-t`}>
              <div className="oms-kit-art" aria-hidden="true">
                <ShellIcon name="key" size={30} />
              </div>
              <div className="oms-kit-text">
                <h2 id={`${ids.kit}-t`} className="oms-kit-title">
                  Emergency kit <span className="oms-req">Required</span>
                </h2>
                <p className="om-hint">
                  One page with your <strong>owner recovery key</strong> and <strong>backup key</strong>. If this box dies or you lose every device, it is the only way back in. OneMind cannot recover it for you.
                </p>
                <div className="oms-kit-actions">
                  <button
                    type="button"
                    className={cx('om-btn', kitDownloaded ? 'om-btn-secondary' : 'om-btn-primary')}
                    onClick={() => {
                      onDownloadKit?.();
                      setKitDownloaded(true);
                    }}
                  >
                    <ShellIcon name={kitDownloaded ? 'check' : 'download'} size={18} />
                    {kitDownloaded ? 'Downloaded · download again' : 'Download emergency kit (PDF)'}
                  </button>
                </div>
                <label className={cx('oms-confirm', !kitDownloaded && 'oms-confirm-off', tried && !d.backup.kitSaved && 'oms-confirm-bad')}>
                  <input
                    type="checkbox"
                    checked={d.backup.kitSaved}
                    disabled={!kitDownloaded}
                    aria-describedby={`${ids.kit}-why`}
                    onChange={(e) => set({ backup: { ...d.backup, kitSaved: e.target.checked } })}
                  />
                  <span>I printed it or saved it somewhere safe, away from this box.</span>
                </label>
                <p id={`${ids.kit}-why`} className="oms-field-hint">
                  {kitDownloaded ? 'This step cannot be skipped.' : 'Download the kit first. This step cannot be skipped.'}
                </p>
              </div>
            </section>}
          </>
        );
      case 'done': {
        return (
          <>
            <div className="oms-done-art" aria-hidden="true">
              <svg viewBox="0 0 160 160" width="132" height="132">
                <circle className="oms-done-ring oms-done-ring-3" cx="80" cy="80" r="76" />
                <circle className="oms-done-ring oms-done-ring-2" cx="80" cy="80" r="58" />
                <circle className="oms-done-core" cx="80" cy="80" r="40" />
                <Check className="oms-done-check" x={54} y={54} size={52} strokeWidth={3.2} />
              </svg>
            </div>
            <dl className="oms-summary">
              <div>
                <dt>Place</dt>
                <dd>
                  <span>
                    {site ? (
                      <><strong>{site.name}</strong>{site.location && <> · {formatLocation(site.location)}</>} · {site.status === 'saved' ? 'saved on this box' : 'already on this box, kept as it was'}</>
                    ) : (
                      <><strong>{d.placeName.trim() || 'Home'}</strong>
                        {d.location ? <> · {formatLocation(d.location)} · {onSaveLocation ? 'not saved' : 'on your map'}</> : ' · no position yet; draw it later on the Map'}</>
                    )}
                  </span>
                </dd>
              </div>
              {steps.some((x) => x.id === 'spaces') && <div>
                <dt>First Space</dt>
                <dd>{space ? <><strong>{space.name}</strong> · {space.placed ? 'its place is on your map' : 'no place yet'}</> : 'Not now. Add Spaces from the dock any time.'}</dd>
              </div>}
              <div>
                <dt>Approvals</dt>
                <dd>{d.practice === 'approved' ? 'You approved the practice request' : d.practice === 'denied' ? 'You said no to the practice request' : 'Practice skipped'} · AI can ask, only you approve</dd>
              </div>
              {onSaveFeatures && <div>
                <dt>Brief</dt>
                <dd>{d.brief ? 'On: Overview greets you with what needs you' : 'Off: turn it on again from Overview'}</dd>
              </div>}
              <div>
                <dt>Box</dt>
                <dd>
                  <span>
                    <strong>{d.boxName}</strong>{!onSaveSettings && '.local'} · {d.timeZone.replace(/_/g, ' ')}
                  </span>
                </dd>
              </div>
              {(!ownerConfigured || d.ownerName.trim()) && <div>
                <dt>Owner</dt>
                <dd>
                  {d.ownerName.trim()}{!ownerConfigured && <> · <StatusPill tone="ok" label="Passkey saved" /></>}
                </dd>
              </div>}
              <div>
                <dt>Look</dt>
                <dd>
                  <span className="oms-mini-swatch" style={accentVars(d.accent)} aria-hidden="true" />
                  {accentName(d.accent)} · {d.theme === 'system' ? 'matches your device' : d.theme}{onSaveFeatures && ' · your phone and Mac follow it'}
                </dd>
              </div>
              <div>
                <dt>Backups</dt>
                <dd>
                  {onSaveSettings ? `${d.backup.destinationId ? 'Existing destination selected' : 'Destination choice left for later'}. ${kitConfirmed ? 'Emergency kit confirmed.' : kitSkipped ? 'Emergency kit skipped for now. Create it from Backups.' : 'This does not enable backups or issue a recovery kit.'}` : <>{d.backup.destination === 'later' ? <StatusPill tone="warn" label="Not set up" /> : DESTS.find((x) => x.id === d.backup.destination)!.title} · emergency kit saved</>}
                </dd>
              </div>
              <div>
                <dt>Starter apps</dt>
                <dd>{requests.length === 0 ? 'None. Browse the Market from Home.' : previewPlan ? 'Apps with a plan go to Approvals.' : `${requests.length} install ${requests.length === 1 ? 'request' : 'requests'} will wait for you on Home`}
                  {previewPlan && requests.map((r) => <PlanLine key={r.params.app_id} appId={r.params.app_id} name={apps.find((a) => a.id === r.params.app_id)?.name ?? r.params.app_id} previewPlan={previewPlan} onSettled={recordPlan} />)}
                </dd>
              </div>
            </dl>
            {!ownerConfigured && <details className="oms-twin">
              <summary>Set up the next box from a terminal</summary>
              <p className="om-hint">The same steps, headless (planned verb; the passkey step stays interactive):</p>
              <pre className="om-code">
                <code>{initCommand(d)}</code>
              </pre>
            </details>}
          </>
        );
      }
    }
  })();

  const lede: Record<(typeof ONBOARDING_STEPS)[number]['id'], string> = {
    welcome: 'Your own box, at home. Setup draws your map as you go.',
    box: onSaveSettings ? 'The place name goes on your Map. The box name is a software display name and the time zone a preference; host settings stay unchanged.' : 'The place name shows on your Map and your phone. The box name is how you find it on your network.',
    address: 'Paste coordinates or a map link and your map moves there. Your address is kept on this box; OneMind looks nothing up online.',
    decide: 'Agents can read and ask. Nothing installs, deletes or moves without a person’s yes. The practice is optional, and nothing will happen.',
    owner: 'The owner approves every change: installs, updates, restores. Agents can only ask.',
    spaces: 'A Space is a desktop for one part of your life or work, with the panels it needs. Optional: pick one to start, or skip.',
    features: 'All optional, and each one lives in Network or Settings later.',
    appearance: 'Pick a theme and an accent. Everyone who signs in can choose their own later.',
    apps: 'Each app you tick becomes an install request and joins your dock, waiting. Nothing installs until you approve it.',
    backups: onSaveSettings ? 'Select an existing backup destination or decide later.' : 'A box without a backup is a box you can lose. Choose a destination and save your keys.',
    done: `${d.boxName || 'Your box'} is ready. Here is what you set up; next you land on your map.`,
  };

  // The recovery kit has its own form. On this step only the footer submits the wizard.
  const hasRecoveryKit = s.id === 'backups' && !!onSaveSettings && !!kit;
  const StepCard = hasRecoveryKit ? 'div' : 'form';
  const StepFooter = hasRecoveryKit ? 'form' : 'footer';

  return (
    <div ref={root} className={cx('oms-onb', beat && 'oms-onb-beating')} style={accentVars(d.accent)}>
      <h1 className="om-visually-hidden">Set up OneMind</h1>
      <div className="oms-onb-bar">
        <div className="oms-onb-brand">
          <BrandMark className="om-brand-mark" />
          <span>
            <span className="oms-onb-brand-name">{BRAND.shortName}</span>
            <span className="oms-onb-brand-sub">Setting up {d.boxName || 'a new box'}</span>
          </span>
        </div>
        <nav className="oms-onb-progress" aria-label="Setup progress">
          <span className="oms-onb-count">
            Step {step + 1} of {steps.length} · {s.short}
          </span>
          <ol className="oms-steps">
            {steps.map((x, i) => {
              const done = i < step && (onSaveSettings && x.id === 'backups' || stepIssues(x.id, d).length === 0);
              const can = !saving && i <= Math.max(reach, step) && i !== step && !(onSaveSettings && x.id === 'done');
              return (
                <li key={x.id} className={cx('oms-step', i === step && 'oms-step-on', done && 'oms-step-done')}>
                  <button type="button" className="oms-step-btn" aria-current={i === step ? 'step' : undefined} disabled={!can} onClick={() => void moveTo(i)}>
                    <span className="oms-step-num" aria-hidden="true">
                      {done ? <ShellIcon name="check" size={14} /> : i + 1}
                    </span>
                    <span className="oms-step-name">
                      {x.title}
                      {done && <span className="om-visually-hidden"> (done)</span>}
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
        </nav>
      </div>
      <aside className="oms-onb-side" aria-label="Your map">
        <SetupDesktop
          boxName={d.boxName}
          placeName={d.placeName}
          location={d.location}
          space={space?.placed ? space.name : undefined}
          stage={{ spaces: step > at('box'), place: !!d.location && step > at('box'), approvals: step >= at('apps'), dock: step >= at('apps') || phonePaired }}
          apps={step >= at('apps') ? d.starterApps.map((id) => offer.find((x) => x.id === id)).filter((x): x is StarterApp => !!x).map(({ id, name, category }) => ({ id, name, category })) : []}
          phone={phonePaired}
        >
          <SetupMap
            boxName={d.boxName}
            timeZone={d.timeZone}
            placeName={d.placeName}
            address={d.address}
            location={d.location}
            drawn={step > at('box')}
            play={mapPlay}
            space={space?.placed ? space.name : undefined}
            approvals={step > at('decide') || d.practice !== 'none'}
            waiting={step >= at('apps') ? d.starterApps.length : 0}
            backup={step > at('backups') && d.backup.destination !== 'later'}
            ready={step > at('box')}
            phone={phonePaired}
            phoneAt={phoneAt}
            mapDataHref={mapDataHref}
            reach={step >= at('features') ? reachNow : undefined}
            basemap={basemap}
          />
        </SetupDesktop>
        <p className="om-visually-hidden" role="status">{drawing ? 'Your map is drawing itself. Press Escape to skip the animation.' : ''}</p>
        {!ownerConfigured && <p className="oms-onb-side-foot">Everything here can also be done with <code>onemind init</code>.</p>}
      </aside>
      <div className="oms-onb-main">
        {beat ? (
          <section className="oms-onb-form oms-onb-beat" aria-labelledby="oms-onb-beat-title">
            <header className="oms-onb-head">
              <h2 ref={heading} id="oms-onb-beat-title" tabIndex={-1} className="oms-onb-title">Drawing your map</h2>
              <p className="oms-onb-lede">{d.placeName.trim() || 'Your place'} and this box as the first pin. Press Escape to skip.</p>
            </header>
            <footer className="oms-onb-foot">
              <span />
              <button type="button" className="om-btn om-btn-ghost" onClick={() => setDrawing(false)}>Skip animation</button>
            </footer>
          </section>
        ) : (
        <StepCard ref={(card: HTMLElement | null) => { stepCard.current = card; }} className="oms-onb-form" key={s.id}
          onSubmit={hasRecoveryKit ? undefined : next} noValidate={!hasRecoveryKit || undefined}>
          <header className="oms-onb-head">
            <h2 ref={heading} tabIndex={-1} className="oms-onb-title">
              {s.title}
            </h2>
            <p className="oms-onb-lede">{lede[s.id]}</p>
          </header>
          <div className="oms-onb-body">{body}</div>
          {saveError && <p role="alert">{saveError}</p>}
          {tried && issues.length > 0 && (
            <div className="oms-issues om-tone-bad" role="alert" id={ids.issues}>
              <ShellIcon name="alert" size={18} />
              <ul>
                {issues.map((i) => (
                  <li key={i}>{i}</li>
                ))}
              </ul>
            </div>
          )}
          <StepFooter className="oms-onb-foot" onSubmit={hasRecoveryKit ? next : undefined} noValidate={hasRecoveryKit || undefined}>
            {step > 0 ? (
              <button type="button" disabled={saving} className="om-btn om-btn-ghost" onClick={() => void moveTo(step - 1)}>
                Back
              </button>
            ) : (
              <span />
            )}
            <span className="oms-onb-foot-end">
              {((s.id === 'address' && !site) || (s.id === 'decide' && d.practice === 'none') || (s.id === 'spaces' && !space) || s.id === 'features') && (
                <button type="button" disabled={saving} className="om-btn om-btn-ghost" onClick={() => void next(undefined, true)}>
                  Skip
                </button>
              )}
              <button type="submit" disabled={saving || plansPending} aria-busy={saving || plansPending || undefined} className="om-btn om-btn-primary oms-onb-next" aria-describedby={tried && issues.length ? ids.issues : undefined}>
                {saving ? 'Saving…' : s.id === 'done' ? finishLabel : s.id === 'backups' ? 'Finish setup' : s.id === 'welcome' ? 'Start'
                  : s.id === 'box' ? 'Draw my map' : s.id === 'address' && d.location && onSaveLocation && !site ? 'Save my place'
                  : s.id === 'spaces' && d.spaceKit && !space ? 'Create this Space' : 'Continue'}
                <ShellIcon name="arrow" size={18} />
              </button>
            </span>
          </StepFooter>
        </StepCard>
        )}
      </div>
    </div>
  );
}

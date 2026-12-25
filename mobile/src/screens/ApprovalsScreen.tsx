// SPDX-License-Identifier: Apache-2.0
import { Fragment, useContext, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { SafeAreaView } from 'react-native-safe-area-context';
import { NavigationContext, NavigationRouteContext } from '@react-navigation/native';
import type { TabParams } from '../nav';
import type { components } from '@onemind/sdk';
import { OP, type OneMindApi } from '../api/client';
import { pulse } from '../device/haptics';
import { HoldButton, requiresHold } from '../ui/HoldButton';
import { TwoPane } from '../ui/TwoPane';
import { useTwoPane } from '../ui/layout';
import { approvalKeyNative, type ApprovalKeyNative } from '../../modules/onemind-approval-key';
import { forget, keyRemembers } from '../approvalKey';
import { ApprovalKeySection, useApprovalKey } from '../approvalKey/ApprovalKeySection';
import { Pressable, Text, TextInput, View } from 'react-native';
import type { Action, AppSecrets, ApproveBody, ApproveOptions, Risk, SecretValues } from '../api/types';
import { sealInstallSecrets, secretsToAsk } from '../lib/installSecrets';
import { InstallSecretsForm } from './InstallSecretsForm';
import { useHubData, useNow } from '../data';
import { useDeepGate } from '../lock/deepAction';
import { actionTitle, approveAndRemember, decide, deepCheckFor, isPending, keyCovers, keyMayRemember, principalLabel, rememberOffer, sortByRecent, type Decision, type StepUp } from '../lib/approvals';
import { platformPasskeys } from '../lib/passkeys';
import { passkeysPossible } from '../lib/signin';
import { formatAgo, secondsSince } from '../lib/time';
import { summarizeAgents } from '../lib/people';
import { useSignedIn, type Ability } from '../session';
import { savedLine, useSavedApprovals } from '../sync/useSaved';
import { Badge, Button, Card, H1, Loading, Notice, P, Row, Screen, StateBadge, s, type Tone } from '../ui/bits';
import { font, radiusControl, space, touchTarget, useTheme } from '../ui/theme';

const RISK_TONE: Record<Risk, Tone> = { read: 'neutral', write: 'info', sensitive: 'warn', destructive: 'bad', actuate: 'bad' };

const SYSTEM_TITLES: Record<string, string> = {
  'system.restart': 'Restart the box',
  'system.shutdown': 'Shut down the box',
  'system.factory_reset': 'Factory reset the box',
};

function requestTitle(a: Action): string {
  return a.plan?.summary || (Object.hasOwn(SYSTEM_TITLES, a.type) ? SYSTEM_TITLES[a.type]! : actionTitle(a));
}

/** The request behind an open secrets form is still waiting and not expired (hub clock). */
function formStillOpen(id: string, actions: Action[] | undefined, hubNow: number): boolean {
  const a = actions?.find((x) => x.id === id);
  return !!a && isPending(a) && Date.parse(a.expires_at) > hubNow;
}

const SEGMENTS = ['Waiting', 'Decided', 'Agents'] as const;
type Segment = (typeof SEGMENTS)[number];
const DASHBOARD_APPROVAL = 'Review this request in the box dashboard on a device that can complete the required check.';

function isPhysicalApproval(a: Action): boolean {
  const physical = typeof a.approval === 'object' ? a.approval?.physical : undefined;
  return physical ?? (a.risk === 'actuate');
}

function riskLabel(a: Action) {
  if (a.risk === 'actuate' || (typeof a.approval === 'object' && a.approval?.physical)) return 'Moves a device';
  if (a.risk === 'destructive') return 'Cannot be undone';
  return a.risk && Object.hasOwn(RISK_TONE, a.risk) ? 'Can be undone' : 'Risk unknown';
}

function durationLabel(a: Action) {
  const planParams = a.plan && 'params' in a.plan ? a.plan.params : undefined;
  for (const source of [a.plan, planParams, a.params]) {
    if (!source || typeof source !== 'object') continue;
    const values = Object.entries(source);
    const minutes = values.find(([key]) => key === 'duration_min' || key === 'duration_minutes')?.[1];
    if (typeof minutes === 'number' && Number.isFinite(minutes) && minutes > 0) return `${minutes} min`;
    const seconds = values.find(([key]) => key === 'duration_s' || key === 'duration_seconds')?.[1];
    if (typeof seconds === 'number' && Number.isFinite(seconds) && seconds > 0) {
      return seconds % 60 === 0 ? `${seconds / 60} min` : `${seconds} s`;
    }
  }
  return undefined;
}

function expiryText(expiresAt: string, now: number) {
  const remaining = Date.parse(expiresAt) - now;
  if (!Number.isFinite(remaining)) return 'Expiry unavailable';
  if (remaining <= 0) return 'Expired';
  if (remaining < 60_000) return 'Less than 1 min left. If nobody answers, nothing is approved.';
  return `${Math.floor(remaining / 60_000)} min left. If nobody answers, nothing is approved.`;
}

/** `sha256:9a1e5c…8f7a`: enough to compare with the dashboard or CLI, short enough to read. */
export function shortHash(h: string | null | undefined): string | undefined {
  if (!h) return undefined;
  const [alg, hex] = h.includes(':') ? h.split(':', 2) : ['sha256', h];
  return hex && hex.length > 14 ? `${alg}:${hex.slice(0, 6)}…${hex.slice(-4)}` : h;
}

function List({ label, items }: { label: string; items: unknown[] | undefined }) {
  const t = useTheme();
  if (!items?.length) return null;
  return (
    <View style={{ gap: 2 }}>
      <Text style={{ color: t.muted, fontSize: 12 }}>{label}</Text>
      {items.slice(0, 8).map((x, i) => (
        <Text key={i} style={{ color: t.text, fontSize: 13 }}>
          • {typeof x === 'string' ? x : JSON.stringify(x)}
        </Text>
      ))}
      {items.length > 8 && <Text style={{ color: t.muted, fontSize: 12 }}>and {items.length - 8} more</Text>}
    </View>
  );
}

/** §12.4 plan: what will actually run. The approval is bound to its hash. */
function PlanBlock({ a, details }: { a: Action; details: boolean }) {
  const t = useTheme();
  const p = a.plan;
  const evidence = typeof a.approval === 'object' ? a.approval : undefined;
  const warnings = p?.warnings ?? [];
  const rollbackAt = p && 'rollback_at' in p && typeof p.rollback_at === 'string' ? new Date(p.rollback_at) : undefined;
  const rollback = rollbackAt && Number.isFinite(rollbackAt.getTime()) ? rollbackAt.toLocaleString() : undefined;
  if (!details && !evidence?.preview?.text && !evidence?.limits?.length && !warnings.length && !rollback) return null;
  return (
    <View testID={`plan-${a.id}`} style={{ gap: space.sm, borderTopWidth: 1, borderTopColor: t.border, paddingTop: space.sm }}>
      <Text style={{ color: t.text, fontWeight: '600' }}>What will happen</Text>
      {rollback && <Row label="Goes back at" value={rollback} />}
      {evidence?.preview?.text && <P small>{evidence.preview.text}</P>}
      {!!evidence?.limits?.length && (
        <List label="Limits" items={evidence.limits.map(({ name, value, unit }) => `${name} · ${value}${unit ? ` ${unit}` : ''}`)} />
      )}
      {warnings.map((w, i) => <Notice key={i} tone="warn" text={w} />)}
      {details && (
        <>
          <List label="Images" items={p?.images} />
          <List label="Storage" items={p?.volumes} />
          <List label="Machines" items={p?.nodes} />
          <List label="Objects" items={p?.objects} />
          {a.plan_sha256 && <Row label="Plan" value={shortHash(a.plan_sha256)} />}
          <View style={{ backgroundColor: t.neutralBg, borderRadius: 8, padding: space.md }}>
            <P muted small>Exact request</P>
            <Text testID={`params-${a.id}`} style={{ color: t.text, fontFamily: 'monospace', fontSize: 13 }}>
              {exactParams(a)}
            </Text>
          </View>
        </>
      )}
    </View>
  );
}

/** The requester's own words. From an agent this is untrusted text, so it is labelled as such. */
function ReasonBlock({ a }: { a: Action }) {
  const t = useTheme();
  if (!a.reason) return null;
  const agent = a.requested_by?.kind === 'agent';
  return (
    <View testID={`reason-${a.id}`} style={{ backgroundColor: agent ? t.agentBg : t.neutralBg, borderRadius: 8, padding: space.md, gap: 4 }}>
      <Text style={{ color: agent ? t.agent : t.muted, fontSize: 12, fontWeight: '600' }}>
        {agent ? 'Reason given by the agent (its words, not checked by the hub)' : 'Reason given'}
      </Text>
      <Text style={{ color: t.text, fontSize: 14 }}>{a.reason}</Text>
    </View>
  );
}

/** The exact request, as the hub stores it: what is approved is what runs. */
export function exactParams(a: Action): string {
  return JSON.stringify({ type: a.type, params: a.params }, null, 2);
}

/** One line of the list pane on a wide window: the request and its risk; the chosen one is marked. */
function PendingRow({ a, selected, onSelect }: { a: Action; selected: boolean; onSelect: () => void }) {
  const t = useTheme();
  return (
    <Pressable accessibilityRole="button" accessibilityState={{ selected }} accessibilityLabel={`Review ${requestTitle(a)}`}
      onPress={onSelect} testID={`row-${a.id}`}
      style={{ minHeight: touchTarget, borderRadius: 12, borderWidth: selected ? 2 : 1, padding: space.md, gap: 2,
        borderColor: selected ? t.accent : t.border, backgroundColor: selected ? t.accentSoft : t.card }}>
      <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>{requestTitle(a)}</Text>
      <Text style={{ color: t.muted, fontSize: font.sm }}>{riskLabel(a)}</Text>
    </Pressable>
  );
}

type RememberOpts = ApproveOptions & { remember: NonNullable<ApproveOptions['remember']> };

/**
 * "Approve and remember": the rule exactly as the hub wrote it, and the proof it takes. The phone never writes or
 * edits the rule; the approval key signs the hash of these words, so what is read here is what is approved.
 */
function RememberSheet({ a, opts, keyOk, passkeysHere, busy, onConfirm, onCancel }: {
  a: Action; opts: RememberOpts; keyOk: boolean; passkeysHere: boolean; busy: boolean; onConfirm: () => void; onCancel: () => void;
}) {
  const t = useTheme();
  const mem = opts.remember;
  const withPassword = !!opts.password_available && !keyOk; // D-046: the password typed on the card
  const blocked = !keyOk && !passkeysHere && !withPassword;
  return (
    <Card testID={`remember-${a.id}`}>
      <Text accessibilityRole="header" style={{ color: t.text, fontSize: font.md, fontWeight: font.bold }}>Approve and remember</Text>
      <P muted small>The hub approves this request and keeps this rule, in its own words:</P>
      <View style={{ backgroundColor: t.neutralBg, borderRadius: 8, padding: space.md }}>
        <Text testID={`remember-summary-${a.id}`} style={{ color: t.text, fontSize: 14 }}>{mem.summary}</Text>
      </View>
      <Row label="Needs" value={mem.required_level} />
      <Text testID={`remember-proof-${a.id}`} style={{ color: t.text, fontSize: font.sm }}>{`Proof: ${mem.proof}.`}</Text>
      {!mem.phone_key.allowed && mem.phone_key.why && (
        <Notice testID={`remember-why-${a.id}`} text={`This phone's approval key cannot make this rule: ${mem.phone_key.why}.`} />
      )}
      {blocked && <Notice tone="warn" text="This rule needs a passkey, which this phone cannot give. Approve and remember it on the dashboard, or approve once." />}
      <View style={{ gap: space.sm }}>
        <Button testID={`remember-confirm-${a.id}`} disabled={busy || blocked} onPress={onConfirm}
          label={keyOk ? 'Approve and remember with biometrics' : withPassword ? 'Approve and remember with password' : 'Approve and remember with passkey'} />
        <Button testID={`remember-cancel-${a.id}`} label="Cancel" variant="secondary" disabled={busy} onPress={onCancel} />
      </View>
    </Card>
  );
}

function PendingCard({
  a,
  now,
  canDecide,
  busy,
  offline,
  keyed,
  expanded,
  onExpand,
  canSign,
  hasCredential,
  passkeysHere,
  passkeyReady,
  canSetUpKey,
  passwordOnly = false,
  password = '',
  onPassword,
  onDecide,
  onRemember,
}: {
  a: Action;
  now: number;
  canDecide: Ability;
  busy: boolean;
  offline: boolean;
  keyed: boolean;
  expanded: boolean;
  onExpand: () => void;
  canSign: boolean;
  hasCredential: boolean;
  /** This device can use an enrolled passkey or set one up for this box address. */
  passkeysHere: boolean;
  passkeyReady: boolean;
  canSetUpKey: boolean;
  /** D-045: the account has no passkey and no authenticator, so approving asks for the account password. */
  passwordOnly?: boolean;
  password?: string;
  onPassword?: (value: string) => void;
  onDecide: (a: Action, d: Decision, holdMs?: number) => void;
  /** Open the "Approve and remember" sheet (agent requests only; the hub decides whether a rule may cover it). */
  onRemember?: (a: Action) => void;
}) {
  const t = useTheme();
  const [details, setDetails] = useState(false);
  const expires = Date.parse(a.expires_at);
  const expired = !Number.isFinite(expires) || expires <= now;
  const hold = requiresHold(a);
  const off = busy || canDecide === 'no' || expired || offline;
  const physical = isPhysicalApproval(a);
  const needsOtherClient = physical && !passkeyReady;
  const needsPassword = passwordOnly && canSign && canDecide !== 'no' && !needsOtherClient;
  const approveOff = off || !canSign || !hasCredential || needsOtherClient || (needsPassword && !password);
  const keyForRequest = keyCovers(a) && !physical;
  const approveLabel = needsPassword ? 'Approve with password'
    : keyed && keyForRequest ? 'Approve with biometrics'
    : !keyed && passkeyReady ? 'Approve with passkey' : 'Approve';
  const isAgent = a.requested_by?.kind === 'agent';
  const title = requestTitle(a);
  const risk = riskLabel(a);
  const duration = durationLabel(a);
  const tone = a.risk ? RISK_TONE[a.risk] : 'neutral';
  if (!expanded) {
    return (
      <Pressable accessibilityRole="button" accessibilityState={{ expanded }} accessibilityLabel={`Review ${title}`}
        onPress={onExpand} testID={`expand-${a.id}`}>
        <Card testID={`pending-${a.id}`}>
          <P>{title} ›</P>
          <P muted small>{risk}</P>
        </Card>
      </Pressable>
    );
  }
  return (
    <Card testID={`pending-${a.id}`}>
      <View style={[s.row, { flexWrap: 'wrap' }]}>
        <View style={{ flexShrink: 1 }}>
          <P>{a.requested_by ? `${a.requested_by.id} asks` : 'Requester unavailable'}</P>
          {isAgent && <P muted small>AI agent · can ask, cannot act</P>}
        </View>
        <Badge label={`${hold ? '◆' : '○'} ${risk}`} tone={tone ?? 'neutral'} />
      </View>
      <Text accessibilityRole="header" style={{ color: t.text, fontSize: 22, fontWeight: font.bold }}>{title}</Text>
      <P muted small>Asked {formatAgo(secondsSince(a.created_at ?? '', now))}</P>
      <ReasonBlock a={a} />
      <Pressable accessibilityRole="button" accessibilityState={{ expanded: details }} testID={`details-${a.id}`}
        onPress={() => setDetails(!details)} style={{ minHeight: touchTarget, justifyContent: 'center' }}>
        <Text style={{ color: t.accent, fontSize: font.sm, fontWeight: font.semibold }}>{details ? 'Hide request details' : 'Review request details'}</Text>
      </Pressable>
      <PlanBlock a={a} details={details} />
      {canDecide !== 'no' && canSign && !needsOtherClient && keyed && (keyForRequest || passkeysHere) && (
        <P muted small>{keyForRequest
          ? "This phone's approval key signs after you confirm with your fingerprint or face. A PIN is not accepted."
          : 'This request may ask for your passkey instead of the approval key. Physical actions always take the passkey.'}</P>
      )}
      {needsPassword && (
        <View testID={`password-${a.id}`} style={{ gap: space.xs }}>
          <P muted small>Type your account password to approve. You can add an authenticator app or a passkey later on the dashboard, in Account and security.</P>
          <TextInput testID={`password-input-${a.id}`} accessibilityLabel="Your password" value={password}
            onChangeText={onPassword} placeholder="Your password" placeholderTextColor={t.subtle} secureTextEntry
            textContentType="password" autoComplete="password" autoCapitalize="none" autoCorrect={false} editable={!off}
            style={{ borderWidth: 1, borderRadius: radiusControl, paddingHorizontal: space.md, paddingVertical: space.md,
              fontSize: font.md, minHeight: touchTarget, color: t.text, borderColor: t.border, backgroundColor: t.card }} />
        </View>
      )}
      {canDecide !== 'no' && canSign && needsOtherClient && <Notice text={DASHBOARD_APPROVAL} />}
      {canDecide !== 'no' && canSign && !needsOtherClient && !hasCredential && (
        <Notice text={passkeysHere ? 'Add a passkey to approve from this phone.'
          : canSetUpKey && keyForRequest
            ? 'Choose Set up approval key below to use your fingerprint or face. If setup needs a stronger check, use the box dashboard. You can still refuse here.'
            : `This phone cannot approve this request yet. ${DASHBOARD_APPROVAL} You can still refuse here.`} />
      )}
      {canDecide !== 'no' && canSign && !needsOtherClient && keyed && !passkeysHere && !keyForRequest && (
        <Notice text="If the box asks for a stronger check, review this request in the box dashboard on a device that can complete it." />
      )}
      <View style={{ gap: space.sm }}>
        {hold ? (
          <HoldButton key={`${a.updated_at}:${a.plan_sha256}`} testID={`approve-${a.id}`}
            label={duration ? `Hold to approve ${duration}` : 'Hold to approve'} disabled={approveOff}
            onComplete={(holdMs) => onDecide(a, 'approve', holdMs)} />
        ) : (
          <Button testID={`approve-${a.id}`} label={approveLabel}
            disabled={approveOff} onPress={() => onDecide(a, 'approve')} />
        )}
        {!hold && isAgent && onRemember && (
          <Button testID={`remember-open-${a.id}`} label="Approve and remember" variant="secondary"
            disabled={approveOff} onPress={() => onRemember(a)} />
        )}
        <Button testID={`deny-${a.id}`} label="Refuse" variant="secondary" disabled={off} onPress={() => onDecide(a, 'deny')} />
      </View>
      <P muted small>{expiryText(a.expires_at, now)}</P>
    </Card>
  );
}

export function ApprovalsScreen({ keyNative = approvalKeyNative }: { keyNative?: ApprovalKeyNative } = {}) {
  const now = useNow();
  const t = useTheme();
  const { api, canDecide, markForbidden, features, me, connection } = useSignedIn();
  const hub = useHubData();
  const { hubOffsetMs, loading, reload, live } = hub;
  // G3b: with the box out of reach since the app opened, show the requests last saved on this phone, for reading only.
  // A saved copy can never be decided: the decision needs the box (and its signed challenge), so it stays disabled.
  const saved = useSavedApprovals();
  const fromSaved = hub.actions === undefined && !!saved;
  const actions = hub.actions ?? (fromSaved ? saved.value : undefined);
  const error = hub.error; // always set while a copy is shown, which keeps Approve and Refuse off
  const nav = useContext(NavigationContext);
  const twoPane = useTwoPane();
  useLayoutEffect(() => nav?.setOptions({ headerShown: false }), [nav]);
  const route = useContext(NavigationRouteContext);
  const { id: reviewId, reviewKey } = (route?.params as TabParams['Approvals']) ?? {};
  const deciding = useRef(false);
  const gate = useDeepGate();
  const [busy, setBusy] = useState<string>();
  const [msg, setMsg] = useState<{ text: string; ok: boolean }>();
  const hubNow = now + (hubOffsetMs ?? 0);
  const [selection, setSelection] = useState<{ reviewId?: string; reviewKey?: number; segment: Segment; id?: string }>();
  const canSign = features.has(OP.approveOptions);
  const hubUrl = connection.mode === 'live' ? connection.hubUrl : undefined;
  const key = useApprovalKey(keyNative, hubUrl);
  const passkeys = platformPasskeys();
  const passkeysSupported = passkeys?.supported() ?? false;
  const passkeyEnrolled = (me?.passkeys ?? 0) > 0;
  const passkeyReady = passkeyEnrolled && passkeysSupported;
  const passkeysHere = passkeysSupported && (passkeyEnrolled || (!!hubUrl && passkeysPossible(hubUrl)));
  const canSetUpKey = key.rec === null && !!hubUrl && features.has(OP.approverKeys) && keyNative?.status().biometrics === 'ok';
  // D-045 (founder, 2026-12-06): password-only approvals for now. A signed-in account with no passkey and no
  // authenticator approves by typing its password; the hub decides which requests that covers.
  const passwordOnly = !!me?.session && (me?.passkeys ?? 0) === 0 && !me?.totp && !key.signer;
  const [password, setPassword] = useState('');
  const hasCredential = passkeyReady || !!key.signer || passwordOnly;
  const ctx: StepUp = { features, passkeys, ownerHasPasskey: true, hubUrl, approvalKey: key.signer };
  // #528: the install secrets form, open for one request (the typed values live only inside the form).
  const [secretsForm, setSecretsForm] = useState<{ action: Action; secrets: AppSecrets; holdMs?: number; error?: string }>();
  const [sealing, setSealing] = useState(false);
  // Approve and remember: the hub's rule for one request, open until approved, refused or cancelled.
  const [remember, setRemember] = useState<{ action: Action; opts: RememberOpts }>();
  // #1706: only a key kept in secure hardware AND proven by the box (L2/L3) may approve and remember; the hub
  // checks the same and refuses with a plain reason, this only keeps the sheet honest.
  const keyInHardware = keyRemembers(key.rec);

  async function onRemember(a: Action) {
    if (deciding.current || busy !== undefined || error || canDecide === 'no') return;
    setBusy(a.id);
    setMsg(undefined);
    const r = await rememberOffer(api, a);
    setBusy(undefined);
    if (r.ok) setRemember({ action: a, opts: r.opts });
    else setMsg({ text: r.message, ok: false });
  }

  async function confirmRemember() {
    if (!remember || deciding.current || error) return;
    const { action: a, opts } = remember;
    deciding.current = true;
    setBusy(a.id);
    setMsg(undefined);
    // The approval key asks inside the system biometric prompt; the passkey path gets the explicit fresh check first.
    const kind = deepCheckFor(a, keyMayRemember(opts, ctx, keyInHardware));
    const ok = kind ? await gate.guard(kind, `Request ${a.id}`) : { ok: true as const };
    const withPassword = passwordOnly && !!password ? { ...ctx, password } : ctx;  // D-046: the password typed on the card
    const r = ok.ok ? await approveAndRemember(api, a, opts, withPassword, keyInHardware) : { ok: false as const, message: ok.message };
    if (withPassword !== ctx) setPassword('');
    if (!r.ok && 'forbidden' in r && r.forbidden) markForbidden();
    pulse(r.ok ? 'approved' : 'failed');
    setMsg({ text: r.message, ok: r.ok });
    setRemember(undefined);
    await reload();
    deciding.current = false;
    setBusy(undefined);
  }

  /** Approve: an install whose app needs owner-typed secrets opens the form first; everything else goes straight on. */
  async function onApprove(a: Action, holdMs?: number) {
    if (deciding.current || busy !== undefined || !canSign || !hasCredential || (requiresHold(a) && holdMs === undefined)) return;
    if (isPhysicalApproval(a) && !passkeyReady) return;
    let secrets: AppSecrets | undefined;
    try {
      secrets = await secretsToAsk(api, features, a);
    } catch (e) {
      setMsg({ text: `Could not read what ${requestTitle(a)} needs: ${e instanceof Error ? e.message : String(e)}. Nothing was approved.`, ok: false });
      return;
    }
    if (secrets) setSecretsForm({ action: a, secrets, holdMs });
    else await onDecide(a, 'approve', holdMs);
  }

  async function submitSecrets(values: SecretValues) {
    if (!secretsForm) return;
    const { action, secrets, holdMs } = secretsForm;
    setSealing(true);
    try {
      const sealed = await sealInstallSecrets(api, secrets, values);
      if (await onDecide(action, 'approve', holdMs, sealed)) setSecretsForm(undefined);
      else setSecretsForm((f) => f && { ...f, error: 'Nothing was approved. Type the secrets again to retry.' });
    } catch (e) {
      // Never echo the values: only the sealing step's own message.
      setSecretsForm((f) => f && { ...f, error: `Could not seal the secrets: ${e instanceof Error ? e.message : String(e)}` });
    } finally {
      setSealing(false);
    }
  }

  async function onDecide(a: Action, d: Decision, holdMs?: number, sealed?: ApproveBody['sealed']): Promise<boolean> {
    if (deciding.current || error || canDecide === 'no' || !(Date.parse(a.expires_at) > Date.now() + (hubOffsetMs ?? 0))) return false;
    if (d === 'approve' && (!canSign || !hasCredential || (requiresHold(a) && holdMs === undefined))) return false;
    // The gateway requires the hold duration alongside the signed approval. Leave the challenge,
    // plan binding and signer untouched. Only decorate the final write after the completed hold.
    const decisionApi = holdMs === undefined ? api : Object.assign(Object.create(api) as OneMindApi, {
      approveOptions: api.approveOptions.bind(api),
      approve(id: string, body?: ApproveBody) {
        const request = { ...body, hold_ms: holdMs } satisfies ApproveBody &
          Pick<components['schemas']['onemind_core__routers__actions__ApproveBody'], 'hold_ms'>;
        return api.approve(id, request);
      },
    });
    deciding.current = true;
    setBusy(a.id);
    setMsg(undefined);
    // Approving is a deeper action: a fresh fingerprint or face check, at this moment. The approval key already
    // asks inside the system biometric prompt; a passkey and every physical action get the explicit check first.
    const kind = d === 'approve' ? deepCheckFor(a, !!ctx.approvalKey && keyCovers(a)) : undefined;
    if (kind) {
      const ok = await gate.guard(kind, `Request ${a.id}`);
      if (!ok.ok) {
        setMsg({ text: ok.message, ok: false });
        deciding.current = false;
        setBusy(undefined);
        return false;
      }
    }
    const typed = d === 'approve' && passwordOnly ? password : undefined;
    if (d === 'approve' && passwordOnly && !typed) {
      deciding.current = false;
      setBusy(undefined);
      return false;
    }
    const r = await decide(decisionApi, a, d, { ...ctx, ...(sealed ? { sealed } : {}), ...(typed !== undefined ? { password: typed } : {}) });
    if (typed !== undefined) setPassword('');
    if (!r.ok && r.forbidden) markForbidden();
    // A new fingerprint or face killed the key: revoke it on the hub (best effort) and offer set-up again.
    if (!r.ok && r.reason === 'invalidated' && key.rec) {
      await forget(api, key.rec, keyNative).catch(() => undefined);
      key.set(null);
    }
    pulse(!r.ok ? 'failed' : d === 'approve' ? 'approved' : 'denied');
    setMsg({ text: r.message, ok: r.ok });
    await reload();
    deciding.current = false;
    setBusy(undefined);
    return r.ok;
  }

  // A form stays open only while its request is still waiting and not expired. When the request is decided
  // elsewhere, expires or drops on reload, the form closes, so the other cards are usable again.
  useEffect(() => {
    if (secretsForm && !formStillOpen(secretsForm.action.id, actions, hubNow)) setSecretsForm(undefined);
  }, [secretsForm, actions, hubNow]);
  const openForm = secretsForm && formStillOpen(secretsForm.action.id, actions, hubNow) ? secretsForm : undefined;

  if (loading && !actions) return <Loading what="requests" />;
  const latest = sortByRecent(actions ?? []);
  const pending = latest.filter(isPending);
  const review = pending.find((a) => a.id === reviewId);
  const visible = review ? [review, ...pending.filter((a) => a.id !== reviewId)] : pending;
  const currentSelection = selection?.reviewId === reviewId && selection?.reviewKey === reviewKey ? selection : undefined;
  const selectedId = currentSelection?.id;
  const expandedId = visible.find((a) => a.id === selectedId)?.id ?? (reviewId ? review?.id : visible[0]?.id);
  const selectedSegment = currentSelection?.segment ?? 'Waiting';
  const decided = latest.filter((a) => !isPending(a) && a.state !== 'requested');
  const agents = summarizeAgents(latest, undefined);

  const renderPending = (a: Action) => (
    <Fragment key={a.id}>
      <PendingCard a={a} now={hubNow} canDecide={canDecide} busy={busy !== undefined || !!openForm} offline={!!error}
        keyed={!!key.signer} canSign={canSign} hasCredential={hasCredential} passkeysHere={passkeysHere} passkeyReady={passkeyReady}
        canSetUpKey={canSetUpKey} expanded={a.id === expandedId}
        passwordOnly={passwordOnly} password={password} onPassword={setPassword}
        onExpand={() => setSelection({ reviewId, reviewKey, segment: 'Waiting', id: a.id })}
        onDecide={(x, d, holdMs) => void (d === 'approve' ? onApprove(x, holdMs) : onDecide(x, d, holdMs))}
        onRemember={(x) => void onRemember(x)} />
      {remember?.action.id === a.id && (
        <RememberSheet a={a} opts={remember.opts} keyOk={keyMayRemember(remember.opts, ctx, keyInHardware)}
          passkeysHere={passkeysHere} busy={busy !== undefined} onConfirm={() => void confirmRemember()}
          onCancel={() => setRemember(undefined)} />
      )}
      {openForm?.action.id === a.id && (
        <InstallSecretsForm appName={openForm.secrets.app_id} secrets={openForm.secrets}
          busy={sealing || busy !== undefined} error={openForm.error} submitLabel="Seal and approve"
          onSubmit={(v) => void submitSecrets(v)} onCancel={() => setSecretsForm(undefined)} />
      )}
    </Fragment>
  );

  return (
    <SafeAreaView edges={['top']} style={{ flex: 1 }}>
      <Screen key={reviewKey ?? reviewId} testID="approvals" wide={twoPane}>
        <H1>Needs you</H1>
        {fromSaved ? (
          <Notice tone="warn" text={`${savedLine(saved.savedAt)} The box is out of reach, so these are the requests it last showed. Approve and Refuse stay off until it answers.`} />
        ) : error ? (
          <Notice tone="warn" text="Could not refresh requests. Approve and Refuse are disabled until the next successful refresh." />
        ) : actions === undefined ? (
          <Notice text="This account cannot read approval requests." />
        ) : connection.mode === 'live' ? (
          <P muted small>{live === 'open' ? 'Live updates' : 'Checking for requests while the app is open'}</P>
        ) : null}
        <View accessibilityRole="tablist" style={{
          flexDirection: 'row', padding: 2, borderRadius: 12, borderWidth: 1, borderColor: t.border, backgroundColor: t.sunken,
        }}>
          {SEGMENTS.map((tab) => (
            <Pressable key={tab} testID={`segment-${tab}`} accessibilityRole="tab"
              accessibilityState={{ selected: selectedSegment === tab }}
              onPress={() => setSelection({ reviewId, reviewKey, segment: tab, id: expandedId })}
              style={{ flex: 1, minHeight: touchTarget, borderRadius: 10, alignItems: 'center', justifyContent: 'center',
                backgroundColor: selectedSegment === tab ? t.card : t.sunken }}>
              <Text style={{ fontSize: font.sm, fontWeight: font.semibold, color: selectedSegment === tab ? t.accent : t.muted }}>
                {tab === 'Waiting' ? `Waiting · ${pending.length}` : tab}
              </Text>
            </Pressable>
          ))}
        </View>
        {msg && <Notice tone={msg.ok ? 'ok' : 'bad'} text={msg.text} />}
        {selectedSegment === 'Waiting' && (
          <>
            {reviewId && !review && actions !== undefined && !error && <Notice text="This request is no longer waiting for approval." />}
            {canDecide === 'no' && actions !== undefined && <Notice tone="warn" text="Only an owner can approve or refuse requests." />}
            {canDecide === 'unknown' && actions !== undefined && <Notice text="The hub checks that you are an owner when you approve or refuse." />}
            {canDecide !== 'no' && !canSign && !!pending.length && <Notice text="This hub cannot sign phone approvals." />}
            {!visible.length && actions !== undefined && !error && <P muted>Nothing is waiting.</P>}
            {twoPane ? (
              /* Wide window: the list of waiting requests beside the one being reviewed. Same cards, same rules. */
              <TwoPane testID="approvals-panes"
                list={visible.map((a) => (
                  <PendingRow key={a.id} a={a} selected={a.id === expandedId}
                    onSelect={() => setSelection({ reviewId, reviewKey, segment: 'Waiting', id: a.id })} />
                ))}
                detail={visible.filter((a) => a.id === expandedId).map((a) => renderPending(a)).concat(
                  !expandedId && actions !== undefined && !error ? [<P key="none" muted>Choose a request to review it.</P>] : [])} />
            ) : visible.map((a) => renderPending(a))}
            <ApprovalKeySection api={api} features={features} native={keyNative} hubUrl={hubUrl} state={key} owner={canDecide !== 'no'} />
            {hubUrl && nav && <Button label="Notification settings" variant="secondary" onPress={() => nav.navigate('Settings')} />}
          </>
        )}
        {selectedSegment === 'Decided' && (
          <>
            {!decided.length && <P muted>No decided requests.</P>}
            {decided.map((a) => (
              <Card key={a.id} testID={`decided-${a.id}`}>
                <P>{requestTitle(a)}</P>
                <StateBadge state={a.state} />
                {a.decided_by && <Row label="Decided by" value={principalLabel(a.decided_by)} />}
                <P muted small>Updated {formatAgo(secondsSince(a.updated_at ?? a.decided_at ?? '', hubNow))}</P>
              </Card>
            ))}
          </>
        )}
        {selectedSegment === 'Agents' && (
          <>
            {!agents.length && <P muted>No agent requests.</P>}
            {agents.map((agent) => (
              <Card key={agent.id} testID={`approval-agent-${agent.id}`}>
                <P>{agent.id}</P>
                <P muted small>{agent.asks} requests · {agent.waiting} waiting</P>
                {agent.last && <P muted small>Last asked {formatAgo(secondsSince(agent.last, hubNow))}</P>}
              </Card>
            ))}
          </>
        )}
      </Screen>
    </SafeAreaView>
  );
}

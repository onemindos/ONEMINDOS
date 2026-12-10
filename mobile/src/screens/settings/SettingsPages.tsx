// SPDX-License-Identifier: Apache-2.0
// Settings parity (PHONE-AUDIT 1c, G1k): the hub's Notifications, Security and Recovery pages, read on the phone.
// Read only on purpose: changing a choice here adds power or touches keys, which stays on the dashboard where the
// proven-key step-up and the box screen code live. Every value is what the box said just now.
import { useNavigation } from '@react-navigation/native';
import { Text, View } from 'react-native';
import { OP } from '../../api/client';
import { arr, obj, str, useHubRead } from '../../lib/hubRead';
import { Badge, Card, H1, H2, Notice, P, Screen, s } from '../../ui/bits';
import { Button } from '../../ui/bits';
import { font, useTheme } from '../../ui/theme';
import { ReadGate } from '../HubRead';
import { Fact } from './Fact';

const count = (unit: string) => (d: unknown) => (Array.isArray(d) ? `${d.length} ${unit}` : undefined);
const when = (iso: unknown) => {
  const v = str(iso);
  return v && Number.isFinite(Date.parse(v)) ? new Date(v).toLocaleString() : undefined;
};

export function NotificationsSettingsScreen() {
  const t = useTheme();
  const prefs = useHubRead('/v1/notifications/preferences', OP.notificationPrefs);
  const channels = useHubRead('/v1/notifications/channels', OP.notificationChannels);
  return (
    <Screen testID="settings-notifications">
      <H1>Notifications</H1>
      <P muted>What your box may send you and where. To change a choice, open Settings on the dashboard.</P>
      <ReadGate read={prefs} what="notification choices">
        {(d) => {
          const p = obj(d);
          const silence = obj(p.silence);
          const until = when(silence.until);
          const mutes = arr(p.mutes).map(obj);
          return (
            <Card testID="notif-prefs">
              <H2>Your choices</H2>
              <Text style={{ color: t.text, fontSize: font.md }}>{until ? `Paused until ${until}${str(silence.reason) ? `: ${str(silence.reason)}` : ''}` : 'Not paused'}</Text>
              <P muted small>{`The inbox keeps ${typeof p.retention_days === 'number' ? p.retention_days : 90} days.`}</P>
              {mutes.length === 0 ? <P muted small>Nothing is muted.</P> : (
                <View style={s.wrap}>
                  {mutes.map((m, i) => <Badge key={`${str(m.topic)}-${str(m.channel)}-${i}`} label={`${str(m.topic) ?? '*'} on ${str(m.channel) ?? '*'}`} tone="warn" />)}
                </View>
              )}
            </Card>
          );
        }}
      </ReadGate>
      <H2>Where it goes</H2>
      <ReadGate read={channels} what="notification channels">
        {(d) => {
          const rows = arr(d).map(obj);
          if (rows.length === 0) return <P muted>No channel is set up. The inbox in the app is always on.</P>;
          return <>{rows.map((c, i) => (
            <Card key={str(c.id) ?? i} testID={`channel-${str(c.id) ?? i}`}>
              <View style={s.row}>
                <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>{str(c.label) ?? str(c.name) ?? str(c.id) ?? 'Channel'}</Text>
                <Badge label={str(c.kind) ?? str(c.type) ?? 'channel'} />
              </View>
              {c.enabled === false ? <Badge label="off" tone="warn" /> : null}
            </Card>
          ))}</>;
        }}
      </ReadGate>
    </Screen>
  );
}

export function SecuritySettingsScreen() {
  const nav = useNavigation();
  return (
    <Screen testID="settings-security">
      <H1>Security</H1>
      <P muted>A summary from your box. Keys and codes are managed on the dashboard; the phone never shows a secret.</P>
      <Card>
        <H2>You</H2>
        <Fact label="Sign-in keys" path="/v1/auth/passkeys" op={OP.passkeys} show={(d) => {
          if (!Array.isArray(d)) return undefined;
          const proven = d.filter((x) => ['L2', 'L3'].includes(String(obj(x).level))).length;
          return `${d.length} registered, ${proven} proven`;
        }} />
        <Fact label="Authenticator code" path="/v1/auth/methods" op={OP.authMethods} show={(d) => (obj(d).totp === true ? 'On' : obj(d).totp === false ? 'Off (a fallback)' : undefined)} />
        <Fact label="Signed-in devices" path="/v1/auth/sessions" op={OP.authSessions} show={count('sessions')} />
        <Fact label="API tokens" path="/v1/tokens" op={OP.tokens} show={count('issued')} />
      </Card>
      <Card>
        <H2>Your box</H2>
        <Fact label="Agent kill switch" path="/v1/agents/kill-switch" op={OP.killSwitch} show={(d) => (obj(d).on === true ? 'On' : obj(d).on === false ? 'Off' : undefined)} />
        <Fact label="Audit chain" path="/v1/audit/verify" op={OP.auditVerify} show={(d) => (obj(d).ok === true ? 'Verified' : obj(d).ok === false ? 'Verification failed' : undefined)} />
        <Fact label="Certificate" path="/v1/tls" op={OP.tls} show={(d) => {
          const v = obj(d);
          if (v.https === false) return 'HTTPS off';
          const e = when(v.not_after);
          return e ? `Expires ${e}` : undefined;
        }} />
        <Fact label="Verification levels" path="/v1/verification-requirements" op={OP.verificationRequirements} show={(d) => {
          const v = obj(d);
          if (v.recovery_needed === true) return 'Waiting for a proven key';
          if (v.grace === true) return 'Before your first proven key';
          return str(v.household_level) ? `Strongest key ${str(v.household_level)}` : v.household_level === null ? 'No passkey yet' : undefined;
        }} />
        <Fact label="Standing approvals" path="/v1/approval-policies" op={OP.approvalPolicies} show={count('configured')} />
      </Card>
      <View style={s.wrap}>
        <Button label="Standing approvals" variant="secondary" onPress={() => nav.navigate('StandingApprovals' as never)} />
        <Button label="Recovery" variant="secondary" onPress={() => nav.navigate('RecoverySettings' as never)} />
      </View>
    </Screen>
  );
}

const KIT: Record<string, { label: string; tone: 'ok' | 'warn' | 'bad' }> = {
  confirmed: { label: 'Confirmed', tone: 'ok' },
  issued: { label: 'Needs confirmation', tone: 'warn' },
  missing: { label: 'Missing', tone: 'bad' },
};

export function RecoverySettingsScreen() {
  const t = useTheme();
  const kit = useHubRead('/v1/backups/kit', OP.backupKit);
  const controls = useHubRead('/v1/system/controls', OP.systemControls);
  return (
    <Screen testID="settings-recovery">
      <H1>Recovery</H1>
      <P muted>Whether you could get back in and get your data back. The kit itself is made and printed on the dashboard.</P>
      <H2>Emergency kit</H2>
      <ReadGate read={kit} what="the emergency kit" owner>
        {(d) => {
          const k = obj(d);
          const st = KIT[String(k.state)] ?? { label: 'Unknown', tone: 'warn' as const };
          const unc = arr(k.uncovered_destinations);
          return (
            <Card testID="kit-state">
              <Badge label={st.label} tone={st.tone} />
              {when(k.confirmed_at) ? <P muted small>{`Confirmed ${when(k.confirmed_at)}`}</P> : null}
              {k.disk_key_included === false ? <Notice tone="warn" text="The disk key is not in your kit yet." /> : null}
              {unc.length > 0 ? <Notice tone="warn" text={`${unc.length} backup destination${unc.length === 1 ? ' is' : 's are'} not covered by the kit.`} /> : null}
            </Card>
          );
        }}
      </ReadGate>
      <Card>
        <Fact label="Last verified restore" path="/v1/backups/status" op={OP.backupStatus} show={(d) => {
          const v = obj(d).last_verified_restore_at;
          return when(v) ?? (v === null ? 'No verified restore' : undefined);
        }} />
      </Card>
      <H2>Restart, shut down and reset</H2>
      <P muted small>Factory reset is managed on the dashboard. An owner approves restart and shut down requests.</P>
      <ReadGate read={controls} what="system controls" owner>
        {(d) => {
          const entries = arr(obj(d).controls).map(obj);
          const powerUnavailable = entries.some((c) => c.available === false && (c.type === 'system.restart' || c.type === 'system.shutdown'));
          return (
            <>
              {powerUnavailable && <Notice tone="warn" text="Use the controls on the box itself to restart or shut down while these requests are unavailable." />}
              {entries.map((c) => (
                <Card key={str(c.type) ?? str(c.label)}>
                  <Text style={{ color: t.text, fontSize: font.md }}>{str(c.label) ?? str(c.type)}</Text>
                  <P muted small>{c.available === true ? 'Available to request'
                    : c.available === false ? 'This box cannot receive this request right now.'
                    : 'The box did not report availability.'}</P>
                  {c.needs_passkey === true && <P muted small>Needs a passkey</P>}
                </Card>
              ))}
            </>
          );
        }}
      </ReadGate>
    </Screen>
  );
}

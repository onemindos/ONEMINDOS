// SPDX-License-Identifier: Apache-2.0
// Standing approvals (contract §12.17, D-028): the owner's "yes, in advance" for a narrow kind of request.
// The phone lists them and can REMOVE one (that takes power away, so the box allows it at once, after a second
// tap here). Making one or turning a paused one back on adds power: that needs the proven key and stays on the
// dashboard. Owner only; the box refuses everyone else.
import { useState } from 'react';
import { Text, View } from 'react-native';
import { OP } from '../../api/client';
import { requestError } from '../../lib/manage';
import { arr, obj, str, useHubRead } from '../../lib/hubRead';
import { useSignedIn } from '../../session';
import { Badge, Button, Card, H1, Notice, P, Screen, s } from '../../ui/bits';
import { font, useTheme } from '../../ui/theme';
import { ReadGate } from '../HubRead';

const day = (iso: unknown) => {
  const v = str(iso);
  return v && Number.isFinite(Date.parse(v)) ? new Date(v).toLocaleDateString() : 'unknown';
};

export function StandingApprovalsScreen() {
  const t = useTheme();
  const { api, features } = useSignedIn();
  const read = useHubRead('/v1/approval-policies', OP.approvalPolicies);
  const [confirming, setConfirming] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; tone: 'ok' | 'bad' }>();
  const mayRemove = features.has(OP.approvalPolicyRemove) && typeof api.deleteJson === 'function';

  async function remove(id: string, name: string) {
    setBusy(true);
    setMsg(undefined);
    try {
      await api.deleteJson!(`/v1/approval-policies/${encodeURIComponent(id)}`);
      setMsg({ text: `${name} removed. Its requests wait for you again.`, tone: 'ok' });
      await read.reload();
    } catch (e) {
      setMsg({ text: requestError(e, 'removing it').text, tone: 'bad' });
    } finally {
      setBusy(false);
      setConfirming(undefined);
    }
  }

  return (
    <Screen testID="standing-approvals">
      <H1>Standing approvals</H1>
      <P muted>Yes in advance to a narrow kind of request, so it does not wait for you each time. Only read and write requests can be covered, never sensitive or destructive ones. Creating one is done on the dashboard.</P>
      <ReadGate read={read} what="standing approvals" owner>
        {(d) => {
          const rows = arr(d).map(obj);
          if (rows.length === 0) return <P muted>None yet. Every request waits for you in Needs you.</P>;
          return <>{rows.map((p) => {
            const id = str(p.id) ?? '';
            const name = str(p.name) ?? id;
            const allow = obj(p.allow);
            const state = str(p.state) ?? 'active';
            return (
              <Card key={id} testID={`policy-${id}`}>
                <View style={s.row}>
                  <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold, flexShrink: 1 }}>{name}</Text>
                  <Badge label={state === 'active' ? 'On' : state === 'paused' ? 'Paused' : 'Ended'} tone={state === 'active' ? 'ok' : state === 'paused' ? 'warn' : 'neutral'} />
                </View>
                <P muted small>{`Covers ${arr(allow.types).join(', ') || 'nothing named'}`}</P>
                <P muted small>{`Who may ask: ${arr(allow.requested_by).join(', ') || 'nobody named'}`}</P>
                <P muted small>{`Today ${String(p.uses_24h ?? 0)} of ${String(obj(p.limits).per_day ?? '?')} · ends ${day(p.expires_at)}`}</P>
                {state === 'paused' ? <Notice tone="warn" text="Paused. Turn it back on from the dashboard, where it asks for your proven key." /> : null}
                {mayRemove && (confirming === id ? (
                  <View style={s.wrap}>
                    <Button testID={`policy-confirm-${id}`} variant="danger" label="Confirm remove" disabled={busy} onPress={() => void remove(id, name)} />
                    <Button variant="secondary" label="Keep it" disabled={busy} onPress={() => setConfirming(undefined)} />
                  </View>
                ) : (
                  <Button testID={`policy-remove-${id}`} variant="secondary" label="Remove" disabled={busy} onPress={() => setConfirming(id)} />
                ))}
              </Card>
            );
          })}</>;
        }}
      </ReadGate>
      {msg && <Notice tone={msg.tone} text={msg.text} />}
    </Screen>
  );
}

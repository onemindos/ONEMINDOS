// SPDX-License-Identifier: Apache-2.0
// Files > Requests: who asked for what in your files (move, share, give access, empty the trash), and your answer.
// Approving uses the same proof as the Approvals tab (passkey, approval key, or your password under D-046).
import { useState } from 'react';
import { Text, TextInput, View } from 'react-native';
import { requestError } from '../../lib/manage';
import { useLoad } from '../../lib/useLoad';
import { useSignedIn } from '../../session';
import { Badge, Button, Card, H2, Loading, Notice, P, s } from '../../ui/bits';
import { font, space, useTheme } from '../../ui/theme';
import { useRequestDecision } from './useRequestDecision';

const STATE: Record<string, string> = { awaiting_approval: 'Waiting for you', approved: 'Approved', succeeded: 'Done', failed: 'Failed', denied: 'Refused', cancelled: 'Cancelled', expired: 'Expired' };

export function FilesRequests() {
  const t = useTheme();
  const { api, principal } = useSignedIn();
  const list = useLoad(() => api.filesRequests!(), [api]);
  const d = useRequestDecision(() => list.reload());
  const [cancelMsg, setCancelMsg] = useState<string>();
  if (list.loading) return <Loading what="requests" />;
  if (list.error) return <Notice tone="bad" text={requestError(list.error, 'reading file requests').text} />;
  const rows = [...(list.data ?? [])].sort((a, b) => Number(b.state === 'awaiting_approval') - Number(a.state === 'awaiting_approval') || b.expires_at.localeCompare(a.expires_at));
  async function cancel(id: string) {
    try { await api.filesRequestCancel!(id); setCancelMsg('Request cancelled. Nothing changed.'); } catch (e) { setCancelMsg(requestError(e, 'cancelling the request').text); }
    await list.reload();
  }
  return (
    <View testID="files-requests" style={{ gap: space.sm }}>
      <H2>Requests</H2>
      {d.msg ? <Notice tone={d.msg.ok ? 'info' : 'bad'} text={d.msg.text} /> : null}
      {cancelMsg ? <Notice text={cancelMsg} /> : null}
      {rows.length === 0 ? <P muted>No one has asked for anything in your files.</P> : null}
      {d.passwordOnly && rows.some((r) => r.state === 'awaiting_approval') ? (
        <TextInput testID="request-password" accessibilityLabel="Your password" value={d.password} onChangeText={d.setPassword} placeholder="Your password, to approve" placeholderTextColor={t.subtle} secureTextEntry autoCapitalize="none" autoCorrect={false}
          style={{ borderWidth: 1, borderColor: t.borderStrong, borderRadius: 8, padding: space.sm, color: t.text }} />
      ) : null}
      {rows.map((r) => {
        const waiting = r.state === 'awaiting_approval';
        const mine = r.requested_by.id === principal?.id;
        return (
          <Card key={r.id} testID={`request-${r.id}`}>
            <View style={s.row}>
              <Text style={{ color: t.text, fontSize: font.md, flexShrink: 1 }}>{r.plan.summary ?? 'A change to your files'}</Text>
              <Badge label={STATE[r.state] ?? r.state.replace(/_/g, ' ')} tone={waiting ? 'warn' : r.state === 'succeeded' ? 'ok' : 'neutral'} />
            </View>
            {r.reason ? <P muted small>Reason: {r.reason}</P> : null}
            {r.deny_reason ? <P muted small>Refused: {r.deny_reason}</P> : null}
            {waiting ? (
              <View style={s.wrap}>
                <Button testID={`request-approve-${r.id}`} label={d.passwordOnly ? 'Approve with password' : 'Approve'} disabled={!!d.busy || !d.hasCredential || (d.passwordOnly && !d.password)} onPress={() => void d.approve(r)} />
                <Button testID={`request-deny-${r.id}`} variant="secondary" label="Refuse" disabled={!!d.busy} onPress={() => void d.deny(r)} />
                {mine ? <Button testID={`request-cancel-${r.id}`} variant="secondary" label="Cancel my request" disabled={!!d.busy} onPress={() => void cancel(r.id)} /> : null}
              </View>
            ) : null}
          </Card>
        );
      })}
    </View>
  );
}

// SPDX-License-Identifier: Apache-2.0
// Files > Share links, Access given and App passwords. A share link or a grant FILES a request an owner approves;
// revoking and app passwords act at once (the hub asks for your passkey where the change is sensitive).
import { useState } from 'react';
import { Text, TextInput, View } from 'react-native';
import type { MadeAppPassword } from '../../api/types';
import { requestError } from '../../lib/manage';
import { useLoad } from '../../lib/useLoad';
import { useSignedIn } from '../../session';
import { Badge, Button, Card, H2, Loading, Notice, P, s } from '../../ui/bits';
import { font, space, useTheme } from '../../ui/theme';
import { FilesChoice } from './FilesChoice';

const SHARE_STATE: Record<string, { label: string; tone: 'ok' | 'warn' | 'bad' | 'neutral' }> = {
  active: { label: 'Active', tone: 'ok' }, awaiting_approval: { label: 'Waiting for approval', tone: 'warn' }, expired: { label: 'Expired', tone: 'neutral' }, revoked: { label: 'Stopped', tone: 'neutral' },
};
const itemName = (it: { path?: string; kind: string }) => (it.path ? it.path.split('/').filter(Boolean).pop() ?? it.path : it.kind === 'photo' ? 'A photo' : 'An item');

export function FilesShares() {
  const t = useTheme();
  const { api } = useSignedIn();
  const list = useLoad(() => api.filesShares!(), [api]);
  const [msg, setMsg] = useState<{ text: string; ok: boolean }>();
  async function revoke(id: string) {
    setMsg(undefined);
    try { await api.filesShareRevoke!(id); setMsg({ text: 'The link is stopped.', ok: true }); } catch (e) { setMsg({ text: requestError(e, 'stopping the link').text, ok: false }); }
    await list.reload();
  }
  return (
    <View testID="files-shares" style={{ gap: space.sm }}>
      <H2>Share links</H2>
      <P muted small>Make a link from a file in the folder view (Share link). A link works from outside your home only after an owner approves it.</P>
      {msg ? <Notice tone={msg.ok ? 'info' : 'bad'} text={msg.text} /> : null}
      {list.loading ? <Loading what="share links" /> : null}
      {list.error ? <Notice tone="bad" text={requestError(list.error, 'reading share links').text} /> : null}
      {!list.loading && !list.error && (list.data ?? []).length === 0 ? <P muted>No share links.</P> : null}
      {(list.data ?? []).map((l) => {
        const st = SHARE_STATE[l.state] ?? { label: l.state, tone: 'neutral' as const };
        return (
          <Card key={l.id} testID={`share-${l.id}`}>
            <View style={s.row}>
              <Text style={{ color: t.text, fontSize: font.md, flexShrink: 1 }}>{l.name || l.items.map(itemName).join(', ')}</Text>
              <Badge label={st.label} tone={st.tone} />
            </View>
            <P muted small>{l.items.length} item{l.items.length === 1 ? '' : 's'}{l.password ? ', with a password' : ''}. Ends {new Date(l.expires_at).toLocaleString()}. Opened {l.opened_count} time{l.opened_count === 1 ? '' : 's'}.</P>
            {l.state === 'active' || l.state === 'awaiting_approval' ? <Button testID={`share-revoke-${l.id}`} variant="danger" label="Stop this link" onPress={() => void revoke(l.id)} /> : null}
          </Card>
        );
      })}
    </View>
  );
}

export function FilesGrants() {
  const t = useTheme();
  const { api } = useSignedIn();
  const list = useLoad(() => api.filesGrants!(), [api]);
  const [msg, setMsg] = useState<{ text: string; ok: boolean }>();
  async function revoke(id: string) {
    setMsg(undefined);
    try { await api.filesGrantRevoke!(id); setMsg({ text: 'Access taken back.', ok: true }); } catch (e) { setMsg({ text: requestError(e, 'taking access back').text, ok: false }); }
    await list.reload();
  }
  const live = (list.data ?? []).filter((g) => !g.revoked_at);
  return (
    <View testID="files-grants" style={{ gap: space.sm }}>
      <H2>Who can open your files</H2>
      {msg ? <Notice tone={msg.ok ? 'info' : 'bad'} text={msg.text} /> : null}
      {list.loading ? <Loading what="access" /> : null}
      {list.error ? <Notice tone="bad" text={requestError(list.error, 'reading who has access').text} /> : null}
      {!list.loading && !list.error && live.length === 0 ? <P muted>No one has been given extra access.</P> : null}
      {live.map((g) => (
        <Card key={g.id} testID={`grant-${g.id}`}>
          <View style={s.row}>
            <Text style={{ color: t.text, fontSize: font.md, flexShrink: 1 }}>{g.path === '/' ? 'Everything' : g.path}</Text>
            <Badge label={g.access === 'rw' ? 'Read and write' : 'Read only'} />
          </View>
          <P muted small>Given to {g.subject.kind === 'app' ? 'an app' : g.subject.kind === 'agent' ? 'an agent' : 'a person'}{g.slot ? ` (${g.slot})` : ''}.</P>
          <Button testID={`grant-revoke-${g.id}`} variant="danger" label="Take access back" onPress={() => void revoke(g.id)} />
        </Card>
      ))}
    </View>
  );
}

const ACCESS = [['', 'None'], ['r', 'Read'], ['rw', 'Read and write']] as const;

export function AppPasswordsSection() {
  const t = useTheme();
  const { api } = useSignedIn();
  const list = useLoad(() => api.appPasswords!(), [api]);
  const [label, setLabel] = useState('');
  const [home, setHome] = useState('rw');
  const [shared, setShared] = useState('r');
  const [made, setMade] = useState<(MadeAppPassword & { label: string }) | undefined>();
  const [msg, setMsg] = useState<string>();
  const scopes = [home && `home:${home}`, shared && `shared:${shared}`].filter(Boolean) as string[];
  async function create() {
    setMsg(undefined);
    try {
      const r = await api.appPasswordCreate!({ label: label.trim(), scopes });
      setMade({ ...r, label: label.trim() });
      setLabel('');
    } catch (e) { setMsg(requestError(e, 'making the app password').text); }
    await list.reload();
  }
  async function revoke(id: string) {
    setMsg(undefined);
    try { await api.appPasswordRevoke!(id); } catch (e) { setMsg(requestError(e, 'revoking the app password').text); }
    await list.reload();
  }
  const Pick = ({ id, value, set }: { id: string; value: string; set: (v: string) => void }) => (
    <View style={s.wrap}>{ACCESS.map(([v, text]) => <FilesChoice key={v} testID={`${id}-${v || 'none'}`} selected={value === v} label={text} onPress={() => set(v)} />)}</View>
  );
  return (
    <View testID="files-app-passwords" style={{ gap: space.sm }}>
      <H2>App passwords</H2>
      <P muted small>Finder and other file managers open your files with a user name and a password of their own. Make one per device so you can stop one without the others.</P>
      {msg ? <Notice tone="bad" text={msg} /> : null}
      {made ? <Notice testID="app-password-made" text={`App password for ${made.label}. User name: ${made.username}. Password: ${made.password}. It is shown once and cannot be looked up again.`} /> : null}
      <Card>
        <TextInput testID="app-password-label" accessibilityLabel="Device or app" value={label} onChangeText={setLabel} maxLength={64} placeholder="MacBook Finder" placeholderTextColor={t.subtle}
          style={{ borderWidth: 1, borderColor: t.borderStrong, borderRadius: 8, padding: space.sm, color: t.text }} />
        <P small>My files</P>
        <Pick id="apw-home" value={home} set={setHome} />
        <P small>Shared</P>
        <Pick id="apw-shared" value={shared} set={setShared} />
        <Button testID="app-password-make" label="Make an app password" disabled={!label.trim() || scopes.length === 0} onPress={() => void create()} />
      </Card>
      {list.loading ? <Loading what="app passwords" /> : null}
      {list.error ? <Notice tone="bad" text={requestError(list.error, 'reading app passwords').text} /> : null}
      {!list.loading && !list.error && (list.data?.app_passwords ?? []).length === 0 ? <P muted>No app passwords yet.</P> : null}
      {(list.data?.app_passwords ?? []).map((p) => (
        <Card key={p.id} testID={`app-password-${p.id}`}>
          <Text style={{ color: t.text, fontSize: font.md }}>{p.label}</Text>
          <P muted small>{p.scopes.map((x) => { const [sp, a] = x.split(':'); return `${sp === 'home' ? 'My files' : sp === 'pim' ? 'Calendar and contacts' : 'Shared'} ${a === 'rw' ? 'read and write' : 'read only'}`; }).join(', ')}. {p.last_used_at ? `Last used ${new Date(p.last_used_at).toLocaleDateString()}.` : 'Not used yet.'}</P>
          <Button testID={`app-password-revoke-${p.id}`} variant="danger" label="Stop this password" onPress={() => void revoke(p.id)} />
        </Card>
      ))}
    </View>
  );
}

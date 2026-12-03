// SPDX-License-Identifier: Apache-2.0
// Settings > Account: be someone's recovery contact or legacy contact (F-01, F-02 of the final review; gateway
// permissions 25d/25e/25f, D-028). A person accepts the invite they were sent, sees the recoveries and claims of
// their owner, confirms a recovery by picking the number on the owner's screen (or cancels it), reads notices,
// steps down and, for a legacy contact, files a claim and downloads the export. The contact token (omc_...) reaches
// only the contact routes, so these calls use it and not the signed-in session; they never use usePoll, because a
// 401 there would sign the person out of the dashboard. Nothing here approves for anyone: the person types or picks.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { OneMind, OneMindError, type components } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { useSignedIn } from '../session';
import { loadContacts, saveContacts } from '../data/contactVault';
import { certificateBase64, makeAccept, signVouch, type ContactCred } from './contactKeys';

type Self = components['schemas']['ContactSelf'];
type Notice = components['schemas']['Notice'];
type Request = components['schemas']['ContactRequest'];
type Claim = components['schemas']['ClaimView'];
type Manifest = components['schemas']['ExportManifest'];

const why = (e: unknown) => (e instanceof OneMindError ? e.message : e instanceof Error ? e.message : 'Something went wrong.');
const when = (s?: string | null) => (s ? new Date(s).toLocaleString() : '');

export function ContactSide() {
  const { person } = useSignedIn();
  const [creds, setCreds] = useState<ContactCred[]>([]);
  // The legacy access key lives only here, in memory: shown once after accepting, never saved (V-1606-2).
  const [accessKey, setAccessKey] = useState<string>();
  const loaded = useRef('');
  // The vault is scoped to the signed-in person: another person on this browser starts from nothing.
  useEffect(() => {
    let live = true;
    setCreds([]);
    setAccessKey(undefined);
    loaded.current = '';
    void loadContacts(person).then((rows) => { if (live) { loaded.current = person; setCreds(rows); } });
    return () => { live = false; };
  }, [person]);
  const update = (next: ContactCred[]) => { setCreds(next); if (loaded.current === person) void saveContacts(person, next); };
  return (
    <>
      <AcceptInvite creds={creds} onAccepted={(c, key) => { update([...creds.filter((x) => x.role !== c.role), c]); setAccessKey(key); }} />
      {creds.map((c) => c.role === 'recovery'
        ? <RecoveryContact key={c.role} cred={c} onResigned={() => update(creds.filter((x) => x.role !== c.role))} />
        : <LegacyContact key={c.role} cred={c} shownKey={accessKey} onDismissKey={() => setAccessKey(undefined)} onResigned={() => { setAccessKey(undefined); update(creds.filter((x) => x.role !== c.role)); }} />)}
    </>
  );
}

function AcceptInvite({ creds, onAccepted }: { creds: ContactCred[]; onAccepted: (c: ContactCred, accessKey?: string) => void }) {
  const { token } = useSignedIn();
  const [invite, setInvite] = useState('');
  const [label, setLabel] = useState('this browser');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const accept = async () => {
    setError('');
    setBusy(true);
    try {
      const made = await makeAccept(invite, label.trim());
      if (creds.some((c) => c.role === made.role)) throw new Error(`You are already a ${made.role} contact in this browser. Step down first.`);
      // A household invite is accepted from that adult's own session; an outside invite ignores it.
      const sdk = new OneMind({ baseUrl: window.location.origin, token, retries: 0 });
      const r = await sdk.call<{ contact_id: string; one_time: { contact_token: string; access_key?: string } }>({
        method: 'POST', path: made.role === 'legacy' ? `/v1/legacy/invites/${encodeURIComponent(made.inviteId)}/accept` : `/v1/recovery/invites/${encodeURIComponent(made.inviteId)}/accept`, body: made.body,
      });
      onAccepted({ role: made.role, contactId: r.contact_id, token: r.one_time.contact_token, key: made.key }, r.one_time.access_key);
      setInvite('');
    } catch (e) {
      setError(why(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card title="Be someone's recovery or legacy contact" subtitle="Paste the invite they sent you. The contact key is made here, cannot be copied out of this browser and is forgotten when you sign out; you count only after the owner's cooling-off.">
      <form onSubmit={(e) => { e.preventDefault(); void accept(); }}>
        <label>Invite <textarea value={invite} onChange={(e) => setInvite(e.target.value)} rows={3} required placeholder="omri1...." /></label>
        <label>Name this device <input value={label} onChange={(e) => setLabel(e.target.value)} maxLength={100} /></label>
        <Button type="submit" size="sm" disabled={busy || !invite.trim()}>Accept invite</Button>
      </form>
      {error && <p role="alert">{error}</p>}
    </Card>
  );
}

/** One contact card's data: the contact, its notices and its role's requests or claims, read with the contact token. */
function useContact<T>(cred: ContactCred, load: (sdk: OneMind) => Promise<T>) {
  const sdk = useMemo(() => new OneMind({ baseUrl: window.location.origin, token: cred.token, retries: 1 }), [cred.token]);
  const [data, setData] = useState<T>();
  const [error, setError] = useState('');
  const reload = useCallback(async () => {
    try { setData(await load(sdk)); setError(''); } catch (e) { setError(why(e)); }
  }, [sdk, load]);
  useEffect(() => { void reload(); }, [reload]);
  return { sdk, data, error, setError, reload };
}

function Common({ cred, self, notices, sdk, onResigned, setError }: {
  cred: ContactCred; self?: Self; notices?: Notice[]; sdk: OneMind; onResigned: () => void; setError: (e: string) => void;
}) {
  const resign = async () => {
    try {
      await sdk.call({ method: 'POST', path: cred.role === 'legacy' ? '/v1/legacy/contact/resign' : '/v1/recovery/contact/resign' });
      onResigned();
    } catch (e) {
      setError(why(e));
    }
  };
  return (
    <>
      {self && <p>Contact for {self.owner_display_name ?? 'an owner'} · {self.state === 'cooling_off' && self.usable_at ? `counts from ${when(self.usable_at)}` : self.state}</p>}
      {notices && notices.length > 0 && <ul aria-label="Notices">{notices.slice(0, 8).map((n) => <li key={n.id}>{when(n.at)} · {n.event}</li>)}</ul>}
      <Button size="sm" variant="ghost" onClick={() => void resign()}>Step down as {cred.role} contact</Button>
    </>
  );
}

function RecoveryContact({ cred, onResigned }: { cred: ContactCred; onResigned: () => void }) {
  const load = useCallback(async (sdk: OneMind) => {
    const [self, notices, requests] = await Promise.all([
      sdk.call<Self>({ method: 'GET', path: '/v1/recovery/contact' }),
      sdk.call<Notice[]>({ method: 'GET', path: '/v1/recovery/contact/notices' }),
      sdk.call<Request[]>({ method: 'GET', path: '/v1/recovery/requests' }).catch(() => [] as Request[]), // 409 until you count
    ]);
    return { self, notices, requests };
  }, []);
  const { sdk, data, error, setError, reload } = useContact(cred, load);
  const act = async (job: () => Promise<unknown>) => {
    try { await job(); await reload(); } catch (e) { setError(why(e)); }
  };
  return (
    <Card title="You are a recovery contact" subtitle="Only confirm a recovery after you have talked to the owner yourself. If you do not trust it, cancel.">
      {!data && !error && <p role="status">Loading…</p>}
      {data && <Common cred={cred} self={data.self} notices={data.notices} sdk={sdk} onResigned={onResigned} setError={setError} />}
      {data && data.requests.length === 0 && <p className="om-hint">No recovery is waiting for you.</p>}
      {data?.requests.map((r) => (
        <div key={r.id} role="group" aria-label={`Recovery ${r.id}`}>
          <p>{r.owner_display_name ?? 'Your owner'} started a recovery. Call them, then pick the number shown on <strong>their</strong> screen:</p>
          {(r.choices ?? []).map((n) => (
            <Button key={n} size="sm" aria-label={`Pick ${n}`} onClick={() => void act(async () => sdk.call({
              method: 'POST', path: `/v1/recovery/requests/${encodeURIComponent(r.id)}/vouch`,
              body: { picked: n, signature: await signVouch(cred, r.id, n, r.challenge ?? '') },
            }))}>{n}</Button>
          ))}
          <Button size="sm" variant="ghost" aria-label={`Cancel recovery ${r.id}`} onClick={() => void act(() => sdk.call({ method: 'POST', path: `/v1/recovery/requests/${encodeURIComponent(r.id)}/cancel` }))}>This is not them: cancel</Button>
        </div>
      ))}
      {error && <p role="alert">{error}</p>}
    </Card>
  );
}

function LegacyContact({ cred, shownKey, onDismissKey, onResigned }: { cred: ContactCred; shownKey?: string; onDismissKey: () => void; onResigned: () => void }) {
  const load = useCallback(async (sdk: OneMind) => {
    const [self, notices, claims] = await Promise.all([
      sdk.call<Self>({ method: 'GET', path: '/v1/legacy/contact' }),
      sdk.call<Notice[]>({ method: 'GET', path: '/v1/legacy/contact/notices' }),
      sdk.call<Claim[]>({ method: 'GET', path: '/v1/legacy/claims' }),
    ]);
    const granted = claims.some((c) => c.state === 'granted');
    const manifest = granted ? await sdk.call<Manifest>({ method: 'GET', path: '/v1/legacy/export' }).catch(() => undefined) : undefined;
    return { self, notices, claims, manifest };
  }, []);
  const { sdk, data, error, setError, reload } = useContact(cred, load);
  const [file, setFile] = useState<File>();
  const [key, setKey] = useState('');
  const act = async (job: () => Promise<unknown>) => {
    try { await job(); await reload(); } catch (e) { setError(why(e)); }
  };
  const download = () => act(async () => {
    const res = await fetch(`${window.location.origin}/v1/legacy/export/download`, { method: 'GET', headers: { Authorization: `Bearer ${cred.token}` } });
    if (!res.ok) throw new Error((await res.text().catch(() => '')) || `The download was refused (${res.status}).`);
    const a = document.createElement('a');
    a.href = URL.createObjectURL(await res.blob());
    a.download = 'onemind-legacy-export.tar';
    a.click();
    URL.revokeObjectURL(a.href);
  });
  const claim = () => act(async () => {
    if (!file) throw new Error('Choose the death certificate (PDF, JPEG or PNG).');
    await sdk.call({ method: 'POST', path: '/v1/legacy/claims', body: { access_key: key.trim(), certificate_type: file.type, certificate: await certificateBase64(file) } });
    setFile(undefined);
  });
  const others = (data?.notices ?? []).filter((n) => n.event === 'legacy.claim.started' && typeof n.data.claim_id === 'string' && !data?.claims.some((c) => c.id === n.data.claim_id));
  return (
    <Card title="You are a legacy contact" subtitle="After an owner's death you may ask for a read-only copy of their files. OneMind cannot check the certificate: the wait and the owner's household are the check.">
      {!data && !error && <p role="status">Loading…</p>}
      {shownKey && (
        <p role="status">Your legacy access key, shown only now: <code>{shownKey}</code>. Print it or write it down. It is not saved anywhere, and you type it in to ask for access.{' '}
          <Button size="sm" variant="ghost" onClick={onDismissKey}>I have it</Button></p>
      )}
      {data && <Common cred={cred} self={data.self} notices={data.notices} sdk={sdk} onResigned={onResigned} setError={setError} />}
      {data && data.claims.length === 0 && <p className="om-hint">No claims yet.</p>}
      {data?.claims.map((c) => <p key={c.id}>Claim {c.id} · {c.state}{c.state === 'granted' ? ` · export open until ${when(c.access_until)}` : ` · can be granted after ${when(c.ends_at)}`}{c.needs_second && !c.second_confirmed ? ' · needs a second person' : ''}</p>)}
      {others.map((n) => <Button key={n.id} size="sm" variant="ghost" aria-label={`Confirm claim ${String(n.data.claim_id)}`} onClick={() => void act(() => sdk.call({ method: 'POST', path: `/v1/legacy/claims/${encodeURIComponent(String(n.data.claim_id))}/confirm` }))}>Confirm claim {String(n.data.claim_id)} as second person</Button>)}
      {data?.manifest && (
        <div role="region" aria-label="Legacy export">
          <p>{data.manifest.files.length} files, {data.manifest.total_bytes} bytes, read only until {when(data.manifest.access_until)}.</p>
          <Button size="sm" onClick={() => void download()}>Download the export</Button>
        </div>
      )}
      {data && !data.claims.some((c) => c.state === 'waiting' || c.state === 'awaiting_second' || c.state === 'granted') && (
        <form onSubmit={(e) => { e.preventDefault(); void claim(); }}>
          <label>Access key <input value={key} onChange={(e) => setKey(e.target.value)} required /></label>
          <label>Death certificate <input type="file" accept="application/pdf,image/jpeg,image/png" onChange={(e) => setFile(e.target.files?.[0])} /></label>
          <Button type="submit" size="sm">Ask for legacy access</Button>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
    </Card>
  );
}

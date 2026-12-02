// SPDX-License-Identifier: Apache-2.0
// The Mesh section of the Network screen (NETWORKING.md §5.5): people's phones and laptops on the box's mesh,
// from GET /v1/mesh/devices. "Add a device" files the action mesh.device.add; nothing joins until an owner
// approves it on the Approvals screen. For a key (Android, laptops) the person who asked then collects it here,
// once: the box keeps no copy, so it is shown only in this card until the page is left. For an iPhone or iPad
// the owner enters the auth id the device shows instead, and approval registers that device. Removing a
// device needs no approval (it only takes reach away) and is audited.
import { useState } from 'react';
import { OneMind, OneMindError, type MeshDevice, type MeshDeviceKey, type MeshDeviceList } from '@onemind/sdk';
import { Button, Card, QrSvg, StatusPill, Table } from '@onemind/ui';
import { ApiError } from '../api/types';
import { usePoll } from '../lib/hooks';
import { Load } from './parts';

const LABEL_RE = /^[\p{L}\p{N}_][\p{L}\p{N}_ .'()-]{0,39}$/u;
const AUTH_ID_RE = /^[A-Za-z0-9_-]{8,128}$/;

function problem(e: unknown): string {
  return e instanceof OneMindError ? e.message : 'The box could not be reached. Refresh the list to see what happened.';
}

/** The one-time key, shown once. The box keeps no copy; leaving the page forgets it. */
function KeyShown({ k, onDone }: { k: MeshDeviceKey; onDone: () => void }) {
  return (
    <section aria-label={`Key for ${k.label}`} className="om-net-ticket">
      <QrSvg text={k.auth_key} label={`One-time key for ${k.label}`} />
      <div className="om-net-ticket-body">
        <p>
          In the Tailscale app on <strong>{k.label}</strong>, choose a custom coordination server (Android: Settings,
          Accounts, Use an alternate server), enter the server below, then use this auth key. It works once, until{' '}
          {k.expires_at}. The box keeps no copy: if it is lost, ask again.
        </p>
        <dl className="om-facts">
          <div>
            <dt>Server</dt>
            <dd><code>{k.control_url}</code></dd>
          </div>
          <div>
            <dt>Auth key</dt>
            <dd><code>{k.auth_key}</code></dd>
          </div>
          <div>
            <dt>Joins as</dt>
            <dd><code>{k.user}</code></dd>
          </div>
        </dl>
        <p className="om-hint">On a laptop: <code>sudo tailscale up --login-server {k.control_url} --auth-key file:PATH</code> with the key saved in a file only you can read.</p>
        <Button onClick={onDone}>I have entered it, hide the key</Button>
      </div>
    </section>
  );
}

function AddForm({ client, done }: { client: OneMind; done: (text: string, tone: 'ok' | 'bad') => void }) {
  const [label, setLabel] = useState('');
  const [method, setMethod] = useState<'auth_key' | 'register'>('auth_key');
  const [authId, setAuthId] = useState('');
  const [busy, setBusy] = useState(false);
  const ok = LABEL_RE.test(label) && (method === 'auth_key' || AUTH_ID_RE.test(authId));
  return (
    <form
      aria-label="Add a device"
      onSubmit={(e) => {
        e.preventDefault();
        if (!ok || busy) return;
        setBusy(true);
        client.mesh
          .addDevice(method === 'register' ? { label, method, auth_id: authId } : { label, method })
          .then(
            () => done(method === 'register'
              ? `Request filed. Once an owner approves it on the Approvals screen, ${label} joins the mesh.`
              : `Request filed. Once an owner approves it on the Approvals screen, collect the one-time key for ${label} here.`, 'ok'),
            (err: unknown) => done(problem(err), 'bad'),
          )
          .finally(() => setBusy(false));
      }}
    >
      <h4>Add a device</h4>
      <label htmlFor="mesh-label">Device name</label>
      <input id="mesh-label" value={label} maxLength={40} autoComplete="off" onChange={(e) => setLabel(e.target.value)} />
      <label htmlFor="mesh-method">What kind of device</label>
      <select id="mesh-method" value={method} onChange={(e) => setMethod(e.target.value === 'register' ? 'register' : 'auth_key')}>
        <option value="auth_key">Android phone or a laptop (a one-time key)</option>
        <option value="register">iPhone or iPad (the auth id it shows)</option>
      </select>
      {method === 'register' && (
        <>
          <label htmlFor="mesh-auth-id">Auth id shown on the device</label>
          <input id="mesh-auth-id" value={authId} maxLength={128} autoComplete="off" onChange={(e) => setAuthId(e.target.value.trim())} />
        </>
      )}
      <p className="om-hint">
        The device is yours and reaches only this box&apos;s dashboard and apps. Nothing joins until an owner approves the
        request. The Tailscale app must be able to check this box&apos;s certificate, so a box on its home network only
        needs a relay or a public name first. To add a device for someone else: <code>onemind mesh device add --for PERSON</code>.
      </p>
      <Button type="submit" variant="primary" disabled={!ok || busy}>
        Ask to add this device
      </Button>
    </form>
  );
}

export function MeshDevicesCard({ client }: { client: OneMind }) {
  const list = usePoll(async () => {
    try {
      return await client.mesh.devices();
    } catch (e) {
      if (e instanceof OneMindError) throw new ApiError(e.status, e.status === 401 ? 'unauthenticated' : e.status === 403 ? 'permission_denied' : 'unknown', e.message, e.reason);
      throw e;
    }
  }, 30_000);
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState(false);
  const [shown, setShown] = useState<MeshDeviceKey>();
  const [note, setNote] = useState<{ tone: 'ok' | 'bad'; text: string }>();
  const act = async (job: () => Promise<string | undefined>) => {
    setBusy(true);
    try {
      const text = await job();
      setNote(text ? { tone: 'ok', text } : undefined);
    } catch (e) {
      setNote({ tone: 'bad', text: problem(e) });
    } finally {
      setBusy(false);
      void list.reload();
    }
  };
  return (
    <Card as="article" title="Mesh">
      <Load res={list} what="Loading the mesh devices">
        {(v: MeshDeviceList) => (
          <>
            {v.mesh === 'off' ? (
              <p className="om-note om-tone-warn" role="status">
                The mesh is not on, so no phone or laptop can join it yet. An owner turns it on with{' '}
                <code>onemind mesh settings --provider headscale --enable</code>.
              </p>
            ) : v.control === 'down' ? (
              <p className="om-note om-tone-warn" role="status">The mesh coordinator is not answering, so the device list is unavailable right now.</p>
            ) : (
              <p>Phones and laptops that reach this box from anywhere through its own mesh.</p>
            )}
            {v.mesh === 'on' && (
              <Table<MeshDevice>
                caption="Mesh devices"
                hideCaption
                rows={v.devices}
                rowKey={(d) => d.id}
                empty="No phone or laptop is on the mesh yet."
                columns={[
                  { key: 'label', header: 'Device', sortValue: (d) => d.label },
                  { key: 'person', header: 'Belongs to', render: (d) => (d.mine ? 'You' : d.person_id) },
                  { key: 'online', header: 'State', render: (d) => <StatusPill tone={d.online ? 'ok' : 'neutral'} label={d.online ? 'Online' : 'Offline'} /> },
                  {
                    key: 'do',
                    header: '',
                    render: (d) => (
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={busy}
                        onClick={() => {
                          if (!window.confirm(`Take ${d.label} off the mesh now? It loses access at once and must be added again to come back.`)) return;
                          void act(async () => { await client.mesh.removeDevice(d.id); return `${d.label} was taken off the mesh.`; });
                        }}
                      >
                        Remove {d.label}
                      </Button>
                    ),
                  },
                ]}
              />
            )}
            {v.pending_keys.map((k) => (
              <p key={k.action_id} className="om-note" role="status">
                A one-time key for <strong>{k.label}</strong> is approved and waiting for you until {k.expires_at}.{' '}
                <Button size="sm" variant="primary" disabled={busy} onClick={() => void act(async () => { setShown(await client.mesh.collectKey(k.action_id)); return undefined; })}>
                  Show the key for {k.label}
                </Button>{' '}
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => void act(async () => { await client.mesh.revokeKey(k.action_id); return `The key for ${k.label} was revoked.`; })}>
                  Revoke the key for {k.label}
                </Button>
              </p>
            ))}
            {shown && <KeyShown k={shown} onDone={() => setShown(undefined)} />}
            {v.mesh === 'on' && !adding && (
              <Button variant="primary" onClick={() => { setAdding(true); setNote(undefined); }}>
                Add a device
              </Button>
            )}
            {v.mesh === 'on' && adding && (
              <AddForm client={client} done={(text, tone) => { setNote({ text, tone }); if (tone === 'ok') setAdding(false); void list.reload(); }} />
            )}
            {note && (
              <p className={`om-note om-tone-${note.tone}`} role="status">
                {note.text}
              </p>
            )}
          </>
        )}
      </Load>
    </Card>
  );
}

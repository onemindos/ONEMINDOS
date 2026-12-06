// SPDX-License-Identifier: Apache-2.0
// D-032: the TAK Server link card (GET/PUT/DELETE /v1/tak/bridge, POST /v1/tak/bridge/certificate).
// Switching on files a request the owner approves in Needs you; nothing connects before. Switching off is immediate.
// Every number shown comes from the gateway; an empty value says what is missing.
import { useState, type FormEvent } from 'react';
import type { components } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load, TextField, useRun } from '../../pages/parts';
import { useBuiltinClient } from '../registry';

type View = components['schemas']['TakBridgeView'];
type Action = components['schemas']['Action'];

const STATE: Record<string, string> = {
  connected: 'Connected', connecting: 'Connecting', retrying: 'Not reachable, trying again', off: 'Off',
};

export function TakLink() {
  const client = useBuiltinClient();
  const run = useRun();
  const view = usePoll(() => viaSdk(() => client.call<View>({ method: 'GET', path: '/v1/tak/bridge' })), 10_000);
  const [host, setHost] = useState('');
  const [port, setPort] = useState('8089');
  const [ca, setCa] = useState('');
  const [share, setShare] = useState('');
  const [shareBox, setShareBox] = useState(false);
  const [filed, setFiled] = useState<string>();

  const connect = async (e: FormEvent) => {
    e.preventDefault();
    const body = { host: host.trim(), port: Number(port) || 8089, server_ca_pem: ca, share_box: shareBox,
      share: share.split(/[\s,]+/).filter(Boolean) };
    const act = await run(() => viaSdk(() => client.call<Action>({ method: 'PUT', path: '/v1/tak/bridge', body })), 'The TAK link was not requested');
    if (act) setFiled(act.id);
  };
  const off = async () => {
    await run(() => viaSdk(() => client.call<View>({ method: 'DELETE', path: '/v1/tak/bridge' })), 'The TAK link did not switch off');
    await view.reload();
  };
  const boxCert = async () => {
    await run(() => viaSdk(() => client.call({ method: 'POST', path: '/v1/tak/bridge/certificate', body: { source: 'box_ca' } })),
      'No certificate was made');
    await view.reload();
  };

  return <Card title="TAK Server link">
    <Load res={view} what="the TAK link">{(v) => <>
      <p>{v.enabled ? STATE[v.state] ?? v.state : 'Off. This box sends nothing to TAK.'}
        {v.last_error && v.enabled ? ` (${v.last_error})` : ''}</p>
      <dl className="om-facts">
        <dt>Server</dt><dd>{v.server ? `${v.server.host}:${v.server.port}` : 'None chosen'}</dd>
        <dt>Sends</dt><dd>{[...(v.share_box ? ['this box'] : []), ...v.share].join(', ') || 'Nothing'}</dd>
        <dt>Certificate</dt><dd>{v.client_cert ? `${v.client_cert.subject} (${v.client_cert.source.replace('_', ' ')})` : 'None yet'}</dd>
        <dt>TAK markers on the map</dt><dd>{v.markers}</dd>
        <dt>Sent / received</dt><dd>{v.counters.sent} / {v.counters.received}</dd>
        <dt>TAK tasking ignored</dt><dd>{v.counters.tasking_ignored}</dd>
      </dl>
      {v.enabled && <Button variant="secondary" onClick={() => void off()}>Switch off</Button>}
      {!v.client_cert && <p>
        The link needs a client certificate. <Button size="sm" onClick={() => void boxCert()}>Make one from this box</Button>{' '}
        Then ask the TAK Server&apos;s admin to trust this box&apos;s CA, or use <code>onemind tak bridge enroll</code>.
      </p>}
      {filed
        ? <p role="status">Waiting for your approval in Needs you (request {filed}). Nothing connects before.</p>
        : v.client_cert && <form onSubmit={(e) => void connect(e)} className="dash-stack">
          <TextField id="tak-host" label="TAK Server address" value={host} onChange={setHost} />
          <TextField id="tak-port" label="Port" value={port} onChange={setPort} />
          <label htmlFor="tak-ca">TAK Server CA certificate (PEM)</label>
          <textarea id="tak-ca" rows={4} value={ca} onChange={(e) => setCa(e.target.value)} />
          <TextField id="tak-share" label="Things to send (class.id, separated by spaces)" value={share} onChange={setShare} />
          <label><input type="checkbox" checked={shareBox} onChange={(e) => setShareBox(e.target.checked)} /> Send this box&apos;s position</label>
          <p className="om-note">Everyone on that TAK Server sees what you send. People are never sent.</p>
          <Button type="submit" variant="primary" disabled={!host.trim() || !ca.trim()}>Ask to connect</Button>
        </form>}
    </>}</Load>
  </Card>;
}

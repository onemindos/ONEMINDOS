// SPDX-License-Identifier: Apache-2.0
// OneRadio: ham radio and LoRa on the box (founder 2026-12-06, Debian native first). One read of GET /v1/oneradio:
// the tools the image carries from Debian (with their versions), RTL-SDR receivers the machines report, the USB radio
// cards (confirmed on the Radios card below, owner only), the OneRadio kits with what the image already has, and plain
// words for what is not built yet. Nothing here opens, probes or keys a radio.
import { type components } from '@onemind/sdk';
import { Card, StatusPill } from '@onemind/ui';
import { usePoll } from '../lib/hooks';
import { useGateway } from '../lib/gateway';
import { useSignedIn } from '../session';
import { getJson } from './records';
import { Load } from './parts';
import { Radios } from './nodes/Radios';

type View = components['schemas']['OneRadioView'];
type Kit = components['schemas']['OneRadioKit'];

const mb = (kib: number) => (kib >= 1024 ? `${(kib / 1024).toFixed(1)} MB` : `${kib} KB`);

function parse(value: View): View {
  if (!value || value.schema !== 'onemind.oneradio/v1' || !Array.isArray(value.tools) || !Array.isArray(value.kits)) {
    throw new Error('The hub returned something this page does not understand.');
  }
  return value;
}

export function OneRadio() {
  const { token, person, mock } = useSignedIn();
  if (mock) return <p className="om-note">OneRadio reads a real hub. Sign in to a box to see its radios.</p>;
  return <LiveOneRadio key={person} token={token} />;
}

function KitCard({ kit }: { kit: Kit }) {
  const have = kit.packages.filter((p) => p.in_image).length;
  const own = kit.packages.reduce((s, p) => s + (p.installed_kib ?? 0), 0);
  const gui = kit.packages.filter((p) => p.gui).length;
  return <li aria-label={kit.name}>
    <strong>{kit.name}</strong>{' '}
    <StatusPill tone={kit.installed ? 'ok' : 'neutral'} label={kit.installed ? 'installed' : have ? `${have} of ${kit.packages.length} in the image` : 'not installed'} />
    <p>{kit.description}</p>
    <p className="om-note">Debian task {kit.task}: {kit.packages.length} packages, {mb(own)} of their own{gui ? `, ${gui} with a window` : ''}.</p>
    <details>
      <summary>Packages</summary>
      <ul>{kit.packages.map((p) => <li key={p.name}><code>{p.name}</code> {p.version}{p.in_image ? ' (in the image)' : ''}</li>)}</ul>
    </details>
  </li>;
}

function LiveOneRadio({ token }: { token: string }) {
  const sdk = useGateway(token);
  const view = usePoll(async () => parse(await getJson<View>(sdk, '/v1/oneradio')), 30_000);
  return <>
    <Load res={view} what="Reading OneRadio">{(v) => <>
      <Card title="Radio tools on this box">
          {!v.package_list && <p className="om-note">This hub cannot read its image's package list, so it cannot say which radio tools are installed.</p>}
          <ul>{v.tools.map((t) => <li key={t.package}>
            <strong>{t.command ?? t.package}</strong>{' '}
            <StatusPill tone={t.present ? 'ok' : 'neutral'} label={t.present ? `installed ${t.version}` : 'not installed'} />
            <p>{t.purpose}</p>
          </li>)}</ul>
          <p className="om-note">These come from Debian 13 and start nothing by themselves. A modem or rig daemon runs only after you set it up.</p>
      </Card>
      <Card title="Receivers">
          {v.receivers.length === 0
            ? <p>No SDR receiver found. Plug an RTL-SDR dongle into a machine and it appears here.</p>
            : <ul>{v.receivers.map((r) => <li key={`${r.node_id}-${r.usb_port ?? r.usb_id}`}>
              <strong>{r.model ?? r.kind}</strong> on {r.hostname || r.node_id} <StatusPill tone={r.node_status === 'online' ? 'ok' : 'neutral'} label={r.node_status} />
            </li>)}</ul>}
          <p className="om-note">Found by the USB id alone. OneMind does not open or probe the receiver.</p>
      </Card>
      <Card title="OneRadio kits">
          <p>Each kit is one Debian Hamradio group, installed together.</p>
          {!v.kit_install.available && <p role="status" className="om-note om-tone-warn">{v.kit_install.reason}</p>}
          <ul>{v.kits.map((k) => <KitCard key={k.id} kit={k} />)}</ul>
      </Card>
      <Card title="Messages on the map">
          <p>{v.messages.available ? 'APRS and LoRa positions are on OneMap.' : v.messages.reason}</p>
      </Card>
    </>}</Load>
    <Radios />
  </>;
}

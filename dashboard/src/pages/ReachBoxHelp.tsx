// SPDX-License-Identifier: Apache-2.0
// "Reach your box by its name": the page behind every "this app does not open from here" message (WO-115).
import { Card, PageHeader } from '@onemind/ui';
import { useOpenApp } from '../lib/appOpener';
import { TrustThisBox } from './TrustThisBox';

export function ReachBoxHelp() {
  const { box } = useOpenApp();
  const here = window.location.hostname;
  const name = box?.name ?? (here.endsWith('.local') ? here : undefined);
  return <div className="dash-stack">
    <PageHeader title="Reach your box by its name" lede="OneMind also opens by the box's IP address. Apps open only by its name, because each app has an address of its own below that name." />
    <Card title="Open it by name">
      <p>{name ? <>Your box is <strong>{name}</strong>.{box && <> <a href={box.url}>Open OneMind at {box.name}</a>. You sign in there once more.</>}</>
        : <>The name ends in <strong>.local</strong>. OneMind could not read it just now: reload this page to ask again.</>}</p>
    </Card>
    <Card title="If the name does not open">
      <ul>
        <li>Join the same home network as the box. A guest Wi-Fi often keeps devices apart, and away from home the name is not found.</li>
        <li>Turn off a VPN on this device and try again. Many VPNs look up every name outside your home.</li>
        <li>Type the whole address, with https:// in front, so the browser does not search for it.</li>
        <li>Try another phone or computer. Some devices do not look up names that end in .local.</li>
      </ul>
      <p>If the browser warns about the certificate, this device does not trust your box yet:</p>
      <TrustThisBox />
    </Card>
  </div>;
}

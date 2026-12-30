// SPDX-License-Identifier: Apache-2.0
// How the box is: its health, its network, its sound, and the battery of a computer that has one.
import type { components } from '@onemind/sdk';
import { StatusPill, formatAgo, type IconName } from '@onemind/ui';
import { useHub } from '../../data/hub';
import { useBoxStatus } from '../../data/homeStatus';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useBoxScreen, type BoxScreen } from '../boxScreen';
import { href } from '../routes';
import { useShell } from '../Shell';
import { BarItem, type BarTone } from './barItem';
import { NOT_CONNECTED, useControl, useControlSettings, type ControlId, type PowerMode } from './controls';
import { Choice, Group, LevelRow, Row, SwitchRow } from './parts';

type Row_ = { source: string; label: string; tone: BarTone; word: string; summary: string; to?: string };
const TONE: Record<string, BarTone> = { ok: 'ok', attention: 'warn', critical: 'bad', unknown: 'unknown' };
const WORD: Record<BarTone, string> = { ok: 'OK', warn: 'Needs attention', bad: 'Critical', unknown: 'Unknown' };
const PILL = { ok: 'ok', warn: 'warn', bad: 'bad', unknown: 'neutral' } as const;
/** Always in the panel; the others only when something is wrong with them. */
const ALWAYS = ['storage', 'backups', 'updates'];
/** They stand in the notification centre: what needs the person has one place. */
const ELSEWHERE = ['alerts', 'approvals'];
const LOOK: Record<string, string> = { storage: href.storage, backups: href.backups, updates: href.updates, apps: href.installed, mesh: href.network };

/** The worst of them; "unknown" is never shown as fine. */
export function worst(tones: readonly BarTone[]): BarTone {
  return (['bad', 'warn', 'unknown'] as const).find(tone => tones.includes(tone)) ?? 'ok';
}

export function useBoxHealth(demo?: boolean): { tone: BarTone; rows: Row_[] } {
  const { freshness, ageS } = useHub();
  const status = useBoxStatus();
  const { nav } = useShell();
  const last = ageS === undefined ? '' : `Last answered ${formatAgo(ageS)}`;
  const hub: Row_ = { source: 'hub', label: 'Connection to the hub', summary: demo ? 'Demo data' : freshness === 'live' ? '' : last, ...({
    live: { tone: 'ok', word: 'Connected' }, stale: { tone: 'warn', word: 'Slow to answer' }, offline: { tone: 'bad', word: 'Not connected' }, unknown: { tone: 'unknown', word: 'Connecting' },
  } as const)[freshness], ...(demo ? { tone: 'unknown', word: 'Demo data', summary: '' } : {}) };
  const rows = demo ? [] : status.filter(row => !ELSEWHERE.includes(row.source) && (ALWAYS.includes(row.source) || row.state === 'attention' || row.state === 'critical')).map((row): Row_ => {
    const tone = freshness === 'offline' ? 'unknown' : TONE[row.state]!;
    const to = LOOK[row.source];
    return { source: row.source, label: row.label, tone, word: WORD[tone], summary: row.summary, to: to && nav.some(item => item.href === to) ? to : undefined };
  });
  const all = [hub, ...rows];
  return { tone: worst(all.map(row => row.tone)), rows: all };
}

const SAID: Record<BarTone, string> = { ok: 'all well', warn: 'needs attention', bad: 'critical', unknown: 'not known yet' };
export function HealthItem({ demo }: { demo?: boolean }) {
  const { tone, rows } = useBoxHealth(demo);
  return <BarItem id="health" title="Box health" label={demo ? 'Box health: demo data' : `Box health: ${SAID[tone]}`} icon={tone === 'bad' || tone === 'warn' ? 'alert' : 'health'}
    tone={tone} width="panel" content={demo && <span className="bar-demo">Demo</span>}>
    {() => <><h3 className="bar-heading">Box health</h3><ul className="bar-health">{rows.map(row => <li key={row.source}>
      <span className="bar-label"><strong>{row.label}</strong>{row.summary && <span className="bar-hint">{row.summary}</span>}</span>
      <StatusPill tone={PILL[row.tone]} label={row.word} />
      {row.to ? <a className="bar-look" href={row.to} aria-label={`Look at ${row.label}`}>Look</a> : <span className="bar-look" />}
    </li>)}</ul><Power /></>}
  </BarItem>;
}

/** A power supply with a battery (UPS) that the box reads, if it has one. */
function Power() {
  const { api, mock } = useSignedIn();
  const ups = usePoll(() => mock ? Promise.resolve(undefined) : api.ups?.() ?? Promise.resolve(undefined), 0);
  if (ups.error || !ups.data?.present) return null;
  const words = { online: 'On mains power', on_battery: 'On battery', low_battery: 'Battery low', unknown: 'Unknown', none: 'None' }[ups.data.state];
  return <p className="bar-text">Backup power: {words}{ups.data.battery_percent != null ? `, ${ups.data.battery_percent}%` : ''}</p>;
}

type Net = components['schemas']['NetworkView'];
type Link = NonNullable<BoxScreen['network']>;
export const NETWORK: Record<Link | 'unknown', { icon: IconName; word: string }> = {
  wired: { icon: 'ethernet', word: 'Wired' }, wifi: { icon: 'wifi', word: 'Wi-Fi' }, offline: { icon: 'wifi-off', word: 'Not connected' }, unknown: { icon: 'network', word: 'Unknown' },
};

/** What the box is connected with: from its own screen, else from the owner's view of the network. */
export function useNetwork(): { link: Link | 'unknown'; ports: { name: string; kind: string }[] } {
  const { token, mock } = useSignedIn();
  const { role } = useShell();
  const sdk = useGateway(token);
  const here = useBoxScreen()?.network;
  const allowed = !mock && role === 'owner';
  const res = usePoll(() => allowed ? viaSdk(() => sdk.call<Net>({ method: 'GET', path: '/v1/network' })) : Promise.resolve(undefined), 60_000);
  const view = !res.error && res.data?.available ? res.data : undefined;
  const up = (view?.interfaces ?? []).filter(item => item.state === 'up' && (item.kind === 'ethernet' || item.kind === 'wifi'));
  const link = here ?? (!view ? 'unknown' : up.some(item => item.kind === 'ethernet') ? 'wired' : up.length ? 'wifi' : 'offline');
  return { link, ports: up.map(item => ({ name: item.name, kind: item.kind === 'wifi' ? 'Wi-Fi' : 'Cable' })) };
}

/** The way to a control's page in Settings, in its place also before that page exists. */
function SettingsRow({ id, children }: { id: ControlId; children: string }) {
  const to = useControlSettings(id);
  const { nav } = useShell();
  if (to && !to.startsWith('/settings') && !nav.some(item => item.href === to)) return null;
  return <Group label="Settings"><Row icon="settings" href={to} off={to ? undefined : NOT_CONNECTED}>{children}</Row></Group>;
}

export function NetworkItem({ boxName, network }: { boxName: string; network: ReturnType<typeof useNetwork> }) {
  const { link } = network;
  const { icon, word } = NETWORK[link];
  return <BarItem id="network" title="Network" label={`Network: ${word}`} icon={icon} width="panel" phone="hide">
    {() => <NetworkPanel boxName={boxName} network={network} />}
  </BarItem>;
}

export function NetworkPanel({ boxName, network: { link, ports } }: { boxName: string; network: ReturnType<typeof useNetwork> }) {
  return <><h3 className="bar-heading">Network<span className="bar-hint">of {boxName}</span></h3>
      <Group label="Connection">
        <p className="bar-text"><strong>{link === 'unknown' ? 'What it is connected to is not known here' : link === 'offline' ? 'Not connected' : `Connected with ${link === 'wired' ? 'a cable' : 'Wi-Fi'}`}</strong></p>
        {ports.map(port => <p className="bar-text" key={port.name}>{port.kind} · {port.name}</p>)}
      </Group>
      <Group label="Wi-Fi"><WifiSwitch /></Group>
      <SettingsRow id="wifi">Network settings</SettingsRow>
  </>;
}
function WifiSwitch() {
  const wifi = useControl('wifi');
  return <SwitchRow icon="wifi" name="Wi-Fi" on={wifi?.on ?? false} state={wifi?.state ?? NOT_CONNECTED} off={!wifi} busy={wifi?.busy} onChange={wifi?.set} />;
}

export function SoundItem({ boxName }: { boxName: string }) {
  return <BarItem id="sound" title="Sound" label="Sound" icon="sound" width="panel" phone="hide">
    {() => <SoundPanel boxName={boxName} />}
  </BarItem>;
}
function SoundPanel({ boxName }: { boxName: string }) {
  const sound = useControl('sound');
  return <><h3 className="bar-heading">Sound<span className="bar-hint">on {boxName}</span></h3>
    <Group label="Volume">
      <LevelRow icon="sound" name="Volume" control={sound} />
      <SwitchRow name="Mute" on={sound?.muted ?? false} state={sound ? sound.muted ? 'On' : 'Off' : NOT_CONNECTED} off={!sound?.setMuted} busy={sound?.busy} onChange={sound?.setMuted} />
    </Group>
    <SettingsRow id="sound">Sound settings</SettingsRow>
  </>;
}

/** Below this many percent the battery is a warning. */
const LOW_BATTERY = 15;
const MODES: readonly (readonly [PowerMode, string])[] = [['saver', 'Save'], ['balanced', 'Balanced'], ['performance', 'Fast']];

export function BatteryItem({ boxName }: { boxName: string }) {
  const battery = useBoxScreen()?.battery;
  if (!battery) return null;
  const { percent, charging } = battery;
  const low = percent < LOW_BATTERY;
  const icon: IconName = charging ? 'battery-charging' : low ? 'battery-warning' : percent < 40 ? 'battery-low' : percent < 75 ? 'battery-medium' : 'battery-full';
  return <>
    <BarItem id="battery" title="Battery" label={`Battery: ${percent}%${charging ? ', charging' : ''}`} icon={icon} width="panel" tone={low ? 'bad' : undefined} content={<span>{percent}%</span>}>
      {() => <BatteryPanel boxName={boxName} percent={percent} charging={charging} />}
    </BarItem>
    {/* Always there, so a screen reader hears the warning when it appears; without the number, so it hears it once. */}
    <span role="status" className="om-visually-hidden">{low ? (charging ? 'Battery low' : 'Battery low, plug in') : ''}</span>
  </>;
}
function BatteryPanel({ boxName, percent, charging }: { boxName: string; percent: number; charging: boolean }) {
  return <><h3 className="bar-heading">Battery<span className="bar-hint">of {boxName}</span></h3>
    <p className="bar-text"><strong>{percent}%</strong> · {charging ? 'Charging' : 'On battery'}</p>
    <Choice name="Power use" options={MODES} control={useControl('powerMode')} />
    <SettingsRow id="powerMode">Battery settings</SettingsRow>
  </>;
}

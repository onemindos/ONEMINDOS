// SPDX-License-Identifier: Apache-2.0
// The menu on the OneMind logo: this box, its settings, what was open last, and leaving.
import { useState } from 'react';
import { Link } from 'react-router';
import { BrandMark, Button, Dialog, type IconName } from '@onemind/ui';
import type { components } from '@onemind/sdk';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { storageTile } from '../quick/quickData';
import { href } from '../routes';
import { BarItem } from './barItem';
import { NOT_CONNECTED, useControl, type PowerControl } from './controls';
import { Group, Row } from './parts';

export interface RecentApp { path: string; title: string }
type Power = 'sleep' | 'restart' | 'shutdown';
const POWER: Record<Exclude<Power, 'sleep'>, { icon: IconName; row: string; title: (box: string) => string; text: string; go: string }> = {
  restart: { icon: 'restart', row: 'Restart…', title: box => `Restart ${box}?`, go: 'Ask to restart',
    text: 'Everyone using the box loses the connection for a few minutes. It restarts only after an owner approves the request.' },
  shutdown: { icon: 'power', row: 'Shut down…', title: box => `Shut down ${box}?`, go: 'Ask to shut down',
    text: 'The box switches off and stays off until someone presses its power button. It happens only after an owner approves the request.' },
};

export function OneMindMenu({ boxName, name, recent, front, onShowDesktop, onClose, onLock, onSignOut }: {
  boxName: string;
  /** The person's name, for "Sign out". */
  name?: string;
  recent: readonly RecentApp[];
  front?: string;
  onShowDesktop?: () => void;
  onClose?: () => void;
  onLock?: () => void;
  onSignOut: () => void;
}) {
  const [dialog, setDialog] = useState<'about' | 'restart' | 'shutdown'>();
  const shut = () => setDialog(undefined);
  return <>
    <BarItem id="onemind" side="left" title="OneMind" label="OneMind menu" className="dsk-preview-brand" content={<BrandMark size={19} />}>
      {({ run }) => <Panel {...{ recent, front, name, run }} onAbout={() => run(() => setDialog('about'))} onPower={kind => run(() => setDialog(kind))}
        onShowDesktop={onShowDesktop && (() => run(onShowDesktop))} onClose={onClose && (() => run(onClose))} onLock={onLock && (() => run(onLock))} onSignOut={() => run(onSignOut)} />}
    </BarItem>
    {dialog === 'about' && <AboutDialog boxName={boxName} close={shut} />}
    {dialog === 'restart' && <PowerDialog kind="restart" boxName={boxName} close={shut} />}
    {dialog === 'shutdown' && <PowerDialog kind="shutdown" boxName={boxName} close={shut} />}
  </>;
}

function Panel({ recent, front, name, onAbout, onPower, onShowDesktop, onClose, onLock, onSignOut }: {
  recent: readonly RecentApp[]; front?: string; name?: string;
  onAbout: () => void; onPower: (kind: 'restart' | 'shutdown') => void;
  onShowDesktop?: () => void; onClose?: () => void; onLock?: () => void; onSignOut: () => void;
}) {
  const [more, setMore] = useState(false);
  const sleep = useControl('sleep');
  const restart = useControl('restart');
  const shutdown = useControl('shutdown');
  const why = (control: PowerControl | undefined) => control ? control.off : NOT_CONNECTED;
  return <>
    <Group label="This box">
      <Row icon="info" onClick={onAbout}>About this box</Row>
    </Group>
    <Group label="Places">
      <Row icon="settings" href={href.settings}>Settings</Row>
      <Row icon="market" href={href.market}>Market</Row>
      <Row icon="clock" off={recent.length ? undefined : 'Nothing opened yet'} expanded={recent.length ? more : undefined} onClick={() => setMore(!more)}>Recent</Row>
      {more && <Group label="Recent apps">{recent.map(app => <Row key={app.path} href={app.path}><span className="bar-indent">{app.title}</span></Row>)}</Group>}
    </Group>
    <Group label="Windows">
      <Row icon="monitor" off={onShowDesktop ? undefined : 'No window is open'} onClick={onShowDesktop}>Show desktop</Row>
      {front && onClose && <Row icon="x" shortcut="Esc" onClick={onClose}>Close {front}</Row>}
    </Group>
    <Group label="Power">
      <Row icon="moon" off={why(sleep)} onClick={() => void sleep?.ask()}>Sleep</Row>
      {(['restart', 'shutdown'] as const).map(kind => <Row key={kind} icon={POWER[kind].icon} off={why({ restart, shutdown }[kind])} onClick={() => onPower(kind)}>{POWER[kind].row}</Row>)}
    </Group>
    <Group label="Leave">
      {onLock && <Row icon="lock" onClick={onLock}>Lock screen</Row>}
      <Row icon="sign-out" onClick={onSignOut}>Sign out{name ? ` ${name}` : ''}</Row>
    </Group>
  </>;
}

function PowerDialog({ kind, boxName, close }: { kind: 'restart' | 'shutdown'; boxName: string; close: () => void }) {
  const control = useControl(kind);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [sent, setSent] = useState<string>();
  const words = POWER[kind];
  const ask = async () => {
    if (!control || busy) return;
    setBusy(true);
    setError('');
    try { setSent((await control.ask()).id); }
    catch (e) { setError(`The request was not sent. ${e instanceof Error ? e.message : ''}`); }
    finally { setBusy(false); }
  };
  if (sent !== undefined) return <Dialog open onClose={close} title="Waiting for approval" description={`${boxName} does nothing until an owner approves the request.`}
    actions={<Button onClick={close}>Close</Button>}><Link to={href.approval(sent)} onClick={close}>Open the request</Link></Dialog>;
  return <Dialog role="alertdialog" open onClose={close} title={words.title(boxName)} description={words.text} actions={<>
    <Button variant="ghost" onClick={close}>Cancel</Button>
    <Button variant="danger" busy={busy} disabled={!control || !!control.off} onClick={() => void ask()}>{words.go}</Button>
  </>}>{error ? <p role="alert">{error}</p> : control?.off ? <p role="status">{control.off}</p> : null}</Dialog>;
}

function AboutDialog({ boxName, close }: { boxName: string; close: () => void }) {
  const { token, mock } = useSignedIn();
  const sdk = useGateway(token);
  const get = <T,>(path: string) => (mock ? Promise.resolve(undefined) : viaSdk(() => sdk.call<T>({ method: 'GET', path })));
  const box = usePoll(() => get<components['schemas']['Instance']>('/v1/instance'), 0);
  const address = usePoll(() => get<components['schemas']['InstanceAddress']>('/v1/instance/address'), 0);
  const storage = usePoll(() => get<unknown>('/v1/storage'), 0);
  const said = (res: { loading: boolean; error?: { status: number } }, value: string | undefined) =>
    mock ? 'Demo data' : value ?? (res.error?.status === 403 ? 'Not shown for your account' : res.loading ? 'Checking' : 'Unknown');
  const facts = [
    ['Version', said(box, box.data?.version)],
    ['Address', said(address, address.data?.url)],
    ['Storage', said(storage, storage.data === undefined || storage.error ? undefined : storageTile(storage.data).value)],
  ];
  return <Dialog open onClose={close} title="About this box" size="sm" actions={<Button onClick={close}>Close</Button>}>
    <div className="bar-about">
      <BrandMark size={56} />
      <strong>{box.data?.name ?? boxName}</strong>
      <dl>{facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
      <Link to={href.setting('about')} onClick={close}>More about this box</Link>
    </div>
  </Dialog>;
}

// SPDX-License-Identifier: Apache-2.0
// The switches a person uses every day, in one panel: tiles and sliders, no list of links.
import { useEffect, useRef, useState } from 'react';
import { useOptionalCustomize } from '@onemind/ui';
import { useBoxScreen } from '../boxScreen';
import { MODE_LABELS, useHubMode } from '../modes/hubMode';
import { MODE_HINTS, ModeControls } from '../modes/ModeControls';
import type { ViewChoice } from '../quick/viewPref';
import { PRO_ROLES } from '../roles';
import { useShell } from '../Shell';
import { BarItem, useBar } from './barItem';
import { NOT_CONNECTED, useControl } from './controls';
import { Choice, Group, LevelRow, Row, Tile } from './parts';
import { NETWORK, NetworkPanel, type useNetwork } from './StatusItems';

export interface ControlCentreProps {
  boxName: string;
  viewChoice: ViewChoice;
  onViewChoice: (choice: ViewChoice) => void;
  onSearch: () => void;
  onAsk: () => void;
  onConsoleView?: () => void;
}

type Props = ControlCentreProps & { network: ReturnType<typeof useNetwork> };

export function ControlCentre({ network, ...props }: Props) {
  const [modes, setModes] = useState(false);
  const { show } = useBar();
  return <>
    <BarItem id="controls" title="Control centre" label="Control centre" icon="settings" width="panel">
      {({ run }) => <Panel {...props} link={network.link} run={run} onNetwork={() => show('network')}
        onModes={() => run(() => setModes(true))} />}
    </BarItem>
    {modes && <ModeControls close={() => setModes(false)} />}
  </>;
}

export function DetachedControlCentre({ network, ...props }: Props) {
  const [modes, setModes] = useState(false);
  const [networkOpen, setNetworkOpen] = useState(false);
  const content = useRef<HTMLDivElement>(null);
  useEffect(() => { content.current?.querySelector('button')?.focus(); }, [networkOpen]);
  return <div ref={content}>
    {networkOpen ? <>
      <Row icon="menu" onClick={() => setNetworkOpen(false)}>Back to Control centre</Row>
      <NetworkPanel boxName={props.boxName} network={network} />
    </> : <Panel {...props} link={network.link} run={action => action()}
      onNetwork={() => setNetworkOpen(true)} onModes={() => setModes(true)} />}
    {modes && <ModeControls close={() => setModes(false)} />}
  </div>;
}

function Panel({ boxName, viewChoice, onViewChoice, onSearch, onAsk, onConsoleView, link, run, onModes, onNetwork }: ControlCentreProps & {
  link: keyof typeof NETWORK; run: (action: () => void) => void; onModes: () => void; onNetwork: () => void;
}) {
  const { role, view } = useShell();
  const here = useBoxScreen();
  const theme = useOptionalCustomize();
  const mode = useHubMode()?.mode;
  const quiet = useControl('doNotDisturb');
  const bluetooth = useControl('bluetooth');
  const sound = useControl('sound');
  const pro = typeof role === 'string' && PRO_ROLES.has(role);
  return <>
    <div className="bar-tiles" role="group" aria-label="Switches">
      <Tile icon={NETWORK[link].icon} name="Network" state={NETWORK[link].word} onClick={onNetwork} />
      <Tile icon="bluetooth" name="Bluetooth" state={bluetooth?.state ?? NOT_CONNECTED} on={bluetooth?.on ?? false} off={!bluetooth || bluetooth.busy} onClick={() => bluetooth?.set(!bluetooth.on)} />
      <Tile icon="bell" name="Do not disturb" state={quiet?.state ?? NOT_CONNECTED} on={quiet?.on ?? false} off={!quiet || quiet.busy} onClick={() => quiet?.set(!quiet.on)} />
      <Tile icon="gauge" name={mode ? `Mode: ${MODE_LABELS[mode]}` : 'Mode'} state={mode ? MODE_HINTS[mode] : 'Not known yet'} onClick={onModes} />
      <Tile icon="search" name="Search" state="Ctrl/⌘ K" onClick={() => run(onSearch)} />
      <Tile icon="agent" name="Ask" state="Option Space" onClick={() => run(onAsk)} />
    </div>
    <Group title={`On ${boxName}`}>
      <LevelRow icon="sound" name="Sound" control={sound} />
      {here && <BrightnessRow />}
    </Group>
    <Group label="Looks">
      {theme && <Choice name="Colours" options={[['light', 'Light'], ['dark', 'Dark'], ['system', 'Auto']] as const}
        control={{ value: theme.prefs.theme === 'schedule' ? undefined : theme.prefs.theme, set: next => theme.update({ theme: next }) }} />}
      {pro && <Choice name="Screens" options={[['simple', 'Simple'], ['auto', 'Everything']] as const} control={{ value: view === 'simple' ? 'simple' : viewChoice, set: onViewChoice }} />}
    </Group>
    {onConsoleView && <Group label="More">
      <Row icon="menu" onClick={() => run(onConsoleView)}>Console view</Row>
    </Group>}
  </>;
}

/** Only on the box's own screen: elsewhere it would dim a screen the person does not see. */
function BrightnessRow() {
  return <LevelRow icon="brightness" name="Brightness" control={useControl('brightness')} />;
}

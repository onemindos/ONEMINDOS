// SPDX-License-Identifier: Apache-2.0
// The switches a person uses every day, in one panel: tiles and sliders, no list of links.
import { useState } from 'react';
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
import { NETWORK, type useNetwork } from './StatusItems';

export interface ControlCentreProps {
  boxName: string;
  viewChoice: ViewChoice;
  onViewChoice: (choice: ViewChoice) => void;
  onSearch: () => void;
  onAsk: () => void;
  onConsoleView?: () => void;
}

export function ControlCentre({ network, ...props }: ControlCentreProps & { network: ReturnType<typeof useNetwork> }) {
  const [modes, setModes] = useState(false);
  return <>
    <BarItem id="controls" title="Control centre" label="Control centre" icon="settings" width="panel">
      {({ run }) => <Panel {...props} link={network.link} run={run} onModes={() => run(() => setModes(true))} />}
    </BarItem>
    {modes && <ModeControls close={() => setModes(false)} />}
  </>;
}

function Panel({ boxName, viewChoice, onViewChoice, onSearch, onAsk, onConsoleView, link, run, onModes }: ControlCentreProps & {
  link: keyof typeof NETWORK; run: (action: () => void) => void; onModes: () => void;
}) {
  const { role, view } = useShell();
  const { show } = useBar();
  const here = useBoxScreen();
  const theme = useOptionalCustomize();
  const mode = useHubMode()?.mode;
  const quiet = useControl('doNotDisturb');
  const bluetooth = useControl('bluetooth');
  const sound = useControl('sound');
  const pro = typeof role === 'string' && PRO_ROLES.has(role);
  return <>
    <div className="bar-tiles" role="group" aria-label="Switches">
      <Tile icon={NETWORK[link].icon} name="Network" state={NETWORK[link].word} onClick={() => show('network')} />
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

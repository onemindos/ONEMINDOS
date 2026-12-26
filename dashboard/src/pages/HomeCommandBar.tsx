// SPDX-License-Identifier: Apache-2.0
import { Button } from '@onemind/ui';
import { appOpening, onBox, type OpenableApp } from '../data/adapters';
import { OpenNote } from '../lib/appOpener';

interface Props {
  apps: readonly OpenableApp[];
  openPalette: () => void;
  /** useOpenApp's: how the agent's app opens from this page, and opening it (WO-115). */
  opening?: (app: OpenableApp) => ReturnType<typeof appOpening>;
  onOpen?: (app: OpenableApp) => void;
  location?: Pick<Location, 'hostname' | 'protocol'>;
}

/** The chat lives in the installed Hermes app behind the hub's app proxy. */
export function HomeCommandBar({ apps, openPalette, opening, onOpen, location }: Props) {
  const agent = apps.find((app) => app.id === 'hermes-agent');
  const how = agent && onBox(agent) ? (opening ?? ((a: OpenableApp) => appOpening(a, undefined, location)))(agent) : undefined;
  return (
    <div role="group" aria-label="Home commands" className="om-cz-swatches">
      <Button onClick={openPalette}>Run a command</Button>
      {how?.kind === 'here' && <a className="om-btn om-btn-secondary" href={how.url} target="_blank" rel="noopener noreferrer"
        onClick={(e) => { if (onOpen) { e.preventDefault(); onOpen(agent!); } }}>Ask an agent<span className="om-visually-hidden"> (opens Hermes in a new tab)</span></a>}
      {how && how.kind !== 'here' && <>
        <Button aria-describedby="ask-agent-note" onClick={() => onOpen?.(agent!)}>Ask an agent</Button>
        <OpenNote id="ask-agent-note" opening={how} />
      </>}
    </div>
  );
}

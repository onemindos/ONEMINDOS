// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { Link } from 'react-router';
import { Button, Card, Dialog, Icon, PageHeader } from '@onemind/ui';
import { useShell } from '../Shell';
import { useSpacesDesktop } from '../spacesDesktop';
import { MODE_LABELS, useHubMode, type Mode } from './hubMode';
import './modes.css';

const MODE_HINTS: Record<Mode, string> = {
  calm: 'Everyday view', focus: 'Focused work', away: 'Away from your place',
  night: 'Dim the desktop', ops: 'Operations view', omni: 'Emergency display · 30 minutes',
};

export function ModeChip() {
  const { enabled } = useSpacesDesktop();
  const mode = useHubMode()?.mode;
  return enabled ? <Link to="/modes" className="dsk-mode-chip" data-mode={mode} aria-label={mode ? `Mode: ${MODE_LABELS[mode]}` : 'Mode'}>
    {mode ? MODE_LABELS[mode] : 'Mode'} <Icon name="chevron" size={14} />
  </Link> : null;
}

export function ModeControls() {
  const { enabled } = useSpacesDesktop();
  const hub = useHubMode();
  const { role } = useShell();
  const [confirm, setConfirm] = useState(false);
  const owner = role === 'owner';

  if (!enabled) return <Card title="Modes"><Link to="/settings/desktop">Turn on the Spaces desktop in Desktop settings</Link></Card>;
  return <div className="dash-stack">
    <PageHeader title="Modes" lede="Mode is shared across the hub." />
    {hub?.changeError && <p role="alert">{hub.changeError}</p>}
    {hub?.refreshFailed && hub.mode && <p role="status">Could not refresh the mode. Showing the last report.</p>}
    {!hub?.mode ? <p role="status">{hub?.loading ? 'Reading the hub mode…' : 'Not connected yet.'}</p>
      : <div className="dsk-mode-options" role="group" aria-label="Mode choices">
        {!owner && <p className="om-hint">Only the hub owner can change the mode.</p>}
        {(Object.keys(MODE_LABELS) as Mode[]).map(mode => <Button key={mode} type="button"
          variant={mode === 'omni' ? 'danger' : 'secondary'} disabled={!owner || hub.busy || hub.mode === mode}
          aria-pressed={hub.mode === mode} onClick={() => mode === 'omni' ? setConfirm(true) : void hub.setMode(mode)}>
          <strong>{MODE_LABELS[mode]}</strong><span>{MODE_HINTS[mode]}</span>
        </Button>)}
      </div>}
    <Dialog open={confirm} onClose={() => setConfirm(false)} title="Activate Omni mode?"
      description="Omni highlights the desktop for 30 minutes. The hub records when you activate it. The hub may ask you to verify your identity."
      actions={<Button variant="danger" onClick={() => { setConfirm(false); void hub?.setMode('omni'); }}>Activate Omni</Button>}>
      <Button variant="ghost" onClick={() => setConfirm(false)}>Cancel</Button>
    </Dialog>
  </div>;
}

export function ModeEffects() {
  const hub = useHubMode();
  const { role } = useShell();
  if (hub?.mode === 'night') return <div className="dsk-night-veil" aria-hidden="true" />;
  if (hub?.mode !== 'omni') return null;
  const minutes = String(Math.floor(hub.remaining / 60)).padStart(2, '0');
  const seconds = String(hub.remaining % 60).padStart(2, '0');
  return <>
    <div className="dsk-omni-frame" aria-hidden="true" />
    <div className="dsk-omni-banner" role="region" aria-label="Omni active">
      <strong>OMNI ACTIVE</strong> · <span role="timer">{minutes}:{seconds} left</span>
      {role === 'owner' && <> · <Button size="sm" variant="danger" busy={hub.busy} onClick={() => void hub.setMode('end-omni')}>End Omni</Button></>}
      {hub.changeError && <span role="alert">{hub.changeError}</span>}
    </div>
  </>;
}

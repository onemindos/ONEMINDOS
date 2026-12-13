// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { OneMindError, type SpacesDocument } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { usePoll } from '../lib/hooks';
import { useOptionalSpacesController } from '../shell/spaces/SpacesController';
import { displayLabel, displayOption, kioskHref, useDisplayTargets } from '../shell/spaces/displayTargets';
import { useSignedIn } from '../session';
import { useGateway } from '../lib/gateway';

const MAX_PINS = 16;

export function SpacesHubSettings() {
  const { token, mock } = useSignedIn();
  const client = useGateway(token);
  // On the desktop the shell holds the same document: it reads again after a save made here.
  const desktop = useOptionalSpacesController();
  const current = usePoll(() => mock ? Promise.resolve(undefined) : client.me.spaces.get(), 0);
  const displays = useDisplayTargets();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [display, setDisplay] = useState('');
  const [spaceId, setSpaceId] = useState('');
  const spaces = current.data?.spaces;
  const pins = spaces?.display_pins;
  const available = displays.monitors.filter(monitor => monitor.enabled);
  const selected = available.find(monitor => monitor.connector === display);
  const atLimit = !!pins && !!selected && Object.keys(pins).length >= MAX_PINS && !Object.hasOwn(pins, display);

  async function save(change: (doc: SpacesDocument) => SpacesDocument, failure: string) {
    const loaded = current.data;
    if (!loaded?.etag || saving) return;
    setSaving(true);
    setError('');
    try {
      await client.me.spaces.save(change(loaded.spaces), loaded.etag);
    } catch (e) {
      setError(e instanceof OneMindError && e.status === 412
        ? 'Your Spaces changed on another device. Review the current settings and try again.'
        : failure);
    } finally {
      desktop?.reload();
      await current.reload();
      setSaving(false);
    }
  }

  function pin(displayId: string, space: string | null) {
    void save(doc => {
      const display_pins = { ...doc.display_pins };
      if (space) display_pins[displayId] = space;
      else delete display_pins[displayId];
      return { ...doc, display_pins };
    }, 'Could not save the display pin.');
  }

  return <Card title="Saved Spaces">
    {error && <p role="alert">{error}</p>}
    {mock || current.error ? <p role="status">Hub Spaces storage is not connected yet.
      {!mock && <> <Button size="sm" onClick={() => void current.reload()}>Retry</Button></>}
    </p>
      : !spaces ? <p role="status">Loading your Spaces…</p>
      : <>
        <label>Active space{' '}
          <select value={spaces.active_space_id} disabled={saving || !current.data?.etag} onChange={event => {
            const active_space_id = event.currentTarget.value;
            void save(doc => ({ ...doc, active_space_id }), 'Could not save your active space.');
          }}>
            {spaces.spaces.map(space => <option key={space.id} value={space.id}>{space.name}</option>)}
          </select>
        </label>
        <h3>Display pins</h3>
        {!pins ? <p>Display pins are not connected yet.</p> : <>
          <form onSubmit={event => {
            event.preventDefault();
            if (selected && !atLimit) pin(selected.connector, spaceId || spaces.active_space_id);
          }}>
            <p>After pinning a Space, open its kiosk link on the display and sign in.</p>
            {displays.loading ? <p role="status">Checking connected displays…</p>
              : !displays.known ? <p role="status">Display availability could not be verified.</p>
                : !available.length && <p role="status">No enabled displays are connected to this hub.</p>}
            <label>Display{' '}
              <select value={selected?.connector ?? ''} disabled={saving || !available.length} required onChange={event => setDisplay(event.currentTarget.value)}>
                <option value="">Choose a connected display</option>
                {available.map(monitor => <option value={monitor.connector} key={monitor.connector}>{displayOption(monitor)}</option>)}
              </select>
            </label>{' '}
            <label>Space for display{' '}
              <select value={spaceId || spaces.active_space_id} onChange={event => setSpaceId(event.currentTarget.value)}>
                {spaces.spaces.map(space => <option key={space.id} value={space.id}>{space.name}</option>)}
              </select>
            </label>{' '}
            <Button size="sm" type="submit" disabled={saving || !current.data?.etag || !selected || atLimit}>Pin Space</Button>
            {atLimit && <p>Remove an existing pin before adding another display.</p>}
          </form>
          {Object.entries(pins).length > 0 && <ul>
            {Object.entries(pins).map(([displayId, space]) => {
              const label = displayLabel(displays, displayId);
              return <li key={displayId}>
                <strong>{label}</strong>{' · '}{spaces.spaces.find(item => item.id === space)?.name ?? 'Space unavailable'}{' '}
                <a href={kioskHref(displayId)} target="_blank" rel="noopener" aria-label={`Open kiosk for ${label}`}>Open kiosk</a>{' '}
                <Button size="sm" variant="ghost" disabled={saving || !current.data?.etag} aria-label={`Unpin ${label}`} onClick={() => pin(displayId, null)}>Unpin</Button>
              </li>;
            })}
          </ul>}
        </>}
      </>}
  </Card>;
}

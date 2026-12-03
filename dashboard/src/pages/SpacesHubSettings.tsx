// SPDX-License-Identifier: Apache-2.0
import { useId, useMemo, useState } from 'react';
import { OneMind, OneMindError, type SpacesDocument } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { usePoll } from '../lib/hooks';
import { useOptionalSpacesController } from '../shell/spaces/SpacesController';
import { useSignedIn } from '../session';

const DISPLAY_ID = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$/;
const MAX_PINS = 16;

export function SpacesHubSettings() {
  const { token, mock } = useSignedIn();
  const client = useMemo(() => new OneMind({ baseUrl: window.location.origin, token }), [token]);
  // On the desktop the shell holds the same document: it reads again after a save made here.
  const desktop = useOptionalSpacesController();
  const current = usePoll(() => mock ? Promise.resolve(undefined) : client.me.spaces.get(), 0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [display, setDisplay] = useState('');
  const [spaceId, setSpaceId] = useState('');
  const formId = useId();
  const spaces = current.data?.spaces;
  const pins = spaces?.display_pins;
  const id = display.trim();
  const atLimit = !!pins && Object.keys(pins).length >= MAX_PINS && !Object.hasOwn(pins, id);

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
            if (DISPLAY_ID.test(id) && !atLimit) pin(id, spaceId || spaces.active_space_id);
          }}>
            <p>Give the display a stable ID such as HDMI-A-1. Open its kiosk link on that screen and sign in.</p>
            <label htmlFor={formId}>Display ID{' '}</label>
            <input id={formId} value={display} maxLength={80} required onChange={event => setDisplay(event.currentTarget.value)} />{' '}
            <label>Space for display{' '}
              <select value={spaceId || spaces.active_space_id} onChange={event => setSpaceId(event.currentTarget.value)}>
                {spaces.spaces.map(space => <option key={space.id} value={space.id}>{space.name}</option>)}
              </select>
            </label>{' '}
            <Button size="sm" type="submit" disabled={saving || !current.data?.etag || !DISPLAY_ID.test(id) || atLimit}>Pin Space</Button>
            {id && !DISPLAY_ID.test(id) && <p>Use only letters, numbers, periods, underscores, colons or dashes, starting with a letter or number.</p>}
            {atLimit && <p>Remove an existing pin before adding another display.</p>}
          </form>
          {Object.entries(pins).length > 0 && <ul>
            {Object.entries(pins).map(([displayId, space]) => <li key={displayId}>
              <strong>{displayId}</strong>{' · '}{spaces.spaces.find(item => item.id === space)?.name ?? 'Space unavailable'}{' '}
              <a href={`/display/${encodeURIComponent(displayId)}?kiosk=1`} target="_blank" rel="noopener">Open kiosk for {displayId}</a>{' '}
              <Button size="sm" variant="ghost" disabled={saving || !current.data?.etag} aria-label={`Unpin ${displayId}`} onClick={() => pin(displayId, null)}>Unpin</Button>
            </li>)}
          </ul>}
        </>}
      </>}
  </Card>;
}

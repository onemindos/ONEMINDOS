// SPDX-License-Identifier: Apache-2.0
import { useMemo, useState } from 'react';
import { OneMind, OneMindError } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';

export function SpacesHubSettings() {
  const { token, mock } = useSignedIn();
  const client = useMemo(() => new OneMind({ baseUrl: window.location.origin, token }), [token]);
  const current = usePoll(() => mock ? Promise.resolve(undefined) : client.me.spaces.get(), 0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  async function selectSpace(id: string) {
    const loaded = current.data;
    if (!loaded?.etag || saving) return;
    setSaving(true);
    setError('');
    try {
      await client.me.spaces.save({ ...loaded.spaces, active_space_id: id }, loaded.etag);
    } catch (e) {
      setError(e instanceof OneMindError && e.status === 412
        ? 'Your Spaces changed on another device. Check the current space and try again.'
        : 'Could not save your active space.');
    } finally {
      await current.reload();
      setSaving(false);
    }
  }

  return <Card title="Saved Spaces">
    {error && <p role="alert">{error}</p>}
    {mock || current.error ? <p role="status">Hub Spaces storage is not connected yet.
      {!mock && <> <Button size="sm" onClick={() => void current.reload()}>Retry</Button></>}
    </p>
      : !current.data ? <p role="status">Loading your Spaces…</p>
      : <label>Active space{' '}
        <select value={current.data.spaces.active_space_id} disabled={saving || !current.data.etag}
          onChange={event => void selectSpace(event.currentTarget.value)}>
          {current.data.spaces.spaces.map(space => <option key={space.id} value={space.id}>{space.name}</option>)}
        </select>
      </label>}
  </Card>;
}

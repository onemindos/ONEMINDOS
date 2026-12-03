// SPDX-License-Identifier: Apache-2.0
// The optional starter kit (L4): real Market apps and Space layouts, offered on Discover. Reading it
// installs nothing. An app goes through the normal install request and owner approval; the layouts
// are saved by this person with the same call as any Spaces change, and hold no records.
import { useCallback, useState } from 'react';
import { OneMindError, type StarterKit } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { useGateway } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';

const MAX_SPACES = 10; // the gateway's limit on one person's Spaces

export function StarterKitCard({ token, onRequestInstall, blocked }: {
  token: string;
  onRequestInstall: (appId: string) => void;
  /** Why this person cannot request installs, if so. */
  blocked?: string;
}) {
  const sdk = useGateway(token);
  const kit = usePoll<StarterKit>(() => sdk.starterKit.get(), 0);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  const addLayouts = useCallback(async () => {
    if (!kit.data || busy) return;
    setBusy(true);
    setNote('');
    try {
      const { spaces: doc, etag } = await sdk.me.spaces.get();
      const have = new Set(doc.spaces.map((s) => s.id));
      const fresh = kit.data.spaces.filter((s) => !have.has(s.id));
      if (fresh.length === 0) setNote('These layouts are already in your Spaces.');
      else if (doc.spaces.length + fresh.length > MAX_SPACES) setNote('You have too many Spaces to add these. Remove one first.');
      else {
        await sdk.me.spaces.save({ ...doc, spaces: [...doc.spaces, ...fresh] }, etag);
        setNote(`Added ${fresh.map((s) => s.name).join(' and ')} to your Spaces.`);
      }
    } catch (e) {
      setNote(e instanceof OneMindError && e.status === 412 ? 'Your Spaces changed elsewhere. Try again.'
        : e instanceof OneMindError && e.status === 403 ? 'Only a person has Spaces.' : 'Could not add the layouts.');
    } finally {
      setBusy(false);
    }
  }, [kit.data, busy, sdk]);

  // Nothing to offer, or the hub cannot say: show no card rather than an empty one.
  if (!kit.data || (kit.data.apps.length === 0 && kit.data.spaces.length === 0)) return null;
  const { apps, spaces } = kit.data;
  return <Card title="Starter kit">
    <p className="om-hint">A few real apps and two empty layouts to begin with. Nothing is installed until an owner approves each request.</p>
    {apps.length > 0 && <ul>
      {apps.map((app) => <li key={app.id}>
        <strong>{app.name ?? app.id}</strong>{' · '}{app.why}{' '}
        {app.installed ? <span>Installed</span>
          : <Button size="sm" disabled={!!blocked} aria-label={`Request install of ${app.name ?? app.id}`} onClick={() => onRequestInstall(app.id)}>Request install</Button>}
      </li>)}
    </ul>}
    {blocked && <p className="om-note om-tone-info">{blocked}</p>}
    {spaces.length > 0 && <p>
      <Button size="sm" disabled={busy} onClick={() => void addLayouts()}>Add layouts: {spaces.map((s) => s.name).join(', ')}</Button>
    </p>}
    {note && <p role="status">{note}</p>}
  </Card>;
}

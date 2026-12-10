// SPDX-License-Identifier: Apache-2.0
import type { operations } from '@onemind/sdk';
import { Button, Card } from '@onemind/ui';
import { useNavigate } from 'react-router';
import { BuiltinAppScreen } from '../../apps/BuiltinAppScreen';
import notesPresentation from '../../apps/notes/presentation';
import { listRecords, useBuiltinApps } from '../../apps/registry';
import { useGateway, viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { selectSpace, spaceCapacity, type Space } from '../../shell/spaces/model';
import { useOptionalSpacesController } from '../../shell/spaces/SpacesController';
import { useSpacesDesktop } from '../../shell/spacesDesktop';

type Projects = operations['work.projects_list']['responses'][200]['content']['application/json'];

const preset: Space = {
  id: 'founder-desk', name: 'Founder desk', kind: 'panels', place_id: null,
  layout: 'two', split: 0.5, wallpaper: 'signal',
  slots: ['work', 'founder-notes'].map(id => ({ tabs: [id], active_tab: 0 })),
};

export function OfferFounderDesk() {
  const { mock, token } = useSignedIn();
  const { enabled } = useSpacesDesktop();
  const store = useOptionalSpacesController();
  if (mock || !enabled || !store?.doc || store.error) return null;
  return <FounderDeskButton key={token} token={token} store={store} />;
}

function FounderDeskButton({ token, store }: { token: string; store: NonNullable<ReturnType<typeof useOptionalSpacesController>> }) {
  const sdk = useGateway(token);
  const navigate = useNavigate();
  const access = usePoll(async () => {
    await Promise.all([
      viaSdk(() => sdk.call<Projects>({ method: 'GET', path: '/v1/work/projects' })),
      listRecords(sdk, 'notes', ''),
    ]);
    return true;
  }, 30_000);
  if (!access.data || access.error || !store.doc || store.doc.active_space_id === preset.id) return null;
  if (store.doc.spaces.length >= spaceCapacity(store.doc) && !store.doc.spaces.some(space => space.id === preset.id)) {
    return <p className="om-hint">Remove a Space to make room for Founder desk.</p>;
  }
  return <Button size="sm" variant="secondary" onClick={() => {
    store.update(doc => {
      if (doc.spaces.some(space => space.id === preset.id)) return selectSpace(doc, preset.id);
      if (doc.spaces.length >= spaceCapacity(doc)) return doc;
      return { ...doc, active_space_id: preset.id, spaces: [...doc.spaces, preset] };
    });
    navigate('/spaces');
  }}>Open Founder desk</Button>;
}

export function FounderNotes() {
  const { token } = useSignedIn();
  return <NotesPanel key={token} />;
}

function NotesPanel() {
  const apps = useBuiltinApps();
  const notes = apps.error ? undefined : apps.data?.find(app => app.id === 'notes' && app.route === '/apps/notes' && app.state === 'records');
  if (notes) return <BuiltinAppScreen app={notes} presentation={notesPresentation} />;
  return <Card title="Notes">
    <p role="status">{apps.loading ? 'Checking for Notes…' : 'Notes is unavailable for this account.'}</p>
  </Card>;
}

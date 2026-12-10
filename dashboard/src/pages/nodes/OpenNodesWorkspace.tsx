// SPDX-License-Identifier: Apache-2.0
import { Button } from '@onemind/ui';
import { useNavigate } from 'react-router';
import { useSignedIn } from '../../session';
import { useOptionalSpacesController } from '../../shell/spaces/SpacesController';
import { selectSpace, spaceCapacity, type Space } from '../../shell/spaces/model';
import { useSpacesDesktop } from '../../shell/spacesDesktop';

const preset: Space = {
  id: 'nodes-workspace', name: 'Nodes', place_id: null, kind: 'panels', layout: 'main-two',
  split: 0.66, wallpaper: 'signal',
  slots: [{ tabs: ['node-topology'], active_tab: 0 }, { tabs: ['node-events'], active_tab: 0 }, { tabs: ['nodes'], active_tab: 0 }],
};

export function OpenNodesWorkspace() {
  const { mock } = useSignedIn();
  const { enabled } = useSpacesDesktop();
  const store = useOptionalSpacesController();
  const navigate = useNavigate();
  if (mock || !enabled || !store?.doc || store.error || store.doc.active_space_id === preset.id) return null;
  const exists = store.doc.spaces.some(space => space.id === preset.id);
  if (!exists && store.doc.spaces.length >= spaceCapacity(store.doc)) return <p className="om-hint">Remove a Space to make room for Nodes.</p>;
  return <Button size="sm" variant="secondary" onClick={() => {
    store.update(doc => {
      if (doc.spaces.some(space => space.id === preset.id)) return selectSpace(doc, preset.id);
      if (doc.spaces.length >= spaceCapacity(doc)) return doc;
      return { ...doc, active_space_id: preset.id, spaces: [...doc.spaces, preset] };
    });
    navigate('/spaces');
  }}>Open Nodes workspace</Button>;
}

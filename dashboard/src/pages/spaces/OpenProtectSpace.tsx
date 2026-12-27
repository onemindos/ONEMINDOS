// SPDX-License-Identifier: Apache-2.0
import { Button } from '@onemind/ui';
import { useNavigate } from 'react-router';
import { useSpacesDesktop } from '../../shell/spacesDesktop';
import { fromKit } from '../../shell/spaces/kits';
import { MAX_SPACES, selectSpace } from '../../shell/spaces/model';
import { useOptionalSpacesController } from '../../shell/spaces/SpacesController';

const PROTECT_SPACE_ID = 'protect';

export function OpenProtectSpace() {
  const store = useOptionalSpacesController();
  const { enabled } = useSpacesDesktop();
  const navigate = useNavigate();
  if (!enabled || !store?.doc) return null;
  const exists = store.doc.spaces.some(space => space.id === PROTECT_SPACE_ID);
  if (!exists && store.doc.spaces.length >= MAX_SPACES) {
    return <p className="om-hint">Remove a Space to make room for Protect.</p>;
  }

  function open() {
    store?.update(current => {
      if (current.spaces.some(space => space.id === PROTECT_SPACE_ID)) return selectSpace(current, PROTECT_SPACE_ID);
      if (current.spaces.length >= MAX_SPACES) return current;
      const preset = fromKit({ name: 'Protect', description: 'System slots, backups and snapshots', panels: [['protect']] });
      return {
        ...current,
        active_space_id: PROTECT_SPACE_ID,
        spaces: [...current.spaces, { ...preset, id: PROTECT_SPACE_ID }],
      };
    });
    navigate('/spaces');
  }

  return <Button size="sm" variant="secondary" onClick={open}>Open Protect Space</Button>;
}

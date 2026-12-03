// SPDX-License-Identifier: Apache-2.0
import { uuid4 } from '@onemind/sdk';
import { Dialog } from '@onemind/ui';
import { useEffect, useRef, useState } from 'react';
import { decodeSpaceKit, encodeSpaceKit, MAX_SPACE_KIT_BYTES } from './kitFile';
import type { Layout, Space } from './model';

type Kit = {
  name: string;
  description: string;
  layout?: Layout;
  wallpaper?: string;
  panels?: string[][];
  kind?: Space['kind'];
};

const kits: Kit[] = [
  { name: 'C2 operations', description: 'CloudTAK, cameras and approvals', layout: 'main-two', wallpaper: 'signal', panels: [['cloudtak'], ['tak-server', 'machines'], ['cameras', 'approvals', 'agents']] },
  { name: 'Greenhouse', description: 'Cameras, machines, agents and projects', layout: 'grid', wallpaper: 'harvest', panels: [['cameras'], ['machines'], ['agents', 'notes'], ['projects']] },
  { name: 'Warehouse', description: 'Cameras, machines and projects', layout: 'main-two', wallpaper: 'lattice', panels: [['cameras'], ['machines'], ['projects', 'agents']] },
  { name: 'Property management', description: 'Projects, calendar, files and notes', layout: 'two', wallpaper: 'lattice', panels: [['projects', 'calendar'], ['files', 'notes']] },
  { name: 'Family', description: 'Calendar, notes and rooms', layout: 'main-side', wallpaper: 'dawn', panels: [['calendar'], ['notes', 'rooms']] },
  { name: 'Wellness', description: 'Wellness and notes', layout: 'two', wallpaper: 'harvest', panels: [['wellness'], ['notes']] },
  { name: 'Health', description: 'Health, activity, updates and approvals', layout: 'main-two', wallpaper: 'lattice', panels: [['health'], ['activity'], ['updates', 'approvals']] },
  { name: 'NATS Fabric', description: 'Live event stream', wallpaper: 'signal', panels: [['fabric']] },
  { name: 'Desk work', description: 'Notes, files and browser', layout: 'two', panels: [['notes'], ['files', 'browser']] },
  { name: 'Full desktop', description: 'Wallpaper and floating windows', kind: 'desktop' },
  { name: 'Blank', description: 'Start with an empty Space' },
];

function fromKit(kit: Kit): Space {
  return {
    id: uuid4(), name: kit.name, place_id: null, kind: kit.kind ?? 'panels', layout: kit.layout ?? 'one',
    split: kit.layout?.startsWith('main-') ? 0.66 : 0.5, wallpaper: kit.wallpaper ?? 'default',
    slots: kit.panels?.map(tabs => ({ tabs, active_tab: 0 })) ?? [],
  };
}

export function downloadSpaceKit(space: Space) {
  const url = URL.createObjectURL(new Blob([encodeSpaceKit(space)], { type: 'application/json' }));
  const link = document.createElement('a');
  const slug = space.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  link.href = url;
  link.download = `${slug || 'space'}.onemind-space.json`;
  try { link.click(); } finally { window.setTimeout(() => URL.revokeObjectURL(url), 1000); }
}

export function SpaceKitPicker({ install, close }: { install: (space: Space) => void; close: () => void }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; };
  }, []);

  async function importFile(file: File) {
    setLoading(true);
    setError('');
    try {
      if (file.size > MAX_SPACE_KIT_BYTES) throw new Error('The Space kit is larger than 128 KiB.');
      const space = decodeSpaceKit(await file.text());
      if (mounted.current) install(space);
    } catch (cause) {
      if (mounted.current) setError(cause instanceof Error ? cause.message : 'The kit file could not be read.');
    } finally {
      if (mounted.current) setLoading(false);
    }
  }

  return <Dialog open title="New space from kit" onClose={close} size="lg">
    <div className="spaces-thumbnails spaces-kits">
      {kits.map(kit => <button key={kit.name} type="button" onClick={() => install(fromKit(kit))} disabled={loading}>
        <strong>{kit.name}</strong><span>{kit.description}</span>
      </button>)}
    </div>
    <label className="spaces-kit-import">Import kit file <input type="file" accept=".json,application/json" disabled={loading} onChange={event => {
      const file = event.currentTarget.files?.[0];
      event.currentTarget.value = '';
      if (file) void importFile(file);
    }} /></label>
    {loading && <p role="status">Reading kit…</p>}
    {error && <p role="alert">{error}</p>}
  </Dialog>;
}

// SPDX-License-Identifier: Apache-2.0
import { Dialog } from '@onemind/ui';
import { useEffect, useRef, useState } from 'react';
import { useSignedIn } from '../../session';
import { decodeSpaceKit, encodeSpaceKit, MAX_SPACE_KIT_BYTES } from './kitFile';
import { panelScreen, type Space } from './model';
import { availableSpaceKits, fromKit } from './kits';
import { resolvePanel, type PanelAccess } from './panelResolver';


export function downloadSpaceKit(space: Space) {
  const url = URL.createObjectURL(new Blob([encodeSpaceKit(space)], { type: 'application/json' }));
  const link = document.createElement('a');
  const slug = space.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  link.href = url;
  link.download = `${slug || 'space'}.onemind-space.json`;
  try { link.click(); } finally { window.setTimeout(() => URL.revokeObjectURL(url), 1000); }
}

export function NewSpacePicker({ install, close, browserId, access }: { install: (space: Space) => void; close: () => void; browserId?: string; access: PanelAccess }) {
  const { mock } = useSignedIn();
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
      const unavailable = [space, ...(space.saved_layouts ?? [])]
        .flatMap(layout => layout.slots.flatMap(slot => slot.tabs))
        .find(id => !panelScreen(id)?.path.includes(':') && !resolvePanel(id, access) && id !== (browserId ? `browser-${browserId}` : undefined));
      if (unavailable) throw new Error(`This kit requires an unavailable panel: ${unavailable}.`);
      if (mounted.current) install(space);
    } catch (cause) {
      if (mounted.current) setError(cause instanceof Error ? cause.message : 'The kit file could not be read.');
    } finally {
      if (mounted.current) setLoading(false);
    }
  }

  const kits = availableSpaceKits(access);
  return <Dialog open title="New space" onClose={close} size="lg">
    <div className="spaces-thumbnails spaces-kits">
      {kits.map(kit => <button key={kit.name} type="button" onClick={() => install(fromKit(kit, { ...access, mock, browserId }))} disabled={loading}>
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

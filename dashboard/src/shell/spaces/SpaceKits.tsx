// SPDX-License-Identifier: Apache-2.0
import { Dialog } from '@onemind/ui';
import { useEffect, useRef, useState } from 'react';
import { useSignedIn } from '../../session';
import { decodeSpaceKit, encodeSpaceKit, MAX_SPACE_KIT_BYTES } from './kitFile';
import type { Space } from './model';
import { SPACE_KITS, fromKit } from './kits';


export function downloadSpaceKit(space: Space) {
  const url = URL.createObjectURL(new Blob([encodeSpaceKit(space)], { type: 'application/json' }));
  const link = document.createElement('a');
  const slug = space.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  link.href = url;
  link.download = `${slug || 'space'}.onemind-space.json`;
  try { link.click(); } finally { window.setTimeout(() => URL.revokeObjectURL(url), 1000); }
}

export function SpaceKitPicker({ install, close }: { install: (space: Space) => void; close: () => void }) {
  const { account, principal } = useSignedIn();
  const who = account ?? principal;
  const isOwner = who?.kind === 'person' && who.role === 'owner';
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
      {SPACE_KITS.filter(kit => !kit.ownerOnly || isOwner).map(kit => <button key={kit.name} type="button" onClick={() => install(fromKit(kit))} disabled={loading}>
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

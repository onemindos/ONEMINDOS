// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState } from 'react';
import { photoMetadata, type PhotoMetadata } from './metadata';

export function isRaster(mime: string | undefined) {
  const type = mime?.split(';', 1)[0]?.trim().toLowerCase();
  return !!type?.startsWith('image/') && type !== 'image/svg+xml';
}

export function usePhotoPreview(read: () => Promise<Blob>, enabled = true, details = false) {
  const [state, setState] = useState<{ url?: string; failed?: boolean; metadata?: PhotoMetadata }>({});
  useEffect(() => {
    if (!enabled) return;
    let url: string | undefined;
    let live = true;
    read().then((bytes) => {
      if (!live) return;
      if (isRaster(bytes.type)) {
        url = URL.createObjectURL(bytes);
        setState({ url });
      } else {
        setState({ failed: true });
      }
      if (details) void photoMetadata(bytes).then((metadata) => {
        if (live) setState((prev) => ({ ...prev, metadata }));
      });
    }).catch(() => { if (live) setState({ failed: true }); });
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [read, enabled, details]);
  return state;
}

export function PhotoPreview({ url, failed, name }: { url?: string; failed?: boolean; name: string }) {
  const [unreadable, setUnreadable] = useState(false);
  return url && !unreadable
    ? <img className="dash-photo-large" src={url} alt={name} onError={() => setUnreadable(true)} />
    : <p role="status">{failed || unreadable ? 'This browser cannot show this file. The original is still on the box.' : 'Loading the photo'}</p>;
}

export function PhotoDetails({ metadata }: { metadata?: PhotoMetadata }) {
  if (!metadata) return null;
  const { taken, coordinates } = metadata;
  return <dl className="om-facts">
    <div><dt>Camera date</dt><dd>{taken ? taken.toLocaleString() : 'Unavailable'}</dd></div>
    <div><dt>GPS in photo</dt><dd>{coordinates
      ? `${coordinates.latitude.toFixed(5)}, ${coordinates.longitude.toFixed(5)}`
      : 'Unavailable'}</dd></div>
  </dl>;
}

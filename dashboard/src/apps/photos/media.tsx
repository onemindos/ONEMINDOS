// SPDX-License-Identifier: Apache-2.0
// Thumbnails and details made on the box (task I21): GET .../thumbnail and GET .../details run libvips, exiftool and
// mediainfo in a sandbox, so the browser does not parse a file it was handed. The browser's own reading of the bytes
// (metadata.ts) stays as the fallback when the box has no media sandbox (503) or cannot read the file (422).
import { useEffect, useState } from 'react';
import { isRaster } from './PhotoPreview';
import type { PhotoMetadata } from './metadata';

/** What the box says a photo or video is. Hand-written: GET /v1/files/details and /v1/photos/assets/{id}/details
 *  declare no response_model, so the spec has no schema to generate from (the fields are checked at the edge). */
export interface MediaDetails {
  kind: string;
  exif: { taken_at: string | null; camera: { make?: string; model?: string; lens?: string } | null; width?: number; height?: number; gps: { lat: number; lon: number; alt: number | null } | null } | null;
  media: { format: string | null; duration_s: number | null; width: number | null; height: number | null; fps: number | null; video_codec: string | null; audio_codec: string | null } | null;
}

/** Check a details answer at the edge; anything else is an invalid answer, never silently shown. */
export function parseDetails(value: unknown): MediaDetails {
  const v = value as Partial<MediaDetails> | null;
  const exif = v?.exif, media = v?.media;
  if (!v || typeof v.kind !== 'string' || (exif != null && typeof exif !== 'object') || (media != null && typeof media !== 'object')) {
    throw new Error('The hub returned invalid photo details.');
  }
  return { kind: v.kind, exif: exif ?? null, media: media ?? null };
}

/** A JPEG thumbnail as an object URL, or undefined when the box made none (the caller then falls back). */
export async function thumbnailBlob(read: () => Promise<Blob>): Promise<Blob | undefined> {
  try {
    const blob = await read();
    return isRaster(blob.type) ? blob : undefined;
  } catch { return undefined; }
}

export function length(seconds: number): string {
  const s = Math.round(seconds);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), rest = s % 60;
  return h > 0 ? `${h}:${String(m).padStart(2, '0')}:${String(rest).padStart(2, '0')}` : `${m}:${String(rest).padStart(2, '0')}`;
}

/** Load the box's details once per file. `failed` means the box could not say (no sandbox, unreadable file). */
export function useMediaDetails(load: () => Promise<unknown>, enabled = true) {
  const [state, setState] = useState<{ details?: MediaDetails; failed?: boolean }>({});
  useEffect(() => {
    if (!enabled) return;
    let live = true;
    setState({});
    load().then((raw) => { if (live) setState({ details: parseDetails(raw) }); }).catch(() => { if (live) setState({ failed: true }); });
    return () => { live = false; };
  }, [load, enabled]);
  return state;
}

/** The facts a photo or video carries, as the box read them. While the box has not answered, or cannot, the browser's
 *  own reading of the photo (when it has one) is shown instead, so the dialog never claims more than it knows. */
export function MediaFacts({ details, failed, fallback }: { details?: MediaDetails; failed?: boolean; fallback?: PhotoMetadata }) {
  if (!details) {
    if (failed && fallback) return <FallbackFacts metadata={fallback} />;
    return failed ? null : <p role="status">Reading the details</p>;
  }
  const { exif, media } = details;
  if (!exif && !media) return null;
  const camera = exif?.camera ? [exif.camera.make, exif.camera.model].filter(Boolean).join(' ') : '';
  return <dl className="om-facts" aria-label="Details">
    {exif && <>
      <div><dt>Camera date</dt><dd>{exif.taken_at ? new Date(exif.taken_at).toLocaleString() : 'Unavailable'}</dd></div>
      <div><dt>Camera</dt><dd>{camera || 'Unavailable'}</dd></div>
      <div><dt>Size in pixels</dt><dd>{exif.width && exif.height ? `${exif.width} × ${exif.height}` : 'Unavailable'}</dd></div>
      <div><dt>GPS in photo</dt><dd>{exif.gps ? `${exif.gps.lat.toFixed(5)}, ${exif.gps.lon.toFixed(5)}` : 'Unavailable'}</dd></div>
    </>}
    {media && <>
      <div><dt>Length</dt><dd>{media.duration_s !== null ? length(media.duration_s) : 'Unavailable'}</dd></div>
      <div><dt>Size in pixels</dt><dd>{media.width && media.height ? `${media.width} × ${media.height}` : 'Unavailable'}</dd></div>
      <div><dt>Video</dt><dd>{media.video_codec ?? 'Unavailable'}</dd></div>
      <div><dt>Audio</dt><dd>{media.audio_codec ?? 'None'}</dd></div>
    </>}
  </dl>;
}

function FallbackFacts({ metadata }: { metadata: PhotoMetadata }) {
  const { taken, coordinates } = metadata;
  return <dl className="om-facts" aria-label="Details">
    <div><dt>Camera date</dt><dd>{taken ? taken.toLocaleString() : 'Unavailable'}</dd></div>
    <div><dt>GPS in photo</dt><dd>{coordinates ? `${coordinates.latitude.toFixed(5)}, ${coordinates.longitude.toFixed(5)}` : 'Unavailable'}</dd></div>
  </dl>;
}

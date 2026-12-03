// SPDX-License-Identifier: Apache-2.0

export interface PhotoMetadata {
  taken?: Date;
  coordinates?: { latitude: number; longitude: number };
}

const HEADER_LIMIT = 4 * 1024 * 1024;

/** Only inspect an authorized image's bytes. EXIF may be missing, unreadable or outside the part read. */
export async function photoMetadata(bytes: Blob): Promise<PhotoMetadata> {
  try {
    const { default: exifr } = await import('exifr');
    // Hand exifr plain bytes, not the Blob: a Blob from another realm (a worker, a test runtime) is refused as invalid input.
    const data = new Uint8Array(await bytes.slice(0, HEADER_LIMIT).arrayBuffer());
    const tags: Record<string, unknown> | undefined = await exifr.parse(data);
    if (!tags) return {};
    const { DateTimeOriginal: taken, latitude, longitude } = tags;
    const coordinates = typeof latitude === 'number' && Math.abs(latitude) <= 90
      && typeof longitude === 'number' && Math.abs(longitude) <= 180 ? { latitude, longitude } : undefined;
    return { taken: taken instanceof Date && Number.isFinite(taken.getTime()) ? taken : undefined, coordinates };
  } catch {
    return {};
  }
}

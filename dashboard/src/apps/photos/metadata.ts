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
    const data = bytes.slice(0, HEADER_LIMIT);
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

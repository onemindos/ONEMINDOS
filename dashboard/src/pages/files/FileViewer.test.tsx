// SPDX-License-Identifier: Apache-2.0
import { expect, it, vi } from 'vitest';
import { thumbnailData } from './FileViewer';

it.each([
  { requested: 128, limit: 2_097_152 },
  { requested: 1024, limit: 2_097_152 },
  { requested: 2048, limit: 4_194_304 },
])('accepts exactly $limit JPEG bytes for a $requested thumbnail', async ({ requested, limit }) => {
  const thumbnail = vi.fn().mockResolvedValue(new Blob([new Uint8Array(limit)], { type: 'image/jpeg' }));
  await expect(thumbnailData({ thumbnail }, 'home:fixture', '/Tile.jpeg', requested)).resolves.toMatch(/^data:image\/jpeg;base64,/);
  expect(thumbnail).toHaveBeenCalledWith('home:fixture', '/Tile.jpeg', requested);
});

it.each([
  { requested: 128, bytes: 2_097_153, mime: 'image/jpeg' },
  { requested: 1024, bytes: 2_097_153, mime: 'image/jpeg' },
  { requested: 2048, bytes: 4_194_305, mime: 'image/jpeg' },
  { requested: 2048, bytes: 10, mime: 'image/png' },
  { requested: 2048, bytes: 10, mime: 'image/svg+xml' },
  { requested: 2048, bytes: 10, mime: 'text/html' },
])('refuses $bytes bytes of $mime for a $requested thumbnail', async ({ requested, bytes, mime }) => {
  const thumbnail = vi.fn().mockResolvedValue(new Blob([new Uint8Array(bytes)], { type: mime }));
  await expect(thumbnailData({ thumbnail }, 'home:fixture', '/Tile.jpeg', requested)).rejects.toThrow('The thumbnail could not be displayed.');
});

// SPDX-License-Identifier: Apache-2.0
import { ApiError } from '../../api/types';
import { MAX_BYTES, prepare, Refused, whyNot } from './attachFile';

const file = (name: string, size: number, type = '') => new File([new Uint8Array(size)], name, { type });
const WORDS = 'Made smaller to fit: 180 KiB is the most a note can hold.';

/** jsdom draws nothing: a picture of this size, and a canvas whose copies weigh what `weigh` says. */
function drawing(width: number, height: number, weigh: (side: number, type: string) => number, writes = ['image/webp', 'image/jpeg']) {
  const close = vi.fn();
  vi.stubGlobal('createImageBitmap', vi.fn(async () => ({ width, height, close })));
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ fillRect() {}, drawImage() {} } as never);
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (this: HTMLCanvasElement, back, wanted = 'image/png') {
    const type = writes.includes(wanted) ? wanted : 'image/png';
    back(new Blob([new Uint8Array(weigh(Math.max(this.width, this.height), type))], { type }));
  });
  return close;
}
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

it('sends a file that fits as it is, under the name it has', async () => {
  const shot = file('Screenshot 2026-12-26 at 1.02.03\u202fAM.png', 100, 'image/png');
  expect(await prepare(shot)).toEqual({ name: shot.name, content: shot, note: undefined });
  const family = '\u{1F468}\u200D\u{1F469}\u200D\u{1F467}.txt';
  expect((await prepare(file(family, 1))).name).toBe(family);
});

it('makes a big picture smaller, says so, and gives the copy the ending it has', async () => {
  const close = drawing(4000, 3000, (side) => (side > 1024 ? MAX_BYTES + 1 : 9000));
  const png = await prepare(file('a.b.png', MAX_BYTES + 1, 'image/png'));
  expect([png.name, png.content.type, png.content.size, png.note]).toEqual(['a.b.webp', 'image/webp', 9000, WORDS]);
  const jpeg = await prepare(file('a.JPG', MAX_BYTES + 1, 'image/jpeg'));
  expect([jpeg.name, jpeg.content.type]).toEqual(['a.JPG', 'image/jpeg']);
  expect(close).toHaveBeenCalledTimes(2);
});

it('makes a JPEG where the browser cannot write WebP', async () => {
  drawing(2000, 100, () => 5000, ['image/jpeg']);
  const { name, content } = await prepare(file('a.png', MAX_BYTES + 1, 'image/png'));
  expect([name, content.type]).toEqual(['a.jpg', 'image/jpeg']);
});

it('refuses in plain words what cannot go in', async () => {
  await expect(prepare(file('a.txt', 0))).rejects.toThrow('This file is empty.');
  await expect(prepare(file('a.pdf', MAX_BYTES + 1, 'application/pdf'))).rejects.toThrow('Choose a file between 1 byte and 180 KiB.');
  await expect(prepare(file('a.heic', MAX_BYTES + 1))).rejects.toThrow('Save it as JPEG first');
  drawing(900, 900, () => MAX_BYTES + 1);
  await expect(prepare(file('a.png', MAX_BYTES + 1, 'image/png'))).rejects.toThrow(Refused);
});

it('never shows the hub’s codes', () => {
  const said = [new Refused('Own words.'), new Error('x'), new ApiError(0, 'network', 'x'), new ApiError(401, 'unauthenticated', 'x'), new ApiError(404, 'unknown', 'not_found'),
    new ApiError(409, 'unknown', 'a note holds at most ten attachments'), new ApiError(413, 'unknown', 'x'), new ApiError(429, 'unknown', 'rate_limited'), new ApiError(422, 'unknown', 'conflict')].map(whyNot);
  expect(said[0]).toBe('Own words.');
  expect(said[5]).toBe('This note already has 10 files, the most it can hold.');
  expect(new Set(said).size).toBe(said.length);
  expect(said.join(' ')).not.toMatch(/_|conflict|\b\d{3}\b/);
});

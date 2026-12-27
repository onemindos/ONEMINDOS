// SPDX-License-Identifier: Apache-2.0
// What happens to a file between choosing it and sending it: a big picture gets a smaller copy. The hub makes the name plain.
import { ApiError } from '../../api/types';

export const MAX_BYTES = 180 * 1024;
export const MAX_FILES = 10; // The hub's limits for one note.
const PICTURES: Record<string, string> = { png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', gif: 'image/gif', webp: 'image/webp' };
const SIDES = [1600, 1280, 1024, 800, 640, 480, 320];
const QUALITIES = [0.85, 0.7, 0.55];

/** A reason to stop that is already said in plain words. */
export class Refused extends Error {}

const endingOf = (name: string) => /\.([a-z0-9]{1,10})$/i.exec(name)?.[1] ?? '';
/** The kind of a picture the browser can show, by the ending of its name. */
export const pictureType = (name: string): string | undefined => PICTURES[endingOf(name).toLowerCase()];

const encode = (canvas: HTMLCanvasElement, type: string, quality: number) => new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, type, quality));

/** A smaller copy that fits, or undefined when the browser cannot draw the picture. The file itself is not touched. */
async function shrink(file: File, type: string): Promise<Blob | undefined> {
  // Not an <img>: the page's rules allow no blob address for pictures.
  const picture = await createImageBitmap(file).catch(() => undefined);
  if (!picture) return undefined;
  try {
    const longest = Math.max(picture.width, picture.height);
    // WebP keeps see-through parts. A browser that cannot write it answers with another kind; then it is JPEG.
    let kind = type === 'image/jpeg' ? 'image/jpeg' : 'image/webp';
    // At its own size first when that is under 1600, then smaller.
    for (const side of [Math.min(longest, SIDES[0]!), ...SIDES.filter((one) => one < Math.min(longest, SIDES[0]!))]) {
      const scale = side / longest;
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(picture.width * scale));
      canvas.height = Math.max(1, Math.round(picture.height * scale));
      const pen = canvas.getContext('2d');
      if (!pen) return undefined;
      const draw = () => {
        if (kind === 'image/jpeg') { pen.fillStyle = 'white'; pen.fillRect(0, 0, canvas.width, canvas.height); }
        pen.drawImage(picture, 0, 0, canvas.width, canvas.height);
      };
      draw();
      for (const quality of QUALITIES) {
        let copy = await encode(canvas, kind, quality);
        if (copy && copy.type !== kind) {
          kind = 'image/jpeg';
          draw();
          copy = await encode(canvas, kind, quality);
        }
        if (copy && copy.size > 0 && copy.size <= MAX_BYTES) return copy;
      }
    }
    return undefined;
  } finally { picture.close(); }
}

export interface Prepared { name: string; content: Blob; note?: string }

/** Get a file ready to send. Throws `Refused` when it cannot go into a note. */
export async function prepare(file: File): Promise<Prepared> {
  const foreign = /^image\/hei[cf]/i.test(file.type) || /\.hei[cf]$/i.test(file.name);
  const { name } = file;
  const type = file.type || pictureType(name) || '';
  if (!file.size) throw new Refused('This file is empty. Choose another one.');
  if (file.size <= MAX_BYTES) return { name, content: file, note: foreign ? 'This kind of picture cannot be shown here. The file itself is kept.' : undefined };
  if (foreign) throw new Refused('This kind of picture (HEIC) cannot be shown or made smaller here. Save it as JPEG first, then add it.');
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(type)) throw new Refused('Choose a file between 1 byte and 180 KiB.');
  const copy = await shrink(file, type);
  if (!copy) throw new Refused('This picture cannot be shown or made smaller here. Save it as JPEG first, then add it.');
  const ending = endingOf(name);
  const stem = ending ? name.slice(0, -ending.length - 1) : name;
  return {
    name: pictureType(name) === copy.type ? name : `${stem}.${copy.type === 'image/webp' ? 'webp' : 'jpg'}`,
    content: copy, note: 'Made smaller to fit: 180 KiB is the most a note can hold.',
  };
}

/** Why a file did not go in, without the hub's codes. */
export function whyNot(e: unknown): string {
  if (e instanceof Refused) return e.message;
  if (!(e instanceof ApiError)) return 'The file could not be read. Try again or choose another one.';
  if (e.reason === 'step_up_required') return 'The identity check did not finish, so nothing changed. Try again and confirm when asked.';
  if (e.code === 'network') return 'The hub did not answer. Try again; the file will not be added twice.';
  if (e.status === 401) return 'You are no longer signed in. Sign in and try again.';
  if (e.status === 403 || e.status === 404) return 'The note is gone, or you may not add files to it.';
  if (e.status === 409 && e.message.includes('ten attachments')) return `This note already has ${MAX_FILES} files, the most it can hold.`;
  if (e.status === 413) return 'The file is too big for the hub.';
  if (e.status === 429) return 'Too many requests at once. Wait a moment and try again.';
  return 'The hub could not take this file. Try again in a moment.';
}

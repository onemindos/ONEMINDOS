// SPDX-License-Identifier: Apache-2.0
import { PRODUCT_NAME } from '../brand.mjs';
// Build-time list of the numbered lessons in docs/learning/. Like the apps catalog, nothing here is
// hand-maintained: a new NN-name.md file appears on the Learn page at the next build.
import fs from 'node:fs';
import path from 'node:path';

export const LESSONS_DIR = process.env.ONEMIND_LESSONS_DIR
  ? path.resolve(process.env.ONEMIND_LESSONS_DIR)
  : path.resolve(process.cwd(), '..', 'docs', 'learning');
const REPO = 'https://github.com/onemindos/ONEMINDOS';

export type Lesson = { number: string; title: string; minutes: number; url: string };

export function loadLessons(): Lesson[] {
  if (!fs.existsSync(LESSONS_DIR)) return [];
  return fs
    .readdirSync(LESSONS_DIR)
    .filter((f) => /^\d{2}-.+\.md$/.test(f))
    .sort()
    .map((file) => {
      const text = fs.readFileSync(path.join(LESSONS_DIR, file), 'utf8');
      const heading = /^#\s+(.+)$/m.exec(text)?.[1] ?? file.replace(/^\d{2}-|\.md$/g, '').replaceAll('-', ' ');
      // The file's own heading often repeats the number ("Lesson 07: ..."); the page shows it once.
      const title = heading.replace("Running OneMind in", "Running " + PRODUCT_NAME + " in").replace(/\bOne\s*Mind\s+OS\b/g, PRODUCT_NAME).replace(/^(lesson\s+)?\d+\s*[:.–-]\s*/i, '').trim();
      const minutes = Math.max(1, Math.round(text.split(/\s+/).length / 220));
      return { number: file.slice(0, 2), title, minutes, url: `${REPO}/blob/main/docs/learning/${file}` };
    });
}

// SPDX-License-Identifier: Apache-2.0
// Every app OneMind draws itself names its icon in its manifest; a window and a dock tile show that icon, not the stand-in.
// @ts-expect-error -- Node built-in; this package has no @types/node. Tests run in Node.
import { readdirSync, readFileSync } from 'node:fs';
import { expect, it } from 'vitest';
import { appGlyph } from './appGlyphs';

declare const process: { cwd(): string };
interface Entry { name: string; isDirectory(): boolean }

const APPS = `${process.cwd()}/../core/onemind_core/builtin_apps`;

it('has the icon of every built-in app', () => {
  const entries: Entry[] = readdirSync(APPS, { withFileTypes: true });
  const icons = entries.filter((entry) => entry.isDirectory()).flatMap((entry) => {
    let manifest: string;
    try { manifest = readFileSync(`${APPS}/${entry.name}/manifest.yaml`, 'utf8'); } catch { return []; }
    return [[entry.name, /^icon: (\w+)$/m.exec(manifest)?.[1]] as const];
  });
  expect(icons.length).toBeGreaterThan(30);
  const standIn = appGlyph(undefined);
  expect(icons.filter(([, icon]) => appGlyph(icon) === standIn)).toEqual([]);
});

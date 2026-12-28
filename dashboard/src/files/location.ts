// SPDX-License-Identifier: Apache-2.0
import type { FileRoot } from './api';

export interface FileLocation { root: string; path: string }

/** Parse root-relative file coordinates. The gateway still checks the user's root and path grants. */
export function fileLocation(query: URLSearchParams): FileLocation | undefined {
  const [root, ...otherRoots] = query.getAll('root');
  const [path, ...otherPaths] = query.getAll('path');
  if (!root || !path || otherRoots.length || otherPaths.length) return;
  // eslint-disable-next-line no-control-regex
  if (/[\\\x00-\x1f\x7f]/.test(root + path)) return;
  if (root !== 'shared' && (!root.startsWith('home:') || !root.slice(5) || [...root].length > 205)) return;
  if (!path.startsWith('/')) return;
  const utf8 = new TextEncoder();
  if (utf8.encode(path).length > 4096 || (path !== '/' && path.slice(1).split('/').some(part =>
    !part.trim() || part === '.' || part === '..' || utf8.encode(part).length > 255))) return;
  return { root, path };
}

/** select=1 reveals a file in its folder instead of opening its viewer. Existing links keep opening it. */
export function fileLocationPath({ root, path }: FileLocation, select = false): string {
  return `/files?${new URLSearchParams({ root, path, ...(select ? { select: '1' } : {}) })}`;
}

/** A held download's card on Files > Held downloads. */
export const downloadCardPath = (id: string) => `/files?${new URLSearchParams({ download: id })}`;
export const NO_LONGER_THERE = 'This file is no longer there.';

export function fileLocationRoot(target: FileLocation, roots: FileRoot[]): FileRoot | undefined {
  return roots.filter(root => root.root === target.root
    && (root.path === '/' || root.path === target.path || target.path.startsWith(`${root.path}/`)))
    .sort((a, b) => b.path.length - a.path.length)[0];
}

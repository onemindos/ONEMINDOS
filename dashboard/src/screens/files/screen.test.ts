// SPDX-License-Identifier: Apache-2.0
import { expect, it } from 'vitest';
import { fileLocationPath } from '../../files/location';
import { navIdFor } from '../registry';
import { routeFor } from '../../shell/wm/ScreenRoutes';
import files from './screen';

it('keeps Files, the selection URL, the Trash address and the address of a download in one Files window', () => {
  const selection = fileLocationPath({ root: 'home:fixture', path: '/Documents/Fixture.pdf' }, true);
  for (const path of ['/files', '/files/trash', '/files/downloads/dl_aaaaaaaaaaaaaaaaaaaaaaaa', selection]) {
    expect(routeFor(path)).toMatchObject({ screen: { id: 'files' }, window: 'files' });
  }
  expect(navIdFor('/files/trash')).toBe('files');
  expect(navIdFor('/files/downloads/dl_aaaaaaaaaaaaaaaaaaaaaaaa')).toBe('files');
  // The address of a download has a page of its own, which leads on to the file or its card.
  expect(files.extra).toEqual([{ path: '/files/trash' }, { path: '/files/downloads/:id', load: expect.any(Function) }]);
  expect(files.load).toBeTypeOf('function');
});

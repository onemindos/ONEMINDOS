// SPDX-License-Identifier: Apache-2.0
import { expect, it } from 'vitest';
import { fileLocationPath } from '../../files/location';
import { navIdFor } from '../registry';
import { routeFor } from '../../shell/wm/ScreenRoutes';
import files from './screen';

it('keeps Files, the selection URL and the existing Trash address in one Files window', () => {
  const selection = fileLocationPath({ root: 'home:fixture', path: '/Documents/Fixture.pdf' }, true);
  for (const path of ['/files', '/files/trash', selection]) {
    expect(routeFor(path)).toMatchObject({ screen: { id: 'files' }, window: 'files' });
  }
  expect(navIdFor('/files/trash')).toBe('files');
  expect(files.extra).toEqual([{ path: '/files/trash' }]);
  expect(files.load).toBeTypeOf('function');
});

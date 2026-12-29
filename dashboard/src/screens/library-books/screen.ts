// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';
import library from '../library/screen';

const screen: ScreenDef = {
  ...library,
  id: 'library-books',
  path: '/apps/library',
  hidden: true,
  partOf: 'library',
  pro: false,
  extra: [{ path: '/apps/library/*' }],
};
export default screen;

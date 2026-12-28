// SPDX-License-Identifier: Apache-2.0
import { getAppIdentity } from '@onemind/ui';
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'library',
  path: '/library',
  title: getAppIdentity('library')?.name ?? 'Library',
  icon: 'apps',
  section: 'Your box',
  order: 108,
  hue: ['#4fb286', '#1f6b4a'],
  words: ['offline library', 'books', 'reference', 'Wikipedia', 'Kiwix'],
  pro: true,
  load: () => import('../../pages/LibraryApp').then((m) => ({ default: m.LibraryApp })),
};
export default screen;

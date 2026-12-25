// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'files',
  path: '/files',
  title: 'Files',
  icon: 'storage',
  section: 'Your box',
  order: 45,
  dock: 4,
  extra: [
    { path: '/files/trash', load: () => import('../../pages/Files').then(m => ({ default: m.FilesTrash })) },
    { path: '/files/downloads/:id', load: () => import('../../pages/FileDownload').then(m => ({ default: m.FileDownload })) },
  ],
  hue: ['#5fb4f0', '#1c63b0'],
  load: () => import('../../pages/Files').then((m) => ({ default: m.Files })),
};
export default screen;

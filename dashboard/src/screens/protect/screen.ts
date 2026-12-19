// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'protect',
  path: '/protect',
  title: 'Protect',
  icon: 'backups',
  section: 'System',
  order: 151,
  hue: ['#3fc6db', '#0c6b80'],
  hidden: true,
  pro: true,
  load: () => import('../../pages/spaces/Protect').then((page) => ({ default: page.Protect })),
};
export default screen;

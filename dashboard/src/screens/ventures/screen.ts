// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'ventures',
  path: '/ventures',
  title: 'Ventures',
  icon: 'check',
  hue: ['var(--om-color-accent)', 'var(--om-color-accent)'],
  section: 'Your box',
  order: 87,
  hidden: true,
  spacesOnly: true,
  load: () => import('../../pages/Ventures').then((module) => ({ default: module.Ventures })),
};
export default screen;

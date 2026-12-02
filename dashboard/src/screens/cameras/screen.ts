// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'cameras',
  path: '/cameras',
  title: 'Cameras',
  icon: 'apps',
  section: 'Your box',
  order: 77,
  hue: ['#267686', '#267686'],
  hidden: true,
  load: () => import('../../apps/cameras/Cameras').then((module) => ({ default: module.Cameras })),
};

export default screen;

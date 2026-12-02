// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

export const DISPLAY_PATH = '/display/:displayId';

const screen: ScreenDef = {
  id: 'display',
  path: DISPLAY_PATH,
  title: 'Pinned display',
  icon: 'monitor',
  section: 'System',
  order: 299,
  hue: ['#556e9d', '#263a63'],
  hidden: true,
  load: () => import('./DisplayView').then((m) => ({ default: m.DisplayView })),
};

export default screen;

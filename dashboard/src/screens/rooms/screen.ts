// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'rooms', path: '/rooms', title: 'Rooms', icon: 'map', section: 'Your box', order: 63,
  hue: ['var(--om-color-accent)', 'var(--om-color-ok-fg)'],
  load: () => import('./Rooms'),
};
export default screen;

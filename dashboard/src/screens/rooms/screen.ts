// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'rooms', path: '/rooms', title: 'Rooms', icon: 'map', section: 'Your box', order: 194,
  hue: ['var(--om-color-accent)', 'var(--om-color-ok-fg)'], hidden: true,
  load: () => import('../../pages/spaces/Family').then(m => ({ default: m.FamilyRooms })),
};
export default screen;

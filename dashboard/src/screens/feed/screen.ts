// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'feed', path: '/feed', title: 'Feed', section: 'Your box', icon: 'activity',
  order: 71, hue: ['#9d4f25', '#6a391d'], pro: true, hidden: true,
  load: () => import('../../apps/feed/Feed').then((m) => ({ default: m.Feed })),
};
export default screen;

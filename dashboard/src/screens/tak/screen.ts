// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'tak', path: '/tak', title: 'TAK', icon: 'nodes', section: 'Your box', order: 80,
  hue: ['#566c43', '#37432e'], pro: true, hidden: true,
  load: () => import('../../apps/tak/Tak').then((m) => ({ default: m.Tak })),
};
export default screen;

// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'studio', path: '/studio', title: 'Studio', icon: 'apps', section: 'Your box',
  order: 0, hidden: true, pro: true, hue: ['#85448F', '#85448F'],
  load: () => import('../../apps/studio/Studio').then((part) => ({ default: part.Studio })),
};
export default screen;

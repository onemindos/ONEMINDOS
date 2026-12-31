// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'security-review', path: '/security-review', title: 'Review', icon: 'activity', section: 'Your box',
  order: 82, pro: true, hidden: true, hue: ['#f4637c', '#b0123a'],
  load: () => import('../../pages/spaces/SecurityWorkspace').then(m => ({ default: m.SecurityReview })),
};
export default screen;

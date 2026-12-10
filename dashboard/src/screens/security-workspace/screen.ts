// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'security-workspace', path: '/security-workspace', title: 'Security', icon: 'bell', section: 'Your box',
  order: 81, pro: true, hue: ['#f4637c', '#b0123a'],
  load: () => import('../../pages/spaces/SecurityWorkspace').then(m => ({ default: m.SecurityWorkspace })),
};
export default screen;

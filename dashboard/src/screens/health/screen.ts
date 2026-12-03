// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'health', path: '/health', title: 'Health', icon: 'activity', section: 'Your box', order: 191,
  hue: ['var(--om-color-accent)', 'var(--om-color-ok-fg)'], hidden: true,
  load: () => import('../../pages/spaces/Health').then(m => ({ default: m.HealthSpace })),
};
export default screen;

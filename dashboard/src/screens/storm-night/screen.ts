// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'storm-night', path: '/storm-night', title: 'Storm night', icon: 'alert',
  section: 'Your box', order: 85, pro: true, hue: ['var(--om-color-accent)', 'var(--om-color-info-fg)'],
  load: () => import('../../pages/spaces/StormNight').then(m => ({ default: m.StormNight })),
};
export default screen;

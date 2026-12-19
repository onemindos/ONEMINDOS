// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'storm-alerts', path: '/storm-alerts', title: 'Open alerts', icon: 'bell',
  section: 'Your box', order: 87, pro: true, hidden: true, hue: ['var(--om-color-accent)', 'var(--om-color-info-fg)'],
  load: () => import('../../pages/spaces/StormNight').then(m => ({ default: m.StormAlerts })),
};
export default screen;

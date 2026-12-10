// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'storm-power', path: '/storm-power', title: 'Power and UPS', icon: 'activity',
  section: 'Your box', order: 86, pro: true, hidden: true, hue: ['var(--om-color-accent)', 'var(--om-color-info-fg)'],
  load: () => import('../../pages/spaces/StormNight').then(m => ({ default: m.StormPower })),
};
export default screen;

// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'daily-ops',
  path: '/daily-ops',
  title: 'Daily Ops',
  icon: 'clock',
  hue: ['var(--om-color-accent)', 'var(--om-color-accent)'],
  section: 'Your box',
  order: 87,
  hidden: true,
  load: () => import('./DailyOps').then(({ DailyOps }) => ({ default: DailyOps })),
};
export default screen;

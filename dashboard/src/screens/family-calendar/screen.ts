// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'family-calendar', path: '/family-calendar', title: 'Shared calendar', icon: 'activity', section: 'Your box', order: 192,
  hue: ['var(--om-color-accent)', 'var(--om-color-ok-fg)'], hidden: true,
  load: () => import('../../pages/spaces/Family').then(m => ({ default: m.FamilyCalendar })),
};
export default screen;

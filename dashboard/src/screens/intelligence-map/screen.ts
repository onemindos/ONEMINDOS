// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'intelligence-map', path: '/intelligence-map', title: 'OneMap', icon: 'map',
  section: 'Your box', order: 84, pro: true, hidden: true, hue: ['var(--om-color-accent)', 'var(--om-color-info-fg)'],
  load: () => import('../../pages/spaces/IntelligenceWorkspace').then(m => ({ default: m.IntelligenceMap })),
};
export default screen;

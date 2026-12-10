// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'intelligence-workspace', path: '/intelligence-workspace', title: 'Intelligence', icon: 'network',
  section: 'Your box', order: 83, pro: true, hue: ['var(--om-color-accent)', 'var(--om-color-info-fg)'],
  load: () => import('../../pages/spaces/IntelligenceWorkspace').then(m => ({ default: m.IntelligenceWorkspace })),
};
export default screen;

// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'brand-content', path: '/brand-content', title: 'Brand & Content', icon: 'storage',
  section: 'Your box', order: 97, hidden: true, spacesOnly: true,
  hue: ['var(--om-color-accent)', 'var(--om-color-info-fg)'],
  load: () => import('../../pages/spaces/BrandContent').then(m => ({ default: m.BrandContent })),
};
export default screen;

// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'family-photos', path: '/family-photos', title: 'Shared photos', icon: 'apps', section: 'Your box', order: 193,
  hue: ['var(--om-color-accent)', 'var(--om-color-ok-fg)'], hidden: true,
  load: () => import('../../pages/spaces/Family').then(m => ({ default: m.FamilyPhotos })),
};
export default screen;

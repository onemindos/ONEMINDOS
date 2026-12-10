// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'property-sites',
  path: '/property-sites',
  title: 'Property sites',
  icon: 'map',
  section: 'Your box',
  order: 60,
  hue: ['var(--om-color-accent)', 'var(--om-color-ok-fg)'],
  hidden: true,
  spacesOnly: true,
  load: () => import('../../pages/PropertySites').then((module) => ({ default: module.PropertySites })),
};

export default screen;

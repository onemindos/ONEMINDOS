// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'control-hub',
  path: '/control-hub',
  title: 'Apps and services',
  icon: 'hub',
  section: 'System',
  order: 150,
  hue: ['#e5484d', '#7c0d16'],
  pro: true,
  partOf: 'fabric',
  hidden: true,
  load: () => import('../../pages/fabric/app/FabricApp').then((m) => ({ default: m.FabricApp })),
};
export default screen;

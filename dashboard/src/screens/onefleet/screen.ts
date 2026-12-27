// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

// OneFleet (founder app list, 2026-12-06): every machine and device that joined this OneMind. A signature app,
// opened from the Apps launcher (the built-in app registry's /onefleet route), not the sidebar.
const screen: ScreenDef = {
  id: 'onefleet',
  path: '/onefleet',
  title: 'OneFleet',
  icon: 'nodes',
  section: 'Your box',
  order: 61,
  pro: true,
  hue: ['#3b8db5', '#1f5470'],
  partOf: 'fabric',
  hidden: true,
  load: () => import('../../pages/fabric/app/FabricApp').then((m) => ({ default: m.FabricApp })),
};
export default screen;

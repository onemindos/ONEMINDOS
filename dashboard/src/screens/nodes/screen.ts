// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'nodes',
  path: '/nodes',
  title: 'Computers',
  icon: 'nodes',
  section: 'Your box',
  order: 60,
  hue: ['#38a8f0', '#0b5f9a'],
  pro: true,
  redirects: [{ from: '/settings/devices', to: '/nodes' }],
  partOf: 'fabric',
  hidden: true,
  load: () => import('../../pages/fabric/app/FabricApp').then((m) => ({ default: m.FabricApp })),
};
export default screen;

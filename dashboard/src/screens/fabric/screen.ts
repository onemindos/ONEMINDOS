// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'fabric',
  path: '/fabric',
  title: 'Fabric',
  icon: 'hub',
  section: 'System',
  order: 175,
  hue: ['#284066', '#101a31'],
  hidden: true,
  load: () => import('../../pages/fabric/FabricScreen').then(m => ({ default: m.FabricScreen })),
};
export default screen;

// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'add-machine',
  path: '/add-machine',
  title: 'Add to Fabric',
  icon: 'nodes',
  section: 'Your box',
  order: 65,
  hue: ['#4cc38a', '#13734c'],
  pro: true,
  partOf: 'fabric',
  hidden: true,
  load: () => import('../../pages/fabric/app/FabricApp').then((m) => ({ default: m.FabricApp })),
};
export default screen;

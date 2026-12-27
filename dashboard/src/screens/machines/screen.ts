// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'machines',
  path: '/machines',
  title: 'Virtual machines',
  icon: 'monitor',
  section: 'Your box',
  order: 70,
  hue: ['#9b7bf7', '#5b2bc8'],
  pro: true,
  partOf: 'fabric',
  hidden: true,
  load: () => import('../../pages/fabric/app/FabricApp').then((m) => ({ default: m.FabricApp })),
  extra: [{ path: '/machines/:name', load: () => import('../../pages/MachineConsole').then((m) => ({ default: m.MachineConsoleWindow })) }],
};
export default screen;

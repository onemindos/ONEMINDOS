// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'connection-permissions', path: '/connection-permissions', title: 'Agent permissions', icon: 'settings', section: 'System',
  hidden: true, pro: true, order: 131, hue: ['#8f99a6', '#3e4652'],
  load: () => import('../../pages/spaces/ConnectWorkspace').then(m => ({ default: m.ConnectionPermissions })),
};
export default screen;

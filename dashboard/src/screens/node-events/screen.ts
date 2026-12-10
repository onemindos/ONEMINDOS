// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'node-events', path: '/node-events', title: 'Node events', icon: 'activity', section: 'System', order: 64,
  hidden: true, pro: true, hue: ['#38a8f0', '#0b5f9a'],
  load: () => import('../../pages/nodes/NodeWorkspacePanels').then(m => ({ default: m.NodeEvents })),
};
export default screen;

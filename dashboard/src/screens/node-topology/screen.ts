// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'node-topology', path: '/node-topology', title: 'Node topology', icon: 'nodes', section: 'System', order: 61,
  hidden: true, pro: true, hue: ['#38a8f0', '#0b5f9a'],
  load: () => import('../../pages/nodes/NodeWorkspacePanels').then(m => ({ default: m.NodeTopology })),
};
export default screen;

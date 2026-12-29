// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

// Integration devices (J3): hardware that joined through an integration. Reachable from the Map card and as a
// Spaces panel (every registered screen is one); not a dock tile until a box has devices worth a place there.
const screen: ScreenDef = {
  id: 'devices', path: '/devices', title: 'Devices', icon: 'nodes', section: 'Your box', order: 62,
  hue: ['var(--om-color-accent)', 'var(--om-color-ok-fg)'],
  partOf: 'fabric',
  hidden: true,
  load: () => import('../../pages/fabric/app/FabricApp').then((m) => ({ default: m.FabricApp })),
};
export default screen;

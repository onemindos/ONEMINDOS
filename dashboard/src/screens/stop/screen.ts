// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'stop', path: '/stop', title: 'Stop', icon: 'alert', section: 'System', order: 165,
  hue: ['var(--brand-red)', 'var(--om-color-bad-fg)'], hidden: true, previewOnly: true,
  load: () => import('../../pages/Stop').then(module => ({ default: module.Stop })),
};
export default screen;

// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'modes', path: '/modes', title: 'Modes', icon: 'moon', section: 'System', order: 161,
  hue: ['var(--om-color-accent)', 'var(--om-color-bad-fg)'], hidden: true,
  load: () => import('../../shell/modes/ModeControls').then(m => ({ default: m.ModeControls })),
};
export default screen;

// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'legacy', path: '/legacy', title: 'Legacy', icon: 'agent', section: 'System', order: 163,
  hue: ['var(--brand-red)', 'var(--om-color-danger-fg)'], hidden: true, previewOnly: true,
  load: () => import('../../pages/Legacy').then(module => ({ default: module.Legacy })),
};
export default screen;

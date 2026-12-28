// SPDX-License-Identifier: Apache-2.0
import { getAppIdentity } from '@onemind/ui';
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'legacy', path: '/legacy', title: getAppIdentity('legacy')?.name ?? 'Legacy', icon: 'agent', section: 'System', order: 163,
  hue: ['var(--brand-red)', 'var(--om-color-danger-fg)'], hidden: true, spacesOnly: true,
  load: () => import('../../pages/Legacy').then(module => ({ default: module.Legacy })),
  // The app's own address, where its tile leads: also on the classic desktop.
  extra: [{ path: '/apps/legacy', anyDesktop: true }],
};
export default screen;

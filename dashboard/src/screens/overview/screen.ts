// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'overview', path: '/overview', title: 'OneMind', icon: 'home', section: 'Your box', order: 9,
  hue: ['var(--om-color-accent)', 'var(--om-color-ok-fg)'],
  hidden: true,
  load: () => import('../../pages/overview/Overview').then(m => ({ default: m.Overview })),
};
export default screen;

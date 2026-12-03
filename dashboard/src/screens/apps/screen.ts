// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'apps', path: '/spaces-apps', title: 'Apps', icon: 'apps', section: 'Your box', order: 190,
  hue: ['var(--om-color-accent)', 'var(--om-color-info-fg)'], hidden: true,
  load: () => import('../../pages/spaces/Apps').then(m => ({ default: m.AppsSpace })),
};
export default screen;

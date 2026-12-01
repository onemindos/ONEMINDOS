// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'spaces', path: '/spaces', title: 'Spaces', icon: 'apps', section: 'Your box', order: 5, hidden: true,
  hue: ['var(--om-color-accent)', 'var(--om-color-accent)'],
  load: () => import('../../shell/spaces/SpacesEntry'),
};
export default screen;

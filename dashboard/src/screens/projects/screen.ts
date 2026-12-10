// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'projects', path: '/projects', title: 'Projects', icon: 'check', section: 'Your box', order: 87, hidden: true,
  hue: ['var(--om-color-accent)', 'var(--om-color-accent)'],
  load: () => import('../../apps/projects/Projects').then(module => ({ default: module.ProjectsScreen })),
};
export default screen;

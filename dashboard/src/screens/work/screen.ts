// SPDX-License-Identifier: Apache-2.0
import { getAppIdentity } from '@onemind/ui';
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'work',
  path: '/work',
  title: getAppIdentity('work')?.name ?? 'Projects',
  words: ['work', 'tasks'],
  icon: 'check',
  hue: ['var(--om-color-accent)', 'var(--om-color-accent)'],
  section: 'Your box',
  order: 86,
  load: () => import('../../pages/Work').then((module) => ({ default: module.Work })),
  extra: [{ path: '/projects' }, { path: '/apps/work' }, { path: '/apps/projects' }],
};
export default screen;

// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

// A shell on the box (worklist #35): the rescue console's owner terminal (SEC-TERM-01), opened from here. Owner only.
// Reached from the Apps launcher, not the sidebar.
const screen: ScreenDef = {
  id: 'terminal',
  path: '/terminal',
  title: 'Terminal',
  icon: 'monitor',
  section: 'System',
  order: 168,
  hidden: true,
  pro: true,
  hue: ['#384452', '#384452'],
  load: () => import('../../pages/Terminal').then((m) => ({ default: m.TerminalWindow })),
};
export default screen;

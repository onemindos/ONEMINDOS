// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

// A shell on the box (worklist #35). Owner only: the page refuses everyone else, and the gateway asks for a fresh
// step-up before every session. Reached from the Apps launcher, not the sidebar.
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

// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

// OneMCP (founder app list, 2026-12-06): the owner's console for the box's MCP server. A signature app, opened from
// the Apps launcher (the built-in app registry's /onemcp route), not the sidebar. The gateway answers owners only.
const screen: ScreenDef = {
  id: 'onemcp',
  path: '/onemcp',
  title: 'OneMCP',
  icon: 'agent',
  section: 'System',
  order: 162,
  hidden: true,
  pro: true,
  hue: ['#8a6cc4', '#4f3a80'],
  load: () => import('../../pages/OneMCP').then((m) => ({ default: m.OneMCP })),
};
export default screen;

// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'connectors', path: '/connect/todoist', title: 'Connect Todoist', icon: 'apps', section: 'Your box',
  hidden: true, pro: true, order: 0, hue: ['#A74444', '#873838'],
  load: () => import('../../apps/connectors/Todoist').then((page) => ({ default: page.TodoistConnect })),
};
export default screen;

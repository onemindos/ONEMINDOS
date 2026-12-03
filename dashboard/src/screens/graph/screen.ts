// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

// Reached from "Show links" on a search result, never offered as a tile.
const screen: ScreenDef = {
  id: 'graph',
  path: '/graph',
  title: 'Links',
  icon: 'search',
  section: 'Your box',
  order: 48,
  hue: ['#4fb3a5', '#1f6f66'],
  hidden: true,
  load: () => import('../../pages/Graph').then((m) => ({ default: m.Graph })),
};
export default screen;

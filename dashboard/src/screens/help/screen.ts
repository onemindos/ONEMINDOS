// SPDX-License-Identifier: Apache-2.0
// Help that has to work with no internet: how to reach the box by its name (WO-115). Linked from the message an
// app shows when it does not open from this page's address.
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'help', path: '/help/box-name', title: 'Help', icon: 'info', section: 'Your box', order: 195,
  hue: ['#22c5b0', '#0b7a6c'], hidden: true,
  load: () => import('../../pages/ReachBoxHelp').then((m) => ({ default: m.ReachBoxHelp })),
};
export default screen;

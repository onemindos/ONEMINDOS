// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'morning-agenda', path: '/morning-agenda', title: 'Agenda', icon: 'clock', section: 'Your box', order: 89, hidden: true,
  hue: ['#d99753', '#8c4f71'],
  load: () => import('../../pages/spaces/MorningBriefing').then(m => ({ default: m.MorningAgenda })),
};
export default screen;

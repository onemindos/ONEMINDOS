// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'morning-briefing', path: '/morning-briefing', title: 'Morning briefing', icon: 'clock', section: 'Your box', order: 88,
  hue: ['#d99753', '#8c4f71'],
  load: () => import('../../pages/spaces/MorningBriefing').then(m => ({ default: m.MorningBriefing })),
};
export default screen;

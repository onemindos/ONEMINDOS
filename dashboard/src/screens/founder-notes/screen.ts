// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'founder-notes', path: '/founder-notes', title: 'Notes', icon: 'storage',
  section: 'Your box', order: 89, hidden: true, spacesOnly: true,
  hue: ['var(--om-color-accent)', 'var(--om-color-info-fg)'],
  load: () => import('../../pages/spaces/FounderDesk').then(m => ({ default: m.FounderNotes })),
};
export default screen;

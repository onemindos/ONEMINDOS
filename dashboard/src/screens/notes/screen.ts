// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'notes', path: '/notes', title: 'Notes', icon: 'apps', section: 'Your box', order: 109,
  hue: ['#6d55c0', '#6d55c0'],
  load: () => import('../../apps/notes/NotesPanel').then(module => ({ default: module.NotesPanel })),
};

export default screen;

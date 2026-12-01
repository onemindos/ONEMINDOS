// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'ask', path: '/ask', title: 'Ask', icon: 'agent', section: 'System', order: 164,
  hue: ['var(--brand-red)', 'var(--om-color-danger-fg)'], hidden: true, previewOnly: true,
  load: () => import('../../shell/ask/AskBar').then(module => ({ default: module.AskPage })),
};
export default screen;

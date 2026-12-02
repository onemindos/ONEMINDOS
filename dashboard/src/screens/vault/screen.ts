// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'vault',
  path: '/vault',
  title: 'Vault',
  icon: 'lock',
  hue: ['#655D83', '#655D83'],
  section: 'Your box',
  order: 95,
  hidden: true,
  load: () => import('../../apps/vault/Vault').then((module) => ({ default: module.Vault })),
};

export default screen;

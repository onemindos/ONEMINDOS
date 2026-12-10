// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'connected-accounts', path: '/connected-accounts', title: 'Connected accounts', icon: 'apps', section: 'Your box',
  hidden: true, pro: true, order: 66, hue: ['#4cc38a', '#13734c'],
  load: () => import('../../pages/spaces/ConnectWorkspace').then(m => ({ default: m.ConnectedAccounts })),
};
export default screen;

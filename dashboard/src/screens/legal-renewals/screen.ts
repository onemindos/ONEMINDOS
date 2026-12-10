// SPDX-License-Identifier: Apache-2.0
import type { ScreenDef } from '../types';

const screen: ScreenDef = {
  id: 'legal-renewals', path: '/legal-renewals', title: 'Renewals', icon: 'lock',
  section: 'Your box', order: 96, hidden: true, spacesOnly: true, hue: ['#655D83', '#655D83'],
  load: () => import('../../pages/spaces/LegalRenewals').then(m => ({ default: m.LegalRenewals })),
};
export default screen;

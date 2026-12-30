// SPDX-License-Identifier: Apache-2.0
import type { SettingsPageDef } from '../types';

const page: SettingsPageDef = {
  id: 'optional-features',
  load: () => import('../../pages/SettingsOptionalFeatures').then(m => ({ default: m.SettingsOptionalFeatures })),
};
export default page;

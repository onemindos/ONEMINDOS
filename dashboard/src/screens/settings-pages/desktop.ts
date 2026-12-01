// SPDX-License-Identifier: Apache-2.0
import type { SettingsPageDef } from '../types';

const page: SettingsPageDef = { id: 'desktop', load: () => import('../../pages/SettingsDesktop').then(m => ({ default: m.SettingsDesktop })) };
export default page;

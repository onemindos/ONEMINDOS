// SPDX-License-Identifier: Apache-2.0
import type { SettingsPageDef } from '../types';

const page: SettingsPageDef = { id: 'lock-screen', load: () => import('../../pages/SettingsLockScreen').then((m) => ({ default: m.SettingsLockScreen })) };
export default page;

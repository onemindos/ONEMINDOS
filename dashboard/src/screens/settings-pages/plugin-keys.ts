// SPDX-License-Identifier: Apache-2.0
import type { SettingsPageDef } from '../types';

// Moved into the Settings tree (it was a loose /settings/plugin-keys route outside the section list).
const page: SettingsPageDef = { id: 'plugin-keys', load: () => import('../../pages/PluginKeys').then((m) => ({ default: m.PluginKeys })) };
export default page;

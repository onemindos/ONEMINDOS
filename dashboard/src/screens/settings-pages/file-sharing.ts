// SPDX-License-Identifier: Apache-2.0
import type { SettingsPageDef } from '../types';

// Served by its own screen: /file-sharing (the screen's `redirects` send /settings/file-sharing there).
const page: SettingsPageDef = { id: 'file-sharing', to: '/file-sharing' };
export default page;

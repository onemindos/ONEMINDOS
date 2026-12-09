// SPDX-License-Identifier: Apache-2.0
import type { SettingsPageDef } from '../types';

const page: SettingsPageDef = { id: 'ai', load: () => import('../../pages/AISettings').then((m) => ({ default: m.AISettings })) };
export default page;

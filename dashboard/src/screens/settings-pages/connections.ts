// SPDX-License-Identifier: Apache-2.0
import type { SettingsPageDef } from '../types';

const page: SettingsPageDef = { id: 'connections', load: () => import('../../pages/Connections').then((m) => ({ default: m.Connections })) };
export default page;

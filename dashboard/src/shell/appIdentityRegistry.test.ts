// SPDX-License-Identifier: Apache-2.0
import { readdirSync } from 'node:fs';
import { join } from 'node:path';
import { getAppIdentity } from '@onemind/ui';
import { appIdFor, SCREENS } from '../screens/registry';

it('assigns every built-in manifest an app identity or its containing app identity', () => {
  const manifests = readdirSync(join(__dirname, '../../../core/onemind_core/builtin_apps'), { withFileTypes: true });
  const missing = manifests.filter(entry => entry.isDirectory() && !entry.name.startsWith('_')).flatMap(entry => {
    const id = appIdFor(entry.name);
    return getAppIdentity(id) ? [] : [entry.name];
  });
  expect(missing).toEqual([]);
});

it('resolves the Spatial diagnostics screen to its shared app identity', () => {
  const spatial = SCREENS.find(screen => screen.path === '/spatial/diagnostics');
  expect(spatial).toMatchObject({ id: 'spatial', title: 'Spatial diagnostics', hidden: true });
  expect(getAppIdentity(appIdFor(spatial!.id))).toMatchObject({ name: spatial!.title, icon: 'Scan' });
});

// SPDX-License-Identifier: Apache-2.0
// The launcher files and draws every app the box's registry ships: its manifests live in core/, so this reads them.
const fs = require('node:fs');
const path = require('node:path');
const { groupOf } = require('./launcherModel');
const { APP_ICON_PATHS } = require('./appIconPaths');

const root = path.resolve(__dirname, '../../../core/onemind_core/builtin_apps');
const manifests = fs.existsSync(root)
  ? fs.readdirSync(root).filter((d) => fs.existsSync(path.join(root, d, 'manifest.yaml'))).map((id) => ({
    id, text: fs.readFileSync(path.join(root, id, 'manifest.yaml'), 'utf8'),
  }))
  : [];

const maybe = manifests.length ? it : it.skip;

maybe('files every built-in app in a named group, none falls into More', () => {
  expect(manifests.length).toBeGreaterThan(30);
  expect(manifests.filter((m) => groupOf({ id: m.id }) === 'more').map((m) => m.id)).toEqual([]);
});

maybe('carries the Phosphor icon every manifest names', () => {
  const icons = manifests.map((m) => /^icon:\s*(\S+)/m.exec(m.text)[1]);
  expect(icons.filter((i) => !Object.prototype.hasOwnProperty.call(APP_ICON_PATHS, i))).toEqual([]);
});

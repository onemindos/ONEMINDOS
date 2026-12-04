// SPDX-License-Identifier: Apache-2.0
// The status notification and Quick Settings tiles (N2) are Kotlin that unit tests cannot run, so this checks that
// the pieces agree and that nothing on these surfaces can approve, resume or stop by itself.
// eslint-disable-next-line @typescript-eslint/no-require-imports
const { readFileSync } = require('fs') as { readFileSync(p: string, enc: 'utf8'): string };
const main = [process.cwd(), 'modules', 'onemind-home', 'android', 'src', 'main'].join('/');
const read = (...p: string[]) => readFileSync([main, ...p].join('/'), 'utf8');
const manifest = read('AndroidManifest.xml');
const kt = (f: string) => read('java', 'os', 'onemind', 'home', f);
const tiles = kt('Tiles.kt');
const surface = kt('StatusSurface.kt');
const strings = read('res', 'values', 'strings.xml');

it('declares both tiles as services only the system can bind, with a label, icon and the tile action', () => {
  for (const [name, label] of [['StopTileService', 'onemind_tile_stop'], ['NeedsYouTileService', 'onemind_tile_needs_you']] as const) {
    const m = new RegExp(`<service android:name="os\\.onemind\\.home\\.${name}"([\\s\\S]*?)</service>`).exec(manifest);
    expect(m).not.toBeNull();
    expect(m![1]).toContain('android:permission="android.permission.BIND_QUICK_SETTINGS_TILE"');
    expect(m![1]).toContain('android.service.quicksettings.action.QS_TILE');
    expect(m![1]).toContain(`@string/${label}`);
    expect(m![1]).toContain('@drawable/onemind_tile');
    expect(tiles).toContain(`class ${name} : OneMindTile(`);
    expect(strings).toContain(`name="${label}"`);
  }
  expect(read('res', 'drawable', 'onemind_tile.xml')).toContain('<vector');
});

it('opens only links into this app, and the Stop tile and button open the hold sheet', () => {
  expect(tiles).toContain('class StopTileService : OneMindTile("onemind://stop")');
  expect(tiles).toContain('class NeedsYouTileService : OneMindTile("onemind://approvals")');
  expect(tiles).toContain('HomeStore.safeUri(url)');
  expect(surface).toContain('"onemind://stop"');
});

it('has no Approve, Resume or Deny button and shows nothing private on the lock screen', () => {
  const code = (f: string) => f.replace(/\/\*[\s\S]*?\*\//g, '').replace(/\/\/.*$/gm, '');
  for (const f of [tiles, surface]) expect(code(f)).not.toMatch(/approve|resume|deny|\/v1\//i);
  expect(surface).toContain('VISIBILITY_PRIVATE');
  expect(surface).toContain('setPublicVersion');
  // Off until the person turns it on, and cleared with the box.
  expect(surface).toContain('HomeStore.STATUS_NOTIFY, false');
});

it('exposes the module functions the JS side calls', () => {
  const module = kt('OneMindHomeModule.kt');
  for (const fn of ['setStatus', 'setStatusNotification', 'statusNotificationEnabled']) expect(module).toContain(`Function("${fn}")`);
});

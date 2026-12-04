// SPDX-License-Identifier: Apache-2.0
// The Android home-screen module (widgets, G4) cannot be built in unit tests, so this checks that its pieces
// agree: every receiver in the manifest is a class in the module, every provider names files that exist, every
// id the Kotlin code reads is in the layout, and the app turns the module and quick actions on.
// eslint-disable-next-line @typescript-eslint/no-require-imports
const { readFileSync, existsSync } = require('fs') as { readFileSync(p: string, enc: 'utf8'): string; existsSync(p: string): boolean };
const join = (...p: string[]) => p.join('/');

const root = join(process.cwd());
const mod = join(root, 'modules', 'onemind-home');
const main = join(mod, 'android', 'src', 'main');
const read = (...p: string[]) => readFileSync(join(...p), 'utf8');

const manifest = read(main, 'AndroidManifest.xml');
const kotlin = read(main, 'java', 'os', 'onemind', 'home', 'Widgets.kt') + read(main, 'java', 'os', 'onemind', 'home', 'OneMindHomeModule.kt');
const strings = read(main, 'res', 'values', 'strings.xml');
const layout = read(main, 'res', 'layout', 'onemind_widget.xml');

it('declares each widget receiver as a class the module defines, home screen only', () => {
  const receivers = [...manifest.matchAll(/receiver android:name="os\.onemind\.home\.(\w+)"/g)].map((m) => m[1]!);
  expect(receivers.sort()).toEqual(['LegacyWidget', 'NeedsYouWidget', 'SpaceWidget']);
  for (const r of receivers) expect(kotlin).toContain(`class ${r} : HomeWidget()`);
  for (const f of ['needs_you', 'legacy', 'space']) {
    const xml = read(main, 'res', 'xml', `onemind_widget_${f}.xml`);
    expect(manifest).toContain(`@xml/onemind_widget_${f}`);
    expect(xml).toContain('android:widgetCategory="home_screen"'); // never on the lock screen
    expect(xml).toContain('android:updatePeriodMillis="0"'); // the app pushes updates; the widget never polls
    expect(strings).toContain(`name="onemind_widget_${f}_desc"`);
    expect(strings).toContain(`name="onemind_widget_${f}"`);
  }
});

it('reads only ids and strings that exist', () => {
  for (const m of kotlin.matchAll(/R\.id\.(\w+)/g)) expect(layout).toContain(`@+id/${m[1]}`);
  for (const m of kotlin.matchAll(/R\.layout\.(\w+)/g)) expect(existsSync(join(main, 'res', 'layout', `${m[1]}.xml`))).toBe(true);
  for (const c of ['onemind_widget_bg', 'onemind_widget_text', 'onemind_widget_muted']) {
    expect(read(main, 'res', 'values', 'colors.xml')).toContain(`name="${c}"`);
    expect(read(main, 'res', 'values-night', 'colors.xml')).toContain(`name="${c}"`);
  }
});

it('only opens links into this app and keeps request text off the widgets', () => {
  expect(kotlin).toContain('it.scheme == "onemind"');
  expect(kotlin).toContain('.setPackage(context.packageName)');
  expect(kotlin).toContain('FLAG_IMMUTABLE');
  expect(kotlin).not.toMatch(/ACTION_SEND|android\.permission\./);
});

it('has JS-side functions for every native one', () => {
  const js = read(mod, 'index.ts');
  for (const name of ['setNeedsYou', 'setSpacePanel', 'clear', 'canPin', 'pinShortcut']) {
    expect(js).toContain(`${name}(`);
    expect(kotlin).toContain(`Function("${name}")`);
  }
});

it('turns on quick actions at an exact version', () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const { expo } = require('../../app.json') as { expo: { plugins: Array<string | unknown[]> } };
  expect(expo.plugins).toContain('expo-quick-actions');
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  expect((require('../../package.json') as { dependencies: Record<string, string> }).dependencies['expo-quick-actions']).toMatch(/^\d+\.\d+\.\d+$/);
});

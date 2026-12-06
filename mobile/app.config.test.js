// SPDX-License-Identifier: Apache-2.0
const appConfig = require('./app.config');
const { expo } = require('./app.json');

describe('app.config.js', () => {
  const before = process.env.ONEMIND_APP_VARIANT;
  afterEach(() => {
    if (before === undefined) delete process.env.ONEMIND_APP_VARIANT;
    else process.env.ONEMIND_APP_VARIANT = before;
  });

  it('leaves every normal build exactly as app.json says', () => {
    delete process.env.ONEMIND_APP_VARIANT;
    expect(appConfig({ config: expo })).toBe(expo);
  });

  it('makes the dev variant a separate Android app next to the real one', () => {
    process.env.ONEMIND_APP_VARIANT = 'dev';
    const dev = appConfig({ config: expo });
    expect(dev.android.package).toBe('com.onemindos.mobile.dev');
    expect(dev.name).toBe('OneMind Dev');
    expect(dev.android.permissions).toEqual(expo.android.permissions);
    expect(dev.plugins).toEqual(expo.plugins);
    expect(expo.android.package).toBe('com.onemindos.mobile'); // app.json itself is not changed
  });

  it('refuses an unknown variant instead of building something unexpected', () => {
    process.env.ONEMIND_APP_VARIANT = 'release';
    expect(() => appConfig({ config: expo })).toThrow(/must be "dev" or unset/);
  });
});

// SPDX-License-Identifier: Apache-2.0
// Expo reads app.json and passes it here as `config`. Every normal build (CI, release, tests) gets it unchanged.
// ONEMIND_APP_VARIANT=dev (scripts/dev-on-phone.sh, docs/learning/lab-live-loop.md) makes a second Android app,
// "OneMind Dev" (com.onemindos.mobile.dev), that installs NEXT TO the real one: a dev build never replaces, re-signs
// or signs out the app the founder uses with the live box. Everything else (native modules, the box CA pinning of
// the pairing flow, permissions) is the same app.
const DEV_SUFFIX = '.dev';

function appConfig({ config }) {
  const variant = process.env.ONEMIND_APP_VARIANT;
  if (!variant) return config;
  if (variant !== 'dev') throw new Error(`ONEMIND_APP_VARIANT must be "dev" or unset, not "${variant}"`);
  return {
    ...config,
    name: 'OneMind Dev',
    android: { ...config.android, package: `${config.android.package}${DEV_SUFFIX}` },
  };
}

module.exports = appConfig;

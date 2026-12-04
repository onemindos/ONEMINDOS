// SPDX-License-Identifier: Apache-2.0
// Expo config plugin scaffold for the small surfaces (Wear OS, Apple Watch, Android Auto, CarPlay).
// OFF by default: with ONEMIND_SURFACES unset, the app config is returned untouched, so shipping builds carry
// nothing from here. The switch is a comma list of surface ids (see src/surfaces/registry.ts), for example
//   ONEMIND_SURFACES=android-auto npx expo prebuild
// Today only Android Auto gets build files (the Car App Library dependency and its app descriptor, both
// declarations with no screen). Wear OS, Apple Watch and CarPlay are named, validated and reported, and add
// nothing yet: see docs/surfaces.md for what each one still needs.
const fs = require('fs');
const path = require('path');
const { withAndroidManifest, withAppBuildGradle, withDangerousMod } = require('expo/config-plugins');

const SURFACE_IDS = ['wear-os', 'apple-watch', 'android-auto', 'carplay'];
const CAR_DESCRIPTOR = 'automotive_app_desc';
const CAR_META = 'com.google.android.gms.car.application';
const CAR_LIBRARY = "implementation 'androidx.car.app:app:1.4.0'";
const GRADLE_MARK = '// onemind: Android Auto Car App Library (plugins/withSurfaces.js)';
const DESCRIPTOR_XML = '<?xml version="1.0" encoding="utf-8"?>\n<automotiveApp>\n    <uses name="template" />\n</automotiveApp>\n';

function parseSurfaces(raw) {
  const wanted = String(raw || '').split(',').map((s) => s.trim()).filter(Boolean);
  const unknown = wanted.filter((s) => !SURFACE_IDS.includes(s));
  if (unknown.length) throw new Error(`ONEMIND_SURFACES names unknown surface(s): ${unknown.join(', ')}. Known: ${SURFACE_IDS.join(', ')}`);
  return [...new Set(wanted)];
}

function addCarMeta(manifest) {
  const app = manifest.manifest.application && manifest.manifest.application[0];
  if (!app) return manifest;
  app['meta-data'] = app['meta-data'] || [];
  if (!app['meta-data'].some((m) => m.$['android:name'] === CAR_META)) {
    app['meta-data'].push({ $: { 'android:name': CAR_META, 'android:resource': `@xml/${CAR_DESCRIPTOR}` } });
  }
  return manifest;
}

function addCarLibrary(gradle) {
  if (gradle.includes(GRADLE_MARK)) return gradle;
  return `${gradle.trimEnd()}\n\n${GRADLE_MARK}\ndependencies {\n    ${CAR_LIBRARY}\n}\n`;
}

const withSurfaces = (config, options = {}) => {
  const surfaces = parseSurfaces(options.surfaces !== undefined ? options.surfaces : process.env.ONEMIND_SURFACES);
  if (!surfaces.length) return config;
  for (const id of surfaces.filter((s) => s !== 'android-auto')) {
    console.warn(`[withSurfaces] ${id}: scaffold only, nothing is added to the build yet (see mobile/docs/surfaces.md)`);
  }
  if (!surfaces.includes('android-auto')) return config;
  config = withAndroidManifest(config, (c) => {
    c.modResults = addCarMeta(c.modResults);
    return c;
  });
  config = withAppBuildGradle(config, (c) => {
    c.modResults.contents = addCarLibrary(c.modResults.contents);
    return c;
  });
  return withDangerousMod(config, ['android', async (c) => {
    const dir = path.join(c.modRequest.platformProjectRoot, 'app', 'src', 'main', 'res', 'xml');
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, `${CAR_DESCRIPTOR}.xml`), DESCRIPTOR_XML);
    return c;
  }]);
};

module.exports = withSurfaces;
module.exports.parseSurfaces = parseSurfaces;
module.exports.addCarMeta = addCarMeta;
module.exports.addCarLibrary = addCarLibrary;
module.exports.DESCRIPTOR_XML = DESCRIPTOR_XML;

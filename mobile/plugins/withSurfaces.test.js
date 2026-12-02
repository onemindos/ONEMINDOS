// SPDX-License-Identifier: Apache-2.0
const withSurfaces = require('./withSurfaces');
const { parseSurfaces, addCarMeta, addCarLibrary, DESCRIPTOR_XML } = withSurfaces;

describe('withSurfaces', () => {
  it('returns the config untouched when the switch is off', () => {
    const config = { name: 'OneMind', mods: {} };
    expect(withSurfaces(config, { surfaces: '' })).toBe(config);
    expect(withSurfaces(config, { surfaces: undefined })).toBe(config);
  });
  it('parses the comma list and refuses an unknown surface', () => {
    expect(parseSurfaces(' android-auto, wear-os ,android-auto')).toEqual(['android-auto', 'wear-os']);
    expect(() => parseSurfaces('android-auto,tv')).toThrow(/unknown surface.*tv/);
  });
  it('declares the car app descriptor once', () => {
    const manifest = { manifest: { application: [{ $: {} }] } };
    addCarMeta(manifest);
    addCarMeta(manifest);
    const meta = manifest.manifest.application[0]['meta-data'];
    expect(meta).toHaveLength(1);
    expect(meta[0].$['android:resource']).toBe('@xml/automotive_app_desc');
  });
  it('adds the Car App Library dependency once', () => {
    const out = addCarLibrary('android {\n}\n');
    expect(out).toContain("androidx.car.app:app:1.4.0");
    expect(addCarLibrary(out)).toBe(out);
  });
  it('the descriptor asks for the template (read-only list and message) category only', () => {
    expect(DESCRIPTOR_XML).toContain('<uses name="template" />');
    expect(DESCRIPTOR_XML).not.toMatch(/media|navigation|notification/);
  });
  it('only reports watch and CarPlay surfaces, adding no mods', () => {
    const warn = jest.spyOn(console, 'warn').mockImplementation(() => {});
    const config = { name: 'OneMind', mods: {} };
    expect(withSurfaces(config, { surfaces: 'wear-os,apple-watch,carplay' })).toBe(config);
    expect(warn).toHaveBeenCalledTimes(3);
    warn.mockRestore();
  });
});

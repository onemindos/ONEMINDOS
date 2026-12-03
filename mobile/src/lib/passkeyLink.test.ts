// SPDX-License-Identifier: Apache-2.0
// A1: the real check (jest.setup.ts mocks it to "linked" for the other tests).
const { passkeysLinked } = jest.requireActual<typeof import('./passkeyLink')>('./passkeyLink');

describe('passkeysLinked (A1)', () => {
  it('an iPhone app with no associated domain has no usable passkey', () => {
    expect(passkeysLinked('ios', { ios: {} })).toBe(false);
    expect(passkeysLinked('ios', {})).toBe(false);
    expect(passkeysLinked('ios', null)).toBe(false);
    expect(passkeysLinked('ios', { ios: { associatedDomains: ['applinks:x.example'] } })).toBe(false);
    expect(passkeysLinked('ios', { ios: { associatedDomains: ['webcredentials:'] } })).toBe(false);
  });
  it('an iPhone app that lists webcredentials:<name> is linked', () => {
    expect(passkeysLinked('ios', { ios: { associatedDomains: ['webcredentials:keys.example'] } })).toBe(true);
  });
  it('Android is decided by the platform (asset links), not by the config', () => {
    expect(passkeysLinked('android', {})).toBe(true);
  });
});

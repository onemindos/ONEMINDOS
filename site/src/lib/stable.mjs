// SPDX-License-Identifier: Apache-2.0
// check-signed.py emits bare versions. The download links add the v prefix.
export function isStable({ version, prerelease = false, draft = false }) {
  return typeof version === 'string' && /^\d+\.\d+\.\d+$/.test(version) && prerelease === false && draft === false;
}

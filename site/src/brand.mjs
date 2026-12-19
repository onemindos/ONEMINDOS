// SPDX-License-Identifier: Apache-2.0
// Website copy is independent of the OS-generated brand and literal code.
import shared from './brand.generated.json' with { type: 'json' };

export const PRODUCT_NAME = 'Onemind OS';
export const TAGLINE = 'The Future is Sovereign';
export const productCopy = (/** @type {string} */ value) => value.replaceAll('PRODUCT_NAME', PRODUCT_NAME);
export default {
  ...shared,
  name: PRODUCT_NAME,
  shortName: 'OneMind',
  tagline: TAGLINE,
  description: 'Keep your files and apps on a computer you own. When AI asks to make a change, you decide.',
  themeColor: '#0b0b0b',
};

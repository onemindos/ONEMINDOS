// SPDX-License-Identifier: Apache-2.0
// The website follows the founder's December 12 spelling while the shared
// generator still serves the other products. Never hand-edit its output.
import shared from './brand.generated.json' with { type: 'json' };

export const PRODUCT_NAME = 'OneMindOS';
export const productCopy = (/** @type {string} */ value) => value.replaceAll('PRODUCT_NAME', PRODUCT_NAME);
export default { ...shared, name: PRODUCT_NAME, shortName: 'OneMind', themeColor: '#171717' };

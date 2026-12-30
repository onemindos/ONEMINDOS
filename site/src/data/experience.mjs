// SPDX-License-Identifier: Apache-2.0
// Public content only. Add approved HTTPS URLs and rebuild to replace the
// corresponding placeholders. Do not add credentials, tokens or private links.
export const embeds = { subscribe: '', contact: '', 'book-a-call': '' };
export const founder = { photo: '', video: '', captions: '' };
// The display name can change independently of the published URL and media.
export const PERSONAL_FIELD_LABEL = 'Personal Performance';
/** @satisfies {Record<string, keyof typeof import('./field-colors.mjs').fieldColors>} */
export const fieldRedirects = {
  security: 'defense',
  business: 'entrepreneurship',
  education: 'home-education',
  'personal-optimization': 'personal-performance',
};
// Omitted fields keep their illustrations or screenshots. Key videos by field slug.
/** @type {Partial<Record<keyof typeof import('./field-colors.mjs').fieldColors, {src: string, captions?: string}>>} */
export const fieldVideos = {};
export const communityUrl = ''; // https://community.onemindos.com when live
// Only redirect navigation in an explicitly opted-in local review build.
// Keep the published URL, canonical metadata, feeds and embeds independent.
const preview = process.env.PRIVATE_ZEUS_ORIGIN;
if (preview && !['http://127.0.0.1:4651', 'http://127.0.0.1:4659'].includes(preview))
  throw new Error('Expected the local personal-site preview origin');
export const founderUrl = (preview || 'https://zeusdelacruz.com') + '/';
export const bookingUrl = founderUrl + 'book/';
export const contactZeus = founderUrl + 'contact/';
export const classesUrl = founderUrl + 'classes/';

const mediaUrls = Object.values(fieldVideos).flatMap((media) => [media.src, media.captions]);
for (const value of [...Object.values(embeds), ...Object.values(founder), ...mediaUrls, communityUrl]) {
  if (!value) continue;
  const url = new URL(value);
  if (url.protocol !== 'https:' || url.username || url.password)
    throw new Error('Expected a public HTTPS URL in the site experience config');
}

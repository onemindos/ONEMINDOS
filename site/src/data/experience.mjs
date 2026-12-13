// SPDX-License-Identifier: Apache-2.0
// Public content only. Add approved HTTPS URLs and rebuild to replace the
// corresponding placeholders. Do not add credentials, tokens or private links.
export const embeds = { subscribe: '', contact: '', 'book-a-call': '' };
export const founder = { photo: '', video: '', captions: '' };
export const communityUrl = ''; // https://community.onemindos.com when live
export const bookingUrl = ''; // https://zeusdelacruz.com/book when live
export const contactZeus = 'https://zeusdelacruz.com/contact/';

for (const value of [...Object.values(embeds), ...Object.values(founder), communityUrl, bookingUrl, contactZeus]) {
  if (!value) continue;
  const url = new URL(value);
  if (url.protocol !== 'https:' || url.username || url.password)
    throw new Error('Expected a public HTTPS URL in the site experience config');
}

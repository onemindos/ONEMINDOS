// SPDX-License-Identifier: Apache-2.0
import type { APIRoute } from 'astro';
import { getCollection } from 'astro:content';
import brand from '../brand.mjs';

const escape = (text: string) => text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
export const GET: APIRoute = async ({ site }) => {
  const posts = (await getCollection('docs', (entry) => entry.id.startsWith('blog/') && !entry.data.draft && !!entry.data.date)).sort(
    (a, b) => b.data.date!.getTime() - a.data.date!.getTime(),
  );
  const root = new URL(import.meta.env.BASE_URL, site);
  const items = posts.map(({ id, data }) => {
    const url = escape(new URL(id + '/', root).href);
    return `<item><title>${escape(data.title)}</title><link>${url}</link><guid>${url}</guid>
      <description>${escape(data.description ?? '')}</description><pubDate>${data.date!.toUTCString()}</pubDate></item>`;
  });
  return new Response(
    `<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>
    <title>${escape(brand.name)} Blog</title><link>${root}blog/</link><description>${escape(brand.tagline)}</description>
    ${items.join('')}</channel></rss>`,
    { headers: { 'Content-Type': 'application/rss+xml; charset=utf-8' } },
  );
};

// SPDX-License-Identifier: Apache-2.0
import type { APIRoute } from 'astro';

// Advertise the public sitemap without overriding crawler rules managed at the edge.
export const GET: APIRoute = ({ site }) =>
  new Response(`Sitemap: ${new URL(import.meta.env.BASE_URL + 'sitemap-index.xml', site)}\n`, {
    headers: { 'Content-Type': 'text/plain; charset=utf-8' },
  });

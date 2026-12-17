// SPDX-License-Identifier: Apache-2.0
// @ts-check
import { readFileSync, writeFileSync } from 'node:fs';
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';
import sitemap from '@astrojs/sitemap';
import { satteri } from '@astrojs/markdown-satteri';
import react from '@astrojs/react';
import tailwindcss from '@tailwindcss/vite';
// Share the website's product spelling with Starlight.
import brand, { productCopy } from './src/brand.mjs';
import { fieldRedirects } from './src/data/experience.mjs';

const REPO = 'https://github.com/onemindos/ONEMINDOS';
// Site root with one leading and one trailing slash, whether BASE_PATH is unset, '/x' or '/x/'.
const ROOT = `/${(process.env.BASE_PATH || '').replace(/^\/+|\/+$/g, '')}/`.replace(/\/\/+/g, '/');

const oldFieldPaths = new Set(Object.keys(fieldRedirects).map(slug => `${ROOT}fields/${slug}/`));

// Tab backgrounds can differ from the browser color scheme. Use the header
// mark on the ICO's dark surface without editing the shared brand-sync files.
const tabIcon = readFileSync(new URL('./src/assets/brand/onemind-mark-on-dark.svg', import.meta.url), 'utf8')
  .replace('<path', `<rect width="100%" height="100%" fill="${brand.themeColor}"/><path`);

export default defineConfig({
  site: process.env.SITE_URL || 'https://onemindos.com',
  base: process.env.BASE_PATH || undefined,
  // The content cache includes rendered Markdown. A naming change must
  // invalidate it even when none of the Markdown sources changed.
  cacheDir: './node_modules/.astro/' + encodeURIComponent(brand.name),
  trailingSlash: 'always',
  // The wallpaper endpoint reads shared UI patterns from ../ui.
  vite: { plugins: [tailwindcss()], server: { fs: { allow: ['..'] } } },
  // Resolve the public name in prose only, leaving code and paths untouched.
  markdown: {
    processor: satteri({ mdastPlugins: [{
      name: 'product-name',
      text(node) {
        if (node.value.includes('PRODUCT_NAME')) return { type: 'text', value: productCopy(node.value) };
      },
    }] }),
  },
  integrations: [
    {
      name: 'onemind-tab-icon',
      hooks: {
        'astro:build:done': ({ dir }) => writeFileSync(new URL('favicon.svg', dir), tabIcon),
        'astro:server:setup': ({ server }) => {
          server.middlewares.use((request, response, next) => {
            if (request.url?.split('?')[0] !== ROOT + 'favicon.svg') return next();
            response.setHeader('Content-Type', 'image/svg+xml');
            response.end(tabIcon);
          });
        },
      },
    },
    react(),
    {
      name: 'private-hub-demo',
      hooks: {
        'astro:config:setup': ({ injectRoute }) => {
          if (process.env.PRIVATE_HUB_DEMO === '1') {
            injectRoute({ pattern: '/demo', entrypoint: new URL('./src/demo/Hub.astro', import.meta.url) });
          }
        },
      },
    },
    sitemap({ filter: page => {
      const path = new URL(page).pathname;
      return path !== ROOT + 'demo/' && !oldFieldPaths.has(path);
    } }),
    starlight({
      title: brand.name,
      description: brand.description,
      logo: { light: './src/assets/brand/onemind-mark-color.svg', dark: './src/assets/brand/onemind-mark-on-dark.svg', alt: brand.logoAlt },
      social: [{ icon: 'github', label: 'GitHub', href: REPO }],
      editLink: { baseUrl: `${REPO}/edit/main/site/` },
      lastUpdated: false,
      customCss: ['@fontsource-variable/inter', '@fontsource-variable/jetbrains-mono', './src/styles/theme.css'],
      components: {
        Footer: './src/components/DocsFooter.astro',
        Header: './src/components/DocsHeader.astro',
        PageTitle: './src/components/PageTitle.astro',
        Head: './src/components/DocsHead.astro',
        MobileMenuFooter: './src/components/DocsLinks.astro',
        MobileMenuToggle: './src/components/DocsToggle.astro',
        ThemeProvider: './src/components/DarkTheme.astro',
      },
      sidebar: [
        {
          label: 'Start here',
          items: [
            { label: 'What works today', slug: 'docs' },
            { label: 'Install', slug: 'docs/getting-started/install' },
            { label: 'First steps', slug: 'docs/getting-started/first-steps' },
            { label: 'Try it on a Mac', slug: 'docs/getting-started/mac' },
          ],
        },
        {
          label: 'Concepts',
          items: [
            { label: 'Approvals and agents', slug: 'docs/concepts/approvals-and-agents' },
            { label: 'Apps and trust cards', slug: 'docs/concepts/apps-and-trust-cards' },
            { label: 'Updates and rollback', slug: 'docs/concepts/updates-and-rollback' },
            { label: 'Backups', slug: 'docs/concepts/backups' },
            { label: 'Fabric (many nodes)', slug: 'docs/concepts/fabric' },
            { label: 'Security', slug: 'docs/concepts/security' },
          ],
        },
        {
          label: 'Reference',
          items: [
            { label: 'Contract API', slug: 'docs/reference/contract-api' },
            { label: 'CLI', slug: 'docs/reference/cli' },
            { label: 'App manifest', slug: 'docs/reference/app-manifest' },
          ],
        },
        {
          label: 'More',
          collapsed: true,
          items: [
            { label: 'Apps catalog', link: '/apps/' },
            { label: 'Blog', link: '/blog/' },
            { label: 'Community', link: '/community/' },
          ],
        },
      ],
    }),
  ],
});

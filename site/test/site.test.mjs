// SPDX-License-Identifier: Apache-2.0
// Checks on the built site (run `npm run build` first): the marketing pages exist, and the numbers
// they show come from the repository (apps/, docs/learning/), so they cannot drift from it.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { hash } from 'node:crypto';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import path from 'node:path';
import { fieldColors } from '../src/data/field-colors.mjs';
import { change, sample } from '../src/demo/model.ts';
import { PRODUCT_NAME, TAGLINE } from '../src/brand.mjs';
import { isStable } from '../src/lib/stable.mjs';
import { embeds, communityUrl, PERSONAL_FIELD_LABEL, fieldVideos } from '../src/data/experience.mjs';

const site = path.resolve(import.meta.dirname, '..');
const dist = path.join(site, 'dist');
const page = (name) => readFileSync(path.join(dist, name, 'index.html'), 'utf8');
const count = (html, needle) => html.split(needle).length - 1;
const fieldNames = {
  defense: 'Defense',
  agriculture: 'Agriculture',
  homesteading: 'Homesteading',
  entrepreneurship: 'Entrepreneurship',
  'personal-performance': PERSONAL_FIELD_LABEL,
  'home-education': 'Home Education',
};
const fields = Object.keys(fieldNames);
const features = [
  'gateway',
  'onemap',
  'approvals',
  'desktop',
  'market',
  'backups',
  'fabric',
  'notifications',
  'phone',
  'ai',
  'activity',
  'updates',
];
const pages = [
  'hardware',
  'features',
  ...features.map((id) => 'features/' + id),
  'fields',
  ...fields.map((slug) => 'fields/' + slug),
  '',
  'os',
  'apps',
  'learn',
  'about',
  'downloads',
  'community',
  ...Object.keys(embeds),
];
const main = (route) => page(route).split('<main id="main"')[1].split('</main>')[0];
// The private workspace has no public navigation, share cards or canonical.
const demo = 'demo/index.html';
const htmlFiles = readdirSync(dist, { recursive: true }).filter((f) => f.endsWith('.html') && f !== demo);

test('the opt-in workspace stays out of public navigation, sitemaps, search and feeds', () => {
  for (const file of [...htmlFiles, 'rss.xml', 'sitemap-0.xml']) {
    assert.doesNotMatch(readFileSync(path.join(dist, file), 'utf8'), /(?:href="[^"]*|<loc>[^<]*|<link>[^<]*)\/demo\/?(?:["<#?])/, file);
  }
  const optedIn = process.env.PRIVATE_HUB_DEMO === '1';
  assert.equal(existsSync(path.join(dist, demo)), optedIn, 'use the same PRIVATE_HUB_DEMO flag for build and test');
  if (!optedIn) return;
  const html = page('demo');
  assert.match(html, /data-pagefind-ignore="all"/);
  assert.match(html, /name="robots" content="noindex, nofollow, noarchive"/);
  assert.match(html, /connect-src 'none'/);
  assert.match(html, /data-astro-prefetch="false"/);
  assert.doesNotMatch(html, /<(?:form|input|iframe)|(?:src|href)="(?:https?:)?\/\//);
  for (const text of ['Demo · Sample data', 'Reset', 'Enable JavaScript', 'Hub dock', 'Sample trust card']) {
    assert.ok(html.includes(text), text);
  }
});

test('sample decisions are independent, retryable after decline and lost on reset', () => {
  const session = sample();
  assert.deepEqual(session.status, { note: 'pending', ntfy: 'available' });
  assert.equal(change(session, 'ntfy', 'approved'), undefined);
  assert.equal(change(session, 'ntfy', 'pending').screen, 'approvals');
  assert.equal(change(session, 'ntfy', 'pending'), undefined);
  for (const item of ['note', 'ntfy']) {
    assert.equal(change(session, item, 'declined').screen, 'approvals');
    assert.equal(change(session, item, 'pending').screen, 'approvals');
    assert.equal(change(session, item, 'approved').screen, item === 'note' ? 'greenhouse' : 'ntfy');
    assert.equal(change(session, item, 'declined'), undefined);
  }
  assert.deepEqual(session.status, { note: 'approved', ntfy: 'approved' });
  assert.equal(session.history.length, sample().history.length + 7);
  assert.deepEqual(sample().status, { note: 'pending', ntfy: 'available' });
});

test('navigation, skip links and founder routes work without scripts', () => {
  for (const name of [...pages, 'docs', 'blog', 'apps/memos']) {
    const html = page(name);
    assert.equal(count(html, '<h1'), 1, name);
    assert.ok(html.includes('Skip to content'), name);
    const menu = html.split('aria-label="Main"')[1].split('</nav>')[0];
    for (const path of [
      'features/',
      'fields/',
      'hardware/',
      'hardware/#parts',
      'hardware/#carry',
      'blog/',
      'docs/',
      'downloads/',
      'docs/guides/troubleshooting/',
      'community/',
      'contact/',
      'classes/',
    ])
      assert.ok(menu.includes('/' + path), name + ' ' + path);
    assert.match(menu, /Blog<\/a>.*?Menu /s);
    assert.match(menu, /Zeus Delacruz ↗/);
    assert.ok(html.includes('class="site-end') && html.includes(TAGLINE), name);
    assert.doesNotMatch(html, /data-lookmenu|data-terrain|starlight-theme-select|\/scenes\/|\/film\//);
  }
});

test('the six home sections keep the hub, setup and progress routes within reach', () => {
  const body = main('');
  assert.equal(count(body, '<section '), 6);
  assert.equal(body.match(/<h1[^>]*>([^<]+)<\/h1>/)?.[1], TAGLINE);
  assert.match(body, /href="#hub"[^>]*>See the hub/);
  assert.match(body, /href="[^"]*\/hardware\/"[^>]*>Explore the DIY build/);
  for (const id of [
    'hub',
    'apps',
    'market',
    'approval',
    'fields',
    'install',
    'work',
    'works',
    'founder',
    'hands-on',
    'see',
    'box',
    'looks',
    'onemap',
    'machines',
    'global-risks',
    'impact',
    'growth',
    'why',
  ]) {
    assert.ok(body.includes('id="' + id + '"'), id);
  }
  for (const asset of [
    'home-in-use',
    'hub-dock-live',
    'hub-launcher',
    'hub-market',
    'demo-approvals',
    'grower',
    'demo-greenhouse',
  ])
    assert.ok(body.includes(asset), asset);
  assert.match(body, /developer install/i);
  assert.match(body, /Planned bundle/);
  assert.doesNotMatch(body, /<iframe|<form|href="[^"]*subscribe\//);
});

test('the local control comparison links the two severity horizons to the report and a practical guide', () => {
  const section = main('').split('id="global-risks"')[1].split('</section>')[0];
  assert.match(section, /potential severity.*likelihood or timing/);
  assert.match(section, /2028.*Two years.*#4.*Extreme weather.*2036.*Ten years.*#1.*Extreme weather/s);
  for (const link of ['https://www.weforum.org/publications/global-risks-report-2026/', 'https://www.regenvillages.com/', '/docs/guides/backups/'])
    assert.ok(section.includes(link), link);
});

test('the full approval exercise and status board live on the OS overview', () => {
  const html = main('os');
  assert.ok(html.includes('data-approval') && html.includes('data-approve') && html.includes('data-deny'));
  assert.ok(html.includes('Install ntfy') && html.includes('requested') && html.includes('Sample data'));
  assert.equal(count(html.split('id="works"')[1].split('</section>')[0], 'class="board-row"'), 15);
  assert.match(html, /No OS rollback/);
});

test('app and lesson counts come from the repository', () => {
  const appsDir = path.join(site, '..', 'apps');
  const apps = readdirSync(appsDir).filter(
    (d) => !d.startsWith('_') && existsSync(path.join(appsDir, d, 'onemind.app.yaml')),
  );
  assert.equal(count(page('apps'), 'class="card"'), apps.length);
  assert.ok(page('apps').includes(`${apps.length} in the catalog`));
  const lessons = readdirSync(path.join(site, '..', 'docs', 'learning')).filter((f) => /^\d{2}-.+\.md$/.test(f));
  assert.equal(count(page('learn').split('The track')[1].split('</ol>')[0], '<li'), lessons.length);
});

test('only a stable version qualifies even if a prerelease has a valid signature', () => {
  for (const version of ['0.1.0-alpha', '0.2.0-rc.1', 'nightly', '']) {
    assert.equal(isStable({ signed: true, version }), false);
  }
  assert.equal(isStable({ version: '1.0.0', prerelease: true }), false);
  assert.equal(isStable({ version: '1.0.0', draft: true }), false);
  assert.equal(isStable({ version: '1.0.0' }), true);
});

test('no download is offered while there is no signed stable release', () => {
  const releases = JSON.parse(readFileSync(path.join(site, 'src', 'data', 'releases.json'), 'utf8')).releases.filter(
    (r) => r.signed === true && isStable(r),
  );
  const html = page('downloads');
  if (releases.length === 0) {
    assert.match(html, /Coming <span[^>]*>soon/);
    assert.match(html, /href="[^"]*blog\/"[^>]*>Build updates/);
    assert.match(main(''), /Stable download coming soon/);
    assert.doesNotMatch(html, /\/releases|alpha|pre-release|SHA256SUMS/i);
  } else assert.ok(html.includes('/releases/download/'));
});

test('brand spelling, page metadata and social cards are consistent throughout the build', () => {
  assert.equal(PRODUCT_NAME, 'Onemind OS');
  assert.equal(TAGLINE, 'The Future is Sovereign');
  assert.ok(page('').includes('<title>' + TAGLINE + ' | ' + PRODUCT_NAME + '</title>'));
  for (const file of htmlFiles) {
    const html = readFileSync(path.join(dist, file), 'utf8');
    const text = html.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ');
    assert.doesNotMatch(text, /bring\s*your\s*cloud\s*home/i, file);
    assert.doesNotMatch(html.replaceAll(PRODUCT_NAME, ''), /\bOne\s*Mind\s*OS\b|\bOne\s+Mind\b|PRODUCT_NAME/, file);
    assert.ok(html.match(/<title>([^<]+)/)?.[1].includes(PRODUCT_NAME), file);
    if (html.includes('http-equiv="refresh"')) continue;
    assert.ok(html.includes('property="og:site_name" content="' + PRODUCT_NAME + '"'), file);
    for (const tag of ['og:image', 'twitter:image', 'twitter:title', 'twitter:description', 'og:description']) {
      assert.ok(html.includes('"' + tag + '"'), file + ' ' + tag);
    }
    assert.ok(html.includes('rel="canonical"'), file);
    assert.doesNotMatch(html.split('</head>')[0], /127\.0\.0\.1:/, file);
  }
  const rss = readFileSync(path.join(dist, 'rss.xml'), 'utf8');
  assert.ok(rss.includes(PRODUCT_NAME) && rss.includes(TAGLINE) && rss.includes('why-onemind/'));
  assert.ok(existsSync(path.join(dist, 'social.png')));
  const badgedCard = '52735d0e2cb581238a2a2c0bf8f6704a34dc05b0c2040d87dc23aa636dca4ebe';
  assert.notEqual(hash('sha256', readFileSync(path.join(dist, 'social.png'))), badgedCard, 'Retired social card with badge');
});

test('indexable pages have distinct metadata and all layouts use the site mark', () => {
  const svg = readFileSync(path.join(dist, 'favicon.svg'), 'utf8');
  const mark = readFileSync(path.join(site, 'src/assets/brand/onemind-mark-on-dark.svg'), 'utf8');
  const background = '<rect width="100%" height="100%" fill="#0b0b0b"/>';
  assert.ok(svg.includes(background));
  assert.equal(svg.replace(background, ''), mark);
  const seen = [new Set(), new Set(), new Set()];
  for (const file of htmlFiles) {
    const head = readFileSync(path.join(dist, file), 'utf8').split('</head>')[0];
    for (const icon of ['favicon.ico', 'favicon.svg', 'favicon-64.png', 'apple-touch-icon.png']) {
      assert.ok(head.includes('/' + icon + '"') && existsSync(path.join(dist, icon)), file + ' ' + icon);
    }
    if (file === '404.html' || head.includes('http-equiv="refresh"')) {
      assert.match(head, /name="robots" content="noindex"/, file);
      continue;
    }
    const values = [head.match(/<title>([^<]+)/), head.match(/name="description" content="([^"]+)/), head.match(/rel="canonical" href="([^"]+)/)];
    for (const [i, match] of values.entries()) {
      assert.ok(match?.[1] && !seen[i].has(match[1]), file + ' missing or duplicate metadata');
      seen[i].add(match[1]);
    }
  }
  const schema = (route) => JSON.parse(page(route).match(/<script type="application\/ld\+json">([^<]+)/)[1]);
  assert.equal(schema('')['@type'], 'WebSite');
  assert.equal(schema('').publisher.name, 'OneMind');
  const post = schema('blog/why-onemind');
  assert.equal(post['@type'], 'BlogPosting');
  assert.ok(page('blog/why-onemind').includes('datetime="' + post.datePublished + '"'));
  assert.ok(page('blog/why-onemind').includes(post.author.name));
  assert.ok(readFileSync(path.join(dist, 'robots.txt'), 'utf8').includes('sitemap-index.xml'));
});

test('personal preview mode only changes outbound founder navigation', () => {
  const story = page('');
  const founder = story.match(/href="([^"]+)"[^>]*>Zeus Delacruz ↗/)[1];
  assert.ok(['https://zeusdelacruz.com/', 'http://127.0.0.1:4651/', 'http://127.0.0.1:4659/'].includes(founder));
  for (const file of htmlFiles) {
    const html = readFileSync(path.join(dist, file), 'utf8');
    if (html.includes('http-equiv="refresh"')) continue;
    const menu = html.split('aria-label="Main"')[1].split('</nav>')[0];
    const compact = menu.split('class="compact')[1];
    assert.equal(compact.match(/<a [^>]*href="([^"]+)"/)?.[1], founder, file);
    assert.equal(count(menu, 'href="' + founder + '"'), 2, file);
  }
  for (const [route, target] of [
    ['learn', 'classes/'],
    ['book-a-call', 'book/'],
    ['contact', 'contact/'],
  ]) {
    assert.ok(main(route).includes('href="' + founder + target + '"'), route);
  }
  assert.equal(page('community').includes('Community forum coming soon'), !communityUrl);
  for (const [tool, url] of Object.entries(embeds)) {
    assert.equal(page(tool).includes('<iframe'), Boolean(url), tool);
    if (!url) assert.doesNotMatch(main(tool), /<form|<input/);
  }
});

test('hub and demo labels stay visible and illustrated scenes retain alt text', () => {
  for (const name of pages) {
    const html = page(name);
    for (const [figure] of html.matchAll(/<figure\b.*?<\/figure>/gs)) {
      if (figure.includes('demo-')) assert.ok(figure.includes('Spaces demo · sample data'), name);
      if (figure.includes('screens/hub-')) assert.ok(figure.includes('Hub screenshot'), name);
      if (/home-in-use|grower\.|to-class/.test(figure)) {
        assert.match(figure, /<img\b[^>]*\balt="[^"]+"/, name);
        assert.doesNotMatch(figure, /<figcaption\b[^>]*>\s*AI\s+illustration\s*<\/figcaption>/i, name);
        assert.doesNotMatch(figure, /<figcaption\b[^>]*>[\s·|–-]*<\/figcaption>/i, name);
      }
    }
  }
  for (const dir of ['film', 'scenes']) assert.equal(existsSync(path.join(dist, dir)), false);
});

test('DIY parts have matching markers, selectors and static explanations with visible source credit', () => {
  const html = main('hardware');
  for (const token of [
    'id="parts"',
    'id="carry"',
    'Framework Desktop DIY Edition',
    'Framework Computer Inc.',
    '© 2025',
    'https://creativecommons.org/licenses/by/4.0/',
    'https://github.com/FrameworkComputer/Framework-Desktop',
    'guides.frame.work',
    'frame.work/products/framework-desktop-handle',
    'shut down',
    'mains power',
    'Compatibility and parts are unconfirmed',
    'docs/getting-started/install/',
  ])
    assert.ok(html.includes(token), token);
  assert.equal(count(html, 'data-marker='), 6);
  assert.equal(count(html, 'data-part='), 6);
  for (const [i, name] of ['Case', 'Mainboard', 'Cooling', 'Power', 'Tiles', 'Handle'].entries()) {
    assert.ok(html.includes('href="#part-' + (i + 1) + '"'));
    assert.ok(html.includes('aria-controls="part-' + (i + 1) + '"'));
    assert.ok(html.includes('id="part-' + (i + 1) + '"') && html.includes(i + 1 + '. ' + name), name);
  }
});

test('the DIY links lead to AMD’s four-desktop example, separate from the proposed hub', () => {
  assert.match(main(''), /href="[^"]*\/hardware\/#cluster"/);
  const hardware = main('hardware');
  assert.ok(hardware.split('<section id="parts"')[0].includes('href="#cluster"'));
  const cluster = hardware.match(/<section id="cluster"[^>]*>(.*?)<\/section>/s)?.[1];
  assert.ok(cluster);
  const text = cluster.replace(/&nbsp;|\s+/g, ' ');
  for (const fact of [
    'AMD ran Kimi K2.5', 'trillion-parameter', 'four Framework Desktops', '375 GB', '128 GB',
    'Ryzen AI Max+ 395', 'llama.cpp RPC', 'Ubuntu 24.04.3 LTS', '5 Gbps Ethernet',
    `proposed ${PRODUCT_NAME} hub is a separate design for one desktop`,
  ]) assert.ok(text.includes(fact), fact);
  assert.ok(cluster.includes('href="https://www.amd.com/en/developer/resources/technical-articles/2026/how-to-run-a-one-trillion-parameter-llm-locally-an-amd.html"'));
  const image = cluster.match(/<img\b[^>]*>/)?.[0];
  assert.ok(image);
  assert.match(image, /src="[^"]*\/_astro\/four-desktops\.[^"]+\.webp"/);
  assert.match(image, /srcset="[^"]+ 400w,[^"]+ 640w,/);
  assert.match(image, /alt="[^"]*four desktop computers/i);
});

test('all fields have the approved labels, swappable heroes, statuses and cross-links', () => {
  assert.deepEqual(Object.keys(fieldColors), fields);
  const overview = main('fields');
  for (const [slug, name] of Object.entries(fieldNames)) {
    assert.ok(overview.includes('/fields/' + slug + '/') && overview.includes(name), slug);
    const html = page('fields/' + slug);
    assert.ok(html.includes('<title>' + name + ' | ' + PRODUCT_NAME + '</title>'), slug);
    const story = main('fields/' + slug);
    assert.equal(story.match(/<h1[^>]*>([^<]+)<\/h1>/)?.[1], name, slug);
    assert.match(story, /href="[^"]*\/fields\/"[^>]*>All fields<\/a>/, slug);
    assert.match(story, /href="[^"]*\/contact\/"[^>]*>Work with us<\/a>/, slug);
    assert.equal(story.includes('<video '), Boolean(fieldVideos[slug]?.src), slug);
    assert.equal([...story.matchAll(/<li data-state="(works|building|planned)"/g)].length, 3, slug);
    assert.ok(story.includes('Related resources'));
  }
  assert.match(page('fields/defense'), /installation block/);
  assert.match(
    page('fields/defense'),
    /data-state="planned"[^>]*><span[^>]*>Planned<\/span><h3[^>]*>Team positions from ATAK/,
  );
  assert.match(
    page('fields/agriculture'),
    /data-state="planned"[^>]*><span[^>]*>Planned<\/span><h3[^>]*>Greenhouse on OneMap/,
  );
  assert.ok(page('fields/home-education').includes('#approval'));
});

test('old field URLs redirect and no page links to a retired field', () => {
  const redirects = {
    security: 'defense',
    education: 'home-education',
    business: 'entrepreneurship',
    'personal-optimization': 'personal-performance',
  };
  const sitemap = path.join(dist, 'sitemap-0.xml');
  const urls = existsSync(sitemap) ? readFileSync(sitemap, 'utf8') : null;
  for (const [old, slug] of Object.entries(redirects)) {
    const redirect = page('fields/' + old);
    assert.ok(
      redirect.match(/http-equiv="refresh" content="0;url=([^"]+)"/)?.[1].endsWith('/fields/' + slug + '/'),
      old,
    );
    assert.match(redirect, /name="robots" content="noindex"/);
    if (urls) {
      assert.ok(urls.includes('/fields/' + slug + '/</loc>'), slug);
      assert.ok(!urls.includes('/fields/' + old + '/</loc>'), old);
    }
  }
  for (const file of readdirSync(dist, { recursive: true }).filter((f) => f.endsWith('.html'))) {
    assert.doesNotMatch(
      readFileSync(path.join(dist, file), 'utf8'),
      /href="[^"]*\/fields\/(security|education|business|personal-optimization|real-estate)\//,
      file,
    );
  }
  assert.ok(page('docs/concepts/security').includes('<title>Security'));
});

test('the field example stays available after reference material and forms', () => {
  for (const route of [
    'docs',
    'apps',
    'apps/memos',
    'blog',
    'about',
    'community',
    'learn',
    'downloads',
    ...Object.keys(embeds),
  ]) {
    const html = page(route);
    assert.ok(html.includes('Continue exploring'), route);
  }
});

test('all features have deep links, a screen or explanation, scoped status, and six field examples', () => {
  const index = main('features');
  const menu = page('').split('aria-label="Main"')[1].split('</nav>')[0];
  for (const id of features) {
    const href = '/features/' + id + '/';
    assert.ok(index.includes(href) && menu.includes('/features/'), id);
    const body = main('features/' + id);
    assert.match(body, /data-status="(works|building|planned)"/, id);
    assert.match(body, /data-screen=|class="explain\b/, id);
    for (const slug of fields) assert.ok(body.includes('/fields/' + slug + '/#example'), id + '/' + slug);
  }
  for (const slug of fields) {
    const body = page('fields/' + slug)
      .split('aria-label="Features in this example"')[1]
      .split('</nav>')[0];
    assert.ok(features.filter((id) => body.includes('/features/' + id + '/')).length >= 2, slug);
  }
  assert.match(page('features/onemap'), /positions from ATAK are planned/);
  assert.match(page('features/phone'), /no app store release/);
});

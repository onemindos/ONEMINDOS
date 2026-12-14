// SPDX-License-Identifier: Apache-2.0
// Checks on the built site (run `npm run build` first): the marketing pages exist, and the numbers
// they show come from the repository (apps/, docs/learning/), so they cannot drift from it.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import path from 'node:path';
import { fieldColors } from '../src/data/field-colors.mjs';
import { PRODUCT_NAME } from '../src/brand.mjs';
import { isStable } from '../src/lib/stable.mjs';
import { embeds, founder, bookingUrl, communityUrl, PERSONAL_FIELD_LABEL, fieldVideos } from '../src/data/experience.mjs';

const site = path.resolve(import.meta.dirname, '..');
const dist = path.join(site, 'dist');
const page = (name) => readFileSync(path.join(dist, name, 'index.html'), 'utf8');
const count = (html, needle) => html.split(needle).length - 1;
const fieldNames = {
  defense: 'Defense', agriculture: 'Agriculture', homesteading: 'Homesteading',
  entrepreneurship: 'Entrepreneurship', 'personal-performance': PERSONAL_FIELD_LABEL, 'home-education': 'Home Education',
};
const fields = Object.keys(fieldNames);
const features = ['gateway','onemap','approvals','desktop','market','backups','fabric','notifications','phone','ai','activity','updates'];
const pages = ['features', ...features.map(id => 'features/' + id), 'fields', ...fields.map(slug => 'fields/' + slug), '', 'os', 'apps', 'learn', 'about', 'downloads', 'community', ...Object.keys(embeds)];

test('every marketing page is built with one h1, the shared menu and a skip link', () => {
  for (const name of pages) {
    const html = page(name);
    assert.equal(count(html, '<h1'), 1, `${name || 'home'}: one h1`);
    assert.ok(html.includes('Skip to content'), `${name || 'home'}: skip link`);
    const menu = html.split('aria-label="Main"')[1].split('</nav>')[0];
    for (const slug of fields) assert.ok(menu.includes('/fields/' + slug + '/'), slug);
    for (const group of ['Product','Features','Fields','Resources','Connect']) assert.ok(menu.includes('>' + group + '</summary>'));
    assert.ok(html.includes('aria-label="Mobile"') && html.includes('aria-controls="drawer"'));
    assert.ok(!/lorem ipsum/i.test(html));
  }
});

test('the looks are the theme packs of the OS, each with its wallpaper file', () => {
  const packs = count(readFileSync(path.join(site, '..', 'ui', 'src', 'customize', 'packs.ts'), 'utf8'), "{ id: '");
  const html = page('');
  assert.ok(packs >= 2, 'packs found in ui/src/customize/packs.ts');
  assert.equal(count(html, 'class="look"'), packs, 'one tile per pack');
  assert.equal(count(html.split('class="lookmenu-list')[1].split('</div>')[0], 'data-look-set='), packs, 'one menu entry per pack');
  const files = new Set([...html.matchAll(/wallpapers\/([a-z]+-(?:dark|light)\.svg)/g)].map((m) => m[1]));
  assert.ok(files.size >= 2);
  for (const file of files) assert.ok(readFileSync(path.join(dist, 'wallpapers', file), 'utf8').startsWith('<svg'), file);
  // Every other page can change look too, and keeps working without the 3D terrain script.
  for (const name of pages) assert.ok(page(name).includes('data-lookmenu'), `${name || 'home'}: look menu`);
  assert.ok(html.includes('data-terrain'));
});

test('every chapter link on the home page points at a section', () => {
  const html = page('');
  const ids = [...html.split('data-chapters')[1].split('</nav>')[0].matchAll(/href="#([a-z]+)"/g)].map((m) => m[1]);
  assert.ok(ids.length >= 5);
  for (const id of ids) assert.ok(new RegExp(`<section[^>]*id="${id}"[^>]*data-chapter`).test(html), `#${id}`);
});

test('the home page carries the approval demo and the whole status board', () => {
  const html = page('');
  assert.ok(html.includes('data-approval') && html.includes('data-approve') && html.includes('data-deny'));
  // Complete without JavaScript: the waiting request and its first audit line are in the HTML.
  assert.ok(html.includes('Install ntfy') && html.includes('requested'));
  // The whole board is in the "What works today" chapter (the machines chapter repeats two of its rows).
  assert.equal(count(html.split('id="works"')[1].split('</section>')[0], 'class="board-row"'), 15);
  assert.ok(html.includes('developer install'), 'the rollback warning stays next to the install command');
});

test('app and lesson counts come from the repository', () => {
  const appsDir = path.join(site, '..', 'apps');
  const apps = readdirSync(appsDir).filter((d) => !d.startsWith('_') && existsSync(path.join(appsDir, d, 'onemind.app.yaml')));
  assert.equal(count(page('apps'), 'class="card"'), apps.length);
  assert.ok(page('').includes(`<b>${apps.length}</b>`));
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
  const releases = JSON.parse(readFileSync(path.join(site, 'src', 'data', 'releases.json'), 'utf8')).releases.filter((r) => r.signed === true && isStable(r));
  const html = page('downloads');
  if (releases.length === 0) {
    assert.match(html, /Coming <span[^>]*>soon/);
    assert.match(html, /href="[^"]*subscribe\/">Get notified/);
    assert.doesNotMatch(html, /\/releases|alpha|pre-release|SHA256SUMS/i);
  }
  else assert.ok(html.includes('/releases/download/'));
});

test('the home story distinguishes a developer build from the community vision without JavaScript', () => {
  const html = page('');
  const ids = ['box', 'approval', 'impact', 'founder', 'work', 'see', 'works', 'install'];
  let previous = -1;
  for (const id of ids) {
    const position = html.search(new RegExp(`<section[^>]*id="${id}"[^>]*data-chapter`));
    assert.ok(position > previous, id);
    previous = position;
  }
  assert.match(html, /Concept illustration/);
  assert.match(html, /Developer build/);
  assert.match(html, /<noscript>.*Homestead.*In development.*Village.*Long-term vision.*<\/noscript>/s);
  assert.match(html, /href="[^"]*docs\/concepts\/backups\/"/);
});

test('every built page uses the approved product name in copy and metadata', () => {
  for (const file of readdirSync(dist, { recursive: true }).filter(f => f.endsWith('.html'))) {
    const html = readFileSync(path.join(dist, file), 'utf8');
    assert.doesNotMatch(html.replaceAll(PRODUCT_NAME, ''), /\bOne\s*Mind\s*OS\b|\bOne\s+Mind\b|PRODUCT_NAME/, file);
    assert.ok(html.match(/<title>([^<]+)/)?.[1].includes(PRODUCT_NAME), file);
  }
});

test('founder media, community and Zoho handoffs follow the public config', () => {
  const story = page('').split('id="founder"')[1].split('<details class="tour"')[0];
  assert.match(story, /Zeus Delacruz/);
  assert.match(story, /href="https:\/\/zeusdelacruz.com"/);
  for (const [key, label] of [['photo', 'Founder photo'], ['video', 'Founder video']]) {
    assert.equal(story.includes(label), !founder[key]);
  }
  assert.equal(story.includes('Forum coming soon'), !communityUrl);
  assert.ok(story.includes(bookingUrl || 'book-a-call/'));
  for (const [tool, url] of Object.entries(embeds)) {
    const html = page(tool);
    assert.equal(html.includes('<iframe'), Boolean(url), tool);
    if (tool === 'book-a-call') {
      assert.equal(html.includes('Booking opens soon'), !url && !bookingUrl);
      assert.doesNotMatch(html, /\$\d+/);
      if (!url) assert.match(html, /Contact Zeus/);
    } else {
      assert.equal(html.includes('Signup opens soon'), !url);
    }
  }
  for (const name of pages) assert.match(page(name), /href="[^"]*#work"/);
});

test('the box, both sites and each field remain discoverable without scripts', () => {
  const home = page('');
  assert.ok(home.includes('scenes/box.webp'));
  for (const layer of ['Apps', 'AI', 'Approvals', 'Storage and backups']) assert.ok(home.includes('>' + layer + '</summary>'));
  for (const slug of fields) {
    const story = page('fields/' + slug);
    assert.ok(story.includes('https://zeusdelacruz.com') && story.includes('https://onemindos.com'));
    assert.ok(story.includes('scenes/' + slug + '.webp'));
    assert.ok(story.includes('/contact/') && story.includes('Related resources'));
  }
  assert.match(page('fields/defense'), /installation block/);
});

test('field names agree across the menu, home story, directory and individual pages', () => {
  const home = page('');
  const menu = home.split('aria-label="Main"')[1].split('</nav>')[0];
  const story = home.split('id="worlds"')[1].split('</section>')[0];
  const links = home.split('id="fields"')[1].split('</section>')[0];
  const directory = page('fields').split('aria-label="All fields"')[1].split('</nav>')[0];
  assert.equal(count(menu, 'data-scene='), fields.length);
  for (const [slug, name] of Object.entries(fieldNames)) {
    for (const nav of [menu, links, directory]) {
      const link = nav.split('/fields/' + slug + '/"')[1]?.split('</a>')[0];
      assert.ok(link?.includes('>' + name + '<'), slug);
    }
    assert.ok(story.includes('<b>' + name + '</b>'), slug);
    const html = page('fields/' + slug);
    assert.ok(html.includes('<title>' + name + ' | ' + PRODUCT_NAME + '</title>'), slug);
    assert.equal(html.match(/<h1[^>]*>([^<]+)<\/h1>/)?.[1], name, slug);
    const hero = html.split('<section class="hero')[1].split('</section>')[0];
    assert.ok(hero.includes('/scenes/' + slug + '.webp'), slug);
    const video = fieldVideos[slug];
    assert.equal(hero.includes('<video '), Boolean(video?.src), slug);
    if (video?.src) assert.ok(hero.includes(video.src), slug);
    else assert.ok(hero.includes('data-scene="' + slug + '"'), slug);
  }
});

test('old field URLs redirect and no page links to a retired field', () => {
  const redirects = {
    security: 'defense', education: 'home-education', business: 'entrepreneurship',
    'personal-optimization': 'personal-performance',
  };
  const sitemap = path.join(dist, 'sitemap-0.xml');
  const urls = existsSync(sitemap) ? readFileSync(sitemap, 'utf8') : null;
  for (const [old, slug] of Object.entries(redirects)) {
    const redirect = page('fields/' + old);
    assert.ok(redirect.match(/http-equiv="refresh" content="0;url=([^"]+)"/)?.[1].endsWith('/fields/' + slug + '/'), old);
    assert.match(redirect, /name="robots" content="noindex"/);
    if (urls) {
      assert.ok(urls.includes('/fields/' + slug + '/</loc>'), slug);
      assert.ok(!urls.includes('/fields/' + old + '/</loc>'), old);
    }
  }
  for (const file of readdirSync(dist, { recursive: true }).filter(f => f.endsWith('.html'))) {
    assert.doesNotMatch(readFileSync(path.join(dist, file), 'utf8'), /href="[^"]*\/fields\/(security|education|business|personal-optimization|real-estate)\//, file);
  }
  assert.ok(page('docs/concepts/security').includes('<title>Security'));
});

test('the shared wordmarks carry the product name and the footer identifies the company', () => {
  for (const name of pages) {
    const html = page(name);
    const wordmarks = [...html.matchAll(/<a class="brand"[^>]*>(.*?)<\/a>/gs)];
    assert.deepEqual(wordmarks.map(m => m[1].replace(/<[^>]+>/g, '').trim()), [PRODUCT_NAME, PRODUCT_NAME], name);
    assert.match(html, /<strong>OneMind<\/strong><span>Company<\/span>/);
    assert.doesNotMatch(html, /Talk to OneMind\b/);
  }
  assert.ok(page('contact').includes('Talk to ' + PRODUCT_NAME));
});

test('each field has a round trip to the overview and a contact action', () => {
  const overview = page('fields').split('<main id="main">')[1].split('</main>')[0];
  for (const slug of fields) {
    assert.ok(overview.includes('/fields/' + slug + '/'), slug);
    assert.ok(overview.includes('/scenes/' + slug + '.webp'), slug);
    const story = page('fields/' + slug).split('<main id="main">')[1].split('</main>')[0];
    assert.match(story, /href="[^"]*\/fields\/"[^>]*>All fields<\/a>/, slug);
    assert.match(story, /href="[^"]*\/contact\/"[^>]*>Work with us<\/a>/, slug);
  }
});

test('one palette drives six field previews and their status-labelled examples', () => {
  const home = page('');
  assert.deepEqual(Object.keys(fieldColors), fields);
  for (const slug of fields) {
    const variable = '--field-' + slug;
    assert.ok(home.includes('--light-' + slug + ':' + fieldColors[slug].partner));
    for (const color of [fieldColors[slug].light,fieldColors[slug].dark]) assert.ok(home.includes(variable + ':' + color));
    for (const route of ['', 'fields', 'fields/' + slug]) {
      const main = page(route).split('<main id="main">')[1].split('</main>')[0];
      assert.ok(main.includes('var(' + variable + ')'), route + '/' + slug);
    }
    const story = page('fields/' + slug);
    assert.equal([...story.matchAll(/<li data-state="(works|building|planned)"/g)].length, 3, slug);
    assert.ok(story.includes('class="signal ') && story.includes('class="cutaway '), slug);
    assert.ok(existsSync(path.join(dist, 'scenes', slug + '.webp')));
  }
  assert.match(page('fields/defense'), /data-state="planned"[^>]*><span[^>]*>Planned<\/span><h3[^>]*>Team positions from ATAK/);
  assert.match(page('fields/agriculture'), /data-state="planned"[^>]*><span[^>]*>Planned<\/span><h3[^>]*>Greenhouse on OneMap/);
  assert.ok(page('fields/home-education').includes('#approval'));
});

test('the field example stays available after reference material and forms', () => {
  for (const route of ['docs', 'apps', 'apps/memos', 'blog', 'about', 'community', 'learn', 'os', 'downloads', ...Object.keys(embeds)]) {
    const html = page(route);
    assert.ok(html.includes('Continue exploring') && html.includes('class="signal '), route);
  }
});

test('all features have deep links, a visual, scoped status, and six field examples', () => {
  const index = page('features').split('<main id="main">')[1].split('</main>')[0];
  const menu = page('').split('aria-label="Main"')[1].split('</nav>')[0];
  for (const id of features) {
    const href = '/features/' + id + '/';
    assert.ok(index.includes(href) && menu.includes(href), id);
    const body = page('features/' + id).split('<main id="main">')[1].split('</main>')[0];
    assert.match(body, /data-status="(works|building|planned)"/, id);
    assert.match(body, /Design preview with demo data|class="signal /, id);
    for (const slug of fields) assert.ok(body.includes('/fields/' + slug + '/#example'), id + '/' + slug);
  }
  for (const slug of fields) {
    const body = page('fields/' + slug).split('aria-label="Features in this example"')[1].split('</nav>')[0];
    assert.ok(features.filter(id => body.includes('/features/' + id + '/')).length >= 2, slug);
  }
  assert.match(page('features/onemap'), /positions from ATAK are planned/);
  assert.match(page('features/phone'), /no app store release/);
});

test('the film has a static story, honest labels, local cuts and an escape to the controls', () => {
  const html = page('');
  const cinema = html.split('id="storyboard"')[1].split('id="hands-on"')[0];
  const chapters = [...cinema.matchAll(/<section class="reel" id="([a-z]+)"[^>]*>([\s\S]*?)<\/section>/g)];
  assert.deepEqual(chapters.map(([,id]) => id), [
    'scattered', 'box', 'windows', 'memory', 'decision', 'gate', 'place', 'worlds', 'mesh', 'together',
  ]);
  for (const [,id,scene] of chapters) {
    assert.match(scene, /<h2>[^<]+<\/h2>/, id);
    assert.match(scene, /class="readiness">[^<]+<\/p>/, id);
    assert.match(scene, /class="shot-link" href=/, id);
  }
  for (const asset of ['poster.webp','preview.mp4','onemind.mp4','onemind.webm','desktop.webp','notes.webp','files.webp']) {
    assert.ok(existsSync(path.join(dist,'film',asset)), asset);
    assert.ok(html.includes('film/' + asset), asset);
  }
  assert.match(cinema, /ATAK tracks planned/);
  assert.match(cinema, /Village planned/);
  assert.match(html, /href="#hands-on"/);
  assert.match(html, /<video [^>]*muted [^>]*preload="none"[^>]*data-teaser=/);
  assert.match(html, /<dialog id="trailer"/);
});

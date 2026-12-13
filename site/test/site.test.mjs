// SPDX-License-Identifier: Apache-2.0
// Checks on the built site (run `npm run build` first): the marketing pages exist, and the numbers
// they show come from the repository (apps/, docs/learning/), so they cannot drift from it.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import path from 'node:path';

const site = path.resolve(import.meta.dirname, '..');
const dist = path.join(site, 'dist');
const page = (name) => readFileSync(path.join(dist, name, 'index.html'), 'utf8');
const count = (html, needle) => html.split(needle).length - 1;
const pages = ['', 'os', 'apps', 'learn', 'about', 'downloads', 'community'];

test('every marketing page is built with one h1, the shared menu and a skip link', () => {
  for (const name of pages) {
    const html = page(name);
    assert.equal(count(html, '<h1'), 1, `${name || 'home'}: one h1`);
    assert.ok(html.includes('Skip to content'), `${name || 'home'}: skip link`);
    assert.equal(count(html.split('aria-label="Mobile"')[1].split('</nav>')[0], '<a '), 10, `${name || 'home'}: mobile menu links`);
    assert.ok(!/lorem ipsum/i.test(html));
  }
});

test('the looks are the theme packs of the OS, each with its wallpaper file', () => {
  const packs = count(readFileSync(path.join(site, '..', 'ui', 'src', 'customize', 'packs.ts'), 'utf8'), "{ id: '");
  const html = page('');
  assert.ok(packs >= 2, 'packs found in ui/src/customize/packs.ts');
  assert.equal(count(html, 'class="look"'), packs, 'one tile per pack');
  assert.equal(count(html.split('class="lookmenu-list"')[1].split('</div>')[0], 'data-look-set='), packs, 'one menu entry per pack');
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

test('no download is offered while there is no signed stable release', () => {
  const releases = JSON.parse(readFileSync(path.join(site, 'src', 'data', 'releases.json'), 'utf8')).releases.filter((r) => r.signed === true);
  const html = page('downloads');
  if (releases.length === 0) assert.ok(html.includes('No stable release yet') && !html.includes('/releases/download/'));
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

test('founder media and Zoho handoffs remain explicit drafts until configured', () => {
  const story = page('').split('id="founder"')[1].split('<details class="tour"')[0];
  assert.match(story, /Zeus Delacruz/);
  assert.match(story, /href="https:\/\/zeusdelacruz.com"/);
  for (const label of ['Founder photo', 'Founder video', 'Join the list', 'Book a call']) {
    assert.ok(story.includes(label));
  }
  assert.ok(count(story, '[DRAFT: Zeus to confirm]') >= 4);
  assert.doesNotMatch(story, /<(img|video|iframe|form|input)\b/);
  assert.match(story, /href="[^"]*community\/"/);
  for (const name of pages) assert.match(page(name), /href="[^"]*#work"/);
});

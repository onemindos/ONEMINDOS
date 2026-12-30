// SPDX-License-Identifier: Apache-2.0
// Optional offline production tool. See STORYBOARD.md. Run from the repo root.
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { PRODUCT_NAME } from '../src/brand.mjs';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');
const sharp = require('sharp');
const origin = new URL(process.argv[2] ?? 'http://localhost:4321/');
if (!['localhost', '127.0.0.1'].includes(origin.hostname) || origin.protocol !== 'http:') {
  throw new Error('Point the camera at the local production preview.');
}

const titles = `
  .site-header { visibility:hidden }
  .narration,.cue,.track,.v-box figcaption,.shot-link { display:none!important }
  .v-box .cutaway { max-width:95% }
  .lines h2 { margin-bottom:1.5rem }
  .readiness { font-size:1.4rem;font-weight:600 }
  .intertitle { font-size:9rem }
  .phase { font-size:1.2rem }
  .world b { font-size:1.18rem }
  .pin:after {
    content:"${PRODUCT_NAME}     /     Concept film"; position:absolute; left:6.5%; bottom:4.3%;
    color:#fff9; font-size:15px; font-weight:500
  }`;
const preview = `
  .pin:after,.intertitle,.lines { display:none!important }
  .composition.wrap { display:flex; justify-content:center }
  .visual { width:72%; max-width:740px }
  .v-box .cutaway { max-width:715px }
  .v-box .orbit { top:-5% }`;

async function capture(browser, teaser) {
  const page = await browser.newPage({ viewport:{ width:1280, height:784 }, reducedMotion:'no-preference' });
  await page.goto(origin.href);
  await page.evaluate(async () => {
    await document.fonts.ready;
    for (const img of document.querySelectorAll('.cinema img')) img.loading = 'eager';
  });
  await page.waitForFunction(() => [...document.querySelectorAll('.cinema img')].every(i => i.naturalWidth));
  await page.addStyleTag({ content: titles + (teaser ? preview : '') });
  const camera = await page.context().newCDPSession(page);
  const shots = teaser ? ['box','windows','place','mesh','box'] : await page.locator('.reel').evaluateAll(ls => ls.map(e => e.id));
  const count = teaser ? 42 : 100;
  const dir = mkdtempSync(join(tmpdir(), 'film-'));
  const output = 'site/public/film/';
  let frame = 0;
  try {
    for (const id of shots) {
      const [top, travel] = await page.evaluate(id => {
        const rect = document.getElementById(id).getBoundingClientRect();
        return [rect.top + scrollY - 64, rect.height - 720];
      }, id);
      for (let j = 0; j < count; j++) {
        const t = j / (count - 1);
        // Give the result a slower final beat. Close on the initial pose in the loop.
        const cut = t < .34 ? t : t < .86 ? .34 + 1.12 * (t - .34) : .9224 + .45 * (t - .86);
        const loop = id === 'box' && frame > 100 ? .99 - .73 * t : .26 + .73 * t;
        const y = await page.evaluate(async top => {
          scrollTo({top, behavior:'instant'});
          await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done())));
          return scrollY;
        }, top + travel * (teaser ? loop : cut));
        if (!j) {
          if (id === 'box') await page.waitForSelector('.v-box canvas[data-ready]');
          await page.waitForTimeout(145);
        }
        const {data} = await camera.send('Page.captureScreenshot', {
          format:'jpeg', quality:94, fromSurface:true, captureBeyondViewport:false,
          clip:{ x:0, y:y+64, width:1280, height:720, scale:1 }
        });
        const jpg = Buffer.from(data,'base64');
        if (teaser && frame === 29) await sharp(jpg).resize(970,720).webp({quality:88}).toFile(output+'poster.webp');
        writeFileSync(join(dir, String(frame++).padStart(4,'0')+'.jpg'), jpg);
      }
    }
    const common = ['-v','error','-y','-framerate','20','-i',join(dir,'%04d.jpg'),'-an','-pix_fmt','yuv420p'];
    const crop = teaser ? ['-vf','crop=970:720,scale=810:600'] : [];
    execFileSync('ffmpeg', [...common,...crop,'-c:v','libx264','-preset','fast','-crf','23','-movflags','+faststart',
      output+(teaser ? 'preview.mp4' : 'onemind.mp4')]);
    if (!teaser) execFileSync('ffmpeg', [...common,'-c:v','libvpx-vp9','-deadline','good','-speed','5',
      '-row-mt','1','-threads','6','-crf','32','-b:v','0',output+'onemind.webm']);
  } finally {
    await page.close();
    rmSync(dir, {recursive:true, force:true});
  }
}

const browser = await chromium.launch({args:['--enable-unsafe-swiftshader','--disable-background-timer-throttling']});
try {
  await capture(browser, false);
  await capture(browser, true);
} finally {
  await browser.close();
}

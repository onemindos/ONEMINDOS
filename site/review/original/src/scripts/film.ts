// SPDX-License-Identifier: Apache-2.0
// One clock for camera, practical lights, UI panels and chapter headings.
// A static frame is the default. No scroll interception on touch or keyboard.
const motion = matchMedia('(prefers-reduced-motion:no-preference)');
const preview = document.querySelector<HTMLVideoElement>('[data-teaser]')!;
const pause = document.querySelector<HTMLButtonElement>('[data-pause]')!;
const dialog = document.querySelector<HTMLDialogElement>('#trailer')!;
const movie = dialog.querySelector('video')!;
const play = document.querySelector<HTMLAnchorElement>('[data-play]')!;
const reels = [...document.querySelectorAll<HTMLElement>('.reel')];
const saver = (navigator as { connection?: { saveData?: boolean } }).connection?.saveData;
// Five equal beats. The complete status and text equivalents are in the storyboard.
const captions = ['Concept model','Desktop · Works today','ATAK tracks · Planned','Fabric · Being built','Concept model'];
const label = document.querySelector<HTMLElement>('.preview-label')!;
preview.addEventListener('timeupdate', () => {
  const beat = Math.floor(preview.currentTime / preview.duration * captions.length);
  const caption = captions[beat] ?? captions[0];
  if (label.textContent !== caption) label.textContent = caption;
});
let visible = false, stopped = false, started = false;
function syncVideo() {
  if (!motion.matches || !visible || stopped || dialog.open || document.hidden || saver) {
    preview.pause();
    pause.hidden = !motion.matches || !started;
    if (!motion.matches) label.textContent = captions[0];
    return;
  }
  if (!started) {
    preview.src = preview.dataset.teaser!;
    started = true;
  }
  preview.muted = true;
  preview.play().then(() => { pause.hidden = false; }).catch(() => {});
}
new IntersectionObserver(([entry]) => {
  visible = entry.isIntersecting;
  syncVideo();
}).observe(preview);
pause.onclick = () => {
  stopped = !stopped;
  pause.textContent = stopped ? 'Resume preview' : 'Pause preview';
  syncVideo();
};
play.onclick = event => {
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  dialog.showModal();
  syncVideo();
  movie.play().catch(() => {});
};
dialog.querySelector<HTMLButtonElement>('[data-close]')!.onclick = () => dialog.close();
dialog.querySelector<HTMLAnchorElement>('[data-read]')!.onclick = () => dialog.close();
dialog.onclose = () => { movie.pause(); syncVideo(); };
document.addEventListener('visibilitychange',syncVideo);

const clamp = (x:number) => Math.max(0,Math.min(1,x));
const smooth = (x:number) => clamp(x)**2 * (3-2*clamp(x));
let queued = false;
function render() {
  queued = false;
  if (!motion.matches) return;
  const view = innerHeight;
  const positions = reels.map(reel => reel.getBoundingClientRect());
  for (const [i, rect] of positions.entries()) {
    if (rect.top>view || rect.bottom<0) continue;
    const reel = reels[i];
    const pinHeight = reel.firstElementChild!.clientHeight;
    const p = clamp((64-rect.top) / Math.max(1,rect.height-Math.min(view-64,pinHeight)));
    const t = smooth((p-.12)/.12);
    const variables = { p, t, card:1-smooth((p-.02)/.12), a:smooth((p-.2)/.35),
      b:smooth((p-.39)/.28), c:smooth((p-.61)/.21), d:smooth((p-.77)/.2) };
    for (const [key,val] of Object.entries(variables)) reel.style.setProperty('--'+key,String(val));
  }
}
function queue() {
  if (!queued && motion.matches) { queued = true; requestAnimationFrame(render); }
}
let smoothScroll: import('lenis').default | undefined;
const desktop = matchMedia('(pointer:fine) and (min-width: 1024px)');
async function configure() {
  document.documentElement.classList.toggle('screening',motion.matches);
  if (!motion.matches) {
    reels.forEach(reel => {
      for (const key of ['p','t','card','a','b','c','d']) reel.style.removeProperty('--'+key);
    });
  }
  queue();
  if (!motion.matches || !desktop.matches) {
    smoothScroll?.destroy();
    smoothScroll = undefined;
    return;
  }
  const { default:Lenis } = await import('lenis');
  if (motion.matches && desktop.matches && !smoothScroll) {
    smoothScroll = new Lenis({ autoRaf:true, lerp:.16, allowNestedScroll:true,
      prevent: node => !!node.closest('.flyout,dialog,[data-lenis-prevent]') });
  }
}
// A short screen or an expanded cutaway can be taller than the viewport.
// Pin its lower edge only after the reader has passed the top.
const sizes = new ResizeObserver(entries => {
  for (const {target} of entries) {
    const pin = target as HTMLElement;
    pin.style.setProperty('--shot-height', pin.offsetHeight+'px');
  }
  queue();
});
for (const reel of reels) sizes.observe(reel.firstElementChild!);
window.addEventListener('scroll',queue,{passive:true});
window.addEventListener('resize',queue);
motion.addEventListener('change',() => { syncVideo(); void configure(); });
desktop.addEventListener('change',configure);
void configure();

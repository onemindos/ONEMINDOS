// SPDX-License-Identifier: Apache-2.0
// Report a problem: a picture of the dashboard view, drawn by the browser itself from a cleaned copy of the page.
// It is never the box's screen and never a screen-capture permission: the page is cloned, cleaned, put in an SVG
// <foreignObject> and drawn on a canvas, then saved as a small JPEG.
//
// Cleaning happens on the copy, before anything is drawn, because the hub cannot read text in an image:
// - every form field is emptied (inputs, text boxes, lists, editable text) and password fields are left blank;
// - every text node and every kept attribute is passed through redactText, so a join code, token or key shown on
//   the page is drawn as [redacted];
// - scripts, frames, video, audio, embedded objects and the report dialog itself are removed; pictures from a URL
//   are replaced by an empty box (a URL can carry a key, and an outside picture would taint the canvas);
// - elements marked [data-report-private] are blanked whole.
import { redactText } from './redact';

export const MAX_SCREENSHOT_CHARS = 190_000; // the hub takes 200 000; the whole request must stay under 256 KiB
const XHTML = 'http://www.w3.org/1999/xhtml';
const DROP = 'script, noscript, iframe, frame, object, embed, video, audio, template, [data-report-ui]';
const KEEP_ATTRS = new Set(['class', 'style', 'id', 'role', 'dir', 'lang', 'width', 'height', 'colspan', 'rowspan', 'hidden', 'open', 'type']);

function cleanAttributes(el: Element): void {
  for (const a of Array.from(el.attributes)) {
    const keep = KEEP_ATTRS.has(a.name) || a.name.startsWith('aria-') || a.name.startsWith('data-');
    if (!keep || /^on/i.test(a.name)) { el.removeAttribute(a.name); continue; }
    const v = redactText(a.value);
    if (v !== a.value) el.setAttribute(a.name, v);
  }
}

/** A cleaned copy of `root` (see the header); exported for the tests. */
export function cleanClone(root: Element): Element {
  const copy = root.cloneNode(true) as Element;
  copy.querySelectorAll('[data-report-ui]').forEach((n) => (n.closest('.om-dialog-backdrop') ?? n).remove());
  copy.querySelectorAll(DROP).forEach((n) => n.remove());
  copy.querySelectorAll('[data-report-private]').forEach((n) => { n.textContent = ''; n.setAttribute('style', `${n.getAttribute('style') ?? ''};background:#888`); });
  copy.querySelectorAll('input').forEach((n) => { n.removeAttribute('value'); n.removeAttribute('checked'); n.removeAttribute('placeholder'); });
  copy.querySelectorAll('textarea').forEach((n) => { n.textContent = ''; n.removeAttribute('placeholder'); });
  copy.querySelectorAll('option').forEach((n) => { n.textContent = ''; n.removeAttribute('selected'); n.removeAttribute('value'); });
  copy.querySelectorAll('[contenteditable]').forEach((n) => { n.textContent = ''; });
  copy.querySelectorAll('img, picture, source, image').forEach((n) => {
    const box = root.ownerDocument.createElement('span');
    box.setAttribute('style', `display:inline-block;width:${(n as HTMLElement).getAttribute('width') ?? 24}px;height:${(n as HTMLElement).getAttribute('height') ?? 24}px;background:rgba(127,127,127,.35)`);
    n.replaceWith(box);
  });
  // Canvases (maps, charts) do not survive a clone; drop them rather than guess at their pixels.
  copy.querySelectorAll('canvas').forEach((n) => n.replaceWith(root.ownerDocument.createElement('span')));
  const walk = root.ownerDocument.createTreeWalker(copy, NodeFilter.SHOW_TEXT);
  for (let t = walk.nextNode(); t; t = walk.nextNode()) {
    const v = t.nodeValue ?? '';
    const r = redactText(v);
    if (r !== v) t.nodeValue = r;
  }
  [copy, ...Array.from(copy.querySelectorAll('*'))].forEach(cleanAttributes);
  return copy;
}

/** The page's own stylesheets as text (same-origin only; a sheet the browser will not read is left out). */
function styles(doc: Document): string {
  const out: string[] = [];
  for (const sheet of Array.from(doc.styleSheets)) {
    try {
      out.push(Array.from(sheet.cssRules).map((r) => r.cssText).join('\n'));
    } catch {
      /* a cross-origin sheet: skip */
    }
  }
  // url(...) in CSS cannot load inside an SVG picture and could carry a key: drop them.
  return out.join('\n').replace(/url\([^)]*\)/g, 'none');
}

/** The cleaned page as SVG markup the size of the window; exported for the tests. */
export function viewSvg(doc: Document = document, width = doc.defaultView?.innerWidth ?? 1280, height = doc.defaultView?.innerHeight ?? 800): string {
  const html = doc.createElementNS(XHTML, 'html');
  for (const a of Array.from(doc.documentElement.attributes)) if (a.name !== 'xmlns') html.setAttribute(a.name, a.value);
  cleanAttributes(html);
  const style = doc.createElementNS(XHTML, 'style');
  style.textContent = styles(doc);
  html.appendChild(style);
  html.appendChild(cleanClone(doc.body));
  html.setAttribute('style', `${html.getAttribute('style') ?? ''};width:${width}px;height:${height}px;overflow:hidden`);
  const xml = new XMLSerializer().serializeToString(html);
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}"><foreignObject x="0" y="0" width="100%" height="100%">${xml}</foreignObject></svg>`;
}

function load(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const timer = setTimeout(() => reject(new Error('the picture took too long to draw')), 3000);
    img.onload = () => { clearTimeout(timer); resolve(img); };
    img.onerror = () => { clearTimeout(timer); reject(new Error('the picture could not be drawn')); };
    img.src = src;
  });
}

/** A JPEG data: URL of the dashboard view, at most MAX_SCREENSHOT_CHARS long, or null when the browser cannot draw it. */
export async function captureView(doc: Document = document): Promise<string | null> {
  try {
    const width = doc.defaultView?.innerWidth ?? 1280;
    const height = doc.defaultView?.innerHeight ?? 800;
    const svg = viewSvg(doc, width, height);
    const img = await load(`data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`);
    for (const [scale, quality] of [[0.75, 0.7], [0.6, 0.6], [0.5, 0.5], [0.4, 0.4], [0.3, 0.35]] as const) {
      const canvas = doc.createElement('canvas');
      canvas.width = Math.max(1, Math.round(width * scale));
      canvas.height = Math.max(1, Math.round(height * scale));
      const ctx = canvas.getContext('2d');
      if (!ctx) return null;
      ctx.fillStyle = '#fff';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      const url = canvas.toDataURL('image/jpeg', quality);
      if (url.startsWith('data:image/jpeg;base64,') && url.length <= MAX_SCREENSHOT_CHARS) return url;
    }
    return null;
  } catch {
    return null;
  }
}

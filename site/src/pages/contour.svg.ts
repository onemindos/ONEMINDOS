// SPDX-License-Identifier: Apache-2.0
// The hero background: OneMind's own Contour wallpaper (ui/src/customize/wallpapers.ts,
// consoleContour), drawn once at build time as a transparent SVG in the wallpaper's dark colours.
import type { APIRoute } from 'astro';

const LINE = '#1f262a';
const HOT = '#681d22';
const r1 = (n: number) => Math.round(n * 10) / 10;

function ringSet(cx: number, cy: number, n: number, seed: number): string {
  let out = '';
  for (let i = 0; i < n; i++) {
    const base = 30 + i * 30;
    let d = '';
    for (let k = 0; k <= 96; k++) {
      const a = (k / 96) * Math.PI * 2;
      const rr = base * (1 + 0.09 * Math.sin(3 * a + i * 0.35 + seed) + 0.05 * Math.sin(5 * a - i * 0.22) + 0.03 * Math.cos(7 * a + seed));
      d += `${k ? 'L' : 'M'}${r1(cx + Math.cos(a) * rr * 1.25)} ${r1(cy + Math.sin(a) * rr)}`;
    }
    const hot = i % 7 === 4;
    out += `<path d="${d}Z" fill="none" stroke="${hot ? HOT : LINE}" stroke-width="${hot ? 1.3 : 1}"/>`;
  }
  return out;
}

export const GET: APIRoute = () =>
  new Response(
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">${ringSet(1010, 360, 26, 0.4)}${ringSet(260, 860, 16, 2.1)}</svg>`,
    { headers: { 'Content-Type': 'image/svg+xml' } },
  );

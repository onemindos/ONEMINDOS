// SPDX-License-Identifier: Apache-2.0
// The OS's own wallpapers as static SVG files, one per wallpaper and theme a look pack uses.
// They come straight from the generator in ui/src/customize/wallpapers.ts (see src/lib/looks.ts).
import type { APIRoute } from 'astro';
import { wallpaperFiles, wallpaperSvg } from '../../lib/looks';

export function getStaticPaths() {
  return wallpaperFiles.map((w) => ({ params: { name: w.file.replace(/\.svg$/, '') }, props: w }));
}

export const GET: APIRoute = ({ props }) =>
  new Response(wallpaperSvg(props.wallpaper, props.theme), { headers: { 'Content-Type': 'image/svg+xml; charset=utf-8' } });

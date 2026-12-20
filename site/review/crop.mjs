// SPDX-License-Identifier: Apache-2.0
// Keep the original single-viewport interface and share all browser checks.
const [input, file, height = '1500'] = process.argv.slice(2);
if (!input || !file) throw new Error('Usage: node review/crop.mjs <url> <out.png> [height]');
const url = new URL(input);
if (url.username || url.password || url.search) throw new Error('Use a URL without credentials or a query.');
process.argv.splice(2, process.argv.length, url.origin, file, url.pathname + url.hash, '--file', '--height=' + height);
await import('./shot.mjs');

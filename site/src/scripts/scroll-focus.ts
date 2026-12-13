// SPDX-License-Identifier: Apache-2.0
// Only scrollable code blocks, tables and diagrams need an extra tab stop.
// Recheck when a disclosure opens, fonts load or the viewport changes.
const regions = document.querySelectorAll<HTMLElement>('main :is(pre, .fabric-map, .table, table):not([tabindex])');
function syncTabStop(region: HTMLElement) {
  const overflow = getComputedStyle(region).overflowX;
  if (region.scrollWidth > region.clientWidth && (overflow === 'auto' || overflow === 'scroll')) {
    region.tabIndex = 0;
  } else {
    region.removeAttribute('tabindex');
  }
}
const observer = new ResizeObserver(entries => {
  for (const entry of entries) syncTabStop(entry.target as HTMLElement);
});
for (const region of regions) observer.observe(region);
document.fonts.ready.then(() => regions.forEach(syncTabStop));

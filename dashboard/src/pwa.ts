// SPDX-License-Identifier: Apache-2.0
// Registers the service worker (public/sw.js) in a production build served over HTTPS or from
// localhost. Never in the demo (VITE_MOCK) or in development, where a cached shell would hide edits.
import { onManagedDesktop } from './shell/lock/state';

export function registerServiceWorker(enabled: boolean): void {
  if (!enabled || typeof navigator === 'undefined' || !('serviceWorker' in navigator)) return;
  window.addEventListener('load', () => {
    // The box's own screen: its STOP and control windows never wait for the page's worker (public/sw-screen.js says why).
    if (onManagedDesktop()) navigator.serviceWorker.register('/sw-screen.js', { scope: '/desktop-' }).catch(() => {});
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {
      /* the app works the same without it */
    });
  });
}

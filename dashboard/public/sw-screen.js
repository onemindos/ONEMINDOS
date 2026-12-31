// SPDX-License-Identifier: Apache-2.0
// For OneMind's own small windows on the box's screen (/desktop-stop, /desktop-panel; src/pwa.ts registers it for them).
// It handles nothing, on purpose: a window with a worker that listens to no request goes straight to the hub. The worker of
// the other pages (sw.js) can share a process with OneMind's page, and when that page hangs, STOP must not wait for it.
self.addEventListener('install', () => self.skipWaiting());

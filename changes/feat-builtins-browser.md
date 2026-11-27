---
pr: pending
branch: feat/builtins-browser
---
Register Browser as a built-in that can be switched off. Off, its routes under /v1/browsers and every person's browser host answer the same 409 app_disabled (HTTP and websocket) before any connection to the browser pod, and forward-auth says the same. Switching it back on needs no restart; other app hosts are unaffected. Chromium and Firefox stay Market apps.

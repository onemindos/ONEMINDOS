---
pr: pending
branch: codex/h2-hub-window
---
Desktop app, Lane H2 first slice: "Open hub" opens the box dashboard in the app's own window. The window never talks to the box itself: it loads a private app address and the app answers every request over the same connection that trusts only the box certificate pinned at join, so a box that does not present that certificate stays unreachable. The window has no app permissions, may not leave its own address, and a box joined without a pinned certificate is refused. Passkey approvals still open in the browser, where the box's real address lets the passkey work. New menu shortcuts: Option+Space and Command+K show the hub and focus its run bar, Command+Shift+H opens it; the Edit menu gives copy and paste. The live event stream is not forwarded in this slice; the dashboard refreshes on its own. Rust unit tests cover address safety, cookies, redirects and headers.

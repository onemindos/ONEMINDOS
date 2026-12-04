---
pr: pending
branch: fix/files-list-429
---
The Files window now reads through the dashboard's one shared gateway transport, so a list read the hub refuses only for pace (429 with a short Retry-After) waits and asks again instead of leaving the window on "HTTP 429 rate_limited" with no Upload button. Files was the one client that sent its reads through plain fetch and so skipped the bounded retry every other screen already had. Changes are never resent and a limit that persists still shows the error with Try again.

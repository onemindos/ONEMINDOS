---
pr: pending
branch: codex/h5b-deeplinks-sso
---
Desktop hub window: no second sign-in (the page gets a placeholder session and the app swaps in the real token from the keychain, renewing it once on 401; the token never enters the page) and live updates (the dashboard's event stream is answered as a long poll over the pinned connection, resuming with Last-Event-ID). onemind:// links open the approval card, an app item, a Space, a dashboard page or Needs you, and onemind-join: links fill the join form; a click on a native banner opens the item it is about. A link only shows something and never approves.

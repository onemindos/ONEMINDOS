---
pr: pending
branch: codex/x2-brief-v2
---
The morning and evening brief is now built by fixed rules from real box views, with no AI model needed. `GET /v1/legacy/briefing` keeps its one-line `text` and adds sections, each with its state, source, age and an in-app link: what waits for you (decisions and serious alerts), overnight activity in the morning or today's activity in the evening, the next calendar event (tomorrow's first event in the evening), backups, OS updates and weather once it is set up. A view the person may not open is left out, and a view that fails says "unavailable", never zero. With `words=legacy` and an on-box model, Legacy words the same facts in a short summary without tools; with no model or a failing one the brief stays the plain facts and says so. The TypeScript SDK's `legacy.briefing` takes the new `words` option (task X2, ONEMIND-EXPERIENCE §2.4).

# One mind (cross-cutting)

Generated from `docs/map/features.json` by `scripts/featuremap.py`. Do not edit by hand.

| Feature | What | Status | Reach | Proof | Refs | Gap |
|---|---|---|---|---|---|---|
| Native command bar across everything (act, not just open) | Ask bar, palette and Home command bar open things, set layouts and search the hub. | partly | Dashboard Ask, palette, Home; onemind find | pages/HomeCommandBar.test.tsx, shell/ask/AskBar.test.tsx; core/tests/test_search.py | #844, #509, research/dive-graph.md T3 | No action catalogue with inline approval, no /v1/assist, not on phone or desktop app, no proof every app registers a search provider. |
| Relation graph | A graph of how people, records, apps, agents, nodes and places relate. | missing | none | none | research/dive-graph.md T1-T2 | No code in core, dashboard or mobile. |
| Voice and gestures | Speak to the box (read-only intents, approval-gated actions) and gestures. | missing | none | none | #246, #895, research/dive-ai.md T3-T4 | No speech in/out service, no wake word, no gesture handling. |
| Phone and desktop twins of the hub | Phone app and desktop app show the same hub (Spaces, approvals, nodes, agents, map). | partly | mobile Spaces/Approvals/Nodes/Map screens; desktop tray | mobile SpacesScreen.test.tsx, ApprovalsScreen.test.tsx, MapScreen.test.tsx | #1395, Lanes G and H | Phone shows panel order only; no Fabric/mesh screen or command bar on phone; desktop app is a tray, not a hub twin. |

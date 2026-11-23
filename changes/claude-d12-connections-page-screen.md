---
pr: pending
branch: claude/d12-connections-page-screen
---
Settings has a new Connections page for accounts on outside services (#775). A person picks OpenAI, Anthropic or GitHub, pastes an API key, and the browser seals it to the box key before sending it; the key is never shown again. Each connection shows Live, Stale or Needs sign-in with its last sync, and has Check now and Disconnect. Guests and children see the list but no connect form. The page talks to /v1/connections through @onemind/sdk, whose call helper now also sends DELETE.

---
pr: pending
branch: claude/d12-connections-page
---
The gateway keeps person-scoped accounts and connections (#775). New routes /v1/connections list, connect, show, check and disconnect a person's own OpenAI, Anthropic or GitHub API key. The key arrives sealed to the box key (context onemind/connections/<provider>), is stored AES-256-GCM encrypted with the secret-store key and is never shown back: no answer, log line or audit entry carries it. Each connection reports live, stale or needs-sign-in and its last sync; check sends one read-only request to the provider; disconnect deletes the key and the record. Another person's connection is 404, and an agent can neither list nor connect (403 owner_approval_required, audited).

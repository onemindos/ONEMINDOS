---
pr: pending
branch: test/confirm-no-passkey-409
---
Adds the missing test that an owner without a passkey who confirms a paused standing approval gets 409 no_owner_passkey under the real defaults, and that the rule stays paused, matching what creating one already asserts.

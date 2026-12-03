---
pr: pending
branch: codex/s-e-uki-hardening
---
Lane S, part S-E: every signed UKI now carries an SBAT section, so old builds can be revoked later without touching db or dbx. The health gate also runs a light anti-downgrade check on the signed-UKI route before it marks a slot good: the booted kernel must be the kernel of the mounted root, and the OS version must not be older than the highest this box committed, unless the owner asked for a rollback. A trial slot that fails it is rolled back. The README names dbx revocation and db rotation as the next step. Unit tests only; a boot test of the gate check is still to come (SB10).

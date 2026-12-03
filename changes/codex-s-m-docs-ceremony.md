---
pr: pending
branch: codex/s-m-docs-ceremony
---
Lane S, part S-M (D-019, D-041): the Secure Boot documents now agree with the code and with each other. KEYS.md holds the one Secure Boot key plan, marked "Proposed, needs Zeus": the kernel-signing (db) key goes online in a GitHub Environment only main can use, PK and KEK stay offline (YubiKeys or encrypted sticks), Microsoft's keys stay enrolled, and a PCR signing key comes only if the signed PCR 11 policy is built. The "holders A and B" wording is gone (Zeus is the sole key holder). The key ceremony gains a Secure Boot section and checklist rows in rehearsal form with throwaway keys. The Secure Boot README no longer says the two routes use different partitions or that the db key never sits in CI. The Dell kit gives optional steps to turn Secure Boot on instead of only "keep it off". DECISIONS.md records the 2026-12-02 go as D-041 with the assumed defaults listed as open.

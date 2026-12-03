---
pr: pending
branch: fix/f28-harness
---
The power-cut battery's F28 now takes app_present from its wait loop for apps/broken-app (APP=present once the app answers, APP=absent after the same 300 s), and app_uid (F27's starting state, F33) takes the uid from the call that answered, because in CI #1458 the wait succeeded and a second kubectl call then failed on its own, so F28 reported app_present=False with every other check true; an app that never answers still fails both checks.

---
pr: pending
branch: codex/g1c-stop-modes
---
Phone top bar with the red Stop and the mode chip on every tab (G1c, G1d). Stop opens a sheet that uses the box's scoped Stop routes (stop.list, stop.apply, stop.resume): choose everything, one of the box's own places, or one kind of thing, then how long and how (Pause, Freeze, Safe state), and hold for two seconds to apply it. Active Stops show how many targets the box confirmed and resume after a confirm and the owner's passkey. A retry after a lost answer reuses the same Idempotency-Key, so it never applies a second Stop. The mode chip reads the hub mode and opens the modes sheet; only the owner changes it, and Omni is confirmed first and asks for a passkey. Adults see the mode and are told only the owner can use Stop; an older box without these routes says so instead of showing anything made up.

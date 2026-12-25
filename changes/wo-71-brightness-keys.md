---
pr: 2529
branch: wo/71-brightness-keys
---
The brightness keys of a laptop now work on the box's own desktop, also while its screen is locked, so a dim lock screen can be made readable without a second device. Each press moves the built-in panel five percentage points, never below 5 percent and never above 100. These two keys are the only ones that work at the lock, and each runs one fixed command that changes the brightness and nothing else. Each press asks the gateway first, which answers only the box's own screen and logs one line for one hold of a key; a refusal changes nothing. Only while the gateway is starting or down, or the box is not set up yet, do the two keys work without it, with a line in the system log. The number saved in Settings does not follow the keys: it is set again when the screen session starts or when the owner saves screen settings. A box without a built-in panel does nothing.

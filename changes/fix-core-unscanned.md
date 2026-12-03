---
pr: 1627
branch: fix/core-unscanned
---
The golden-path Market spec for an unscanned app looked for its card on the Discover page, which lists only a few apps per category, so the app was never on the page. The spec now opens the app's own page and checks that it is marked "Not scanned yet", that Request install is disabled, and that no other request button on the page is enabled. No product change: the Market already disables the button and gives the reason.

---
pr: pending
branch: wo/79-sign-in-lasts
---
A sign-in to the dashboard lasts while you use it. People sign in as a browser: with a password, a passkey, first setup, an invite or a finished recovery, the hub sets a cookie no script can read, and no token of theirs is stored. A reload, a new tab and a second window open signed in. The page's own lock closes every tab at once and locks the sign-in at the hub, and a page that was closed for longer than the person's lock time (15 minutes for somebody without one) opens locked. The box's locked screen is no longer a sign-out: the page hides everything, comes back after the unlock, and always offers a new sign-in too. The map's live positions come back by themselves after that unlock. Setting the computer's clock back does not hold off the page's own lock. Signing out clears every tab. Installed apps stay open while the page is open and not locked. An access token is still for one tab only.

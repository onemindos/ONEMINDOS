---
pr: pending
branch: wo/06-setup-without-network
---
Setting up a new box with no router and no internet now finishes. First boot then waits minutes for an address and for the clock, longer than the setup page waited for it, so the page reported a failure, the owner token was lost and the page kept port 8080 from the dashboard until a restart. The page now says that it is still setting up, checks again by itself and shows the result, with the owner token, to the browser that sent the form and to nobody else. It gives the port back as soon as the result was shown, or two minutes after the box is set up when nobody came for it. If the setup did fail, the page says so and shows the form again.

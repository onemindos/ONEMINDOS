---
pr: pending
branch: wo/15-search-words-out-of-the-log
---
What a person types no longer ends up in the box's log. The gateway writes a line in the log for every request, and until now that line held the full address, so search words, a typed street address or a one-time ticket could be read there by anyone who can read the log. The line now stops before the ?: it keeps the method, the path and the answer. The same is true for live connections such as a machine's screen, and for the requests the gateway makes itself, such as a weather lookup with the home's coordinates. The secret of a public share link stays hidden as before.

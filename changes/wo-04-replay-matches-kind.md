---
pr: pending
branch: wo/04-replay-matches-kind
---
A repeated request is now matched by who sent it, not by its id alone. If an agent and a person shared an id and used the same request key, the person got the agent's stored request back. Now the kind of requester counts too, and nothing runs twice. The same comparison is used everywhere a stored request is matched to a new one, including four places beyond the two first reported: requests to share a folder or empty the trash in Files, a change to an app's secret settings that arrives at the same moment as another, the fix button of an alert, and the start of an agent browser session. A true repeat by the same requester still returns the stored request.

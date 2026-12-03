---
pr: pending
branch: ma/mh-17-teams
---
Meta harness MH-17: agent teams. The owner can make a team with one controller agent and a scope ceiling (PUT /v1/agents/teams/{team}, `onemind agents teams set`, Legacy > Teams). Members hold a subset of the ceiling, sit in a session group under their controller, and each has its own daily request budget, refused with 429 team_member_budget when used up. Lowering the ceiling cuts every member's scopes to fit; raising it widens nobody. A new hire (or new scopes for a member) is the action agent.team.hire: the controller or the owner files it, only the owner approves it with the same step-up as agent.join, and it is checked again against the ceiling at approval. The Teams tab draws the org chart with hires waiting in Approvals. Tests cover the gateway rules, the CLI requests and the screen.

---
pr: pending
branch: wo/129-stop-is-never-refused-for-pace
---
A stop is never refused because the page asked too much. The calls that stop or lock something (stop all agents, a scoped Stop, cancel one agent, pause automation, turn off one rule, lock the box's screen) now have a request allowance of their own, 2 a second and 10 at once per person, so loading the desktop can no longer use it up. Sign-in, permissions, the pause after wrong sign-ins, the size limit and the audit record are unchanged. When the box does not take "Stop all AI agents", the page now says so where the person pressed: "The agents are still running. The box did not take the stop. Try again."

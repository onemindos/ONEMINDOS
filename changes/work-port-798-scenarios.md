---
pr: pending
branch: work/port-798-scenarios
---
Ports the 17 scenario tests from the closed first Work-engine draft onto the Work engine on main (stale revisions, writer serialisation, dependency cycles, non-member and guest access, idempotent capture, the audit and activity trail, agent access rules, repeating tasks, assignee-only reminders, titles kept out of the household audit). The scenarios found one real gap, fixed here: a task that waits on an open task could be completed, and now answers 409 blocked_by_dependency until the blocker is done.

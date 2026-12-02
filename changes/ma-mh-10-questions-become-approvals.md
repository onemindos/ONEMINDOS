---
pr: pending
branch: ma/mh-10-questions-become-approvals
---
An agent's query chunk is now classified by its harness. A permission question becomes an Approvals card (action type agent.query) that only the owner can approve, and no answer before the deadline (five minutes by default) means no. A clarification goes to the Legacy chat, not the queue. A harness or question kind the table does not know counts as a permission question. Tests cover the classification table, timeout to deny, owner approve and deny, and the card being created. Not done: the gateway code that streams an agent's reply and calls AgentQueries.handle, and the Legacy chat message sink (clarifications are audit-logged for now).

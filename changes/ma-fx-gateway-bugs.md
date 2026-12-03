---
pr: pending
branch: ma/fx-gateway-bugs
---
GET /v1/actions is now paged (limit up to 500, default 100; cursor; state filter) with the next page in a Link header, so the call no longer loads every action ever filed, and lazy expiry runs only on the returned page. A one-minute sweep expires undecided actions past their deadline. The Go SDK gains ListPage and ListAll, and the onemind CLI and dashboard follow the pages. A NUL byte in a dashboard path is a clean 404, and an MCP reason with a lone surrogate is refused with invalid params before any ledger write. The phone app, the TypeScript SDK (listPage, listAll), the Python SDK (list_page, list_all) and three dashboard screens now read every request awaiting approval instead of the first page; GET /v1/status counts waiting approvals and the MCP actions tool lists an agent's own actions with bounded reads.

---
pr: pending
branch: ma/fx-cli-http
---
Every onemind CLI command now reaches the gateway through the checked client. mcp (login, doctor), services and box logs, migrate and fabric used http.DefaultClient with the bearer token, so ONEMIND_GATEWAY_CA, the plain-http warning and the no-redirect rule did not apply to them. They now go through the SDK client (new Client.Raw for non-JSON streams), and the shared clientFor never follows a redirect. onemind node --agent keeps a tokenless local call but refuses redirects.

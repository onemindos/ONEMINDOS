---
pr: 1627
branch: fix/core-ws
---
Core tests no longer leak a WebSocket handshake key between tests: one test handed the shared OWNER headers to Starlette's websocket_connect, which wrote sec-websocket-key into them, so a later real handshake in the same worker sent the key twice and was refused with 400 (test_domain_ingress on core train #1627). The test now passes a copy, and conftest fails any test that changes a shared header dict and puts it back.

<!-- SPDX-License-Identifier: Apache-2.0 -->
# Integration conformance suite (lane J4)

Proves a device integration keeps the integration contract (`sdk/contracts/integrations.md`,
`sdk/schema/onemind.integration.schema.json`) before it is listed. The guide for outside developers
is the website page "Build an integration" (`site/src/content/docs/docs/guides/build-an-integration.md`).

```sh
uv run onemind-integration-conformance --app-id acme-rover --adapter-url http://127.0.0.1:8090 \
  --report conformance.json -- python3 -m acme_rover --port 8090
```

| Check | What must hold |
|---|---|
| join | identity (fits `#/$defs/device`) and a state for every device, with the integration's own token |
| scopes | own intake only, kind `asset` name `device`, device ids prefixed with the app id, simulators say `simulated` |
| telemetry | every event fits `#/$defs/telemetry`, positions fit the datapoint position, revisions only go up |
| actuate | no token, a foreign key, another body, app or verb, an expired or a replayed token: 401/403 and nothing moves; the approved command gets a `#/$defs/result` |
| offline | box unreachable for 12 s: at most 2 calls/s, a moving device leaves motion, posting resumes |
| stop | a signed stop is confirmed `safe: true` even while the intake is down; every device reports `safe` |
| revoke | after a 401, at most 3 more calls in 10 s |

The suite plays the box on loopback (`gateway.py`): the bridge intake and dispatch tokens built
like `core/onemind_core/plugins/dispatch.py`. Tests: `make -C sdk test-integrations` (a simulated
rover in `tests/fixture_adapter.py`, with one switch per broken rule).

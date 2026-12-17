---
title: Build an integration
description: For hardware makers, vendors and tinkerers. How a robot, drone, camera or sensor joins PRODUCT_NAME through the one door, and how to prove it with the conformance suite.
status: in-review
---

<!-- SPDX-License-Identifier: Apache-2.0 -->

An **integration** is a small program, the **adapter**, that connects a kind of device to PRODUCT_NAME: a drone that speaks MAVLink, an IP camera, a sensor on MQTT, a vendor robot. Every integration uses the same door: it is a PRODUCT_NAME app with its own key, the owner approves it once with scopes, its devices then show up on OneMap, in Spaces and in the command bar like anything OneMind ships itself, and revoking it cuts it off at once.

The message shapes are the integration contract, `sdk/contracts/integrations.md` and `sdk/schema/onemind.integration.schema.json` in the PRODUCT_NAME repository. This page is the short version for builders.

## The five rules

1. **Speak only for yourself.** The adapter posts telemetry to `POST /v1/bridges/<your app id>/events` with the plugin token it was given (`ONEMIND_PLUGIN_TOKEN`). Every event is kind `asset`, name `device`, and every device id starts with your app id.
2. **Use the standard shapes.** A device first sends its `identity` (type, name, the actuate commands it offers), then `state`, `battery`, `position`, `health` and `video` as the contract defines them. OneMap and the panels need no code of yours.
3. **Nothing moves without a person's yes.** A command that drives, flies, opens or switches something only ever arrives as `POST /onemind/v1/integration/actuate` after a person approved it on the Approvals screen. The request carries a dispatch token: an EdDSA token signed by the box (`ONEMIND_DISPATCH_PUBKEY`), for your app id, for the verb `actuate`, for exactly this body, valid for 60 seconds and usable once. Refuse anything else with 401 or 403, and do nothing.
4. **Stop always works.** `POST /onemind/v1/integration/stop` puts every device in its safe state and answers `safe: true` only when every device got there. It must work even when the device cannot reach the box. A moving device that loses the box for 10 seconds goes to its safe state on its own.
5. **Be gentle and let go.** When the box is unreachable, retry slowly (at most 2 calls a second on average). When the box answers 401, the owner revoked you: stop calling.

## Prove it: the conformance suite

The suite plays the box for your adapter, starts it, and runs seven checks: join, scopes, telemetry, actuate, offline, stop and revoke. It needs Python 3.12 and a checkout of the PRODUCT_NAME repository.

```sh
cd sdk/integrations/conformance
uv run onemind-integration-conformance \
  --app-id acme-rover --adapter-url http://127.0.0.1:8090 --report conformance.json \
  -- python3 -m acme_rover --port 8090
```

Your adapter starts with `ONEMIND_GATEWAY_URL`, `ONEMIND_PLUGIN_TOKEN` and `ONEMIND_DISPATCH_PUBKEY` pointing at the stand-in box, exactly as on a real one. For a declared command whose input needs values, put one valid example in its input schema's `examples`; the suite sends that example as the approved command. A full run takes about a minute. `--quick` shortens the waits while you develop, but only a run at the normal timing gives a record that can be listed.

The record, `onemind.integration.conformance/v1`, says which checks passed. It is what the Market will show next to an integration under "Integrations" with its risk tier <span class="om-tag om-tag--unknown">coming soon</span>.

## What stays yours

Your adapter runs as a separate program with only the scopes the owner granted. A vendor cloud account is optional and must be marked as such; a closed vendor SDK stays inside your adapter and is never copied into PRODUCT_NAME. Work offline wherever your hardware allows.

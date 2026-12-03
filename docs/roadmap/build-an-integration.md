# Build an integration

For outside developers and vendors who want their hardware or service to work with OneMind.

**Read this first.** The one-door contract (Lane J) is not built yet. There is no `sdk/integrations/` package and no device kind. This page tells you what you can build **today**, and what will be added. Everything below is checked against the repository; what is planned is marked.

## The rules that will never change

1. **The owner approves.** Nothing joins, gets a permission or changes a setting without an owner approving it.
2. **AI never actuates alone.** Anything that moves something in the physical world needs a person to approve at that moment. The validator already refuses a plugin tool with `effect: actuate`.
3. **Your code runs separately** with its own key and only the scopes it was granted. Revoking cuts it off at once.
4. **Sovereign.** It must work without an outside account wherever the hardware allows. Any vendor cloud part is optional and clearly marked. Do not copy closed vendor SDKs into an open repository; run them in your own process.
5. **No credentials in a manifest.** The validator refuses keys, tokens and passwords in any field.

## Path 1: a plugin or app (code that runs on the box)

Use the command line:

```
onemind plugin init my-integration     # create a local declarative plugin
onemind plugin validate my-integration # check the manifest (does not verify signatures)
onemind plugin pack my-integration     # pack a local OCI layout, unsigned
onemind plugin sign <layout>           # sign it with your own private key
onemind plugin inspect <layout>        # inspect pinned local content
```

(`onemind app` is the same command group.) A plugin declares what it needs: hosts it may call, tools it offers, settings, and any host access such as a USB device. Each ask becomes an approval request for the owner. A new version that asks for more access (`widens_grants`) needs a new approval. Contracts: `sdk/contracts/plugin-*.md`.

## Path 2: bring data in (bridges and connectors)

For a feed, an outside account or a camera source, follow `sdk/contracts/connectors.md`:

- A **bridge** fetches or receives outside data and posts it to `POST /v1/bridges/<id>/events` with its own installation token.
- A **connector** is an outside account the owner connects. The gateway holds the credential.
- You must include a **terms record** naming each provider and what its terms allow. Hostnames only, no wildcards. A schedule is at least 60 seconds. Personal data about private individuals is never allowed.
- Duplicate events are safe to retry. A bridge that has 20 refusals in 5 minutes is paused and the owner is told.

## Path 3: an agent that joins the bus

The Agent SDK lives in `sdk/agents/` (Python, Go and TypeScript, with an example in `sdk/agents/examples/echo.py`). An agent announces itself, asks to join, and the owner approves it with scopes. The owner can revoke it at any time.

## What the one door adds (planned, Lane J)

- A device kind for the Fabric: robot, drone, vehicle, sensor, camera, radio or gateway, with capabilities, health and battery.
- Standard shapes for position, state, battery, video reference and alerts, so OneMap and panels need no vendor code.
- Typed commands (read, write, actuate) where actuate always goes to Approvals, and a required Stop and safe state.
- A simulator, a conformance suite, and a Market listing under "Integrations" with a risk tier.
- Bridges for open standards: MAVLink, ONVIF and RTSP, MQTT, plus CoT for TAK.

When these land, this page will be updated with the real contract and examples. Until then, build on Path 1 to 3 and keep your device logic behind a small adapter so it moves to the contract with little change.

<!-- SPDX-License-Identifier: Apache-2.0 -->
# Messages development engine

This optional Compose service runs the stock Synapse v1.166.0 image under its AGPL-3.0-or-later terms. Its pinned manifest contains linux/amd64 and linux/arm64 builds. SQLite is for single-host development. Appliance packaging and backup validation are separate. [Upstream release and source](https://github.com/element-hq/synapse/releases/tag/v1.166.0) · [Licence](https://github.com/element-hq/synapse/blob/v1.166.0/LICENSE-AGPL-3.0)

Use a Linux development hub with a local gateway. Stage the digest-pinned image through the normal image review process before starting the service. The recipe's `pull_policy: never` lets it start without registry access. Its bridge network is internal, and the gateway reaches the client API only through the host loopback binding on port 8008. Configure no other apps on this homeserver.

Provide absolute paths outside Git for the four Compose inputs.

| Variable | Required contents |
| --- | --- |
| `ONEMIND_SYNAPSE_CONFIG_FILE` | The operator's private homeserver YAML, including `macaroon_secret_key` and `form_secret` if set explicitly. Keep any auxiliary file paths inside the mounted directories. Use Synapse's default stdout logging or an operator-supplied configuration that avoids debug/request-body logging. |
| `ONEMIND_SYNAPSE_APPSERVICE_FILE` | A private registration YAML for the Messages gateway. See the field constraints below. |
| `ONEMIND_SYNAPSE_SIGNING_KEY_FILE` | An existing signing-key file in Synapse's supported format. |
| `ONEMIND_SYNAPSE_DATA_DIR` | A private directory for the development database and media under the Messages app storage area. The container user, 991:991, needs write access to this directory and read access to the three mounted files. |

Synapse reads `local-only.yaml` last. It fixes the server name, database path, loopback-only publication via Compose, and disables public registration and password login. Use a fresh development data directory for that server name. [Config merge](https://github.com/element-hq/synapse/blob/v1.166.0/synapse/config/_base.py#L975) · [Docker arguments](https://github.com/element-hq/synapse/blob/v1.166.0/docker/start.py#L235)

The registration requires an `id`, a dedicated `sender_localpart`, an externally supplied `as_token` and `hs_token`, and an explicit `url: null`. Set `namespaces.users` to a single entry with `exclusive: true` and regex `^@om_[a-f0-9]{64}:messages\.onemind\.internal$`. Leave room and alias namespaces empty. Keep `io.element.msc4190` off so the gateway can use appservice device login. Synapse loads the registration directly from its read-only bind mount. [Registration requirements](https://github.com/element-hq/synapse/blob/v1.166.0/synapse/config/appservice.py#L116)

Set the gateway's `ONEMIND_MESSAGES_ORIGIN` to `http://127.0.0.1:8008` and `ONEMIND_MESSAGES_SERVER_NAME` to `messages.onemind.internal`. Set `ONEMIND_MESSAGES_CREDENTIAL_FILE` to the gateway's private file containing the registration's `as_token` alone. This file stays outside the Synapse mounts. Keep credentials and signing material out of the environment values, source tree and chat history.

With all input paths set, validate the recipe using `docker compose -f deploy/messages/compose.yaml config --quiet`. On the prepared development hub, start it with `docker compose -f deploy/messages/compose.yaml up -d`. Confirm that two real gateway sessions can activate Messages, accept an invitation and exchange messages, that a third cannot read their room, and that history survives restart.

<!-- SPDX-License-Identifier: Apache-2.0 -->
# The Mac NATS leaf (retired 2026-12-21): what ran, what we learned, how to rebuild it

**For:** Zeus (learning track) and whoever builds the Mac app leaf · **Date:** 2026-12-21
**Status:** founder-approved record of a retired, hand-installed setup. It adds no decision.
**Feeds:** [#2488](https://github.com/onemindos/ONEMINDOS/issues/2488) (run a NATS leaf as a background process of the Mac app), CORE-FABRIC [#170](https://github.com/onemindos/ONEMINDOS/issues/170) (leaf mode in `onemindd`), [#274](https://github.com/onemindos/ONEMINDOS/issues/274) (per-node NATS accounts, nkeys and leaf TLS).
**Background:** [The NATS fabric in plain words](nats-fabric.md) explains leaves, accounts and JetStream.

**Words used here.** A **leaf** (leaf node) is a small NATS server that joins a bigger one, the **hub**, over one outgoing link and forwards messages both ways. A **LaunchAgent** is a macOS job file that tells `launchd` (the Mac's service manager) to start a program when you log in. **JetStream** is the part of NATS that stores messages on disk.

## 1. Status

- Hand-installed on Zeus's MacBook Pro in **July 2026** (first set up 2026-07-01).
- The leaf link worked from July until mid-November 2026. From 2026-11-16 it had no link: the hub it forwarded to, the NATS cluster in the DigitalOcean Kubernetes cluster (DOKS), is offline while DigitalOcean compute is wound down ([#1953](https://github.com/onemindos/ONEMINDOS/issues/1953)). The server kept retrying an upstream that never answered.
- **Retired on 2026-12-21:** the launch job was stopped and removed with the founder's approval. Nothing of it runs on the Mac any more.
- The next Mac leaf is planned as an option of the OneMind Mac app (`desktop-mac/`), not a hand install: [#2488](https://github.com/onemindos/ONEMINDOS/issues/2488).

## 2. As last deployed

| Item | Value |
| --- | --- |
| Role | Forwarding-only leaf: the Mac (cockpit and hardware edge) to the DOKS hub, over Tailscale. JetStream **off since 2026-07-29**; it kept no data of its own. |
| Server name | `zeus-mac` |
| Binary | Homebrew `nats-server` **2.14.2**, plus the `nats` CLI |
| Config | `~/nats-data/nats-server.conf` |
| Launch job | `~/Library/LaunchAgents/com.nats.server.plist`, label `com.nats.server`, **`RunAtLoad`** (start at login) and **`KeepAlive`** (restart if it stops) |
| Logs | Their own folder, `~/nats-data`: the server log rotated at **50 MB** (`logfile_size_limit: 50MB`), plus launchd's stdout and stderr files |
| Upstream | One leaf remote over TLS to the hub's leaf port 7422, bound to account `OMOS` |

### Ports

All five listened on **every interface**, the home network included (see the lessons in section 4).

| Port | What it was for |
| --- | --- |
| 4222 | NATS clients (programs on the Mac publishing and subscribing) |
| 8222 | HTTP monitoring (`/varz`, `/leafz` and the other status pages) |
| 8080 | WebSocket, for browser clients (no TLS) |
| 1883 | MQTT, for small devices that speak MQTT rather than NATS |
| 7422 | Leaf listener, for leaves below this one (none were ever connected) |

### Accounts

- **`$SYS`**, the **system account** (`system_account: "$SYS"`). NATS uses it for its own server events; leaf nodes need one set.
- **`OMOS`**, the account local programs used. The leaf remote is bound to `OMOS`, so whatever local clients published there went upstream.
- **`no_auth_user`** named the `OMOS` user, so a local client that sent no credentials at all was logged in as that user. Convenient, but it means anything that can reach port 4222 is in `OMOS`.

## 3. Templates (placeholders only)

These are the last deployed config and launch job with every credential and host name replaced. Do not run them as they are: section 4 lists what to change first.

Placeholders: `LEAF_USER` and `LEAF_PASSWORD` (the leaf's login on the hub), `SYS_USER` and `SYS_PASSWORD` (the login in the system account `$SYS`), `ACCOUNT_USER` and `ACCOUNT_PASSWORD` (the login in `OMOS`, the one `no_auth_user` names; the two users must differ, or the config does not load), `HUB_URL` (the hub's leaf address, `host:7422`), and `HOME_DIR` (the Mac user's home folder, because launchd does not expand `~`).

With placeholders filled in, this template passes `nats-server -t` (the config check) on `nats-server` 2.14.2, tested 2026-12-21.

`nats-server.conf`:

```
# NATS Server — Mac leaf node (cockpit / hardware edge)
# Role: forwarding pipe only. No local JetStream. No local state.

server_name: "zeus-mac"

# Client
port: 4222

# HTTP monitoring
http_port: 8222

# WebSocket
websocket {
  port: 8080
  no_tls: true
}

# MQTT
mqtt {
  port: 1883
}

# Leaf node to the hub
leafnodes {
  port: 7422
  remotes = [
    {
      urls: ["tls://LEAF_USER:LEAF_PASSWORD@HUB_URL"]
      account: "OMOS"
      tls { insecure: true }
    }
  ]
}

# Accounts
system_account: "$SYS"
accounts {
  $SYS {
    users: [
      { user: "SYS_USER", password: "SYS_PASSWORD" }
    ]
  }
  OMOS {
    users: [
      { user: "ACCOUNT_USER", password: "ACCOUNT_PASSWORD" }
    ]
    # JetStream intentionally off: this is a forwarding leaf only;
    # all JetStream lives on the hub.
  }
}

no_auth_user: "ACCOUNT_USER"

# Logging
logfile: "HOME_DIR/nats-data/nats-server.log"
logfile_size_limit: 50MB
debug: false
trace: false
```

`com.nats.server.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.nats.server</string>
    <key>ProgramArguments</key>
    <array>
        <string>/opt/homebrew/bin/nats-server</string>
        <string>-c</string>
        <string>HOME_DIR/nats-data/nats-server.conf</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>HOME_DIR/nats-data/nats-stdout.log</string>
    <key>StandardErrorPath</key>
    <string>HOME_DIR/nats-data/nats-stderr.log</string>
    <key>WorkingDirectory</key>
    <string>HOME_DIR/nats-data</string>
</dict>
</plist>
```

## 4. Lessons for a rebuild

**Port clash with the Docker dev NATS.** The OneMind OS dev stack in Docker also listens on `127.0.0.1:4222`. NATS CLI contexts pointing at `localhost:4222` or `127.0.0.1:4222` reached whichever server answered that address, which was mostly the Docker one, so it was easy to test the wrong server. Give the leaf its own client port, or bind it to one address nothing else uses, check the port is free before starting, and name each CLI context after the server it reaches.

**Config errors hit while building it** (from the server's stderr log):

- `no_tls` is only valid inside `websocket {}`.
- Leaf nodes and gateways need a `system_account`.
- MQTT needs `server_name`.
- A JetStream cluster needs `cluster.name`.
- Cluster and gateway names must not clash.
- `default_account` is not a valid field.

**Security fixes** (the last deployed setup had every one of these problems):

- **No plain-text password in a file.** The leaf password sat in the remote URL inside the config. Keep the upstream credential out of the config: a credentials file (nkey or JWT, mode 600) through the remote's `credentials` option, or the macOS keychain when an app starts the server (the plan in #2488). Per-node identity comes from #274.
- **Real account passwords.** The two local account passwords were short dictionary words. Generate long random ones, or use nkeys.
- **Bind client ports to one address.** Every port listened on the home network; at retirement the only traffic was the home router probing the WebSocket port. Set `host` (and the `websocket`, `mqtt` and monitoring hosts) to `127.0.0.1`, or the mesh address when another machine must reach it, and drop listeners nothing uses (the leaf listener on 7422 never had a leaf).
- **TLS for WebSocket and MQTT,** or turn them off. Both ran without TLS.
- **Upstream TLS verification on.** The remote used `tls { insecure: true }`, which skips checking the hub's certificate. Verify it against the hub's CA (`tls { ca_file: ... }`).

**Old rotated logs are never deleted.** `logfile_size_limit` rotates the log, but `nats-server` keeps every rotated file, so they pile up in the log folder. Set `logfile_max_num` to cap how many are kept, or clean them on a schedule.

## 5. Rebuild steps (until #2488 exists)

The hub is now the **home hub** (the OneMind box), not the DOKS cluster. Point the leaf there.

1. Install: `brew install nats-server nats-io/nats-tools/nats`.
2. Create `~/nats-data` with mode 700.
3. Copy the config template from section 3 to `~/nats-data/nats-server.conf`. Set `HUB_URL` to the home hub's leaf address and `HOME_DIR` to your home folder. Fill `LEAF_USER`, `LEAF_PASSWORD`, `SYS_USER`, `SYS_PASSWORD`, `ACCOUNT_USER` and `ACCOUNT_PASSWORD` from the **password manager** (never paste them into a repo, chat or ticket). Then apply every fix in section 4 before the server touches the network: a free client port bound to one address, upstream TLS verification on, no plain-text upstream password, real account passwords, unused listeners removed, a cap on rotated logs.
4. Test the config before starting it: `nats-server -t -c ~/nats-data/nats-server.conf`.
5. Copy the launch job template to `~/Library/LaunchAgents/com.nats.server.plist` with `HOME_DIR` filled in, then start it: `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.nats.server.plist`.
6. Check it (use the client port you chose): `nats server info --server nats://127.0.0.1:4222`, then look for `Leafnode connection created` in `~/nats-data/nats-server.log`.

To stop it: `launchctl bootout gui/$(id -u)/com.nats.server`.

## Check yourself

1. Why did a forwarding-only leaf need no JetStream, and where did stored messages live instead?
2. What does `no_auth_user` let a program on the home network do if port 4222 listens on every interface?
3. Why did `nats` commands on the Mac often talk to the Docker dev server instead of this leaf?

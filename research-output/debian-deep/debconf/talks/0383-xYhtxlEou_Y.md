<!-- SPDX-License-Identifier: Apache-2.0 -->
# Outreachy Project: Yarn plugin to resolve node modules installed as Debian packages via apt

| | |
|---|---|
| Talk | https://www.youtube.com/watch?v=xYhtxlEou_Y |
| Event and speaker | DebConf22 (from the recording archive name in the transcript header); speaker introduced as an Outreachy intern, name heard as "Tunji Willis" (UNCERTAIN, caption error possible) |
| Length | 16 min |
| Area | pkg |
| Transcript source | local speech-to-text (errors in names and terms are possible) |
| Worth for OneMind | 1 — a small intern demo of a JavaScript tool; only useful if we ever package Node apps ourselves |

## The answer first
This talk shows a plugin for the Yarn tool. It lets a JavaScript project reuse Node libraries that Debian already installed, instead of downloading them again from the internet. It gives OneMind very little today. It only matters if we build Debian packages of Node.js software for the Market.

## What the talk says
- [00:40] The plugin makes a project use Node libraries already on the machine as Debian packages, so nothing is fetched again from the npm registry (npm is the main online store of JavaScript libraries).
- [03:20] The team chose Yarn over npm. Changing npm would mean keeping a private fork of it forever. Yarn (version 2 and newer) has a "plug and play" feature that accepts plugins.
- [07:46] Newer Yarn can work in two ways: plug and play, or the classic "node_modules" folder. The team chose plug and play because it keeps everything in one cache and avoids an extra folder.
- [09:01] The first command lists a project's dependencies and marks which ones are already installed from Debian, and where on disk they sit. It uses the package database query tool to find them.
- [10:46] A second command resolves one chosen library from the system copy. In this first version it also edited the project's package.json file, which the speaker said should not happen.
- [12:07] A newer version (built by the next group of interns) leaves package.json alone and just links the system copy into the project.
- [12:27] A third command works like a normal "install": it resolves everything in one go.
- [13:25] The planned next step is that one install pulls from the system when possible and from the npm registry for the rest.
- [14:19] In Q&A the speaker said Yarn and npm both read from the same registry, so packages behave the same.

## What OneMind should do with it
| Action | Take / Adapt / Watch / Not for us | Which part of our OS | Why |
|---|---|---|---|
| Keep an eye on the plugin if we package Node-based apps as .debs | Watch | Our own .deb packages, Market kits | It could let a Node app build against Debian's own libraries, which fits "Debian native first" (our note; the talk does not discuss packaging apps) |
| Do not use Yarn or npm downloads inside image builds | Not for us | Image build (pinned snapshot packages) | Fetching from a live registry breaks our pinned, reproducible build rule (our note; the talk's first version still planned registry fallback) |

## Debian packages, tools and commands named
- yarn (plug and play, plugins)
- npm and the npm registry
- node.js, package.json
- dpkg-query (used to find installed Node library packages)
- apt (in the plugin name)

## One line from the talk
"Normally, the package.json file should not be modified."

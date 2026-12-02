# Lane K: the terminal and everything through the API

**Goal:** a really good terminal experience, and every feature reachable through the API, and from it the MCP tools and the CLI. Source: `TASKS-K.md`.

Today the `onemind` command line has about 110 command groups, generated SDKs and MCP read tools (writes become approval requests). What is missing is an interactive experience: you must know the command names.

| ID | What |
|---|---|
| K1 | `onemind` with no arguments opens a shell: logo, connection, who you are, what needs you, slash commands (`/apps`, `/spaces`, `/approve`, `/stop`, `/map`, `/files`, `/logs`, `/mesh`, `/agents`, `/legacy`, `/help`), history and completion. Plain sentences go to Legacy. Any write or actuate becomes an approval request. |
| K2 | The same experience over SSH, in the desktop app and on the phone. Shell completions and `--json` everywhere. |
| K3 | Close the remaining parity gaps so every feature has an API operation, a CLI command and an MCP read tool. |
| K4 | `onemind selftest` walks the feature map against a live box, read-only by default, and prints works, partly or broken per feature. |

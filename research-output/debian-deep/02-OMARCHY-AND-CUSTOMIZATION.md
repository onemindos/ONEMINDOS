# Omarchy and community customization: what to learn, what to build

**Date:** 2026-12-07 · **Build step:** D-041 (Spaces and kits), D-007 (Debian 13 base), the founder's ask "more customization, built for the community to make it their own".
**Rule for this file:** every fact has a URL or a repo path. `UNVERIFIED` means I could not check it. Patterns only, no cloning of Omarchy's look (D-041 stands).

## 1. The short answer

1. **Omarchy is a rolling Arch desktop, not an appliance.** It is Arch Linux + Hyprland (tiling window manager) + Quickshell (its desktop shell toolkit), installed from an ISO. It has no immutable root, no offline/server mode and no apps platform. ([welcome](https://omarchy.org/manual/), [manual: other packages](https://omarchy.org/manual/other-packages/))
2. **Its strength is "malleable by design":** one `omarchy` command, themes that restyle everything from one colour file, hooks, plugins and menu extensions that survive updates, and themes/plugins/games shared as plain git URLs. ([dotfiles](https://omarchy.org/manual/dotfiles/), [themes](https://omarchy.org/manual/making-your-own-theme/), [plugins](https://omarchy.org/manual/shell-plugins/))
3. **We already have the hard parts Omarchy lacks:** signed A/B updates, a health gate, a read-only root, a gateway that approves actions. What we lack is the *community layer*: look kits, a public kit registry, a user-config layer that survives updates, and a "make it yours" command.
4. **Recommended model for an immutable image:** keep the signed baseline untouched, and give people **four user layers on `/data` and in home**: (a) kits (data only), (b) Flatpak apps (already built), (c) config overrides via systemd-confext (later), (d) signed tool packs via systemd-sysext (later). Debian 13 has all the tools for this (section 5).
5. **"Runs on almost anything":** Omarchy states **no minimum hardware** anywhere I could find. Debian 13 itself needs 1 GB RAM (2 GB recommended) with a desktop; k3s (our Kubernetes) needs 2 cores + 2 GB for a server. Our repo states no minimum either. 32-bit x86 (i386) is **not possible** on trixie. See section 6.

## 2. Omarchy facts (verified 2026-12-07)

| Topic | Fact | Source |
|---|---|---|
| Base distro | Arch Linux (homepage never says it; the welcome page says "built on Arch, with Hyprland and Quickshell") | [manual welcome](https://omarchy.org/manual/) |
| Install | ISO written to a USB stick; always full-disk-encrypted (LUKS); dual boot and unattended installs exist; Apple Silicon installs from macOS next to it. "Under a minute on fast machines, up to 5 minutes on older ones". ISO 4.6.0 | [getting started](https://omarchy.org/manual/getting-started/), [homepage](https://omarchy.org/) |
| Architectures | x86 PCs, ARM (NVIDIA DGX Spark and RTX Spark laptops, Raspberry Pi 4 Model B), Snapdragon laptops, Apple Silicon | [supported hardware](https://omarchy.org/manual/omarchy-on/) |
| Hardware minimum | **Not stated.** Manual says only: wired or 2.4 GHz keyboard (Bluetooth cannot type the disk password), Secure Boot off for the USB, TPM 2.0 on. Unlisted hardware: ask on Discord | [getting started](https://omarchy.org/manual/getting-started/), [supported hardware](https://omarchy.org/manual/omarchy-on/) |
| Old laptops | Only hints: default terminal Foot is "compatible with even old computers"; install time "even on an older computer" | [terminal](https://omarchy.org/manual/terminal/), [getting started source](https://github.com/omacom/omarchy/blob/quattro/manual/02-getting-started.md) |
| Licence | **MIT** (GitHub API reports `MIT`); repo is `omacom/omarchy`, default branch `quattro` | [repo](https://github.com/omacom/omarchy), [LICENSE](https://github.com/omacom/omarchy/blob/quattro/LICENSE) |
| Size and cadence | 48.2k stars, 6.5k forks; v4.6.0 released 2026-12-05, v4.5.0 on 2026-11-05 (roughly monthly); about 3,170 merged and 4,600 open pull requests (GitHub search counts) | [releases](https://github.com/omacom/omarchy/releases) |
| Window manager and shell | Hyprland (tiling), Quickshell shell with plugins, greetd login | [welcome](https://omarchy.org/manual/), [package list](https://github.com/omacom/omarchy/blob/quattro/install/omarchy-base.packages) |
| Terminals | **Foot** default; Alacritty, Ghostty, Kitty installable; **tmux** gives tabs and splits (Foot has none natively) | [terminal](https://omarchy.org/manual/terminal/) |
| Editors | Neovim (installs before 4.6) / "Plain" (default text editor on new installs); VS Code, Cursor, Zed, Sublime, Helix, Vim, Emacs installable | [dotfiles](https://omarchy.org/manual/dotfiles/), [homepage](https://omarchy.org/) |
| Browser | Google Chrome is in the base package list; others (Firefox etc.) installable | [package list](https://github.com/omacom/omarchy/blob/quattro/install/omarchy-base.packages) |
| Launcher, bar | Own menu on Super+Space; own app grid; bar is a Quickshell plugin (`omarchy-tiny-launcher`, `omarchy-tiny-status` in package list) | [dotfiles](https://omarchy.org/manual/dotfiles/), [package list](https://github.com/omacom/omarchy/blob/quattro/install/omarchy-base.packages) |
| Bundled desktop apps | Files (Folio), Disks, LibreOffice, Obsidian, Pinta, LocalSend, Signal (on first use), own small apps: Plain, Omawrite, Omaview, Omacut, Monologue, Omacalc, Aether (theme maker), Fantasi and Flowtunes (local-model image/music), Game Vibes | [desktop apps](https://omarchy.org/manual/guis/) |
| Dev tools | Docker, Podman, Lazygit, mise, Node, Ruby, uv, Postgres client libs; Rails, Laravel, Node stacks one click | [package list](https://github.com/omacom/omarchy/blob/quattro/install/omarchy-base.packages), [homepage](https://omarchy.org/) |
| AI tools | About twenty coding agents installable (Claude Code, Codex, OpenCode, Amp, Cursor CLI, Hermes, Qwen Code...); an Agents panel; one shared `~/.agents/AGENTS.md`; seven experimental "skills" (tweak system, make themes/apps, diagnose crashes); crash dump can be handed to your agent; local models via `omarchy models`, offered over Tailscale. **Agents launched through Omarchy run in modes that do not stop to ask approval.** | [AI manual](https://omarchy.org/manual/ai/) |
| Themes | 22 shipped (Catppuccin, Gruvbox, Nord, Rose Pine, Tokyo Night...). A theme is a folder with `colors.toml`; Omarchy generates configs for shell, Hyprland, terminals, btop, Chromium, editors, Qt apps and more from it. Optional app templates in `~/.config/omarchy/themed/*.tpl` | [themes](https://omarchy.org/manual/making-your-own-theme/), [repo themes dir](https://github.com/omacom/omarchy/tree/quattro/themes) |
| Config layout | Defaults live in `/usr/share/omarchy` (package-owned, overwritten on update). Your overrides live in `~/.config` (not touched; if an update must reset one, your copy is saved as `.bak.<timestamp>`). Extra points: `~/.config/omarchy/extensions/omarchy-menu.jsonc`, `~/.config/omarchy/hooks/<event>.d/`, `~/.config/uwsm/env.d/`. Three reset levels. GNU Stow recommended for dotfile backup | [dotfiles](https://omarchy.org/manual/dotfiles/) |
| Updates | `omarchy update`: snapshot first, then packages from Omarchy's own Arch mirror (pacman packages), then **migrations** (small scripts that adapt your setup), then AUR packages. Channels: stable (mirror trails Arch about a month), rc, edge, dev. Direct `pacman -Syu` is blocked | [updates](https://omarchy.org/manual/updates/) |
| Rollback | Snapshot before every update (snapper + boot menu entries: `default/snapper` and `default/limine` exist in the repo). Boot a snapshot, test it (temporary layer), then make it permanent. **Snapshots cover the root only, not `/home`; `~/.config` and the migration record are not rolled back** | [snapshots](https://omarchy.org/manual/system-snapshots/), [repo default/](https://github.com/omacom/omarchy/tree/quattro/default) |
| Packages | Official Arch repos and the AUR ("Anyone can upload", not vetted). Flatpak not included by default (`omarchy install flatpak`); AppImage possible | [other packages](https://omarchy.org/manual/other-packages/) |
| Plugins | Third-party desktop plugins in `~/.config/omarchy/plugins/`, installed from a git URL with a `manifest.json`; `omarchy plugin add` asks to confirm, validates, "never executes an install hook"; `update` shows a diff; `clone <built-in>` copies a built-in so you can modify it without losing changes. **Plugins are unsandboxed** | [shell plugins](https://omarchy.org/manual/shell-plugins/) |
| Community theme sharing | A public git repo named `omarchy-<name>-theme`, installed by URL. **Installed themes have `.lua`, terminal configs and `vscode.json` stripped** because they could run code; those are regenerated from `colors.toml` | [making your own theme](https://omarchy.org/manual/making-your-own-theme/) |
| Security | LUKS by default; firewall (ufw) blocks incoming except LocalSend and mDNS; SSH off until enabled; signed ISOs and packages; optional Secure Boot; optional passwordless sudo (timed) and passwordless boot | [security](https://omarchy.org/manual/security/) |
| Unattended install | A `cidata` drive with `user_configuration.json`, `user_credentials.json`, optional `authorized_keys` and a Tailscale auth key | [unattended](https://omarchy.org/manual/unattended-installs/) |
| Community | Discord (main chat), X, meetups, news RSS, GitHub; manual translated into dozens of languages; a foundation (About, Staff, Patrons, Sponsorships pages) | [welcome](https://omarchy.org/manual/) |
| Contribution process | Pull requests to GitHub. Repo has `AGENTS.md`/`CLAUDE.md`, `agents/skills/*` task guides (migrations, install scripts, shell dev, visual verification) and QEMU acceptance tests (`oligarchy-tests/`, `test/acceptance.d/`). Extra themes listed by PR to the omarchy-site repo | [AGENTS.md](https://github.com/omacom/omarchy/blob/quattro/AGENTS.md), [themes page](https://omarchy.org/manual/making-your-own-theme/) |
| Accessibility | "Omarchy doesn't include a screen reader, on-screen keyboard, or sticky keys" | [common tweaks](https://omarchy.org/manual/common-tweaks/) |

### What users ask for (top open issues by thumbs-up, GitHub search, 2026-12-07)
Source: [issues sorted by reactions](https://github.com/omacom/omarchy/issues?q=is%3Aissue+sort%3Areactions-%2B1-desc).
- 125 votes: use NetworkManager instead of systemd-networkd.
- 46 votes: "failed everything when yay not working after a failed update, dead lock".
- 39 votes: stronger repository signature checking for Omarchy's own repo.
- 31 votes: a **live ISO** (try before install) and 39 votes for a torrent ISO download.
- Many 25 to 37 votes: **Hyprland config errors after an update** (options removed or renamed, e.g. Hyprland 0.51 and 0.55), "LUKS password then Hyprland doesn't start after upgrade", a corrupted `chromium.desktop` after a stable update.

**Reading:** the biggest pain is *rolling-release breakage of user config* (updates change Hyprland and break overrides). That is exactly what an immutable, tested, signed baseline fixes, and our selling point against Omarchy. The "live ISO / try first" request is one we can answer (section 7, idea 10).

### What Omarchy does NOT do (verified absence or contrast)
| Area | Finding |
|---|---|
| Immutable root | No. Normal writable Arch root; snapshots are the safety net ([snapshots](https://omarchy.org/manual/system-snapshots/)). |
| Offline-first | Not a goal. Updates and packages come from online mirrors; no offline kit or map story in the manual ([updates](https://omarchy.org/manual/updates/)). |
| Server, apps platform | None. It is a personal workstation. No k3s, no app approvals, no multi-device fabric. Docker and Podman are tools for developers ([package list](https://github.com/omacom/omarchy/blob/quattro/install/omarchy-base.packages)). |
| Backups | None. The manual says snapshots are not backups and tells you to use your own (cloud sync, rsync) ([snapshots](https://omarchy.org/manual/system-snapshots/)). |
| Security model | Disk encryption, firewall, signed releases. No approval gate for AI; agents run unattended modes ([AI](https://omarchy.org/manual/ai/)). AUR packages unvetted ([other packages](https://omarchy.org/manual/other-packages/)). |
| Safety for non-experts | Terminal-heavy, "expects users to edit config files" ([welcome](https://omarchy.org/manual/)). |

## 3. Our side today (repo facts)

| Item | What the repo says | Path |
|---|---|---|
| Base | Debian 13 "trixie", pinned by image digest and a snapshot date; RAUC A/B updates, k3s, restic | `docs/DECISIONS.md` D-007; `os/rootfs/debian.args` |
| Desktop decision | D-041: desktop built from **Spaces and kits**; "Customization is key"; Omarchy-style tiling and a fixed map home rejected; no new tiling window manager | `docs/DECISIONS.md` D-041 |
| Desktop frame | D-016: wallpaper desktop with windows and dock; D-018: the only front door | `docs/DECISIONS.md` |
| Desktop packages (x86) | `labwc` (stacking Wayland compositor), `waybar`, `fuzzel` (launcher), `mako-notifier`, `foot` (terminal), `chromium`, `thunar` (files), `greetd`+`tuigreet`, `cage` (kiosk), `swaylock`/`swayidle`, `kanshi`, `squeekboard`, `wayvnc`, `pipewire` | `os/boards/x86_64-efi/packages-debian.txt` |
| Desktop config | labwc `rc.xml` and `autostart`, waybar `onemind.conf` (icons: dashboard, apps, files, terminal, browser), mimeapps | `os/rootfs/layers/desktop-pc/etc/xdg/` |
| Image layers | `base`, `debian-services`, `desktop-pc`, `machines`, `networkmanager`, `onemind` | `os/rootfs/layers/` |
| Read-only root | State lives on `/data`; image units adapted to a read-only root | `docs/leap/core/IMAGES.md` section 4 |
| Flatpak | Already in the base list; one installation on `/data`, install only after owner approval (#1097) | `os/rootfs/layers/onemind/etc/flatpak/installations.d/onemind.conf` |
| Snapshots | `snapper`, `btrfs-progs`, `btrfsmaintenance` are in the package list. How they are used for user data: UNVERIFIED (a follow-up "move your files into snapshotted storage" is noted in the founder's list) | `os/rootfs/packages/debian-common.txt` |
| Space kits (look and layout) | `onemind-space-kit` file format, max 128 KiB, strictly validated (layouts, panels, wallpaper ids, tab ids); create from built-in kits or a shared kit file (#1404) | `dashboard/src/shell/spaces/kitFile.ts` |
| Market kits (app bundles) | A kit names several apps (`apps/_bundles/<id>/bundle.json`, max 64 KiB); install together under one approval (`kit.install`) | `core/onemind_core/appstore/kits.py` |
| Plugins | A community app is a plugin: sandboxed in its own container on the box, sandboxed frame in the desktop; never reaches inside OneMind | `docs/DECISIONS.md` (plugins entry), `docs/leap/dev/PLUGIN-SDK.md` |
| Memory tuning | zram swap (`min(ram/2, 4096)` MiB, zstd), no swap file; gateway idle budget 150 MiB | `os/rootfs/layers/base/etc/systemd/zram-generator.conf`; `docs/leap/ROADMAP.md` |
| Boards built | x86_64-efi, x86_64-efi-nvidia, x86_64-efi-rt, arm64-efi, rpi5, jetson-orin, VMs and five cloud boards | `os/boards/` |
| Existing Omarchy lesson | Earlier note recommended Omarchy only as a desktop client edition; it assumed Ubuntu and is dated 2026-11-10 (base is now Debian) | `docs/learning/02-omarchy.md` |

**Conflict flag (not editing docs):** `docs/learning/02-omarchy.md` still says the box is "Ubuntu 24.04 LTS". D-007 (2026-11-11) made it Debian 13. Founder or an evidence-backed `fix(docs):` commit should correct it.

## 4. Comparison by feature

Debian package checks were done against `https://packages.debian.org/trixie/<name>` on 2026-12-07.

| Feature | Omarchy | OneMind OS today | Gap | What we should do (Debian 13 package or mechanism) |
|---|---|---|---|---|
| Base | Arch, rolling | Debian 13, pinned snapshot | None (ours is safer) | Keep. Say it loudly: "same desktop, but updates cannot break your settings" |
| Install | ISO to USB, 5 questions | Images, installer board `installer-x86_64`, first-boot setup | No "try without installing" | Add a live (RAM) boot of the image: `live-build` ([1:20250505](https://packages.debian.org/trixie/live-build)) or our own assembler; keep ours if it already makes a bootable USB |
| Old/small laptop | Claims fine on older machines, no minimum | One test target is a 2015 i3 with 8 GB (Beelink U55); no stated minimum | No published minimum or "low" profile | Measure and publish a floor; add a Lite profile (section 6) |
| Compositor | Hyprland (tiling) | `labwc` | Fine; tiling was rejected (D-041) | Keep `labwc` ([0.8.3](https://packages.debian.org/trixie/labwc)). If a user wants tiling: `sway` ([1.10.1](https://packages.debian.org/trixie/sway)) as an optional **kit/sysext**, not default. Hyprland and Quickshell are **not in trixie** |
| Bar / shell | Quickshell plugins | `waybar` | No plugin story for the bar | `waybar` ([0.12.0](https://packages.debian.org/trixie/waybar)) modules are JSON; let a kit swap `onemind.conf` (see section 5) |
| Launcher | Own menu + app grid | `fuzzel` | Weaker discoverability | Keep `fuzzel` ([1.12.0](https://packages.debian.org/trixie/fuzzel)); alternatives `wofi`, `rofi` are in trixie |
| Terminals | Foot, plus Alacritty/Ghostty/Kitty, tmux | `foot` | Only one; no multiplexer; founder asked for "several terminals" | Add `tmux` ([3.5a](https://packages.debian.org/trixie/tmux)), `kitty` ([0.41.1](https://packages.debian.org/trixie/kitty)), `alacritty` ([0.15.1](https://packages.debian.org/trixie/alacritty)) as one-click installs. `ghostty` and `zellij` are **not in trixie** (use Flatpak or skip) |
| Editors | Plain, Neovim, many | Only `nano` in base list | No developer editor | `neovim` ([0.10.4](https://packages.debian.org/trixie/neovim)) as optional |
| CLI power tools | bat, eza, fzf, ripgrep, zoxide, starship, lazygit, btop, fastfetch, tldr | `htop`, `jq`, `ncdu`, `rsync` | Missing the "feel" tools | One "terminal comfort" kit: `fzf`, `ripgrep`, `zoxide`, `starship`, `btop`, `fastfetch`, `lazygit` (all in trixie: [fzf](https://packages.debian.org/trixie/fzf), [ripgrep](https://packages.debian.org/trixie/ripgrep), [zoxide](https://packages.debian.org/trixie/zoxide), [starship](https://packages.debian.org/trixie/starship), [btop](https://packages.debian.org/trixie/btop), [fastfetch](https://packages.debian.org/trixie/fastfetch), [lazygit](https://packages.debian.org/trixie/lazygit)). `mise` and `lazydocker` are **not in trixie**: use `podman`/containers or a sysext |
| Dev containers | Docker, Podman | k3s, containers for apps | Not a user dev environment | `distrobox` ([1.8.1.2](https://packages.debian.org/trixie/distrobox)) + `podman` ([5.4.2](https://packages.debian.org/trixie/podman)): users get a mutable Debian/Arch/Ubuntu shell without touching the base |
| Theme engine | One `colors.toml` drives ~15 apps; `T` flips themes; 22 themes; Aether maker | Dashboard tokens (`docs/design/TOKENS.md`), Space wallpapers; desktop (waybar/mako/foot/labwc) not themed from one file | No unified Look kit | Build a "Look kit": `colors.toml` + templates rendered for waybar CSS, foot.ini, mako, fuzzel.ini, labwc `themerc`, GTK, Chromium. Python 3 is already in the image (`debian-common.txt`), no new package. Icons: `papirus-icon-theme` ([20250501](https://packages.debian.org/trixie/papirus-icon-theme)), `gnome-themes-extra` ([3.28](https://packages.debian.org/trixie/gnome-themes-extra)) |
| Config override model | Defaults in `/usr/share/omarchy`, overrides in `~/.config`, hooks, `.bak` on reset | Image layers; state on `/data`; Space layouts saved on hub | No documented "your layer vs ours" contract; no hooks | Write the contract (section 5). Use `systemd-confext` for `/etc`, XDG dirs for user config. Package: `systemd` ([257](https://packages.debian.org/trixie/systemd), ships `systemd-sysext` and `systemd-confext`) |
| Dotfile backup | GNU Stow suggested | Export/import of box in progress (#1287) | Dotfiles not part of box export | `stow` ([2.4.1](https://packages.debian.org/trixie/stow)) or `yadm` ([3.5.0](https://packages.debian.org/trixie/yadm)); better: our kit file is the backup. `chezmoi` is **not in trixie** |
| Menu / one command | `omarchy` CLI mirrors every menu action | `onemind` CLI exists; gateway API; Spaces | A "customize" command group is missing | Add `onemind kit list/add/apply/remove/export` on top of the existing CLI (`docs/leap/dev/CLI.md`) |
| Package install by user | Pacman, AUR, Flatpak, AppImage | Flatpak on `/data` (approved), Market apps (k3s) | No CLI/tool route; base is read-only | Flatpak (`flatpak` [1.16.6](https://packages.debian.org/trixie/flatpak)) for desktop apps; `distrobox` for CLI; sysext for signed tool packs |
| Update | Snapshot, packages, migrations; channels stable/rc/edge/dev | RAUC A/B, health gate, signed releases, channels per update-signing design | Channels visible to the user? UNVERIFIED | Offer **stable** and **candidate** channels; no "edge" for the box |
| Rollback | Boot snapshot; home and config NOT rolled back | A/B rollback with health gate | Ours is automatic; user layers need a compatibility rule | Make user layers carry a version level so a bad one auto-disables (section 5) |
| Snapshots/backup | Snapshots only, not backups | restic, snapper in package list, backups roadmap | Parity or better | Keep; add kit layer to the backup set |
| AI tools | ~20 coding agents, default agent, crash to agent, skills, local models; **no approval** | Gateway with human approval (D-027, D-028); Synadia agent wire (D-042); Model Manager vision | Skills for agents to *make kits and themes* not yet shipped | Ship "kit-making skill" files so any agent can author a kit that our validator checks; approvals unchanged |
| Community sharing | Themes, plugins, games by git URL; extra-themes page by PR; Discord | Space kit file import; Market | No public registry or contribution guide for kits | Git registry (section 5) |
| Security of shared content | Themes strip executable files; plugins unsandboxed | Plugins sandboxed; kits validated, size-limited | Kits that touch `/etc` or install tools need a trust tier | Trust tiers: data kit, signed tool pack, unsigned (red label, approval needed) |
| Accessibility | None (says so) | Squeekboard on-screen keyboard in desktop packages | Opportunity | `orca` screen reader: check it in trixie before promising (UNVERIFIED); we already ship `squeekboard`, `espeak-ng` |
| Hardware support breadth | x86, ARM (Pi 4, DGX Spark, Snapdragon, Apple) | x86_64, arm64, Pi 5, Jetson | Fine | Keep |
| Offline / doomsday | Not a goal | Core goal (offline maps, local models, kits) | Ours wins | Offline kit registry mirror on the box (idea 7) |
| Server / apps / fabric | None | k3s, gateway, mesh, approvals | Ours wins | None |
| Documentation | 51-chapter manual in the repo, translated | `docs/` heavy, internal | No end-user "make it yours" guide | Write one page per user layer, in plain words |
| Live "try it" | Mac VM, Windows try-out, web try-out, `Space` for live session | Trial images (`os/assemble/trial-images.py`), `docs/learning/trial-box.md` | Not a one-click "try" | Use the trial image as the "Try OneMind" download |

## 5. Design proposal: community customization for an immutable image

### 5.1 The rule (plain words)
**The base is ours, signed and tested. Everything personal lives in layers that sit on top and can be switched off.** If an update makes a layer unsafe, the layer is switched off automatically and the box still boots. Omarchy cannot promise this: its issues show updates breaking user Hyprland config repeatedly (section 2).

### 5.2 The four user layers

| Layer | What it holds | Where it lives | Survives A/B update? | Mechanism (Debian 13) | Risk | Ship when |
|---|---|---|---|---|---|---|
| **A. Kits (data)** | Spaces, layouts, wallpapers, widgets, look/theme values, app lists | Hub database and `/data` (today) | Yes | Our kit schema, validator in `kitFile.ts` and `kits.py` | Low (data only, size-limited) | Now |
| **B. Flatpak apps** | Desktop apps | `/data/onemind/flatpak` | Yes | `flatpak` 1.16.6 | Low, sandboxed | Built (#1097) |
| **C. Config overrides** | Labwc/waybar/foot/mako/fuzzel files, env vars, small `/etc` tweaks | `/var/lib/confexts` (or a `/data` path linked there) | Yes if the extension still matches | `systemd-confext` (in `systemd` 257) | Medium (a bad file can break a service) | Next |
| **D. Tool packs** | Extra command-line tools or a second compositor (`sway`, `kitty`, `neovim`) not in the base | `/var/lib/extensions/*.raw` | Yes if the extension still matches | `systemd-sysext` + `mkosi` ([25.3](https://packages.debian.org/trixie/mkosi)) | Higher (code in `/usr`) | Later |
| (E.) Dev shell | Anything else, mutable | Home folder | Yes | `distrobox` + `podman` | Isolated | Optional |

### 5.3 Evaluation of the options you asked about

| Option | How it works (source) | Good | Bad | Verdict |
|---|---|---|---|---|
| **systemd-sysext** | Adds files to `/usr` and `/opt` at runtime with overlayfs on top of a read-only host; images searched in `/etc/extensions`, `/run/extensions`, `/var/lib/extensions`; may carry dm-verity signatures; each needs `extension-release` matching the host (`ID=`, and `SYSEXT_LEVEL=` or `VERSION_ID=`) ([systemd-sysext](https://www.freedesktop.org/software/systemd/man/latest/systemd-sysext.html)) | Base image untouched; remove = delete the file; **version mismatch after an update means it does not load**, which is the safety we want; can require our signature | Only `/usr` and `/opt`; the extension must be built against our exact trixie versions (use `mkosi`); no apt-style dependency solving on the box; Debian does not publish ready-made sysext images (UNVERIFIED: I found no Debian-published sysext archive) | **Use for signed tool packs, built by us or the registry's CI, later** |
| **systemd-confext** | Same idea for `/etc` only; mounted `nosuid`, default `noexec` ([same page](https://www.freedesktop.org/software/systemd/man/latest/systemd-sysext.html)) | Perfect for config overrides without touching the image; also versioned (`CONFEXT_LEVEL`) | Only `/etc`; users edit files inside a directory, not in place | **Use for config overrides** |
| **Plain `/etc` overlay** | A hand-made overlayfs on `/etc` | Simple | We would reinvent confext, without matching or signing | Do not build; use confext |
| **Home dotfiles** | `~/.config/...`, which XDG apps read after `/etc/xdg` ([Omarchy does exactly this](https://omarchy.org/manual/dotfiles/)) | Zero new tech; survives every update; the Omarchy pattern users already know | Not everything reads `~/.config`; users can break their own session | **Yes for per-user look and keybinds; keep a "reset to default" button** |
| **Kits as declarative bundles** | A signed/validated file that *says* what to apply (our Space kit and Market kit already do) | One file = share, back up, review, approve; matches D-041 | Needs a clear schema for each kit type; keep each file small | **The primary community unit** |
| **Community kit registry in git** | Public git repo with index and kit folders; install by URL (Omarchy installs themes and plugins from git URLs: [themes](https://omarchy.org/manual/making-your-own-theme/), [plugins](https://omarchy.org/manual/shell-plugins/)) | Anyone can propose via pull request; CI can validate; works offline when mirrored to the box | Needs moderation and a signing step | **Yes** |
| **Layering a package onto the image** (rpm-ostree style) | `rpm-ostree install` builds a new deployment with extra packages, persistent across upgrades ([rpm-ostree handbook](https://coreos.github.io/rpm-ostree/administrator-handbook/)) | Users get any distro package | Needs an ostree-style tool; not available for Debian/RAUC in trixie (`bootc` page is absent from trixie, `ostree` [2025.2](https://packages.debian.org/trixie/ostree) exists but is not our updater) | **Do not copy** (conflicts with RAUC A/B and signed image) |

### 5.4 How others do it (primary sources)

| Project | Model | Lesson for us |
|---|---|---|
| **Fedora Atomic / Silverblue** | Read-only base; users layer packages with `rpm-ostree install`; layered packages persist across upgrades; rollback swaps to the previous deployment; at most two deployments kept ([handbook](https://coreos.github.io/rpm-ostree/administrator-handbook/)) | Layering is popular but ties every update to the user's package set. Keep layering to *tool packs*, never the base |
| **Universal Blue / Bazzite** | Anyone derives an image with a Containerfile and GitHub Actions; images are OCI, hosted on ghcr.io, signed with sigstore (cosign); template: edit the `FROM` line and `build_files/build.sh`; users `bootc switch` to it ([universal-blue.org](https://universal-blue.org/), [image-template](https://github.com/ublue-os/image-template)) | **The best pattern for "work with us to improve it":** a template repo any member forks, CI builds and signs, we optionally promote to "verified". Our equivalent: a *kit template repo* |
| **Vanilla OS** | A/B root ("ABRoot") with atomic transactions between two partitions; updates by OCI images; `abroot pkg` builds a local OCI image with user changes applied on top of the default image, with `apt install -y` as the default add command ([ABRoot README](https://github.com/Vanilla-OS/ABRoot)). `apx` (apps in distrobox containers) page text unreadable: UNVERIFIED details ([apx manual](https://docs.vanillaos.org/docs/en/apx-manual)) | Closest to our shape (Debian-derived, A/B). Their user packages rebuild the root image: heavy. We prefer sysext (no rebuild) |
| **NixOS** | The whole system is declared in one configuration file ([NixOS manual](https://nixos.org/manual/nixos/stable/#sec-changing-config)); `nix-bin` is in trixie ([2.26.3](https://packages.debian.org/trixie/nix-bin)). Generations/rollback details not read: UNVERIFIED | The ideal for "declarative and shareable". Our kits are the small, friendly version. Do not ship Nix itself |
| **Endless OS** | Read-only root managed by OSTree, apps by Flatpak; offline update by USB with `flatpak create-usb` and `ostree` ([tech intro](https://support.endlessos.org/en/endless-os/tech-intro), [USB updates](https://support.endlessos.org/en/endless-os/usb-updates)) | Proof that Flatpak-on-immutable plus offline USB updates works for non-experts in low-connectivity places: our market |
| **GNOME OS** | Developers layer their own builds over the read-only `/usr` with systemd-sysext; a `sysupdate` variant ships beside the OSTree one ([blog](https://blogs.gnome.org/alatiera/2023/08/), [Codethink](https://www.codethink.co.uk/articles/2024/GNOME-OS-systemd-sysupdate/)) | Sysext in real use on an immutable desktop. Note: secondary sources, 2023 to 2024; current status UNVERIFIED |
| **systemd-sysupdate** | A/B or A/B/C updates of partitions and sysext images; server provides `SHA256SUMS` plus a detached `SHA256SUMS.gpg`; marked experimental ([sysupdate.d](https://www.freedesktop.org/software/systemd/man/latest/sysupdate.d.html), [sysupdate](https://www.freedesktop.org/software/systemd/man/latest/systemd-sysupdate.html)) | A fit for *delivering signed tool packs*; not a replacement for RAUC |

### 5.5 Proposed model, concrete

```
SIGNED BASELINE (ours)     RAUC A/B slot, read-only, health-gated      <- only we change this
   |
   +-- /usr/share/onemind/defaults   (package-owned: waybar, labwc, foot, mako, fuzzel defaults)
   |
USER LAYERS (survive updates)
   +-- kits            data, validated, shown in Spaces / Settings
   +-- ~/.config       per-user look and keybinds (XDG order: user beats /etc/xdg beats defaults)
   +-- confext         /etc overrides, matched to the OS version
   +-- sysext          signed tool packs (kitty, tmux, neovim, sway), matched to the OS version
   +-- flatpak         desktop apps, sandboxed, approved by the owner
```

**Rules**
1. **Defaults are never edited in place.** Same as Omarchy ("`/usr/share/omarchy` is package-owned", [dotfiles](https://omarchy.org/manual/dotfiles/)). Ours lives in the read-only image; user changes live elsewhere.
2. **Every user layer carries an OS match (`ID`, `VERSION_ID` or a level).** After an update that changes the match, the layer is not merged and the dashboard shows "this kit needs an update by its author", while the baseline boots normally. This is sysext/confext's built-in behaviour ([systemd-sysext](https://www.freedesktop.org/software/systemd/man/latest/systemd-sysext.html)). Omarchy's migrations run once and are not undone by a rollback ([snapshots](https://omarchy.org/manual/system-snapshots/)); ours must be re-evaluated at every boot instead.
3. **The health gate also checks the layers.** If the first boot after an update fails with layers on, RAUC rolls back as it does today, and the next boot tries with layers off (a "safe mode" for customization). `os/gate/onemind-health-gate` is the place to add this (design, not built).
4. **Trust tiers** (copying Omarchy's "installed themes drop executable files", [themes](https://omarchy.org/manual/making-your-own-theme/)):

| Tier | What it may contain | Who signs it | Approval on the box |
|---|---|---|---|
| Data kit | Layout, colours, wallpapers, widget lists, app lists | Registry CI after validation | Owner taps Apply |
| Config kit | Text config for named files only (an allow-list: waybar, labwc, foot, mako, fuzzel) | Registry CI + a human maintainer | Owner approval via gateway |
| Tool pack | A sysext image | A human maintainer, our key, dm-verity | Owner approval; tier shown as higher risk |
| Unverified | Anything from a git URL | Nobody | Red label; read-only preview; owner approval; AI can never apply it (D-027) |

5. **Everything goes through the gateway** so "every change is an approval" (D-016/D-027) still holds. Kits are applied by the owner, not by the AI.

### 5.6 How a contributor proposes something

| They want to | Route | Reviewed by | Lands as |
|---|---|---|---|
| Share a look, layout or Space | Fork the **kit template repo**, add a folder, open a PR | CI validator (the same code as `kitFile.ts`) + a maintainer | Data kit in the registry |
| Share config tweaks or keybinds | Same, config kit with an allow-list | CI + human | Config kit |
| Add a package to the **base** | PR editing `os/rootfs/packages/debian-common.txt` (or board list) with: Debian trixie package link, size, licence, why it is not a kit/Flatpak/sysext, who needs it | Maintainer + the "Debian native first" rule (founder 2026-12-06) + Opus gate | Base image, next release train |
| Add a tool not in Debian | A tool pack recipe (mkosi file) in the registry | Maintainer + licence check | Signed sysext |
| Add a desktop app | Flatpak on Flathub, referenced from a kit (Flathub availability per app: UNVERIFIED) | Owner approval on the box | Flatpak |
| Fix the baseline | PR to this repo as today (tests, DCO sign-off, change fragment) | Existing gate | Release train |

**Rules that keep the baseline signed and tested:** the baseline CI never includes user layers; layers are built and tested in their own CI against the *latest release candidate image* (so authors learn about breakage before users do); only maintainers' keys sign anything shown as "verified". Universal Blue's template-plus-signing flow is the closest primary-source model ([image-template](https://github.com/ublue-os/image-template)).

### 5.7 What to build first (small)
1. Publish the **layer contract** (this section 5.5) as a one-page user doc.
2. Add a **Look kit** type (theme colours, icon theme, font, wallpaper), starting from the dashboard tokens.
3. Create the **kit template repo** and a **registry repo** with CI that runs the existing validators.
4. Add `onemind kit` CLI commands.
5. Prototype **one confext** (a user `waybar` override) in the VM lane; prove the "mismatch means it does not load" behaviour before promising it.
6. Only then prototype **one sysext** (`tmux` + `neovim`) built with `mkosi`, signed with a non-release key.

## 6. "Runs on almost anything"

| Question | Omarchy | OneMind OS | Source |
|---|---|---|---|
| Minimum RAM/CPU | Not stated | **Not stated in the repo** (searched `docs/DECISIONS.md`, `docs/HARDWARE.md`, `docs/leap/core/IMAGES.md`, `docs/leap/ROADMAP.md`) | [Omarchy getting started](https://omarchy.org/manual/getting-started/) |
| Oldest test hardware | "Older computer" (no model) | Beelink U55: Core i3-5005U (2015, 2 cores), 8 GB, used as "minimum-spec / old hardware test"; Dell Latitude 5540, 16 GB as main x86 test box | `docs/HARDWARE.md` |
| Debian floor | n/a | Debian 13 install: 1 GB min / 2 GB recommended with a desktop; 4 GB min disk without desktop, 10 GB with | [Debian trixie installation guide](https://www.debian.org/releases/trixie/amd64/ch03s04.en.html) |
| Kubernetes floor | n/a | k3s server: 2 cores and 2 GB; agent: 1 core and 512 MB; SD/eMMC not recommended for etcd | [k3s requirements](https://docs.k3s.io/installation/requirements) |
| Compression of memory | n/a | zram swap already on | `os/rootfs/layers/base/etc/systemd/zram-generator.conf` |

**Honest reading:** a 2 GB laptop can run *Debian with a light desktop*, but not our full stack (k3s server + gateway + NATS + desktop). The founder's "small old laptop" is plausible only as one of three roles below.

### 6.1 Proposed profiles (decision for Zeus, not decided)

| Profile | Target | What runs | RAM guess |
|---|---|---|---|
| **Full box** (today) | N150 mini PC, 16 GB | Everything: k3s, apps, gateway, desktop | 8 GB+ comfortable |
| **Desktop only / Leaf** | Old laptop 2 to 4 GB | `labwc` + `waybar` + `foot` + browser, joins a hub; **no k3s server** (k3s agent needs 512 MB, or no k3s at all) | 2 GB works; UNVERIFIED for our exact image |
| **Light box** | 4 GB machine as a small hub | Gateway + NATS + a few apps; either k3s server at 2 GB or no k3s | needs measurement |

### 6.2 What a low-RAM, old-CPU profile needs
| Need | Debian 13 answer | Status |
|---|---|---|
| Light compositor | `labwc` is already a small stacking compositor; alternatives `openbox` ([3.6.1](https://packages.debian.org/trixie/openbox)) for X11, `i3` ([4.24](https://packages.debian.org/trixie/i3)), `lxqt-core`/`xfce4` full desktops ([33.2](https://packages.debian.org/trixie/lxqt-core), [4.20.1](https://packages.debian.org/trixie/xfce4)) | We are already on the light option |
| Light browser | Chromium is heavy; `chromium` is in our list. Alternative lighter browsers: check `epiphany-browser` or `falkon` in trixie first (UNVERIFIED) | Measure the dashboard in Chromium vs. alternatives on the U55 |
| Compressed swap | `systemd-zram-generator` ([1.2.1](https://packages.debian.org/trixie/systemd-zram-generator)) | Already shipped |
| Memory-aware services | Only start what the role needs (our `services.yaml` already lists units by role: `os/rootfs/layers/onemind/usr/lib/onemind/services.yaml`) | Extend with a "leaf desktop" role |
| Lazy or no k3s | k3s is not socket-activated; "lazy k3s" is UNVERIFIED. The alternative is running apps as **podman** services (`podman` [5.4.2](https://packages.debian.org/trixie/podman)), which departs from D-007's stack | Needs a founder decision; do not start without one |
| Fast storage warning | k3s docs: use an SSD; SD/eMMC cannot handle etcd IO | Already known for Pi 5 hubs (`docs/leap/core/IMAGES.md`) |
| Boot time and size | Image size and slot size (4 GiB system slots on cloud boards, `docs/leap/core/CLOUD-IMAGES.md`) | Check against 16 to 32 GB laptop disks |

### 6.3 The 32-bit question (i386 in trixie)
- **Debian 13 has no official kernel and no installer for i386.** The release notes say: "there is no official kernel and no Debian installer for i386 systems"; i386 "is now only intended to be used on a 64-bit (amd64) CPU"; it "will not run successfully on most of the 32-bit CPU types that were supported by Debian 12". ([release notes: issues](https://www.debian.org/releases/trixie/release-notes/issues.html))
- A partial i386 *userland* exists to run old 32-bit programs on a 64-bit machine. ([what's new](https://www.debian.org/releases/trixie/release-notes/whats-new.html))
- **Therefore:** a 32-bit-only laptop (e.g. pre-2005 Pentium M/Atom N270 class) cannot run OneMind OS. Any 64-bit x86 laptop (about 2007 onward) can, subject to RAM. This is a clear, honest line to publish; Omarchy is on Arch, which also dropped i686 (UNVERIFIED here; I did not check Arch's page).
- 32-bit ARM: `armhf` is a supported Debian architecture and k3s supports `armhf`, but our boards build only arm64 and amd64 images (`os/boards/`). Not worth adding. `armel` ends with trixie ([release notes](https://www.debian.org/releases/trixie/release-notes/issues.html)).
- Kernel is the 6.12 series ([what's new](https://www.debian.org/releases/trixie/release-notes/whats-new.html)), which helps old GPUs and Wi-Fi chips; driver firmware list is `os/rootfs/firmware/debian-amd64.txt`.

## 7. Top 12 ideas to take, in order

| # | Idea (small next step) | Why | Debian mechanism |
|---|---|---|---|
| 1 | **Write the "Layers" one-pager**: what is ours, what is yours, what survives updates | Founder's ask in one document; Omarchy has this in its dotfiles chapter | none (doc) |
| 2 | **Measure and publish a hardware floor**: boot the image on the 2015 i3 with 2, 4, 8 GB and record desktop, gateway and k3s RAM | Omarchy publishes none; we can be the honest one | `free`, `htop` already in image |
| 3 | **Look kit v1**: one `colors.toml` drives waybar, foot, mako, fuzzel, labwc, GTK, dashboard tokens | Omarchy's best trick; fits D-041 ("customization is key") | Python 3 already in image; `papirus-icon-theme`, `gnome-themes-extra` |
| 4 | **Terminal comfort kit**: add `tmux`, `kitty`, `alacritty`, `neovim`, `fzf`, `ripgrep`, `zoxide`, `starship`, `btop`, `fastfetch`, `lazygit` as optional | Answers "several terminals" and the CLI feel | all in trixie (links in section 4) |
| 5 | **Kit template repo + registry repo** with CI using our validators, a plain contribution guide, and a theme naming rule like `onemind-<name>-kit` | Universal Blue's template pattern; Omarchy's git-URL sharing | git; `kitFile.ts`, `kits.py` |
| 6 | **`onemind kit` CLI**: list, add from git URL, preview, apply, remove, export | Omarchy's "one command mirrors the menu" | existing CLI |
| 7 | **Offline registry mirror on the box**: the box pulls the signed registry index when online and serves it on the LAN | Ours is offline-first; Omarchy is not | `rsync`, `restic` already in image |
| 8 | **Add `distrobox` + `podman`** as an optional "dev shell" so power users never need to change the base | Gives the freedom without touching the image | `distrobox` 1.8.1.2, `podman` 5.4.2 |
| 9 | **Prototype one confext** (`waybar` override) in the VM lane and prove version-mismatch behaviour and the health gate fallback | Makes "survives A/B updates" true, with evidence | `systemd-confext` (in `systemd` 257) |
| 10 | **"Try OneMind" live boot** from the existing trial image | Top "feature request" shape in Omarchy's issues (live ISO, 31 votes) | `live-build` 1:20250505 or our assembler |
| 11 | **Kit-authoring skill for agents** (a plain file telling any AI agent how to write a valid kit and run the validator), with approval left to humans | Omarchy ships agent skills for themes and plugins, but without approval; ours keeps D-027 | none |
| 12 | **Prototype one sysext tool pack** (`tmux` + `neovim`) built with `mkosi`, signed with a test key | Needed only after 9 works; proves the signed tool-pack tier | `mkosi` 25.3, `systemd-sysext` |

## 8. What NOT to copy, and why

| Do not copy | Why |
|---|---|
| **Omarchy's fixed look and tiling desktop** | Founder rejected it (D-041). Copy the *pattern* (one colour file to themes), not the look |
| **Hyprland and Quickshell** | Neither is in trixie (package pages returned "Error": [hyprland](https://packages.debian.org/trixie/hyprland), [quickshell](https://packages.debian.org/trixie/quickshell)). Shipping them would break "Debian native first" and our signed-image story |
| **Rolling release** | Their top issues are updates breaking configs. We ship a tested, pinned baseline (`os/rootfs/debian.args`) |
| **Pacman/AUR-style open install** | The AUR is unvetted ("Anyone can upload", [manual](https://omarchy.org/manual/other-packages/)). Our community packages must go through the trust tiers in 5.5 |
| **Unattended AI agents with no approval** | Omarchy agents "run in modes that don't stop to ask for approval" ([AI](https://omarchy.org/manual/ai/)). Conflicts with D-027/D-028 (AI never actuates without human approval) |
| **Unsandboxed third-party plugins** | Omarchy plugins run "with everything your user account can reach" ([plugins](https://omarchy.org/manual/shell-plugins/)). Ours stay sandboxed (plugin decision, `docs/leap/dev/PLUGIN-SDK.md`) |
| **Passwordless sudo/boot toggles** | Optional and risky even by Omarchy's own words ([security](https://omarchy.org/manual/security/)); conflicts with our permission-modes decision |
| **Snapshots as the only safety net** | Omarchy snapshots skip `/home`, and rollback does not undo migrations ([snapshots](https://omarchy.org/manual/system-snapshots/)). We keep A/B + health gate + layer match |
| **Migrations that run once** | They drift from state after a rollback (same page). Use declarative layers checked at every boot |
| **Their name, logo, brand and shipped wallpapers/themes** | Their brand and trademark terms are UNVERIFIED (I did not read the project Brand page). Theme colour schemes are mostly third-party works (Catppuccin, Gruvbox, Nord...) with their own licences; wallpaper licences UNVERIFIED |

### Licence note
- **Omarchy's licence: MIT** ([repo](https://github.com/omacom/omarchy), [LICENSE](https://github.com/omacom/omarchy/blob/quattro/LICENSE)). MIT is permissive and Apache-2.0 compatible, so small code snippets could legally be reused with the copyright notice kept in a `THIRD_PARTY` notice (see `os/rootfs/notices/third_party_notices.py`).
- **Our rule stays stricter:** copy patterns, not code, and never branding or assets. D-041 rejected the look. If a snippet is ever reused, the PR must name it and add the notice.
- **Never pull in code from AUR packages or GPL/AGPL sources** into our Apache-2.0 tree. GPL tools installed as separate programs from Debian are fine, as with Samba (D-017). Check each Debian package's copyright file before shipping (UNVERIFIED here for tmux, neovim, kitty).

## 9. Not verified (honest list)
- Omarchy minimum RAM/CPU: not stated anywhere I could read (getting started, supported hardware, FAQ, repo manual grep).
- Whether `plugins.omarchy.org` exists today (named in `docs/learning/02-omarchy.md`; not re-checked).
- Omarchy's brand/trademark terms and the licences of bundled wallpapers.
- Vanilla OS `apx` details and `/etc` handling; NixOS generations and rollback text; GNOME OS current sysupdate status; Fedora Silverblue docs page (blocked by bot protection).
- Debian-published sysext images; availability of `orca`, lighter browsers, and Flathub entries for Obsidian, Signal and LocalSend.
- Where user home and dotfiles physically live on our image today, and how `snapper` is used.
- Whether Arch dropped 32-bit x86 (not checked here).
- Our image's real memory use on a 2 to 4 GB machine (nothing measured in the repo).

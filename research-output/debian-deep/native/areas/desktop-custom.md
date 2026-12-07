# Desktop, terminals and customization: what Debian 13 gives OneMind

**Date:** 2026-12-07. **Build step:** D-041 (Spaces and kits), D-016 (the dashboard is the desktop), D-007 (Debian 13 base), the "Debian native first" rule (2026-12-06).
**Evidence:** every name, version, section and size comes from the shared Debian index (trixie = Debian 13, trixie-backports, forky = Debian 14 test). Sizes are *installed* size of the listed packages only, **not** their dependencies. Licences were read from each package's `debian/copyright` on sources.debian.org on 2026-12-07; anything I could not read is marked UNVERIFIED. This is not legal advice.

**Words used here.** *Compositor* = the program that draws windows on a Wayland screen (labwc is ours). *Kit* = a named set of packages a person can add. *Tool pack* = a signed systemd-sysext layer (a read-only add-on that overlays `/usr` without touching the signed base; we already have the guard, `os/rootfs/layers/base/usr/lib/onemind/sysext-guard`). *Backports* = newer builds of some packages offered for Debian 13 by Debian itself.

## (a) Answer first: what Debian 13 gives us natively here

1. **Almost everything a power-user desktop needs is in Debian 13 `main` (free software):** 1,053 of the 1,073 packages in the `x11` section of Debian 13 are `main` (the other 20 are `non-free` or `contrib`, for example nvidia-driver and displaylink-driver, which we never ship), and the Wayland/wlroots family (sway, labwc, wayfire, waybar, foot, fuzzel, mako, grim, slurp, swaylock, wayvnc, kanshi, cliphist, wlsunset, wob) is all there.
2. **We already use the right core:** labwc + waybar + fuzzel + mako-notifier + foot + greetd/tuigreet + swaylock/swayidle + wayvnc + grim + xdg-desktop-portal(-wlr, -gtk) + squeekboard. It is small and sovereign. The gaps are the *finishing* pieces: fonts, emoji, a polkit agent, clipboard history, screenshot editing, input methods, accessibility, themes.
3. **Terminals:** foot (ours), kitty, alacritty, konsole, gnome-terminal/gnome-console, tilix, terminator, xfce4-terminal, lxterminal, xterm, rxvt-unicode, terminology, cool-retro-term, guake/yakuake; multiplexers tmux, screen, byobu. The fashionable ones (Ghostty, WezTerm, Zellij, Tabby, Hyper, Contour) are **not** in Debian.
4. **Theming is thin but enough:** Papirus, Arc, Orchis, Breeze, Numix, Adwaita(-dark), Kvantum, qt6ct, nwg-look, Bibata and DMZ cursors, Inter/JetBrains Mono/Fira Code/Cascadia/Hack/Noto/Atkinson/OpenDyslexic fonts. Catppuccin, Gruvbox, Nord, Dracula themes and Nerd Fonts are **not** packaged; we ship them ourselves as data (a theme is only colour and image files, so this is cheap).
5. **Newer or fashionable pieces come from backports or Debian 14:** Hyprland and its tools plus Quickshell are in **trixie-backports** (Hyprland 0.55.2); labwc 0.20.3, sway 1.12, foot 1.28, waybar 0.15, kitty 0.48 are in **forky**. niri, river, COSMIC, eww, AGS are in no Debian suite.

## What our image does today (read from the repo)

| Part | We ship | Where |
|---|---|---|
| Compositor | labwc 0.8.3 (GPL-2), cage for the kiosk | `os/boards/x86_64-efi/packages-debian.txt` |
| Login | greetd + tuigreet; kiosk user auto-starts | `os/rootfs/layers/desktop-pc/etc/greetd/config.toml` |
| Bar, launcher, notices | waybar, fuzzel, mako (OneMind colours) | `.../etc/xdg/waybar`, `.../xdg/fuzzel`, autostart |
| Terminal | foot, started by `onemind-desktop terminal`; font `monospace` | `.../etc/xdg/onemind-foot/foot.ini` |
| Look | GTK theme "OneMind" (Adwaita dark + our colours), Adwaita icons, DejaVu Sans only | `.../usr/share/themes/OneMind`, `.../gtk-3.0/settings.ini` |
| Lock, idle, screens | swaylock, swayidle, kanshi, wlr-randr, wlopm, brightnessctl | `packages-debian.txt` |
| Remote, touch | wayvnc, squeekboard, lisgd (edge swipes) | same |
| Apps | Thunar, xarchiver, Chromium, Flatpak (exports under `/data`) | same |
| Dashboard screens | `terminal` (state unavailable), `display`, `desktop-apps`, `spaces`, `settings` | `dashboard/src/screens/`, `docs/map/features.json` |

**Gaps I found in the image list:** no font beyond DejaVu (no emoji, no Noto, no Liberation); **no polkit agent** (a GUI app asking for a privileged action has nobody to ask on labwc; I found no `polkit` or `pkexec` use under `os/rootfs/layers/desktop-pc`); no clipboard history; no screenshot editor or region picker; no input method; no screen reader or magnifier.

## (b) Add to the base image (small, universally useful)

Total for this table: **66.9 MB installed** (direct packages only). All `main`.

| Package | Version | Component | Size MB | Licence | What it gives a OneMind box |
|---|---|---|---|---|---|
| fonts-noto-core | 20201225-2 | main | 41.55 | OFL-1.1 | No "tofu" boxes for most world scripts in the dashboard, Chromium, Thunar |
| fonts-noto-color-emoji | 2.051-0+deb13u1 | main | 10.75 | Apache-2.0 (some SIL-1.1) | Colour emoji in Chromium, chat, Legacy replies |
| fonts-liberation | 1:2.1.5-3 | main | 4.19 | OFL-1.1 | Same widths as Arial/Times/Courier so office files and web pages lay out right |
| fonts-jetbrains-mono | 2.304+ds-5 | main | 7.29 | Apache-2 | A good terminal font for foot (replaces plain `monospace`) |
| cliphist | 0.5.0-1+b9 | main | 2.02 | GPL-3.0 | Clipboard history on top of wl-clipboard (ours); text and images |
| wlsunset | 0.3.0-1 | main | 0.04 | Expat (MIT) | Night light on a schedule; no outside lookup needed if lat/long are typed |
| wob | 0.14.2-1 | main | 0.06 | ISC | On-screen bar for volume and brightness |
| swappy | 1.5.1-2 | main | 0.15 | Expat | Draw on a screenshot (grim is ours) |
| slurp | 1.5.0-1 | main | 0.07 | Expat | Pick a screen region for grim and wf-recorder |
| wf-recorder | 0.5.0-2 | main | 0.15 | Expat | Record the screen (see licence flag: video codecs) |
| wdisplays | 1.1.1-1+b2 | main | 0.16 | GPL-3+ | Drag-and-drop screen layout; its result feeds a kanshi profile (ours) |
| lxpolkit | 0.5.6-2 | main | 0.05 | GPL-2+ | The missing polkit agent (GTK3, tiny); lets Thunar, disks and Flatpak portals ask for a password |
| xdg-terminal-exec | 0.12.3-1 | main | 0.06 | GPL-3+ | One standard way to say "open the user's default terminal"; lets a person swap foot for kitty |
| xdg-user-dirs | 0.18-2 | main | 0.37 | GPL-2+ (MIT-style on some files) | Creates Documents/Pictures/Downloads names that file pickers expect. Licence read from a free-text copyright file, not a machine-readable one |
| libnotify-bin | 0.8.6-1 | main | 0.04 | LGPL-2.1+ | `notify-send` for scripts and automations into mako |

Not recommended for base: gnome-keyring (4.25 MB, GPL-2+; Chromium would use it, but OneMind keeps secrets in the gateway vault), swayosd (20.87 MB, Rust, GPL-3; wob is 340 times smaller), flameshot (3.36 MB, GPL-3+; its copyright file also lists a "Commercial" stanza I did not trace: UNVERIFIED).

## (c) Kits for this area

Delivery words: **base image** = in the signed A/B image; **tool pack** = signed systemd-sysext layer; **offline pack** = files on a USB or the box's `/data` that a person installs without internet; **app container** = k3s or Flatpak.
Sizes are `q.py size` totals (direct packages only; dependencies come on top and the pack builder must bundle those not in the base).

| Kit | Packages (all `main`, trixie) | Size | Licences | Delivery |
|---|---|---|---|---|
| **1. Terminal Pro** | tmux 3.5a-3, fish 4.0.2-1, starship 1.22.1-5, fzf 0.60.3-1+b2, zoxide 0.9.7-1+b1, bat 0.25.0-2+b2, ripgrep 14.1.1-1+b4, fd-find 10.2.0-1+b5, btop 1.3.2-0.1, fastfetch 2.40.4+dfsg-1, lf 34+ds-2+b1, atuin 18.6.1-1+b1, foot-themes 1.21.0-2, tmux-themepack-jimeh 1.1.0-1, fonts-jetbrains-mono, fonts-firacode 6.2-2, fonts-cascadia-code 2407.24-1, alacritty 0.15.1-3, kitty 0.41.1-2+deb13u2 | **115.9 MB** | MIT, ISC, Expat, Apache-2.0, GPL-2 (fish), GPL-3+ (kitty), OFL-1.1 fonts, WTFPL (theme pack) | Tool pack |
| **2. Look and Theme** | papirus-icon-theme 20250501-1, arc-theme 20221218-1, orchis-gtk-theme 2024-11-03+ds-1, breeze-gtk-theme 6.3.4-1, dmz-cursor-theme 0.4.5.2, qt6ct 0.10-2+b1, qt-style-kvantum + qt6-style-kvantum + qt-style-kvantum-themes 1.1.4-3, adwaita-qt6 1.4.2-3+b4, nwg-look 1.0.2-1+b3, azote 1.14.1-1, swaybg 1.2.1-1, fonts-inter-variable 4.1+ds-1. *Optional extra:* bibata-cursor-theme 2.0.6-1 (+173.6 MB) | **231.6 MB** (405 MB with Bibata) | GPL-3, GPL-3+, LGPL-2.1+, GPL-2+, OFL-1.1, Apache-2.0, BSD-2 | Tool pack for the apps; the theme *files* (colours, wallpapers) as a Spaces kit (data only) |
| **3. Access and Input** | orca 48.1-1+deb13u2, speech-dispatcher 0.12.0-5, brltty 6.7-3.1+deb13u5, kmag 4:25.04.0-1, magnus 1:1.0.3-4, wvkbd 0.15-1, fonts-atkinson-hyperlegible, fonts-opendyslexic 20160623-4, fcitx5 5.1.12-2 + frontend-gtk3/gtk4/qt6 + fcitx5-config-qt, engines: fcitx5-mozc (Japanese), fcitx5-hangul (Korean), fcitx5-chinese-addons (Chinese), fcitx5-anthy; fonts-noto-cjk 1:20240730+repack1-1 | **149.7 MB** (fonts-noto-cjk alone is 89.1 MB; drop it for 60.6 MB) | LGPL-2.1+ (orca, fcitx5), LGPL-2.1+ / GPL-2+ / GPL-3+ with exception (speech-dispatcher), GPL-3+ (wvkbd), BSD-3 (mozc), CC-BY-3.0 + Bitstream (OpenDyslexic), OFL-1.1; brltty, kmag, magnus licence UNVERIFIED | Tool pack (screen reader and input methods); fonts as offline pack by language |
| **4. Power Desktop (tiling choice)** | *In Debian 13:* sway 1.10.1-2, swayosd 0.1.0-5, sway-notification-center 0.11.0-1, autotiling 1.9.3-1, rofi 1.7.5-0.1+b2, wlogout 1.2.2-1, swayimg 3.8-1+b1, grimshot 1.10.1-1, swaysome 2.1.2-1+b4 (wdisplays is in base). *From trixie-backports:* hyprland 0.55.2+ds-1~bpo13+1, hyprlock 0.9.6, hypridle 0.1.8, hyprpaper 0.8.4, hyprpicker 0.4.8, hyprsunset 0.4.0, hyprpolkitagent 0.1.3, xdg-desktop-portal-hyprland 1.4.1, quickshell 0.3.0, hyprlauncher 0.1.6 | **25.3 MB** (Debian 13) + **28.0 MB** (backports) | Expat/LGPL-2.1+ (sway), GPL-3 (swayosd, swaync), BSD-3-Clause with some HPND/Expat/LGPL-2.1+ parts (Hyprland and the Hypr* tools), BSD-3-Clause plus LGPL-3.0-only parts (quickshell) | Tool pack (one per compositor; the person picks one at the greeter) |

**Why these four.** Kit 1 serves developers and Omarchy-style users; Kit 2 is the "make it mine" promise of D-041; Kit 3 is the one that decides whether a box can be sold to schools, offices and public buyers; Kit 4 answers "tiling like Omarchy" without leaving Debian. Remote desktop and capture are covered below and need no kit.

**Remote desktop, capture (no kit needed).** wayvnc 0.9.1-1 (ISC, ours) already shares the screen. Add-ons if wanted: freerdp3-wayland 3.15.0+dfsg-2.1+deb13u3 (RDP client, Apache-2.0 base), remmina 1.4.39+dfsg-1+deb13u1 (GPL-2+ with SSL exception), gnome-remote-desktop 48.1-4 (GPL-2+, GNOME session only), waypipe 0.9.2-1 (Expat; runs one Wayland app over SSH), novnc 1:1.6.0-2 (browser VNC client; licence UNVERIFIED), obs-studio 30.2.3+dfsg-3 (GPL-2+), kooha 2.3.0-5 (GPL-3+). Session lock is covered by swaylock + swayidle (ours); xdg-desktop-portal-wlr 0.7.1-2 gives screen-share to Chromium and Flatpak apps.

## (d) Coming in Debian 14 (forky) or backports

| Item | Debian 13 | trixie-backports | forky (Debian 14 test) |
|---|---|---|---|
| labwc (our compositor) | 0.8.3-1 | not offered | **0.20.3-1**, plus labwc-tweaks 0.2.0-1, labwc-menu-generator 0.2.0-3 |
| sway | 1.10.1-2 | not offered | 1.12-2 |
| foot | 1.21.0-2 | not offered | 1.28.0-1 |
| waybar | 0.12.0-1 | not offered | 0.15.0-1+b2 |
| fuzzel | 1.12.0+ds-1 | not offered | 1.15.0+ds-1 |
| mako-notifier | 1.10.0-1 | not offered | 1.11.0-1 |
| wayvnc | 0.9.1-1 | not offered | 0.10.1-1 |
| tuigreet | 0.9.1-5 | not offered | 0.11.1-1 |
| kitty / alacritty | 0.41.1 / 0.15.1 | not offered | 0.48.2-2 / 0.17.0-2 |
| tmux | 3.5a-3 | 3.7c-1~bpo13+1 | 3.8-1 |
| orca (screen reader) | 48.1-1+deb13u2 | **51.2-1~bpo13+1** | 51.2-1 |
| fcitx5 | 5.1.12-2 | not offered | 5.1.23-1 |
| greetd | 0.10.3-4 | 0.10.3-7~bpo13+1 | 0.10.3-7 |
| xdg-desktop-portal | 1.20.3+ds-1 | not offered | 1.22.1+ds-1 |
| Hyprland family, Quickshell | absent | **yes** (see Kit 4) | hyprland 0.57.2+ds-1, quickshell 0.3.2-1 |
| Only in forky | absent | absent | gpu-screen-recorder-cli 5.13.8-2, hyprshade 5.0.0-1.1, nwg-dock 0.4.3-1, rofimoji 6.7.0+dfsg-1, niri-companion 5.0.0-1 (no niri itself) |
| Gone in forky | wayfire 0.9.0-5 | n/a | not found in the index (UNVERIFIED reason) |

Other backports worth knowing: ydotool 1.0.4-2~bpo13+1 (type and click for automation), onboard 1.4.4.6+ds-1~bpo13+1, waydroid 1.6.3+ds-3~bpo13+1, freerdp-sdl 3.33.1+dfsg-3~bpo13+1.
**Caution:** backports have no promise of long security support beyond what the maintainer gives; ship them only in a tool pack, never in the base. A sysext built for Debian 13 stops matching on a base change (docs/learning/debian-14-migration.md), so each kit pack is rebuilt per base.

## (e) Not in Debian 13 (people expect them)

| Expected | Status | Native alternative or our path |
|---|---|---|
| Ghostty, WezTerm, Zellij, Tabby, Hyper, Contour, Warp (the terminal) | In no Debian suite | foot, kitty, alacritty + tmux. Path if demanded: Flatpak (if upstream publishes) or a signed vendor tool pack; check each licence first |
| niri, river, dwl, hikari, miracle-wm, COSMIC (cosmic-comp, cosmic-term, cosmic-session) | In no suite | labwc, sway, wayfire (trixie only), Hyprland (backports). COSMIC would be a source rebuild; Rust-heavy, UNVERIFIED effort |
| Hyprland | Backports only | Kit 4 (backports), not the base |
| eww, AGS, ironbar, sfwbar, nwg-panel, nwg-drawer | In no suite | waybar (ours). Quickshell (backports) is the Debian route to "custom shell" widgets |
| anyrun, walker, ulauncher, albert | In no suite | fuzzel (ours), wofi, tofi, bemenu, rofi, hyprlauncher (backports) |
| swaync, mako (by those names) | Different Debian names | **sway-notification-center** and **mako-notifier** |
| swaylock-effects | In no suite | swaylock (ours) or hyprlock (backports) |
| swww, wpaperd, waypaper, hyprshot, grimblast, satty, wl-screenrec, wlr-which-key, wl-kbptr, wluma, shikane, way-displays, xwayland-satellite, lswt, gowall | In no suite | swaybg, azote, grim + slurp + swappy, kanshi, wdisplays; xwayland (ours) for X apps |
| pywal, wallust, matugen (colours from a wallpaper) | In no suite | Our own small colour generator feeding the GTK, foot, waybar, fuzzel files (we already template them); matches the Omarchy "one colour file" idea |
| Nerd Fonts | In no suite | Ship a data kit; Debian has fonts-powerline 2.8.4-1 and fonts-font-awesome |
| Catppuccin, Gruvbox, Nordic, Dracula, Materia GTK themes; Capitaine and Oxygen cursors | In no suite | Orchis, Arc, Numix, Breeze, Papirus in Kit 2; community colour kits as data files |
| yazi, nushell, helix, zed, lapce | In no suite | lf, ranger, nnn, fish, neovim, micro |
| RustDesk, Sunshine, Moonlight, adw-gtk3, kvantum-manager (old name) | In no suite | wayvnc/remmina/freerdp; qt-style-kvantum (this *is* Kvantum in Debian) |
| Ubuntu font, Microsoft core fonts | Not free | fonts-ubuntu is `non-free`; ttf-mscorefonts-installer is `contrib` and downloads Microsoft files: do not ship (sovereign rule) |

## (f) Name traps

| Looks like | Really is |
|---|---|
| `warp` | GNOME Warp, a file-transfer tool, **not** the Warp terminal |
| `rio` | A Diamond Rio MP3 player controller, **not** the Rio terminal |
| `st-console` | Statistics from the command line, **not** the suckless `st` terminal (no `st` package exists) |
| `peek` | GIF recorder; maintainer is the Debian QA Group (orphaned); not a Wayland-first tool; use wf-recorder |
| `light` | A backlight control tool, not a light theme |
| `mako` | No package of that name exists in Debian; `python3-mako` is a Python template engine. The notification daemon is **mako-notifier** |
| `swaync` | Debian name is **sway-notification-center** |
| `kde-connect` | Debian name is **kdeconnect** (7.99 MB, phone link) |
| `policykit-1` | Gone; now **polkitd** and **pkexec** (126-2). The agent is a separate package (lxpolkit, mate-polkit, hyprpolkitagent) |
| `qt6-style-kvantum`, `qt-style-kvantum` | The same Kvantum, split by Qt version |
| `i3` | A metapackage (0.01 MB); the window manager is `i3-wm` |
| `wl-beta` | A mail reader for Emacs, nothing to do with Wayland |
| `compton` | Old X11 compositor; `picom` is the maintained one (X11 only, not for labwc) |
| `onboard` | On-screen keyboard that leans on X11/GTK; on our Wayland touch screen squeekboard (ours) or wvkbd are the fit (onboard on Wayland: UNVERIFIED) |
| `fonts-ibm-plex` | Section **contrib**, not main |

## (g) Licence flags for this area (not legal advice)

| Flag | Where | What it means for a combined product |
|---|---|---|
| **GPL-2 only** | labwc (ours), fish | Fine as separate programs started by our scripts (Apache-2.0). Never link OneMind code into them. Keep the corresponding source offer |
| **GPL-3 / GPL-3+** | greetd, tuigreet, cliphist, swayosd, sway-notification-center, kitty, wdisplays, squeekboard, wvkbd, kooha, flameshot | Same: separate processes only. GPL-3 is not compatible with GPL-2-only if ever combined into one binary |
| **EUPL-1.2** | eza | Copyleft licence not on our usual list; left out of Kit 1 on purpose (use `ls` or `lf`) |
| **AGPL** | None found among the packages checked above | UNVERIFIED for packages I did not read (kmag, magnus, novnc, krfb, brltty) |
| **Not free** | fonts-ubuntu (`non-free`), icc-profiles (`non-free`), sweethome3d-furniture-nonfree | Never in an image. `contrib`: fonts-ibm-plex, ttf-mscorefonts-installer |
| **Attribution licences** | fonts-opendyslexic (CC-BY-3.0 + Bitstream), foot icon (CC-BY-SA-4.0), Orchis (CC-BY-SA-4.0 parts) | Ship a credits file; CC-BY-SA parts must stay share-alike |
| **Patent-encumbered codecs** | wf-recorder, obs-studio, kooha, vlc, mpv encode/decode H.264/AAC through ffmpeg or x264 | Debian ships them; selling in some countries may need a codec licence. Offer WebM/VP9/AV1 as the default recording format |
| **Mixed "Commercial" stanza** | flameshot copyright file | Cause not traced: UNVERIFIED; stay with swappy + slurp in base |
| **Dictionary data** | fcitx5-mozc (ICOT term licence on a data part), Unicode data | Free per Debian `main`, but list in the credits file |
| **No "research only" model licences** | n/a in this area | Not applicable; voice and models are covered in the AI area files |

## (h) How it plugs into OneMind

| Piece | Existing OneMind hook | Front-end it needs |
|---|---|---|
| Kits 1 to 4 as tool packs | Signed sysext + `sysext-guard`; desktop layer under `os/rootfs/layers/desktop-pc`; Market/Plugins screens | A **Kits** page under Spaces: kit card, size, licence line, "Install" (owner approval, L2) and "Remove"; rollback with the A/B image |
| Terminal choice, font, colours | `onemind-desktop terminal`, `foot.ini`, xdg-terminal-exec | The `terminal` screen is "unavailable" today: give it a Settings tab "Terminal" (shell, font, theme, size) and a live preview |
| Look (GTK/Qt/icons/cursor/font/wallpaper) | `/etc/xdg/gtk-3.0/settings.ini`, theme "OneMind", user `~/.config` wins | Settings, "Look": theme tiles, icon set, cursor, font size slider, **one colour file** generating GTK, foot, waybar, fuzzel, mako (the Omarchy idea) |
| Fonts, emoji | fontconfig (ours) | None; invisible fix. A "Language and fonts" row if a language pack is added |
| Input methods (fcitx5) | Session env via `onemind-desktop` (dbus-update-activation-environment) | Settings, "Keyboard and language": add/remove layouts and engines; same list on the greeter |
| Accessibility (orca, kmag, wvkbd, big text) | greetd, squeekboard, brltty needs udev | Settings, "Accessibility": screen reader on/off with a hotkey shown on the greeter, magnifier, high contrast, large cursor, hold-to-confirm; **must work before sign-in** |
| Power Desktop (sway/Hyprland) | `/usr/share/wayland-sessions/onemind-desktop.desktop` is the session entry | A "Session" picker at the greeter; one more `.desktop` file per compositor |
| Clipboard history, screenshot edit, screen record | Automation and Approvals: screen capture is an *observation* the AI may only do with approval | Quick actions in the dock; the AI "see my screen" button must raise an approval (AI never actuates without human approval) |
| Polkit agent | Owner password prompts for USB mounts and Flatpak portals | None, but add a dashboard-styled prompt later |
| Remote desktop | wayvnc, Fabric one-QR join | "Share this screen" toggle on `display` |

## (i) Five ordered next steps

1. **Fix the invisible gaps in base (Table b):** fonts (Noto core, emoji, Liberation, JetBrains Mono), lxpolkit, cliphist, slurp, swappy, wdisplays, xdg-terminal-exec. Same train as the image; test with a screenshot of the dashboard in Chromium showing emoji and a non-Latin name. (Debian-native: all `main`, no build.)
2. **Add the Access and Input kit first among the kits** (orca, fcitx5, magnifier, Atkinson font): test orca and global hotkeys on labwc in the lab ring before promising it (Orca on wlroots compositors: UNVERIFIED). This is the widest buyer-readiness gain.
3. **Build the one-colour-file theme engine** (our code, because Debian has no pywal/matugen): one `colors` file generating the GTK, foot, waybar, fuzzel and mako files already in the desktop layer, plus a Look settings page. Ship 6 palettes as data (free licences only).
4. **Package Kit 1 (Terminal Pro) and Kit 2 (Look and Theme) as signed tool packs** with the existing sysext guard; record size, licences and credits in each manifest; show them on a Kits page in Spaces (D-041).
5. **Prove a second compositor in the lab:** sway from Debian 13 first (same wlroots 0.18 library as labwc, so it is cheap), Hyprland from backports second, as Kit 4 packs with a greeter session picker. Keep labwc the default. Re-check labwc 0.20 (forky) for the Debian 14 move.

Checked against the Debian 13 index: 112 packages checked, 8 corrected.

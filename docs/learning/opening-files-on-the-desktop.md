<!-- SPDX-License-Identifier: Apache-2.0 -->
# Opening files on the box's desktop

What happens when a person double-clicks a file on the OneMind desktop (x86_64-efi), and where to change it (WO-119).

## Which program opens what

| Kind of file | Program on the screen | Debian package |
|---|---|---|
| Pictures: PNG, JPEG, GIF, WebP, BMP, TIFF, HEIC, HEIF, AVIF, SVG | Picture Viewer | `ristretto`, with `heif-gdk-pixbuf` and `webp-pixbuf-loader` |
| PDF and web pages | Web Browser | `chromium` |
| Films: MP4, MOV, MKV, WebM, AVI | Media Player | `mpv` |
| Songs: MP3, M4A, OGG, Opus, FLAC, WAV | Media Player, with the name and the controls in view | `mpv` |
| Text, and everything Debian's list counts as text: notes, CSV, JSON, logs, scripts | Text Editor | `mousepad` |
| Word, Excel, PowerPoint, OpenDocument | LibreOffice once an owner added it under Desktop apps; until then one message | none on the image |
| Archives | Xarchiver, as before | `xarchiver` |

## How the desktop decides

1. **The type.** Debian's `shared-mime-info` gives every file a type name from its ending and its first bytes. An iPhone photo is `image/heif`, an M4A song is `audio/mp4`.
2. **The program.** GIO, the library Thunar (the file manager) uses, looks the type up in `/etc/xdg/mimeapps.list` and takes the first program there that is installed. If none is, it takes a program whose own entry names the type in its `MimeType` line. If still none, it does the same for the parent type. Nearly every text type has `text/plain` as a parent, so one line covers them all.
3. **The start.** The entries in `/usr/local/share/applications` hide the packages' entries of the same name. They give the program a name a person knows, and start it through `onemind-desktop`, which opens nothing before the screen is unlocked.

Entries are searched folder by folder, and the folder of the owner's Desktop apps comes first. That is why an office program an owner adds takes over from the "no program yet" message by itself.

## Rules that must stay true

- **A text never runs.** Thunar can run a script on a double-click only when `misc-exec-shell-scripts-by-default` says so. The image sets it to "never" and locks it (`/etc/xdg/xfce4/xfconf/xfce-perchannel-xml/thunar.xml`).
- **A playlist is a text.** It can point anywhere on the internet, so it opens in the editor and not in the player.
- **The wallpaper belongs to the gateway.** The Picture Viewer's "Set as Wallpaper" is off, also by a locked setting.

## Adding a kind of file

Add the type to `/etc/xdg/mimeapps.list` and to the `MimeType` line of the program's entry (both under `os/rootfs/layers/desktop-pc`). Use the type's main name, not an alias: `gio info -a standard::content-type FILE` prints it. The image build (`os/boards/x86_64-efi/post-install.sh`) asks GIO about every line and stops when the answer is another program; F87 (`test/qemu/CRITERIA-FIRSTBOOT.md`, section 70) asks again on a booted desktop.

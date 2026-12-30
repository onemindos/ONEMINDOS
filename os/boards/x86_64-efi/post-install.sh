#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# x86_64-efi rootfs step, run inside the Containerfile after the board's files are copied (Step 3, audio and
# Bluetooth for the box's own screen; rpi5 does the same in its post-install.sh). bluez itself comes from
# packages-debian.txt. bluetooth.service is wanted by multi-user.target here, so bluetoothd runs even before an
# adapter shows up (Debian only starts it when udev finds one). Cloud boards have no such step: no bluez, no unit.
set -eu
# Only the Debian leg installs these packages (packages-debian.txt). The Ubuntu hedge builds this same board with
# packages-ubuntu.txt, which carries only the VA-API drivers, so it gets no audio or Bluetooth and must not fail below.
[ "${LEG:-debian}" = debian ] || { echo "x86_64-efi: leg ${LEG} has no audio or Bluetooth packages, skipped"; exit 0; }
test -x /usr/libexec/bluetooth/bluetoothd
test -x /usr/bin/pipewire && test -x /usr/bin/wireplumber && test -x /usr/bin/pipewire-pulse
# The kiosk (on by default): without these the box's monitor falls back to the text screen.
test -x /usr/bin/cage && test -x /usr/bin/chromium
test -f /usr/share/pipewire/pipewire.conf.d/50-onemind-stream-sink.conf
systemctl add-wants multi-user.target bluetooth.service
test -L /etc/systemd/system/multi-user.target.wants/bluetooth.service
# Replace the package's generic greeter with the monitor-gated OneMind session.
cp -a /tmp/onemind/desktop-pc/. /
systemctl disable greetd.service >/dev/null
systemctl enable greetd.service >/dev/null
test -x /usr/bin/labwc && test -x /usr/sbin/greetd && test -x /usr/bin/tuigreet
/usr/bin/fuzzel --check-config --config=/etc/xdg/fuzzel/fuzzel.ini
# The bar's SVG icons need gdk-pixbuf's SVG loader (librsvg2-common); without it Waybar draws none (#2340).
grep -q 'image/svg+xml' /usr/lib/x86_64-linux-gnu/gdk-pixbuf-2.0/2.10.0/loaders.cache
# The typefaces the desktop's settings name. A wrong or missing name never fails by itself: fontconfig silently answers
# with another typeface, so the build asks for each one and compares the answer.
for want in 'Inter=Inter' 'emoji=Noto Color Emoji' 'JetBrains Mono=JetBrains Mono'; do
  got=$(fc-match -f '%{family[0]}' "${want%%=*}")
  [ "$got" = "${want#*=}" ] || { echo "typeface ${want%%=*}: fontconfig gives '$got', not '${want#*=}'" >&2; exit 1; }
done
# xdg-user-dirs ships a login autostart file, which systemd's XDG autostart generator can turn into this user service.
# It stays off and masked: the session makes its own folders (onemind-desktop). None of the other tools ships a service.
login_start="app-$(systemd-escape xdg-user-dirs)@autostart.service"   # the name that generator gives it
systemctl --global mask "$login_start"
test "$(readlink "/etc/systemd/user/$login_start")" = /dev/null
# The desktop's everyday apps and their wiring (CRITERIA-FIRSTBOOT.md F44 checks the same on a booted box).
install -Dm644 /usr/share/onemind/desktop/mako-activation.dbus /usr/local/share/dbus-1/services/fr.emersion.mako.service
test -x /usr/bin/thunar && test -x /usr/bin/foot && test -x /usr/libexec/xdg-desktop-portal-gtk
test -x /usr/libexec/gvfsd-dav && test -x /usr/bin/systemd-run && test -x /usr/lib/onemind/onemind-shell
/usr/bin/foot --check-config --config=/etc/xdg/onemind-foot/foot.ini
grep -qx 'org.freedesktop.impl.portal.FileChooser=gtk' /etc/xdg/xdg-desktop-portal/labwc-portals.conf
grep -qx 'inode/directory=thunar.desktop' /etc/xdg/mimeapps.list
desktop-file-validate /usr/local/share/applications/chromium.desktop /usr/local/share/applications/foot.desktop
# What a double-click opens (WO-119, F87). GIO, the library Thunar asks, answers here from the same files as on the box.
test -x /usr/bin/ristretto && test -x /usr/bin/mousepad && test -x /usr/bin/mpv && test -x /usr/bin/notify-send
test -x /usr/lib/onemind/onemind-no-office
for type in heic avif webp tiff; do grep -q "image/$type" /usr/lib/x86_64-linux-gnu/gdk-pixbuf-2.0/2.10.0/loaders.cache; done
mpv --show-profile=song 2>&1 | grep -q 'osc-visibility=always'
own=/usr/local/share/applications
desktop-file-validate $own/org.xfce.ristretto.desktop $own/org.xfce.mousepad.desktop $own/org.xfce.mousepad-settings.desktop \
  $own/mpv.desktop $own/onemind-no-office.desktop
update-desktop-database $own   # GIO reads MimeType lines from this cache only; the package trigger covers /usr/share
opens() {   # opens TYPE ENTRY: the program GIO names for TYPE is ENTRY, and it is installed
  got=$(LC_ALL=C.UTF-8 gio mime "$1" | sed -n '1s/^Default application for .*: //p')
  [ "$got" = "$2" ] || { echo "a double-click on $1 opens '${got:-nothing}', not $2" >&2; exit 1; }
}
grep '^[a-z].*=' /etc/xdg/mimeapps.list | while IFS='=' read -r type entry; do
  case $entry in org.libreoffice.*) entry=onemind-no-office.desktop ;; esac   # an owner adds LibreOffice later
  opens "$type" "$entry"
done
opens application/zip xarchiver.desktop
# Every type Debian's list puts below text/plain opens in the editor, except web pages, a browser's bookmark
# file among them (browser), and SVG (pictures).
awk '{ child[NR] = $1; parent[NR] = $2 }
  END { text["text/plain"]; do { more = 0; for (i in child) if (parent[i] in text && !(child[i] in text)) {
          text[child[i]]; more = 1 } } while (more); for (type in text) print type }' /usr/share/mime/subclasses |
  grep -vxF -e text/html -e application/xhtml+xml -e application/x-mozilla-bookmarks -e image/svg+xml |
  while read -r type; do
  opens "$type" org.xfce.mousepad.desktop
done
grep -q mdns4_minimal /etc/nsswitch.conf
getent passwd onemind-kiosk | cut -d: -f6 | grep -qx /home/onemind-kiosk
# The ordinary browser blocks only the one-time handover file. Dashboard units bind their own kiosk policy.
/usr/bin/python3 -I - /etc/chromium/policies/managed/onemind-kiosk.json <<'PY_CHROMIUM_POLICY'
import json
import sys

path = sys.argv[1]
expected = {"URLBlocklist": ["file:///run/onemind-session/handoff/start.html"]}
try:
    with open(path, encoding="utf-8") as policy:
        found = json.load(policy)
except (OSError, ValueError) as exc:
    raise SystemExit(f"{path}: cannot read ordinary Chromium policy: {exc}")
if found != expected:
    raise SystemExit(f"{path}: expected {expected!r}, found {found!r}")
PY_CHROMIUM_POLICY
# Worklist 60: the screen lock asks the gateway, never the kiosk account's (empty) Unix password; downloads go to quarantine.
# WO-75: brings a window of the box's own programs to the front (onemind-desktop program-request).
test -x /usr/bin/wlrctl
test -x /usr/lib/onemind/onemind-native-apps && test -x /usr/lib/onemind/onemind-panel
test -f /usr/share/applications/xarchiver.desktop
/usr/bin/python3 -I -c 'import gi
gi.require_version("GioUnix", "2.0")
from gi.repository import GioUnix
app = GioUnix.DesktopAppInfo.new_from_filename("/usr/share/applications/xarchiver.desktop")
assert app is not None and app.get_icon() is not None'
test -x /usr/bin/swaylock
grep -q '^auth[[:space:]]*required[[:space:]]*pam_exec.so quiet expose_authtok /usr/lib/onemind/onemind-screen-unlock$' /etc/pam.d/swaylock
if grep -v '^#' /etc/pam.d/swaylock | grep -q 'pam_unix\|include'; then echo 'swaylock PAM still asks Unix passwords' >&2; exit 1; fi
# WO-72: the sign-in screen's binding and the library behind it load on the system's Python (else every lock falls back
# to swaylock), and its program and picture are on the image.
/usr/bin/python3 -I -c 'import ctypes, gi
ctypes.CDLL("libgtk-session-lock.so.0")
gi.require_version("Gtk", "3.0"); gi.require_version("GtkSessionLock", "0.1")
from gi.repository import Gtk, GtkSessionLock
assert callable(GtkSessionLock.prepare_lock) and GtkSessionLock.Lock.new_surface'
# WO-127: the display session uses this same isolated system Python for logind events and orderly shutdown.
/usr/bin/python3 -I -c 'from gi.repository import Gio, GLib
assert callable(Gio.DBusConnection.signal_subscribe) and callable(GLib.unix_signal_add)'
test -r /usr/share/onemind/sign-in/mark.svg
# The program itself, as onemind-display starts it: without a display it gets as far as GTK and ends with 4 (NO_DISPLAY).
code=0; env -i PATH=/usr/bin:/bin LANG=C.UTF-8 GDK_BACKEND=wayland /usr/bin/python3 -I /usr/lib/onemind/onemind_sign_in.py 2>/dev/null || code=$?
[ "$code" -eq 4 ] || { echo "the sign-in screen ended with $code, not 4" >&2; exit 1; }
grep -q '"DownloadDirectory": "/data/onemind/screen-downloads"' /etc/chromium/policies/managed/onemind-downloads.json
grep -q '"URLBlocklist"' /usr/lib/onemind/chromium-kiosk/onemind-kiosk.json
# Passkeys on the box's own screen (F58): the kiosk opens localhost (WebAuthn refuses an IP address as the relying
# party), and USB security keys reach its seat session through the rules Debian's udev and systemd ship: 60-fido-id.rules
# marks any FIDO key ID_SECURITY_TOKEN=1 and 70-uaccess.rules gives it to the seat's active session.
grep -q '"http://localhost:8080/\*"' /usr/lib/onemind/chromium-kiosk/onemind-kiosk.json
# Live bug #1849: Chromium's URL filter has no path wildcard, so the "/*" entries match nothing; the plain origins do.
grep -q '"http://localhost:8080"' /usr/lib/onemind/chromium-kiosk/onemind-kiosk.json
# Live bug #1849: greetd locks its memory; without this pam_systemd cannot load and the screen falls back to the greeter.
grep -qx 'LimitMEMLOCK=infinity' /usr/lib/systemd/system/greetd.service
grep -Eq '^ReadWritePaths=.* /tmp( |$)' /usr/lib/systemd/system/greetd.service
test -f /usr/lib/udev/rules.d/60-fido-id.rules && test -x /usr/lib/udev/fido_id
grep -q 'ID_SECURITY_TOKEN.*uaccess' /usr/lib/udev/rules.d/70-uaccess.rules

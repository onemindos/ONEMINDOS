#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Assemble the OneMind USB installer stick image (README.md). Runs as root in the tools container
# (os/rootfs/Containerfile target "tools"), like os/assemble/:
#   build.sh <installer-rootfs.tar> <image-dir> <out-dir>
# <image-dir> is a `make image BOARD=<target_board>` output: the disk .img and its SHA256SUMS.
# Output in <out-dir>: onemind-installer-<arch>-<version>.img (GPT: ESP with the boot file,
# read-only ext4 root with the compressed image) and SHA256SUMS. The payload is the already-signed
# image, checked against its SHA256SUMS before it is packed.
# Secure Boot (Lane S part S-F, README.md "Secure Boot"): the stick's boot file is a UKI signed with a db key, and the
# stick carries the PUBLIC PK, KEK and db certificates its installer enrols in setup mode. Two ways to get them:
#   release/rehearsal: SB_KEY + SB_CERT (the db key that signs every UKI) and SB_ENROL=<dir with public PK.crt, KEK.crt>;
#   release without the key (<image-dir>/secureboot/ exists): the ceremony's public PK.crt, KEK.crt and the release
#     db.crt from there, never throwaway keys; the stick's boot file is then the unsigned GRUB one;
#   dev/test (default when <image-dir>/db.crt exists, i.e. a signed-UKI dev image; SB_TEST_KEYS=0 turns it off):
#     THROWAWAY PK, KEK and db made here, private halves deleted with the work directory on exit.
# Neither: the unsigned GRUB stick as before (Secure Boot must be off to boot it). The public certificates are also
# copied to <out-dir>/secureboot/ (for the QEMU test) and to the stick's ESP as onemind-keys/ (for manual import).
# <image-dir>/secureboot/ (a release on the signed-UKI route, filled by scripts/release/installer-payload.py): the db
# certificate and the ceremony's enrolment files, all public. They go into the payload (payload/secureboot/, for the
# installer's key enrolment) and onto the stick's FAT partition (/secureboot/, where a BIOS "import key from file"
# menu can read them). Only the names below are taken; anything else there stops the build.
set -euo pipefail
ROOTFS=$1; IMGDIR=$2; OUT=$3
HERE=$(cd "$(dirname "$0")" && pwd); SRC=$(cd "$HERE/../../.." && pwd)
val() { sed -n "s/^$1: *\([^ #]*\).*/\1/p" "$HERE/board.yaml"; }
NAME=$(val name); ARCH=$(val arch); TARGET=$(val target_board); GRUBT=$(val grub_target)
EFI=$(val efi_binary); VOLID=$(val esp_volume_id); CONSOLE=$(sed -n 's/^console: *"\(.*\)"/\1/p' "$HERE/board.yaml")
log() { echo "[installer $(date -u +%T)] $*"; }
W=$(mktemp -d /tmp/installer.XXXXXX); trap 'rm -rf "$W"' EXIT
mkdir -p "$OUT"

log "payload: the $TARGET image, checked against its SHA256SUMS"
IMG=
for f in "$IMGDIR"/onemind-"$TARGET"-*.img; do [ -f "$f" ] && { IMG=$(basename "$f"); break; }; done
[ -n "$IMG" ] || { echo "no onemind-$TARGET-*.img in $IMGDIR" >&2; exit 1; }
VERSION=${IMG#onemind-"$TARGET"-}; VERSION=${VERSION%.img}
( cd "$IMGDIR" && grep "  $IMG\$" SHA256SUMS | sha256sum -c - )
IMG_SHA=$(grep "  $IMG\$" "$IMGDIR/SHA256SUMS" | cut -c1-64)
IMG_SIZE=$(stat -c %s "$IMGDIR/$IMG")

log "tree"
T=$W/tree; mkdir -p "$T"
tar --numeric-owner -xpf "$ROOTFS" -C "$T"
# Files a container build cannot set (bind mounts during RUN): empty machine-id (systemd makes a
# transient one on the read-only root) and no resolv.conf (the stick needs no DNS).
: > "$T/etc/machine-id"; rm -f "$T/etc/resolv.conf"
P=$T/usr/share/onemind-installer/payload; mkdir -p "$P"
# -12 --long=27 (release preflight 2026-12-07): at -6 the x86_64-efi stick was 2.04 GiB, over GitHub's 2 GiB asset
# limit, so installer-attach could not put it on the release. -12 with a 128 MiB window cuts the payload by 12%
# (1.94 -> 1.72 GB; stick about 1.83 GiB) in 6.5 min on 4 CPUs with Debian's zstd; -19 saved only 80 MB more and took
# over 25 min. The window stays at 2^27, the most `zstd -dc` decodes without --long or --memory, so the installer's
# own unpack (onemind_installer.py, plain `zstd -dc`) is unchanged and needs about 130 MiB of memory.
zstd -q -T0 -12 --long=27 "$IMGDIR/$IMG" -o "$P/$IMG.zst"
ZSHA=$(sha256sum "$P/$IMG.zst" | cut -c1-64)
python3 -I - "$P/payload.json" "$TARGET" "$VERSION" "$IMG" "$IMG_SIZE" "$IMG_SHA" "$IMG.zst" "$ZSHA" <<'PY'
import json, sys
out, board, version, image, size, sha, f, fsha = sys.argv[1:]
json.dump({"schema": "onemind.installer-payload/v1", "board": board, "version": version, "image": image,
           "image_size": int(size), "image_sha256": sha, "compression": "zstd", "file": f, "file_sha256": fsha},
          open(out, "w"), indent=1)
PY
cat "$P/payload.json"
SBNAMES=" db.crt PK.crt KEK.crt PK.esl KEK.esl db.esl PK.auth KEK.auth db.auth "
if [ -d "$IMGDIR/secureboot" ]; then
  [ -s "$IMGDIR/secureboot/db.crt" ] || { echo "$IMGDIR/secureboot has no db.crt" >&2; exit 1; }
  mkdir -p "$P/secureboot" "$W/esp/secureboot"
  for f in "$IMGDIR/secureboot"/* "$IMGDIR/secureboot"/.[!.]*; do
    [ -e "$f" ] || continue
    n=$(basename "$f")
    case "$SBNAMES" in *" $n "*) ;; *) echo "$IMGDIR/secureboot holds $n: only public Secure Boot files may go on the stick" >&2; exit 1 ;; esac
    grep -q 'PRIVATE KEY' "$f" && { echo "$IMGDIR/secureboot/$n holds a private key" >&2; exit 1; }
    cp "$f" "$P/secureboot/$n"; cp "$f" "$W/esp/secureboot/$n"
  done
  log "Secure Boot files on the stick: $(cd "$P/secureboot" && echo *)"
fi
printf 'installer=%s target=%s version=%s\n' "$NAME" "$TARGET" "$VERSION" > "$T/usr/share/onemind-installer/build-info.txt"

log "partition UUIDs (fixed per label, like os/assemble/assemble.py)"
pu() { python3 -I -c 'import sys,uuid; print(uuid.uuid5(uuid.UUID("6e0a8b0e-0000-4a00-8000-000000000000"), sys.argv[1]))' "$1"; }
PU_ESP=$(pu onemind-installer-esp); PU_ROOT=$(pu onemind-installer-root)
FSUUID="${VOLID:0:4}-${VOLID:4:4}"

log "Secure Boot keys for the stick"
SBD=$T/usr/share/onemind-installer/secureboot; SIGN_KEY=${SB_KEY:-}; SIGN_CERT=${SB_CERT:-}
if [ -n "$SIGN_KEY" ]; then
  [ -f "$SIGN_CERT" ] && [ -f "${SB_ENROL:-}/PK.crt" ] && [ -f "$SB_ENROL/KEK.crt" ] || {
    echo "SB_KEY needs SB_CERT and SB_ENROL=<dir with the public PK.crt and KEK.crt>" >&2; exit 2; }
  if grep -q "PRIVATE KEY" "$SIGN_CERT" "$SB_ENROL/PK.crt" "$SB_ENROL/KEK.crt"; then
    echo "SB_CERT and SB_ENROL must hold public certificates only" >&2; exit 2; fi
  mkdir -p "$SBD"; cp "$SB_ENROL/PK.crt" "$SB_ENROL/KEK.crt" "$SBD/"; cp "$SIGN_CERT" "$SBD/db.crt"
  # PK.auth (optional, public): the PK write signed by the PK key at the ceremony (sb_enrol.make_pk_auth), for firmware
  # that refuses an unsigned PK in setup mode. sb_enrol checks it holds exactly PK.crt before using it.
  if [ -f "$SB_ENROL/PK.auth" ]; then cp "$SB_ENROL/PK.auth" "$SBD/"; fi
elif [ -d "$IMGDIR/secureboot" ]; then
  # A release image (installer-payload.py filled <image-dir>/secureboot/, checked above) and no db key here: never
  # throwaway keys on such a stick. The installer offers the ceremony's PK and KEK with the release db certificate
  # when all three are public files there. Without the db key the stick's own boot file is the unsigned GRUB one: it
  # starts with Secure Boot off and in setup mode, the only states the installer installs in.
  if [ -s "$IMGDIR/secureboot/PK.crt" ] && [ -s "$IMGDIR/secureboot/KEK.crt" ]; then
    mkdir -p "$SBD"; cp "$IMGDIR/secureboot/PK.crt" "$IMGDIR/secureboot/KEK.crt" "$IMGDIR/secureboot/db.crt" "$SBD/"
    if [ -s "$IMGDIR/secureboot/PK.auth" ]; then cp "$IMGDIR/secureboot/PK.auth" "$SBD/"; fi
    log "Secure Boot enrolment from the release: PK.crt KEK.crt db.crt"
  else
    log "the release carries no PK.crt and KEK.crt: the installer will not offer Secure Boot enrolment"
  fi
elif [ -f "$IMGDIR/db.crt" ] && [ "${SB_TEST_KEYS:-1}" = 1 ]; then
  python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import uki; uki.make_test_keys(sys.argv[2])' \
    "$SRC/os/assemble" "$W/sbkeys" >/dev/null
  SIGN_KEY=$W/sbkeys/db.key; SIGN_CERT=$W/sbkeys/db.crt
  mkdir -p "$SBD"; cp "$W/sbkeys/PK.crt" "$W/sbkeys/KEK.crt" "$SBD/"; cp "$SIGN_CERT" "$SBD/db-installer.crt"
  # Debian's OVMF (edk2 PcdRequireSelfSignedPk=TRUE) refuses an unsigned PK in setup mode: sign the PK write with the
  # throwaway PK key now, while it still exists (I6; sb_enrol.py docstring).
  python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import sb_enrol; sb_enrol.make_pk_auth(*sys.argv[2:])' \
    "$HERE/rootfs/usr/lib/onemind-installer" "$W/sbkeys/PK.key" "$W/sbkeys/PK.crt" "$SBD/PK.auth"
  echo "Throwaway test keys made by build.sh. Their private halves are gone: never enrol them on a box you keep." > "$SBD/THROWAWAY"
fi
# The image's own db certificate, when it differs from the stick's (a dev image has its own throwaway db key).
if [ -n "$SIGN_KEY" ] && [ -f "$IMGDIR/db.crt" ] && ! cmp -s "$IMGDIR/db.crt" "$SIGN_CERT"; then cp "$IMGDIR/db.crt" "$SBD/db-image.crt"; fi
# The enrollment prompt applies to the entire set, including the image's db certificate.
if [ -d "$SBD" ] && [ ! -f "$SBD/THROWAWAY" ]; then
  python3 -I -c 'from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1]); import sbrelease
enroll = Path(sys.argv[2])
certs = [enroll / "PK.crt", enroll / "KEK.crt", *enroll.glob("db*.crt")]
for cert in certs:
    sbrelease.read_cert(cert)
if any(sbrelease.is_throwaway(cert) for cert in certs):
    (enroll / "THROWAWAY").write_text("Throwaway rehearsal keys: never enrol them on a box you keep.\n")' \
    "$SRC/os/assemble" "$SBD"
fi
mkdir -p "$W/esp/EFI/BOOT"
if [ -n "$SIGN_KEY" ]; then
  rm -rf "$OUT/secureboot"; cp -r "$SBD" "$OUT/secureboot"; mkdir -p "$W/esp/onemind-keys"
  # DER (.cer) and EFI signature list (.esl): what firmware "import key from file" screens accept.
  python3 -I -c 'import os, sys
sys.path.insert(0, sys.argv[1]); import sb_enrol
src, dst = sys.argv[2:]
for n in sorted(os.listdir(src)):
    if n.endswith(".crt"):
        der = sb_enrol.pem_to_der(open(os.path.join(src, n), encoding="ascii").read())
        open(os.path.join(dst, n[:-4] + ".cer"), "wb").write(der)
        open(os.path.join(dst, n[:-4] + ".esl"), "wb").write(sb_enrol.esl([der]))' \
    "$HERE/rootfs/usr/lib/onemind-installer" "$SBD" "$W/esp/onemind-keys"
  log "signed UKI as the stick's boot file (boots with Secure Boot on or off)"
  python3 -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import uki; uki.build_uki(*sys.argv[2:])' \
    "$SRC/os/assemble" "$T/boot/vmlinuz" "$T/boot/initrd.img" \
    "root=PARTUUID=$PU_ROOT ro rootwait $CONSOLE systemd.show_status=error" "$T/usr/lib/os-release" \
    "$W/esp/EFI/BOOT/$EFI" "$SIGN_KEY" "$SIGN_CERT"
  sbverify --cert "$SIGN_CERT" "$W/esp/EFI/BOOT/$EFI"
else
log "GRUB ($GRUBT) from the tree's own GRUB packages (unsigned: Secure Boot must be off)"
mkdir -p "$T/tmp/g"
printf 'insmod part_gpt\ninsmod fat\nsearch --no-floppy --fs-uuid --set=root %s\nconfigfile ($root)/EFI/BOOT/grub.cfg\n' "$FSUUID" > "$T/tmp/g/embed.cfg"
chroot "$T" grub-mkstandalone -O "$GRUBT" -o "/tmp/g/$EFI" "boot/grub/grub.cfg=/tmp/g/embed.cfg"
cp "$T/tmp/g/$EFI" "$W/esp/EFI/BOOT/$EFI"; rm -rf "$T/tmp/g"
cat > "$W/esp/EFI/BOOT/grub.cfg" <<EOF
# SPDX-License-Identifier: Apache-2.0
# OneMind USB installer: boot the live system (read-only root on the stick).
serial --unit=0 --speed=115200
terminal_input console serial
terminal_output console serial
set timeout=3
set default=0
menuentry "Install OneMind $VERSION ($TARGET)" {
  linux (\$root)/vmlinuz root=PARTUUID=$PU_ROOT ro rootwait $CONSOLE systemd.show_status=error
  initrd (\$root)/initrd.img
}
EOF
cp -L "$T/boot/vmlinuz" "$W/esp/vmlinuz"; cp -L "$T/boot/initrd.img" "$W/esp/initrd.img"
fi
cat > "$W/esp/README.txt" <<EOF
OneMind USB installer ($NAME) for OneMind $VERSION ($TARGET).
Boot a computer from this stick, pick the disk to install to, confirm, and it reboots into OneMind.
The disk you pick is erased. Image sha256: $IMG_SHA
EOF

log "filesystems"
ESP_MIB=$(( ( $(du -s -B1M --apparent-size "$W/esp" | cut -f1) + 64 + 31 ) / 32 * 32 ))
mkfs.fat -F 32 -n ONEMIND-USB -i "$VOLID" -C "$W/esp.img" $((ESP_MIB * 1024)) >/dev/null
mcopy -s -i "$W/esp.img" "$W/esp/"* ::/
ROOT_MIB=$(( ( $(du -s -B1M --apparent-size "$T" | cut -f1) * 11 / 10 + 128 + 63 ) / 64 * 64 ))
mke2fs -q -t ext4 -L ONEMIND-INSTALL -E root_owner=0:0 -d "$T" "$W/root.img" "${ROOT_MIB}M"

log "stick image (GPT: ESP ${ESP_MIB} MiB, root ${ROOT_MIB} MiB)"
DISK=$OUT/onemind-installer-$ARCH-$VERSION.img
rm -f "$DISK" "$OUT/SHA256SUMS"
truncate -s $(( (ESP_MIB + ROOT_MIB + 2) << 20 )) "$DISK"
sgdisk -Z "$DISK" >/dev/null
sgdisk -n 1:2048:+"${ESP_MIB}M" -t 1:EF00 -c 1:onemind-installer-esp -u 1:"$PU_ESP" \
       -n 2:0:+"${ROOT_MIB}M" -t 2:8300 -c 2:onemind-installer-root -u 2:"$PU_ROOT" "$DISK" >/dev/null
first() { sgdisk -i "$1" "$DISK" | sed -n 's/^First sector: \([0-9]*\).*/\1/p'; }
dd if="$W/esp.img" of="$DISK" bs=4M seek=$(( $(first 1) * 512 )) oflag=seek_bytes conv=notrunc,sparse status=none
dd if="$W/root.img" of="$DISK" bs=4M seek=$(( $(first 2) * 512 )) oflag=seek_bytes conv=notrunc,sparse status=none
sgdisk -p "$DISK"
( cd "$OUT" && sha256sum "$(basename "$DISK")" > SHA256SUMS && cat SHA256SUMS )
log "done: $DISK (write it to a USB stick with any image writer; it carries $IMG)"

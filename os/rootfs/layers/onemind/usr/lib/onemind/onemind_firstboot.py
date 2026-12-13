# SPDX-License-Identifier: Apache-2.0
"""OneMind first boot (docs/leap/core/IMAGES.md §3): role, per-box secrets, role services, the mesh.

Runs on every boot as onemind-firstboot.service, with the gateway venv's Python (stdlib, PyYAML and
onemind_core, whose box CA and NATS key code this file reuses so an image box and a
deploy/install.sh box are set up the same way, IMG-MESH-01 #292).

  onemind-firstboot apply        configure once (role + secrets on /data), then start the role's units
  onemind-firstboot configure    --role R [--name N] [--join-code C] [--hub-addr IP] (same as the wizard)
  onemind-firstboot kubeconfig   hub: wait for k3s, write the gateway's kubeconfig with a 24-hour token
                                 (onemind-gateway-kube.service at boot, its .timer every 6 hours)
  onemind-firstboot mesh         hub: Headscale up, the hub joins its own mesh, NATS leaf port, gateway mesh
                                 settings (onemind-mesh-setup.service; every boot, skips what is done)
  onemind-firstboot join         worker/leaf: `onemind fabric join` with the saved join code
                                 (onemind-fabric-join.service; the owner approves on the hub)

The box's own monitor shows the OneMind desktop (kiosk, onemind-kiosk.service) by default on the boards whose
image has the compositor (founder decision 2026-11-28): `apply` switches it on once, before setup, so a monitor on
a fresh box shows the setup page and then the desktop. `kiosk = off` in the settings, the wizard's choice, or
`onemind kiosk disable` turns it off, and first boot never turns it back on.

Where the settings come from, first match wins:
  1. a cloud-init / NoCloud seed: `onemind:` mapping in the #cloud-config user-data
     (cloud-init's copy on cloud boards, else a filesystem labelled CIDATA/cidata, read-only)
  2. /boot/efi/onemind.conf: key = value lines a user edits after flashing (renamed .applied after use)
  3. none: start the local setup wizard (onemind-setup.service, http://onemind.local:8080/)

The root filesystem is read-only, so all state is under /data/onemind and every unit is started
at runtime (`systemctl start`), never enabled in /etc. The owner token and the boot menu password are shown
once on the box's screen (never in the journal, never on a serial console: see show_secret) and kept in /run
(tmpfs) for the wizard and the recovery kit. The mesh keys
(Headscale pre-auth key, Headscale API key) never reach the journal or the console either.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import os
import pathlib
import pwd
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import onemind_files_storage as files_storage  # noqa: E402
import onemind_k3s_state as durable  # noqa: E402  (atomic writes, syncfs; same folder, -I does not add it)

ROLES = ("hub", "worker", "leaf")
# Started on every boot. A unit whose Condition* is not met yet is skipped without error (for
# example tailscaled before the box CA exists, or the NATS leaf before `onemind fabric join` wrote
# its config); whoever creates the missing file starts the unit itself.
ROLE_UNITS = {
    "hub": ["onemind-starting.service", "onemind-nats.service", "onemind-nats-accounts.path", "onemindd.service", "onemind-gateway.service",
            "onemind-gateway-kube.service", "onemind-gateway-kube.timer", "tailscaled.service", "onemind-headscale.service",
            "onemind-mesh-setup.service", "onemind-rescue.service", "onemind-host.service",
            "onemind-storage.service", "onemind-images.service", "onemind-k3s-settle.service", "onemind-turn.service",
            "onemind-recovery-console.service"],
    # A worker and a leaf both get the mesh and a local NATS leaf (internal/fabric Installer.Apply).
    "worker": ["tailscaled.service", "onemind-nats-leaf.service", "onemindd.service", "onemind-fabric-join.service"],
    "leaf": ["tailscaled.service", "onemind-nats-leaf.service", "onemindd.service", "onemind-fabric-join.service"],
}
# A box configured before IMG-MESH-01 (state.json without "mesh") keeps the units it was set up for.
LEGACY_ROLE_UNITS = {
    "hub": ["onemind-nats.service", "onemindd.service", "onemind-gateway.service", "onemind-gateway-kube.service",
            "onemind-gateway-kube.timer", "onemind-rescue.service", "onemind-host.service", "onemind-k3s-settle.service",
            "onemind-turn.service", "onemind-recovery-console.service"],
    "worker": ["onemindd.service"],
    "leaf": ["onemind-nats.service", "onemindd.service"],
}
# The setup wizard's form takes WIZARD_KEYS only. The two owner-only keys come from a file the owner wrote before the
# first boot (onemind.conf on the ESP, or the user-data): how a box with no screen hands over its owner token (rv7
# OS-03, second review V-1612-1). owner_token_sha256 = the sha256 of a token the owner made (`openssl rand -hex 32`),
# so nothing secret is shown anywhere; secrets_serial = yes shows the token, the boot menu password and the setup
# code on the kernel console's serial ports too (the same opt-in as the onemind.secrets-serial credential).
WIZARD_KEYS = ("role", "name", "join_code", "hub_addr", "kiosk")
KEYS = WIZARD_KEYS + ("owner_token_sha256", "secrets_serial")
# Keys onemind.conf and the cloud-config mapping also accept but the wizard and the CLI never ask for: `trial = yes`
# marks a box that first booted from a trial image (Lane L3); validate() ignores it.
CONF_KEYS = KEYS + ("trial",)
# The kiosk switch (onemind-kiosk.service and onemind-screen.service test the flag; core routers/kiosk.py and
# `onemind kiosk` write the same file). The marker records that first boot set the default, so it does so once.
KIOSK_ON = ("on", "yes", "true", "1")
KIOSK_OFF = ("off", "no", "false", "0")
KIOSK_COMPOSITOR = "/usr/bin/cage"     # only the screen boards' images carry it (os/boards/*/packages-debian.txt)
NAME_RE = re.compile(r"^[^\x00-\x1f\"\\]{1,64}$")
SCHEMA = "onemind.firstboot/v1"

# The join code the owner gets from `onemind fabric ticket` or the dashboard (core/onemind_core/
# fabric.py builds it; internal/fabric/join.go ParseQR reads it):
#   onemind-join:v1?code=7KQ4-M2XP-9D3F&ca=<sha256 of the box CA>&role=worker|leaf&hub=<https URL, %-encoded>
JOIN_CODE_RE = re.compile(r"^onemind-join:v1\?[A-Za-z0-9%=&._:/-]{20,620}$")
TICKET_RE = re.compile(r"^[0-9A-Za-z]{4}-?[0-9A-Za-z]{4}-?[0-9A-Za-z]{4}$")   # join.go codeRe
SHA_RE = re.compile(r"^[0-9a-fA-F]{64}$")
HOSTNAME_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$")

HS_PORT = 8444            # Headscale's own TLS listener until onemind-edge fronts it on :443 (deploy/install.sh)
CONTROL_URL = f"https://control.onemind.internal:{HS_PORT}"
MESH_BASE_DOMAIN = "onemind.internal"   # MagicDNS names: node-<id>.onemind.internal, hub.onemind.internal
# How devices away from home reach the hub (NETWORKING.md §4; ui/src/network/types.ts ReachMode). Only these three
# run a coordinator on the box: "hosted" and "off" have none, so there is no Headscale config to write.
REACH_MODES = ("lan", "relay", "direct")
HS_RECORDS_PATH = "/data/onemind/etc/headscale/extra-records.json"   # Headscale's dns.extra_records_path
MESH_V4 = ipaddress.ip_network("100.64.0.0/10")
# RFC 1918 (10/8, 172.16/12, 192.168/16), as (network, prefix) pairs.
LAN_V4 = tuple(ipaddress.ip_network(n) for n in ((0x0A000000, 8), (0xAC100000, 12), (0xC0A80000, 16)))
HOSTS_BEGIN = "# BEGIN onemind fabric (managed by onemind fabric join)"   # same markers as install.sh and
HOSTS_END = "# END onemind fabric"                                      # internal/fabric/install.go
ONEMIND_CLI = "/usr/bin/onemind"
ONEMINDD = "/usr/bin/onemindd"
HEADSCALE = "/usr/bin/headscale"
TAILSCALE = "/usr/bin/tailscale"
LAN_WAIT_S = 60          # how long `mesh` waits for a LAN IPv4 address (a slow DHCPv4 lease)
# How long first boot waits for a LAN IPv4 address before it makes the box CA. The CA permits only the subnet the
# box is on when it is made (core/onemind_core/ca.py, founder 2026-12-06), and first boot runs before
# network-online.target, so without the wait a lease a few seconds late left the CA with no LAN subnet for life.
CA_LAN_WAIT_S = 60
JOIN_TIMEOUT = "20m"      # how long `onemind fabric join` waits for the owner's approval


class ConfigError(ValueError):
    pass


class Paths:
    """Every path the program touches, under one root (tests point it at a temp dir)."""

    def __init__(self, root: str = "/"):
        j = lambda *p: os.path.join(root, *p)
        self.root = root
        self.data = j("data", "onemind")
        self.etc = j("data", "onemind", "etc")
        self.secrets = j("data", "onemind", "secrets")
        self.identity = j("data", "onemind", "identity")
        self.gateway = j("data", "onemind", "gateway")
        self.photos = os.path.join(self.gateway, "photos")                # default ONEMIND_PHOTOS_DIR
        self.tls = j("data", "onemind", "gateway", "tls")              # the box CA (ONEMIND_NET_TLS_DIR)
        self.accounts = j("data", "onemind", "gateway", "nats", "accounts.conf")
        self.nats_keys = j("data", "onemind", "nats", "keys")
        self.hs_conf = j("data", "onemind", "etc", "headscale", "config.yaml")
        self.hs_records = j(HS_RECORDS_PATH.lstrip("/"))
        self.hs_key = j("data", "onemind", "etc", "headscale.key")
        self.turn_secret = j("data", "onemind", "etc", "turn.secret")     # the Calls relay's shared secret (coturn)
        self.hs_sock = j("run", "onemind-headscale", "headscale.sock")
        self.ts_state = j("var", "lib", "tailscale", "tailscaled.state")  # tailscaled's own state (bind from /data)
        self.lan_file = j("data", "onemind", "etc", "lan-addr")
        self.join_code = j("data", "onemind", "secrets", "join-code")
        self.fabric_state = j("data", "onemind", "etc", "fabric.json")  # written by `onemind fabric join`
        self.hosts = j("etc", "hosts")                                   # a bind mount from /data on the image
        self.units = j("usr", "lib", "systemd", "system")                # the image's unit files (clock wait)
        self.state = j("data", "onemind", "firstboot", "state.json")
        self.kiosk_dir = j("data", "onemind", "kiosk")                   # the gateway owns it (onemind-gateway.service)
        self.kiosk_flag = j("data", "onemind", "kiosk", "enabled")
        self.kiosk_marker = j("data", "onemind", "firstboot", "kiosk-default")
        self.trial_flag = j("data", "onemind", "firstboot", "trial.json")  # the gateway reads it (ONEMIND_TRIAL_FILE)
        self.trial_light = j("data", "onemind", "firstboot", "trial-light")  # exists = heavy optional units stay off (drop-ins test it)
        self.trial_full = j("data", "onemind", "firstboot", "trial-full")    # the owner's switch: everything on, as on a real box
        self.cmdline = j("proc", "cmdline")
        self.compositor = j(KIOSK_COMPOSITOR.lstrip("/"))
        self.espeak = j("usr", "bin", "espeak-ng")                       # the box's voice (Debian espeak-ng), x86 image
        self.esp_conf = j("boot", "efi", "onemind.conf")
        self.esp_boot = j("boot", "efi", "EFI", "BOOT")                  # grub.cfg, grubenv and user.cfg live here
        self.esp_user_cfg = j("boot", "efi", "EFI", "BOOT", "user.cfg")  # the boot menu lock (os/assemble/grub.cfg.in)
        self.rauc_conf = j("etc", "rauc", "system.conf")                 # bootloader=grub or efi: the boot route
        self.efivars = j("sys", "firmware", "efi", "efivars")            # SecureBoot-<EFI_GLOBAL>: Secure Boot on or off
        self.cloud_userdata = j("var", "lib", "cloud", "instance", "user-data.txt")
        self.seed_mnt = j("run", "onemind", "seed")
        self.run = j("run", "onemind")
        self.console = j("dev", "console")
        self.dev = j("dev")
        self.console_active = j("sys", "class", "tty", "console", "active")    # the kernel console's terminals
        self.secrets_serial = j("run", "credentials", "@system", SECRETS_SERIAL_CREDENTIAL)
        # The same credential as the unit sees it. A unit with a mount namespace (PrivateTmp=, ProtectHome=: first boot
        # and the setup helper) cannot see /run/credentials/@system at all; systemd hides that tree and shows only the
        # unit's own $CREDENTIALS_DIRECTORY, filled by ImportCredential=onemind.secrets-serial in the unit.
        creds = os.environ.get("CREDENTIALS_DIRECTORY", "")
        self.unit_secrets_serial = os.path.join(creds, SECRETS_SERIAL_CREDENTIAL) if creds else ""
        self.lib = j("usr", "lib", "onemind")
        self.custodian = j("data", "onemind", "custodian")              # the gateway's backup job key (IMG-BACKUP-01)
        self.job_key = j("data", "onemind", "custodian", "job.key")
        self.backup = j("data", "onemind", "backup")                     # the agent's state; agent.json is its settings
        self.backup_conf = j("data", "onemind", "backup", "agent.json")
        self.backup_export = j("data", "onemind", "gateway", "backup-export")  # the built-ins' export (#616)
        self.rescue_tls = j("data", "onemind", "tls")   # https.crt/https.key for onemind-rescue (CORE-UPDATE-9)
        self.files = j("data", "onemind", "files")      # the gateway's ONEMIND_FILES_ROOT (and Samba's shares)
        self.pim_dav = j("data", "onemind", "pim-dav")
        self.map_packs = j("data", "onemind", "maps", "packs")
        # The @storage subvolume (the owner's files on a btrfs box, #152): data_encrypt.py makes its mount point, and
        # data-storage.mount mounts it here (Where=); snapper snapshots it. test_image_backups.py keeps the three equal.
        self.storage = j("data", "storage")
        self.k3s_data = j("data", "k3s")                # k3s --data-dir (a leaf removes it, retire_k3s)
        self.k3s_run = j("run", "k3s")                  # tmpfs: exists only if k3s started on this boot
        # k3s's node password (a bind of /data/state/etc-rancher-node); written when k3s first starts.
        self.node_password = j("etc", "rancher", "node", "password")
        self.backup_secrets = j("data", "onemind", "backup", "secrets")  # the agent's device key (onemindd backup-init)
        self.gateway_custodian = j("data", "onemind", "gateway", "custodian")  # the gateway's secret-store key


# ------------------------------------------------------------------ settings
def parse_conf(text: str) -> dict:
    """key = value lines; '#' comments; unknown keys rejected so a typo is not silently ignored."""
    out = {}
    for n, line in enumerate(text.splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if "=" not in line:
            raise ConfigError(f"line {n}: expected key = value")
        k, v = (s.strip() for s in line.split("=", 1))
        k = k.lower().replace("-", "_")
        if k not in CONF_KEYS:
            raise ConfigError(f"line {n}: unknown key {k!r} (known: {', '.join(CONF_KEYS)})")
        out[k] = v.strip("\"'")
    return out


def parse_userdata(text: str) -> dict | None:
    """The `onemind:` mapping of a #cloud-config document, or None when it has none."""
    if not text.lstrip().startswith("#cloud-config"):
        return None
    import yaml  # in the gateway venv
    try:
        doc = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"user-data is not valid YAML: {exc.__class__.__name__}") from exc
    if not isinstance(doc, dict) or "onemind" not in doc:
        return None
    om = doc["onemind"]
    if not isinstance(om, dict):
        raise ConfigError("user-data: 'onemind' must be a mapping")
    out = {}
    for k, v in om.items():
        k = str(k).lower().replace("-", "_")
        if k not in CONF_KEYS:
            raise ConfigError(f"user-data: unknown key onemind.{k}")
        out[k] = "" if v is None else str(v)
    return out


def parse_join_code(text: str) -> dict:
    """Check a join code as strictly as `onemind fabric join` does (internal/fabric/join.go ParseQR and
    Ticket.Validate), before anything is written. The '#' of a conf comment never appears in a code."""
    text = text.strip()
    if not JOIN_CODE_RE.match(text):
        raise ConfigError("join_code: expected the onemind-join:v1?... text from `onemind fabric ticket` or the dashboard")
    try:
        q = parse_qs(text.split("?", 1)[1], keep_blank_values=False, strict_parsing=True)
    except ValueError:
        raise ConfigError("join_code: malformed") from None
    if set(q) - {"code", "ca", "role", "hub"} or any(len(v) != 1 for v in q.values()):
        raise ConfigError("join_code: unexpected or repeated fields")
    t = {k: q.get(k, [""])[0] for k in ("code", "ca", "role", "hub")}
    if not TICKET_RE.match(t["code"]):
        raise ConfigError("join_code: the one-time code must look like 7KQ4-M2XP-9D3F")
    if not SHA_RE.match(t["ca"]):
        raise ConfigError("join_code: the box CA fingerprint must be 64 hex characters")
    if t["role"] not in ("", "worker", "leaf"):
        raise ConfigError("join_code: role must be worker or leaf")
    u = urlsplit(t["hub"])
    if (u.scheme != "https" or not u.hostname or u.username or u.password or u.path not in ("", "/")
            or u.query or u.fragment or not (HOSTNAME_RE.match(u.hostname) or _is_ip(u.hostname))):
        raise ConfigError("join_code: the hub must be an https URL such as https://box.local")
    t["ca"] = t["ca"].lower()
    return t


def _is_ip(s: str) -> bool:
    try:
        ipaddress.ip_address(s)
        return True
    except ValueError:
        return False


def validate(cfg: dict) -> dict:
    role = cfg.get("role", "").strip().lower()
    if role not in ROLES:
        raise ConfigError(f"role must be one of {', '.join(ROLES)} (got {role!r})")
    out = {"role": role, "name": cfg.get("name", "").strip() or "OneMind"}
    if not NAME_RE.match(out["name"]):
        raise ConfigError("name: 1-64 printable characters, no quotes or backslashes")
    kiosk = str(cfg.get("kiosk", "") or "").strip().lower()
    if kiosk:
        if kiosk not in KIOSK_ON + KIOSK_OFF:
            raise ConfigError("kiosk: on or off (whether a monitor on this box shows the OneMind desktop)")
        out["kiosk"] = "on" if kiosk in KIOSK_ON else "off"
    serial = str(cfg.get("secrets_serial", "") or "").strip().lower()
    if serial:
        if serial not in KIOSK_ON + KIOSK_OFF:
            raise ConfigError("secrets_serial: yes or no (whether first-boot secrets are also shown on a serial port)")
        if serial in KIOSK_ON:
            out["secrets_serial"] = "yes"
    owner_sha = str(cfg.get("owner_token_sha256", "") or "").strip()
    if owner_sha:
        if role != "hub":
            raise ConfigError("owner_token_sha256 is for a hub (a worker or leaf has no owner token)")
        if not SHA_RE.match(owner_sha):
            raise ConfigError("owner_token_sha256: the 64 hex characters of sha256 of your token "
                              "(make one: openssl rand -hex 32; hash it: printf %s TOKEN | sha256sum)")
        out["owner_token_sha256"] = owner_sha.lower()
    code, addr = cfg.get("join_code", "").strip(), cfg.get("hub_addr", "").strip()
    if role == "hub":
        if code or addr:
            raise ConfigError("join_code and hub_addr are for a worker or leaf; a hub makes join codes")
        return out
    if not code:
        raise ConfigError("join_code: required for this role. On the hub run `onemind fabric ticket` "
                          "(or Add a device on the dashboard) and copy the onemind-join:v1?... code")
    t = parse_join_code(code)
    if t["role"] and t["role"] != role:
        raise ConfigError(f"join_code: this code is for a {t['role']}, but role is {role}")
    out["join_code"] = code
    if addr:
        if not _is_ip(addr):
            raise ConfigError("hub_addr: the hub's IP address (used when <box>.local does not resolve)")
        out["hub_addr"] = str(ipaddress.ip_address(addr))
    return out


def _read(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def find_seed_device() -> str | None:
    for label in ("cidata", "CIDATA"):
        p = f"/dev/disk/by-label/{label}"
        if os.path.exists(p):
            return p
    return None


def read_nocloud(p: Paths, mount: bool = True) -> dict | None:
    text = _read(p.cloud_userdata)
    if text is None and mount:
        dev = None
        for _ in range(10):                 # udev may still be naming disks this early
            dev = find_seed_device()
            if dev:
                break
            time.sleep(1)
        if dev:
            os.makedirs(p.seed_mnt, exist_ok=True)
            if subprocess.run(["mount", "-o", "ro", dev, p.seed_mnt], capture_output=True).returncode == 0:
                try:
                    text = _read(os.path.join(p.seed_mnt, "user-data"))
                finally:
                    subprocess.run(["umount", p.seed_mnt], capture_output=True)
    return parse_userdata(text) if text else None


def find_config(p: Paths, mount: bool = True) -> tuple[dict | None, str | None]:
    cfg = read_nocloud(p, mount)
    if cfg is not None:
        return validate(cfg), "nocloud"
    text = _read(p.esp_conf)
    if text is not None:
        cfg = parse_conf(text)
        if cfg.get("role"):
            return validate(cfg), "esp"
    return None, None


# ------------------------------------------------------------------ files
def run_dir(p: "Paths") -> None:
    """/run/onemind, mode 0711: other users may pass through to a socket they are allowed on (the
    gateway to /run/onemind/host.sock and storage.sock) but cannot list it; the files in it stay 0600.
    A folder an earlier boot step made 0700 is loosened to 0711, never tightened or widened further."""
    os.makedirs(p.run, mode=0o711, exist_ok=True)
    os.chmod(p.run, 0o711)


def write(path: str, data: str, mode: int = 0o600, owner: tuple[int, int] | None = None) -> bool:
    """Atomic and durable write: temp file, fsync, rename, fsync of the folder. A power cut leaves the old file
    or the new one, never half of one, and once this returns the new one is on the disk (VM 501, bug 1).
    Returns False (and touches nothing) when the file already has exactly this content, mode and owner."""
    try:
        st = os.stat(path)
        if ((st.st_mode & 0o7777) == mode and (owner is None or (st.st_uid, st.st_gid) == owner)
                and _read(path) == data):
            return False
    except OSError:
        pass
    durable.atomic_write(path, data, mode, owner)      # temp + fsync + rename + fsync of the folder
    return True


def user_ids(name: str) -> tuple[int, int] | None:
    """uid/gid of a system user made at image build time (onemind 961, onemind-nats 962,
    onemind-headscale 963; onemind-pim-dav from sysusers.d); None where it does not exist (tests, a
    developer machine)."""
    try:
        pw = pwd.getpwnam(name)
        return pw.pw_uid, pw.pw_gid
    except KeyError:
        return None


def onemind_ids() -> tuple[int, int] | None:
    return user_ids("onemind")


def chown_tree(path: str, ids: tuple[int, int] | None) -> None:
    """Re-own a tree. A file that is gone by the time it is reached is skipped: something else may be working
    in the tree (k3s unpacks its binaries into a *-tmp folder and renames it), and one vanished file must not
    fail first boot, which would leave the box without its role units (cloud C4 reboot, issue #391)."""
    if not ids or not os.path.isdir(path):
        return
    for dirpath, _dirs, files in os.walk(path):
        for n in [dirpath, *(os.path.join(dirpath, f) for f in files)]:
            try:
                os.chown(n, *ids)
            except FileNotFoundError:
                pass


def token() -> str:
    return secrets.token_hex(32)


# ------------------------------------------------------------------ boot menu lock
# GRUB's menu is locked (os/assemble/grub.cfg.in): the A/B entries boot with no password, but editing an
# entry's command line or opening the GRUB shell needs the superuser "onemind". The password is made here,
# once per box, so no two boxes share one and none ships in the image. Only its PBKDF2 hash goes on the ESP
# (GRUB format, the one grub-mkpasswd-pbkdf2 prints); the password is shown once on the console.
BOOT_USER = "onemind"
BOOT_PW_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"   # no 0/o, 1/l/i: it is typed at a bare console
BOOT_PW_GROUPS = 5                                     # 5 groups of 4 from 31 symbols: about 99 bits
GRUB_PBKDF2_ROUNDS = 10000                             # grub-mkpasswd-pbkdf2's default


def boot_password() -> str:
    return "-".join("".join(secrets.choice(BOOT_PW_ALPHABET) for _ in range(4)) for _ in range(BOOT_PW_GROUPS))


def grub_pbkdf2(password: str, salt: bytes | None = None, rounds: int = GRUB_PBKDF2_ROUNDS) -> str:
    """`grub.pbkdf2.sha512.<rounds>.<salt hex>.<hash hex>`, as GRUB's password_pbkdf2 command expects
    (grub-core/lib/crypto.c, grub_crypto_pbkdf2 with HMAC-SHA512 and a 64-byte hash)."""
    salt = salt if salt is not None else secrets.token_bytes(64)
    h = hashlib.pbkdf2_hmac("sha512", password.encode(), salt, rounds, 64)
    return f"grub.pbkdf2.sha512.{rounds}.{salt.hex().upper()}.{h.hex().upper()}"


def boot_route(p: Paths) -> str | None:
    """The RAUC backend this image was built for (`bootloader=` in /etc/rauc/system.conf): "grub" on the GRUB route,
    "efi" on the signed-UKI route (D-019, os/assemble/assemble.py tree --boot efi), None when it cannot be read."""
    try:
        with open(p.rauc_conf) as f:
            for line in f:
                if line.startswith("bootloader="):
                    return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return None


EFI_GLOBAL = "8be4df61-93ca-11d2-aa0d-00e098032b8c"   # EFI_GLOBAL_VARIABLE: the SecureBoot variable's GUID


def secure_boot_on(p: Paths) -> bool:
    """True only when the firmware says Secure Boot is enforced: the SecureBoot variable's value byte is 1 (an efivarfs
    file starts with 4 attribute bytes; the 5th is the value). Absent, 0 or unreadable all count as off."""
    try:
        with open(os.path.join(p.efivars, f"SecureBoot-{EFI_GLOBAL}"), "rb") as f:
            data = f.read(5)
    except OSError:
        return False
    return len(data) == 5 and data[4] == 1


# On the signed-UKI route there is no boot menu to lock: the firmware starts the slot's signed UKI directly (its
# command line is inside the signed file). What still lets someone at the keyboard change how the box starts is the
# firmware's own setup screen (boot entries, Secure Boot on or off), and only a firmware admin password locks that.
# OneMind cannot set it for the owner, so first boot says so once instead of showing a GRUB password that does nothing.
FIRMWARE_LOCK = ("ONEMIND-FIRSTBOOT: no boot menu on this box: it starts a signed kernel directly, with no GRUB "
                 "password. Set a firmware admin password in the BIOS/UEFI setup")
FIRMWARE_LOCK_SB_ON = " so nobody at the keyboard can turn Secure Boot off or change how the box starts."
FIRMWARE_LOCK_SB_OFF = (". Secure Boot is off, so until you set that password anyone at the keyboard can change how "
                        "the box starts; turn Secure Boot on when you are ready (os/secureboot/README.md).")


def firmware_lock_advice(p: Paths) -> str | None:
    """The line first boot shows on the signed-UKI route, or None on every other route (GRUB has its own lock)."""
    if boot_route(p) != "efi":
        return None
    return FIRMWARE_LOCK + (FIRMWARE_LOCK_SB_ON if secure_boot_on(p) else FIRMWARE_LOCK_SB_OFF)


def ensure_boot_lock(p: Paths) -> str | None:
    """Give this box its boot menu password the first time. Returns the password to show, or None when it
    already has one, the box has no GRUB ESP (a board that boots another way), or it is on the signed-UKI route
    (no GRUB reads user.cfg there; firmware_lock_advice says what locks that box). Never raises: a full or
    read-only ESP must not stop first boot (the menu then stays locked with no password: nobody can edit it)."""
    if boot_route(p) == "efi" or not os.path.isdir(p.esp_boot) or os.path.exists(p.esp_user_cfg):
        return None
    pw = boot_password()
    try:
        write(p.esp_user_cfg, f"password_pbkdf2 {BOOT_USER} {grub_pbkdf2(pw)}\n", mode=0o600)
    except OSError as exc:
        log(f"could not write the boot menu password hash ({exc}); the boot menu stays locked for everyone")
        return None
    return pw


def lan_addr() -> str | None:
    """The IPv4 address this box's default route leaves from, read once (at first boot, or by `mesh`
    if the network was not up yet) and kept in /data/onemind/etc/lan-addr. connect() on a UDP socket
    sends no packet: it only asks the kernel which route and source address it would use.
    192.0.2.1 is TEST-NET-1 (RFC 5737), an address no real host has.
    A LAN without a router (offline, or QEMU's restrict=on network) gives no default route; then the
    box's one global IPv4 address on a real interface is its LAN address, if it has exactly one."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        addr = s.getsockname()[0]
    except OSError:
        addr = ""
    finally:
        s.close()
    if addr and not addr.startswith(("0.", "127.")):
        return addr
    try:
        r = run_cmd(["ip", "-4", "-o", "addr", "show", "scope", "global"])
    except OSError:
        return None
    return only_lan_addr(r.stdout) if r.returncode == 0 else None


# Interfaces that are never the LAN: the mesh, k3s (flannel, CNI, pods), containers, bridges.
VIRTUAL_IFACES = ("lo", "tailscale", "flannel", "cni", "veth", "kube", "docker", "virbr", "br-")


def only_lan_addr(ip_addr_out: str) -> str | None:
    """From `ip -4 -o addr show scope global`, the single LAN IPv4 address; None if none or several."""
    found = set()
    for line in ip_addr_out.splitlines():
        f = line.split()                       # "2: enp0s1    inet 192.0.2.10/24 brd ... scope global ..."
        if len(f) < 4 or f[2] != "inet" or f[1].startswith(VIRTUAL_IFACES):
            continue
        try:
            ip = ipaddress.IPv4Address(f[3].split("/")[0])
        except ValueError:
            continue
        if not (ip.is_loopback or ip.is_link_local or ip in MESH_V4):
            found.add(str(ip))
    return found.pop() if len(found) == 1 else None


def wait_for_lan(seconds: int, sleep=None) -> str | None:
    """lan_addr(), asked once a second for up to `seconds` until the box has a LAN IPv4 address. Bounded, never
    fatal: None when the network stays down (the box is then reached by name)."""
    nap = time.sleep if sleep is None else sleep
    for i in range(seconds + 1):
        lan = lan_addr()
        if lan or i == seconds:
            return lan
        nap(1)
    return None


def known_lan(p: Paths) -> str | None:
    v = (_read(p.lan_file) or "").strip()
    try:
        return str(ipaddress.IPv4Address(v))
    except ValueError:
        return None


# ------------------------------------------------------------------ the box CA and NATS keys (onemind_core)
def box_ca(p: Paths, box: str):
    """The gateway's own box CA (core/onemind_core/ca.py), in the gateway's tls dir. One CA signs the
    HTTPS certificate, Headscale's control certificate and the NATS leaf listener (IMG-MESH-01)."""
    from pathlib import Path

    from onemind_core.ca import BoxCA  # the gateway venv
    return BoxCA(Path(p.tls), box)


# The leg's own wait unit, which time-sync.target pulls in (rv7 OS-11, Debian-native audit row 3): Debian's
# chrony-wait.service (with the debian-services drop-in) or, on the Ubuntu CI hedge, systemd-time-wait-sync.service.
CLOCK_WAIT_UNITS = ("chrony-wait.service", "systemd-time-wait-sync.service")
SYSTEMD_UNITS = "/usr/lib/systemd/system"
TURN_SECRET_PATH = "/data/onemind/etc/turn.secret"   # Paths.turn_secret on the box; onemind_turn.SECRET_FILE
CLOCK_WAIT_TIMEOUT = 150   # past the units' own TimeoutStartSec (120 s on Debian, 90 s on Ubuntu)


def wait_for_clock(units_dir: str = SYSTEMD_UNITS, runner=subprocess.run) -> None:
    """Before the box CA is made (rv7 OS-11): give the network clock up to a minute to synchronise, because the CA
    and every certificate it signs carry the clock's date as their start. It re-runs the wait unit (restart, not
    start: when the setup wizard calls this, the boot's wait may be long over and the cable plugged in since). Never
    fatal and always bounded: a box without network makes its CA with the clock as it is (the unit's journal says)."""
    unit = next((u for u in CLOCK_WAIT_UNITS if os.path.exists(os.path.join(units_dir, u))), None)
    if unit is None:
        return
    try:
        runner(["systemctl", "restart", unit], check=False, timeout=CLOCK_WAIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        log(f"clock wait skipped: {exc.__class__.__name__}")


def make_ca(p: Paths, box: str) -> str:
    """Create (or keep) the box CA with the HTTPS and control certificates, then publish its
    certificate as /data/onemind/identity/ca.pem, the file tailscaled trusts (SSL_CERT_FILE).
    The CA key stays in the gateway's tls dir only. Returns the CA's sha256 fingerprint.
    The HTTPS certificate also names the LAN address first boot found (#1719), so the first join QR can offer it;
    the gateway re-checks the address every time it starts (serve.https_cert)."""
    ca = box_ca(p, box)
    lan = known_lan(p)
    ca.ensure_https_cert(lan_ips=[lan] if lan else [])
    ca.ensure_control_cert()
    os.makedirs(p.identity, mode=0o755, exist_ok=True)
    os.chmod(p.identity, 0o755)
    write(os.path.join(p.identity, "ca.pem"), _read(os.path.join(p.tls, "ca.crt")), 0o644)
    return ca.ca_fingerprint()


def nats_service_keys(p: Paths) -> None:
    """Service nkeys for the hub's own NATS clients (CORE-SEC-4, #161), as deploy/install.sh nats_install:
    the keys dir is root's, so the gateway can read its own seed but cannot replace onemindd's."""
    from pathlib import Path

    from onemind_core import natsconf
    os.makedirs(p.nats_keys, mode=0o755, exist_ok=True)
    os.chmod(os.path.dirname(p.nats_keys), 0o755)
    os.chmod(p.nats_keys, 0o755)
    # "observer" (#620) is the gateway's read-only reader of the server's connect and auth-error events:
    # natsconf puts it in the SYS account, not the hub account.
    for name in ("gateway", "onemindd", "observer"):
        natsconf.make_service_key(Path(p.nats_keys), name)
    ids = onemind_ids()
    if ids:
        for name in ("gateway", "observer"):
            os.chown(os.path.join(p.nats_keys, f"{name}.nk"), *ids)
    # The first accounts file (hub account with the two service keys); the gateway owns and rewrites it.
    os.environ.setdefault("ONEMIND_FABRIC_JETSTREAM_MAX_BYTES", str(jetstream_max_bytes(p)))
    natsconf.main([p.accounts, p.nats_keys])


def ensure_observer_key(p: Paths) -> None:
    """Every boot, hub only (#620): a box set up before the observer existed and updated through RAUC has
    no observer key, so the bus would stay unwatched for good. Make the key now, before the gateway starts:
    the gateway rewrites the accounts file at startup and puts the key in the SYS account. A key that is
    already there is kept."""
    from pathlib import Path

    from onemind_core import natsconf
    if not os.path.isfile(os.path.join(p.nats_keys, "gateway.nk")) or os.path.isfile(os.path.join(p.nats_keys, "observer.nk")):
        return
    natsconf.make_service_key(Path(p.nats_keys), "observer")
    ids = onemind_ids()
    if ids:
        os.chown(os.path.join(p.nats_keys, "observer.nk"), *ids)
    log("NATS observer key made (the bus is watched from the next gateway start)")


# The hub NATS reads copies of these from its runtime dir (onemind-nats.service, onemind-nats-files).
NATS_RUN = "/run/onemind-nats"
# The hub's JetStream store: the bind mount /var/lib/onemind-nats (fstab), on the data disk.
JETSTREAM_MOUNT = "/var/lib/onemind-nats"
JETSTREAM_DIR = JETSTREAM_MOUNT + "/jetstream"


def jetstream_max_bytes(p: Paths) -> int:
    """The hub's JetStream cap: a share of the data disk (core/onemind_core/jetstream.py, #601), never a
    fixed size. Read from the disk's total size, so the same disk always gives the same cap. A disk too
    small for JetStream raises: the hub is not set up with an uncapped or a useless store."""
    from onemind_core import jetstream  # the gateway venv (stdlib only at import)
    d = os.path.dirname(p.data)  # /data
    while not os.path.exists(d) and os.path.dirname(d) != d:
        d = os.path.dirname(d)   # not mounted yet (or a test root): the disk that will hold it
    return jetstream.cap_for_path(d)


# onemind-nats.service waits for the mesh address only when this line is in nats.conf. A box set up before
# IMG-MESH-01 has its own `leafnodes {` block (no mesh), so matching that would make it wait and fail.
MESH_LEAF_MARKER = "# onemind: mesh leaf listener"


def hub_nats_conf(mesh_ip: str | None = None, js_max_bytes: int | None = None) -> str:
    """The hub NATS as deploy/install.sh nats_install writes it: clients on loopback only, each with its
    own nkey (the included accounts file); with the mesh, the leaf-node listener on the hub's mesh
    address with TLS from the box CA, and nodes must present a certificate from it (verify).
    `js_max_bytes` is the JetStream cap (default: jetstream_max_bytes of /data); 0 or less is refused (#601)."""
    if js_max_bytes is None:
        js_max_bytes = jetstream_max_bytes(Paths("/"))
    if isinstance(js_max_bytes, bool) or not isinstance(js_max_bytes, int) or js_max_bytes <= 0:
        raise ValueError("hub nats.conf: JetStream without a cap is refused (#601)")
    out = ("# Written by onemind-firstboot (docs/leap/core/IMAGES.md §3; NETWORKING.md §7). Do not edit.\n"
           "# No shared secret: every client signs in with its own nkey (nats-accounts.conf, public keys only).\n"
           "server_name: hub\nlisten: 127.0.0.1:4222\nhttp: 127.0.0.1:8222\nmax_payload: 1MB\n"
           "# A dead leaf link shows within about a minute instead of 3-7 (FB-3 lab, observation \"outage detection\").\n"
           'ping_interval: "20s"\nping_max: 2\nwrite_deadline: "10s"\n'
           "# JetStream for app event streams (streams.py): file store only on the data disk, capped\n"
           "# in total; the ONEMIND account gets the same cap in nats-accounts.conf (natsconf.py).\n"
           f'jetstream {{\n  store_dir: "{JETSTREAM_DIR}"\n  max_file_store: {js_max_bytes}\n  max_memory_store: 0\n}}\n')
    if mesh_ip:
        out += (f"{MESH_LEAF_MARKER}\n"
                "leafnodes {\n"
                f'  listen: "{mesh_ip}:7422"\n'
                "  tls {\n"
                f'    cert_file: "{NATS_RUN}/nats.crt"\n'
                f'    key_file: "{NATS_RUN}/nats.key"\n'
                f'    ca_file: "{NATS_RUN}/ca.crt"\n'
                "    verify: true\n"
                "    timeout: 5\n"
                "  }\n}\n")
    else:
        out += "# No leaf-node listener yet: `onemind-firstboot mesh` adds it on the hub's mesh address.\n"
    return out + 'include "nats-accounts.conf"\n'


def gateway_env(p: Paths, st: dict, mesh_ip: str | None = None, js_max_bytes: int | None = None) -> str:
    """gateway.env, as deploy/install.sh gateway_env, from the state and what `mesh` found."""
    g, box, lan = p.gateway, st["box"], known_lan(p)
    js_max_bytes = jetstream_max_bytes(p) if js_max_bytes is None else js_max_bytes
    out = ("# Written by onemind-firstboot (core/README.md \"Environment\"; deploy/install.sh gateway_env)\n"
           f"ONEMIND_TOKENS_FILE={g}/tokens.yaml\nONEMIND_DATA_DIR={g}\n"
           f"ONEMIND_DB_URL=sqlite:///{g}/onemind.db\nONEMIND_AUDIT_PATH={g}/audit.jsonl\n"
           "ONEMIND_APPS_DIR=/usr/lib/onemind/apps\nONEMIND_CATALOG_DIR=/data/onemind/catalog\nONEMIND_APP_SCHEMA=/usr/lib/onemind/sdk/schema/onemind.app.schema.json\n"
           "ONEMIND_SANDBOX_RULES=/usr/lib/onemind/sdk/policy/app-objects.yaml\n"
           + GATEWAY_SA_ENV +
           "ONEMIND_DASHBOARD_DIST=/usr/lib/onemind/dashboard\nONEMIND_EXECUTOR=kubernetes\n"
           f"ONEMIND_KUBECTL=/usr/lib/onemind/bin/kubectl\nKUBECONFIG={g}/kubeconfig\n"
           "ONEMIND_NATS_URL=nats://127.0.0.1:4222\n"
           "# Files (core/onemind_core/files) live on the data partition, not in the read-only root; storage\n"
           "# actions talk to onemind-storage.service (onemindd storage serve) on /run/onemind/storage.sock.\n"
           "ONEMIND_FILES_ROOT=/data/onemind/files\nONEMIND_STORAGE_ENABLED=1\n"
           f"ONEMIND_NODE_ID={st['node_id']}\nONEMIND_INSTANCE_NAME={st['name']}\n"
           f"ONEMIND_TRIAL_FILE={p.trial_flag}\n"
           "# Plain HTTP :8080 is loopback only once ONEMIND_NET_TLS=1 (H-05, serve.py): local tools and the gate.\n"
           "ONEMIND_HOST=0.0.0.0\nONEMIND_PORT=8080\nONEMIND_GATEWAY_URL=http://onemind.local:8080\n"
           "# Networking (core/onemind_core/netconf.py; NETWORKING.md): HTTPS with the box CA on 443 and 8443,\n"
           "# onemind.local and <box>.local over mDNS (avahi).\n"
           f"ONEMIND_NET_BOX_NAME={box}\n"
           + (f"ONEMIND_NET_LAN_ADDR={lan}\n" if lan else "")
           + f"ONEMIND_NET_TLS=1\nONEMIND_NET_TLS_DIR={p.tls}\nONEMIND_NET_MDNS=1\n"
           "# Fabric joins (owner-approved). ONEMIND_FABRIC_K3S stays off: image workers have no k3s agent yet.\n"
           f"ONEMIND_FABRIC_HUB_URL=https://{box}.local\n"
           f"ONEMIND_FABRIC_NATS_ACCOUNTS_FILE={p.accounts}\n"
           f"ONEMIND_FABRIC_NATS_SERVICE_KEYS={p.nats_keys}\n"
           f"ONEMIND_FABRIC_NATS_NKEY_SEED={p.nats_keys}/gateway.nk\n"
           f"ONEMIND_FABRIC_JETSTREAM_MAX_BYTES={js_max_bytes}\nONEMIND_FABRIC_JETSTREAM_PATH={JETSTREAM_MOUNT}\n")
    out += map_gateway_env(p) + backup_gateway_env(p) + calls_gateway_env(p)
    if mesh_ip:
        out += ("# The mesh (written by `onemind-firstboot mesh` once the hub has its mesh address).\n"
                "ONEMIND_MESH_ENABLED=1\n"
                f"ONEMIND_MESH_HEADSCALE_URL=https://127.0.0.1:{HS_PORT}\n"
                f"ONEMIND_MESH_CONTROL_URL={CONTROL_URL}\n"
                f"ONEMIND_MESH_HEADSCALE_KEY_FILE={p.hs_key}\n"
                f"ONEMIND_MESH_HUB_IP={mesh_ip}\n")
    return out


def calls_gateway_env(p: Paths) -> str:
    """Calls (F4): the gateway signs short-lived TURN credentials with the relay's secret. The relay's host is the name
    each person used to reach the gateway (ONEMIND_CALLS_TURN_HOST stays unset), its port 3479 (onemind_turn.py)."""
    return f"ONEMIND_CALLS_TURN_SECRET_FILE={TURN_SECRET_PATH}\n"


def ensure_calls_relay(p: Paths, ids: tuple[int, int] | None) -> bool:
    """On every hub boot: the Calls relay's shared secret, made once per box (never in the image), 0600 and owned by
    the gateway's user; root (onemind-turn.service's renderer) reads it too. A missing or damaged file is made new:
    a call in progress then fails, nothing else does. Returns True when a new secret was written. Also points a
    gateway.env written before Calls had a relay at the secret."""
    # A symlink is never followed (BUILDER-BRIEFING item 7): it counts as damaged and the rename replaces it.
    current = "" if os.path.islink(p.turn_secret) else (_read(p.turn_secret) or "").strip()
    made = False
    if not re.fullmatch(r"[0-9a-f]{64}", current):
        write(p.turn_secret, token() + "\n", 0o600, ids)   # atomic and durable (temp, fsync, rename, fsync folder)
        made = True
    elif ids:
        try:
            st = os.stat(p.turn_secret)
            if (st.st_uid, st.st_gid) != ids or (st.st_mode & 0o7777) != 0o600:
                os.chown(p.turn_secret, *ids, follow_symlinks=False)
                os.chmod(p.turn_secret, 0o600)   # not a symlink: checked above
        except OSError:
            pass
    env = os.path.join(p.etc, "gateway.env")
    if os.path.exists(env):
        _append_missing(env, "ONEMIND_CALLS_TURN_SECRET_FILE", calls_gateway_env(p))
    return made


def map_gateway_env(p: Paths) -> str:
    return (f"ONEMIND_MAP_PACKS_DIR={p.map_packs}\n"
            f"ONEMIND_MAP_REGION_CATALOG={p.lib}/maps/regions.json\n"
            f"ONEMIND_MAP_REGION_KEY_FILE={p.lib}/keys/map-regions.pub\n")


# Keys gateway_env() writes only some of the time: an old line of these is first boot's own, never kept.
FIRSTBOOT_GATEWAY_KEYS = frozenset({"ONEMIND_NET_LAN_ADDR", "ONEMIND_BACKUPS_ENABLED", "ONEMIND_BACKUPS_JOB_KEY_FILE",
                                    "ONEMIND_BACKUPS_EXPORT_DIR", "ONEMIND_BACKUPS_AGENT_DIRS",
                                    "ONEMIND_BACKUPS_AGENT_PATHS"})
_ENV_KEY = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=")


def keep_operator_env(old: str | None, new: str) -> str:
    """A rewrite of gateway.env keeps every setting first boot never writes, word for word: the operator's
    own lines, such as the Photos hard-off (ONEMIND_PHOTOS_ENABLED=0) or a relocated ONEMIND_PHOTOS_DIR.
    Without this the mesh step's rewrite would switch Photos back on with its default library."""
    ours = {m.group(1) for m in map(_ENV_KEY.match, new.splitlines()) if m} | FIRSTBOOT_GATEWAY_KEYS
    kept = [line for line in (old or "").splitlines()
            if (m := _ENV_KEY.match(line)) and m.group(1) not in ours]
    if not kept:
        return new
    return new + "# Kept from the earlier gateway.env: settings onemind-firstboot does not write.\n" + "\n".join(kept) + "\n"


# ------------------------------------------------------------------ hub: backups (IMG-BACKUP-01)
# restic ships in the image (/usr/lib/onemind/restic). The agent runs inside onemindd and starts when
# agent.json exists; the gateway drives it when ONEMIND_BACKUPS_ENABLED=1. No destination is set here:
# the owner adds one and approves it, and setup stays gated on the emergency (recovery) kit.
K3S_BACKUP_VERSION = "v1.37.2-k3s1"     # os/versions.lock.yaml k3s.version, "+" written as "-"


def backup_system_paths(p: Paths, has_storage: bool | None = None) -> list[str]:
    """What the agent's `system` unit copies as files: settings, the box CA, NATS keys, and (#616) the
    built-ins' table export the gateway writes before each run, the built-in folders on this box (files, photos), and /data/storage, including built-in app records.
    Add the path only after it exists because restic fails the unit on a missing source."""
    if has_storage is None:
        has_storage = os.path.isdir(p.storage)
    paths = [p.etc, p.tls, p.nats_keys] + backup_identity_paths(p) + [p.backup_export, p.files, p.photos]
    if os.path.isdir(p.pim_dav):
        paths.append(p.pim_dav)
    return paths + ([p.storage] if has_storage else [])


def backup_identity_paths(p: Paths) -> list[str]:
    """The files a whole-box restore needs back (Lane S, S-X; final review 2, C-03), in the order the image recovery
    profile reads them (internal/backup/recoveryprofile.go): agent.json, the agent's device key, the gateway's
    secret-store key and the backup job key. agent.json is written by ensure_backup in the same step; the others
    are made by onemindd, the gateway and ensure_backup, so each joins once it exists (upgrade_agent_conf)."""
    return [p.backup_conf] + [d for d in (p.backup_secrets, p.gateway_custodian, p.custodian) if os.path.isdir(d)]


def backup_k3s_paths(p: Paths) -> list[str]:
    """The k3s unit's files. The node password joins once k3s has written it: a whole-box restore needs it, or the
    restored datastore refuses the new node (recoveryindex.go checks every k3s snapshot carries it)."""
    paths = ["/data/k3s/server/token", "/data/k3s/server/tls", "/data/k3s/server/cred"]
    return paths + (["/etc/rancher/node/password"] if os.path.isfile(p.node_password) else [])


def backup_system_excludes(p: Paths, has_storage: bool | None = None) -> list[str]:
    """snapper's snapshots live inside @storage (/data/storage/.snapshots): restic would walk every one of them on every
    run, and they are on-disk undo copies of files the backup already holds, so the system unit leaves them out."""
    if has_storage is None:
        has_storage = os.path.isdir(p.storage)
    excludes = []
    if has_storage:
        excludes.append(os.path.join(p.storage, ".snapshots"))
        work = os.path.join(p.storage, files_storage.WORK_NAME)
        if os.path.lexists(work):
            excludes.append(work)
        if files_storage.committed(pathlib.Path(p.files)):
            # Restic keeps the legacy path (including for restores from older
            # snapshots). The bind mount already carries the live tree.
            excludes.append(os.path.join(p.storage, "files"))
    if os.path.isdir(p.pim_dav):
        # Radicale replaces resources atomically. Its staging directories and rebuildable caches
        # can disappear during a snapshot, so copy the calendars, contacts and collection metadata.
        excludes.extend(os.path.join(p.pim_dav, "**", name) for name in (".Radicale.tmp-*", ".Radicale.cache"))
    return excludes


def agent_paths_line(p: Paths) -> str:
    """ONEMIND_BACKUPS_AGENT_PATHS: the folders agent.json's system unit really copies. The gateway counts a
    built-in folder as backed up only inside one of them, so a relocated library reads as outside the backup."""
    try:
        paths = json.loads(_read(p.backup_conf) or "{}")["units"]["system"]["paths"]
    except (KeyError, TypeError, ValueError):
        paths = None
    if not isinstance(paths, list) or not all(isinstance(x, str) for x in paths):
        paths = backup_system_paths(p)
    return f"ONEMIND_BACKUPS_AGENT_PATHS={','.join(paths)}\n"


def builtin_backup_env(p: Paths) -> str:
    """Tells the gateway where to write the built-ins' export and which default folders the agent copies."""
    return ("# Built-in apps' data in the system unit (#616; core/onemind_core/backups/units.py).\n"
            f"ONEMIND_BACKUPS_EXPORT_DIR={p.backup_export}\n"
            "ONEMIND_BACKUPS_AGENT_DIRS=ONEMIND_FILES_ROOT,ONEMIND_PHOTOS_DIR\n" + agent_paths_line(p))


def backup_gateway_env(p: Paths) -> str:
    """The gateway's backup lines; empty until the job key and agent.json both exist, so a half-done setup
    (a failed key, or an agent with no settings to start from) never reports backups as on."""
    if not (os.path.exists(p.job_key) and os.path.exists(p.backup_conf)):
        return ""
    return ("# Backups (core/onemind_core/backups; onemind-firstboot ensure_backup).\n"
            f"ONEMIND_BACKUPS_ENABLED=1\nONEMIND_BACKUPS_JOB_KEY_FILE={p.job_key}\n" + builtin_backup_env(p))


def backup_agent_conf(p: Paths, node_id: str) -> dict:
    """agent.json for the image (the same keys deploy/backup.sh writes for the developer install)."""
    s = p.backup
    return {
        "box_id": node_id, "node_id": node_id, "generation": 0,
        # Every complete run writes a recovery index, so a whole-box restore has a point to start from (C-03).
        # The "image" profile fixes where that restore finds the live files (internal/backup/recoveryprofile.go).
        # Activating it on the image waits for steps 4-6 of Lane S; staging and verifying works now.
        "exact_recovery": True, "recovery_profile": "image",
        "state_dir": s, "scratch_dir": f"{s}/scratch", "device_key_file": f"{s}/secrets/device.key",
        "restic": {"binary": "/usr/lib/onemind/restic", "cache_dir": f"{s}/cache"},
        "sqlite3_binary": "/usr/bin/sqlite3",
        "listen": "127.0.0.1:7480",
        "job_pubkey_file": f"{s}/job.pub",
        "storage_roots": ["/data/k3s/storage"],
        "schedule": {"minute": -1, "maintenance_hour": 3, "verify_weekday": 0, "verify_min_age": "1h",
                     "gateway_hourly": True},
        "retention": {"hourly": 24, "daily": 7, "weekly": 4, "monthly": 12},
        "targets": [],
        "units": {
            "system": {"paths": backup_system_paths(p),
                       **({"excludes": ex} if (ex := backup_system_excludes(p)) else {}),
                       "sqlite": [{"path": f"{p.gateway}/onemind.db", "name": "gateway.db"}],
                       "audit_log": f"{p.gateway}/audit.jsonl"},
            "k3s": {"paths": backup_k3s_paths(p),
                    "state_db": "/data/k3s/server/db/state.db", "version": K3S_BACKUP_VERSION},
        },
    }


def _append_missing(path: str, key: str, text: str) -> None:
    """Append text to an env file unless it already sets key (the file is 0600, so keep the mode)."""
    old = _read(path)
    if old is None or re.search(rf"(?m)^{key}=", old):
        return
    write(path, old + ("" if old.endswith("\n") else "\n") + text)


def upgrade_agent_conf(p: Paths) -> None:
    """A box set up before #616 (or before its /data/storage existed, #1148) keeps its agent.json; add the system and
    k3s paths and excludes it lacks. A box set up before S-X (C-03) also gets the recovery index turned on with the
    image profile. An OS update can also bump k3s: the k3s unit's version tag must follow the image's k3s
    (K3S_BACKUP_VERSION), or every later snapshot keeps the first-boot tag and ExactRecoveryPoint pairs a datastore
    with the wrong version (final review 2, C-08). Change nothing else."""
    conf = json.loads(_read(p.backup_conf) or "{}")
    units = conf.get("units")
    if not isinstance(units, dict):
        return
    changed = False
    # Only an agent.json this image wrote (its state on /data) gets the image profile.
    if conf.get("state_dir") == p.backup and (conf.get("exact_recovery") is not True or conf.get("recovery_profile") != "image"):
        conf["exact_recovery"], conf["recovery_profile"] = True, "image"
        changed = True
    system = units.get("system")
    if isinstance(system, dict):
        paths = list(system.get("paths") or [])
        excludes = list(system.get("excludes") or [])
        missing = [x for x in backup_system_paths(p) if x not in paths]
        missing_ex = [x for x in backup_system_excludes(p) if x not in excludes]
        if missing:
            system["paths"] = paths + missing
        if missing_ex:
            system["excludes"] = excludes + missing_ex
        changed = changed or bool(missing or missing_ex)
    k3s = units.get("k3s")
    if isinstance(k3s, dict):
        k3s_paths = list(k3s.get("paths") or [])
        missing_k3s = [x for x in backup_k3s_paths(p) if x not in k3s_paths]
        if missing_k3s:
            k3s["paths"] = k3s_paths + missing_k3s
            changed = True
        if k3s.get("version") != K3S_BACKUP_VERSION:
            k3s["version"] = K3S_BACKUP_VERSION
            changed = True
    if changed:
        write(p.backup_conf, json.dumps(conf, indent=2) + "\n")


def upgrade_backup_gateway_env(p: Paths) -> None:
    """Upgrade the old generated folder list, preserving operator-managed backup settings, and keep
    ONEMIND_BACKUPS_AGENT_PATHS equal to what agent.json copies now."""
    path = os.path.join(p.etc, "gateway.env")
    old = _read(path)
    if old is None or not re.search(r"(?m)^ONEMIND_BACKUPS_ENABLED=", old):
        return
    new = old
    if not re.search(r"(?m)^ONEMIND_PHOTOS_DIR=", old):
        new = re.sub(r"(?m)^ONEMIND_BACKUPS_AGENT_DIRS=ONEMIND_FILES_ROOT$",
                     "ONEMIND_BACKUPS_AGENT_DIRS=ONEMIND_FILES_ROOT,ONEMIND_PHOTOS_DIR", new)
    line, seen = agent_paths_line(p), []
    if re.search(r"(?m)^ONEMIND_BACKUPS_AGENT_PATHS=", new):   # one line, where the first one was
        new = re.sub(r"(?m)^ONEMIND_BACKUPS_AGENT_PATHS=.*\n?",
                     lambda _m: "" if seen else (seen.append(1) or line), new)
    else:
        new += ("" if new.endswith("\n") else "\n") + line
    if new != old:
        write(path, new)


def make_gateway_dir(path: str, ids: tuple[int, int] | None, mode: int = 0o700) -> None:
    """Make a folder in the gateway's own tree for the gateway, as root, without switching user (the
    wizard's helper has no CAP_SETUID/CAP_SETGID) and without following a link the gateway placed there:
    the parent and the folder are opened with O_NOFOLLOW, so a symlink raises instead of being followed."""
    parent, name = os.path.split(path.rstrip("/"))
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    pfd = os.open(parent, flags)
    try:
        made = False
        try:
            os.mkdir(name, mode, dir_fd=pfd)
            made = True
        except FileExistsError:
            pass
        fd = os.open(name, flags, dir_fd=pfd)
        try:
            if made:
                os.fchmod(fd, mode)
                if ids:
                    os.fchown(fd, *ids)
        finally:
            os.close(fd)
    finally:
        os.close(pfd)


def ensure_backup(p: Paths, st: dict) -> None:
    """Make a hub able to back up: the gateway's job key (its public half for the agent), agent.json and the
    two env files. Idempotent, so boxes set up before backups get it on their next boot. Any failure is
    logged and leaves backups off; it never stops the box from booting."""
    if st.get("role") != "hub":
        return
    try:
        ids = onemind_ids()
        for d, mode, owner in ((p.custodian, 0o700, ids), (p.backup, 0o700, None)):
            os.makedirs(d, mode=mode, exist_ok=True)
            os.chmod(d, mode)
            if owner:
                os.chown(d, *owner)
        if not os.path.exists(p.job_key):
            from onemind_core.backups.jobs import load_or_create_job_key  # the gateway venv
            load_or_create_job_key(pathlib.Path(p.job_key))
        if ids:
            chown_tree(p.custodian, ids)
        pub = os.path.join(p.backup, "job.pub")
        with open(os.path.join(p.custodian, "job.pub"), encoding="utf-8") as f:
            write(pub, f.read(), 0o644)
        # The gateway writes the built-ins' export here; the agent must find it at its first run (#616).
        os.makedirs(p.backup_export, mode=0o700, exist_ok=True)
        os.chmod(p.backup_export, 0o700)
        if ids:
            os.chown(p.backup_export, *ids)
        # The agent requires every configured source to exist, even before the first upload. The gateway
        # owns this folder and its parent: made for it without following a link it may have put there.
        os.makedirs(p.gateway, mode=0o750, exist_ok=True)
        make_gateway_dir(p.photos, ids)
        if not os.path.exists(p.backup_conf):
            write(p.backup_conf, json.dumps(backup_agent_conf(p, st["node_id"]), indent=2) + "\n")
        else:
            upgrade_agent_conf(p)
        _append_missing(os.path.join(p.etc, "onemindd.env"), "ONEMIND_BACKUP_CONF",
                        f"# Backups (IMG-BACKUP-01): onemindd starts the backup agent from this file.\n"
                        f"ONEMIND_BACKUP_CONF={p.backup_conf}\n")
        _append_missing(os.path.join(p.etc, "gateway.env"), "ONEMIND_BACKUPS_ENABLED", backup_gateway_env(p))
        _append_missing(os.path.join(p.etc, "gateway.env"), "ONEMIND_BACKUPS_EXPORT_DIR", builtin_backup_env(p))
        upgrade_backup_gateway_env(p)
    except Exception as e:  # noqa: BLE001
        log(f"backups not set up: {e}")


class UnsafeControlURL(ValueError):
    """Headscale would refuse this server_url at start (dive-mesh R1)."""


def _go_hostname(host_port: str) -> str:
    """Go's url.URL.Hostname(): drop a trailing ":port" (digits only) and the brackets of an IPv6 literal."""
    colon = host_port.rfind(":")
    if colon != -1 and re.fullmatch(r"[0-9]*", host_port[colon + 1:]):   # Go's validOptionalPort
        host_port = host_port[:colon]
    if host_port.startswith("[") and host_port.endswith("]"):
        host_port = host_port[1:-1]
    return host_port


def server_url_problem(server_url: str, base_domain: str = MESH_BASE_DOMAIN) -> str | None:
    """A line-for-line mirror of Headscale v0.29.8 isSafeServerURL (hscontrol/types/config.go), which makes
    `headscale serve` exit when the control name sits inside the MagicDNS domain: MagicDNS answers every
    *.<base_domain> name itself, so a client could lose its route to control. Returns Headscale's error text, or None.

    The quirk this keeps (on purpose, so the test catches it): Headscale splits url.Host, which still carries the
    port, so "control.onemind.internal:8444" passes only because its last label is "internal:8444", not "internal".
    Without the port ("https://control.onemind.internal", control behind the edge on :443) Headscale refuses to start.
    """
    host_port = urlsplit(server_url).netloc.rpartition("@")[2]     # Go's url.Host: no user info, port kept
    if _go_hostname(host_port) == base_domain:
        return ("server_url cannot use the same domain as base_domain in a way that could make the DERP "
                "and headscale server unreachable")
    server_parts, base_parts = host_port.split("."), base_domain.split(".")
    if len(server_parts) <= len(base_parts):
        return None
    for i in range(len(base_parts)):
        if server_parts[-i - 1] != base_parts[-i - 1]:
            return None
    return "server_url cannot be part of base_domain in a way that could make the DERP and headscale server unreachable"


def derp_ipv4(mode: str, lan: str, public: str | None = None) -> str | None:
    """The address the embedded DERP relay advertises in the DERP map (dive-mesh R2). Every device gets this map,
    so it must be one the device can dial from where it is:
      lan     the hub's LAN address (every device is at home);
      relay   none: devices dial the DERP host name (the control name), which a home node resolves through its
              /etc/hosts block and a device away from home reaches through the owner's relay; a LAN address there
              would send it to a private IP it cannot reach;
      direct  the hub's public address when the owner gave one, else none (the host name is used)."""
    if mode not in REACH_MODES:
        raise ValueError(f"reach mode must be one of {', '.join(REACH_MODES)}, got {mode!r}")
    if mode == "lan":
        addr = ipaddress.IPv4Address(lan)
        if addr in MESH_V4 or addr.is_loopback or addr.is_unspecified or addr.is_multicast:
            raise ValueError(f"lan mode needs the hub's LAN address, got {lan}")
        return str(addr)
    if mode == "direct" and public:
        addr = ipaddress.IPv4Address(public)
        if any(addr in n for n in LAN_V4) or addr in MESH_V4 or addr.is_loopback or addr.is_link_local \
                or addr.is_multicast or addr.is_unspecified:
            raise ValueError(f"direct mode needs the hub's public IPv4 address, got {public}")
        return str(addr)
    return None


def headscale_config(lan: str, mode: str = "lan", public: str | None = None, control_url: str = CONTROL_URL) -> str:
    """deploy/install.sh headscale_install's config, port 8444, with the image's state directory, for one reach mode.
    Refuses (UnsafeControlURL) a control URL Headscale itself would refuse at start, so a bad name fails here, at
    render time, with the reason, instead of as a coordinator that never comes up."""
    problem = server_url_problem(control_url)
    if problem:
        raise UnsafeControlURL(f"{control_url}: {problem} (the control name must move out of {MESH_BASE_DOMAIN}, "
                               f"or base_domain must change: founder call, dive-mesh R1)")
    ipv4 = derp_ipv4(mode, lan, public)
    derp_addr = f"    ipv4: {ipv4}\n" if ipv4 else ""
    return f"""# Written by onemind-firstboot (NETWORKING.md §4.2; same as deploy/install.sh). Do not edit.
# Reach mode: {mode}.
server_url: {control_url}
listen_addr: 0.0.0.0:{HS_PORT}
metrics_listen_addr: 127.0.0.1:9091
grpc_listen_addr: 127.0.0.1:50443
grpc_allow_insecure: false
tls_cert_path: /run/onemind-headscale/tls.crt
tls_key_path: /run/onemind-headscale/tls.key
noise:
  private_key_path: /var/lib/onemind-headscale/noise_private.key
prefixes:
  v4: 100.64.0.0/10
  v6: fd7a:115c:a1e0::/48
  allocation: sequential
derp:
  server:
    enabled: true
    region_id: 999
    region_code: onemind-hub
    region_name: OneMind hub
    verify_clients: true
    stun_listen_addr: 0.0.0.0:3478
    private_key_path: /var/lib/onemind-headscale/derp_server_private.key
    automatically_add_embedded_derp_region: true
{derp_addr}  urls: []
  paths: []
  auto_update_enabled: false
disable_check_updates: true
node:
  ephemeral:
    inactivity_timeout: 30m
database:
  type: sqlite
  sqlite:
    path: /var/lib/onemind-headscale/db.sqlite
    write_ahead_log: true
policy:
  mode: database
dns:
  magic_dns: true
  base_domain: {MESH_BASE_DOMAIN}
  override_local_dns: false
  nameservers:
    global: []
  extra_records_path: {HS_RECORDS_PATH}
unix_socket: /run/onemind-headscale/headscale.sock
unix_socket_permission: "0770"
logtail:
  enabled: false
log:
  level: info
"""


APP_LABEL_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


def mesh_extra_records(hub_ip: str | None, apps: tuple[str, ...] | list[str] = ()) -> str:
    """Headscale's extra-records file (NETWORKING §10): hub.onemind.internal and <app>.apps.onemind.internal point at
    the hub's mesh address. Headscale reloads it when its checksum changes, so keys and records are sorted and the
    same input always gives the same bytes. Before the hub has a mesh address the file is an empty list: Headscale
    refuses to start when the file is missing. Only A records reach clients (Headscale docs, ref/dns)."""
    if not hub_ip:
        return "[]\n"
    if ipaddress.IPv4Address(hub_ip) not in MESH_V4:
        raise ValueError(f"{hub_ip} is not a mesh address")
    names = [f"hub.{MESH_BASE_DOMAIN}"]
    for a in apps:
        if not APP_LABEL_RE.match(a):
            raise ValueError(f"app id {a!r} is not a DNS label")
        names.append(f"{a}.apps.{MESH_BASE_DOMAIN}")
    recs = [{"name": n, "type": "A", "value": hub_ip} for n in sorted(set(names))]
    return json.dumps(recs, indent=2, sort_keys=True) + "\n"


def reach_mode(st: dict) -> tuple[str, str | None]:
    """The reach mode first boot set up, and the owner's public address for direct mode. A box set up before reach
    modes existed has neither key, and was set up for its own LAN."""
    mode = st.get("reach") or "lan"
    if mode not in REACH_MODES:
        raise MeshError(f"reach mode {mode!r} has no coordinator on the box (one of {', '.join(REACH_MODES)})")
    return mode, st.get("public_addr") or None


def headscale_configtest(headscale: str = HEADSCALE, modes: tuple[str, ...] = REACH_MODES) -> int:
    """Image smoke test (dive-mesh M-1): render the config for every reach mode and run `headscale configtest` on it.
    configtest builds the whole server (keys, database), so state goes to a temp folder; nothing else changes."""
    import tempfile
    samples = {"lan": ("192.0.2.10", None), "relay": ("192.0.2.10", None), "direct": ("192.0.2.10", "203.0.113.7")}  # RFC 5737
    bad = 0
    for mode in modes:
        lan, public = samples[mode]
        with tempfile.TemporaryDirectory(prefix="hs-configtest-") as t:
            conf = headscale_config(lan, mode, public)
            for real, tmp in (("/var/lib/onemind-headscale", "state"), ("/run/onemind-headscale", "run"),
                              (HS_RECORDS_PATH, "extra-records.json")):
                conf = conf.replace(real, os.path.join(t, tmp))
            os.makedirs(os.path.join(t, "state"), mode=0o700)
            os.makedirs(os.path.join(t, "run"), mode=0o700)
            pathlib.Path(t, "extra-records.json").write_text(mesh_extra_records(None))
            pathlib.Path(t, "config.yaml").write_text(conf)
            r = subprocess.run([headscale, "configtest", "-c", os.path.join(t, "config.yaml")],
                               capture_output=True, text=True, timeout=60)
            ok = r.returncode == 0 and "Error" not in r.stdout + r.stderr and "deprecated" not in r.stdout + r.stderr
            print(f"headscale configtest {mode}: {'ok' if ok else 'FAILED'}")
            if not ok:
                print((r.stdout + r.stderr).strip()[-2000:], file=sys.stderr)
                bad += 1
    return 1 if bad else 0


def set_hosts(path: str, addr: str) -> bool:
    """The managed block of deploy/install.sh hosts_block: the coordinator names point at addr.
    /etc/hosts is a file bind mount on the image, which a rename cannot replace, so it is rewritten
    in place (as internal/fabric does). Returns True if it changed."""
    old = _read(path) or ""
    keep, skip = [], False
    for line in old.splitlines():
        if line == HOSTS_BEGIN:
            skip = True
        elif line == HOSTS_END:
            skip = False
        elif not skip:
            keep.append(line)
    new = "\n".join(keep + [HOSTS_BEGIN, f"{addr} control.onemind.internal join.onemind.internal", HOSTS_END]) + "\n"
    if new == old:
        return False
    with open(path, "w", encoding="utf-8") as f:
        f.write(new)
        f.flush()
        os.fsync(f.fileno())
    return True


# ------------------------------------------------------------------ rescue console TLS (CORE-UPDATE-9)
def issue_rescue_cert(p: Paths, hostname: str) -> str:
    """Hub only (CORE-UPDATE-9): the HTTPS pair for the rescue console on :7443, signed by the box CA.
    Kept if present. The key stays root-only: the rescue unit runs as root, the gateway never reads it.
    Returns "kept" or "created"."""
    d = p.rescue_tls
    key, csr, crt = (os.path.join(d, f) for f in ("https.key", "https.csr", "https.crt"))
    if os.path.exists(key) and os.path.exists(crt):
        return "kept"
    # The box CA: in the gateway's tls dir since IMG-MESH-01 (box_ca); a box set up before the mesh keeps
    # it in identity/.
    ca_dir = p.tls if os.path.exists(os.path.join(p.tls, "ca.key")) else p.identity
    ca_key = os.path.join(ca_dir, "ca.key")
    ca_crt = os.path.join(ca_dir, "ca.crt" if ca_dir == p.tls else "ca.pem")
    os.makedirs(d, mode=0o700, exist_ok=True)
    os.chmod(d, 0o700)
    ext = os.path.join(d, "https.ext")
    if ca_dir == p.tls:
        # The mesh-era box CA has name constraints (core/onemind_core/ca.py): it may sign only onemind.local,
        # <box>.local, onemind.internal and mesh addresses. A name outside them (bare host, localhost,
        # 127.0.0.1) makes every verifier reject the whole certificate, so ask only for permitted names.
        san = f"DNS:{hostname}.local,DNS:onemind.local"
    else:
        san = f"DNS:{hostname},DNS:{hostname}.local,DNS:onemind.local,DNS:localhost,IP:127.0.0.1"
    write(ext, f"subjectAltName={san}\nextendedKeyUsage=serverAuth\n", 0o600)
    run = lambda *a: subprocess.run(a, check=True, capture_output=True)
    try:
        run("openssl", "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
            "-subj", f"/O=OneMind/CN={hostname}", "-keyout", key, "-out", csr)
        run("openssl", "x509", "-req", "-in", csr, "-CA", ca_crt,
            "-CAkey", ca_key, "-CAcreateserial", "-days", "825", "-sha256",
            "-extfile", ext, "-out", crt)
    finally:
        for f in (csr, ext):
            if os.path.exists(f):
                os.remove(f)
    os.chmod(key, 0o600)
    os.chmod(crt, 0o644)
    return "created"


def ensure_rescue_tls(p: Paths) -> None:
    """Never fatal: without the pair the rescue unit refuses to start and the rest of the box is unaffected."""
    try:
        name = box_name(socket.gethostname())   # the same DNS-safe name the box CA uses
    except Exception:  # noqa: BLE001 - a name problem must not stop the box
        name = "onemind"
    try:
        issue_rescue_cert(p, name)
    except (OSError, subprocess.CalledProcessError) as e:
        log(f"rescue console certificate not made: {e}")



# ------------------------------------------------------------------ configure
def set_kiosk(p: Paths, on: bool) -> None:
    """Create or remove the kiosk flag. The folder belongs to the gateway user (it switches the flag over the
    API), so a flag made here as root stays removable by it. onemind-kiosk.path applies the change."""
    if on:
        os.makedirs(p.kiosk_dir, mode=0o755, exist_ok=True)
        os.chmod(p.kiosk_dir, 0o755)        # the unit's UMask=0077 would make it 0700: the kiosk user must see the flag
        ids = onemind_ids()
        if ids:
            os.chown(p.kiosk_dir, *ids)
        write(p.kiosk_flag, "on\n", 0o644, ids)
    else:
        try:
            os.unlink(p.kiosk_flag)
        except FileNotFoundError:
            pass


TRIAL_SCHEMA = "onemind.trial/v1"
TRIAL_CMDLINE = "onemind.trial=1"


def trial_source(p: Paths) -> str | None:
    """Where this box was told it is a trial box (a VM download), or None. Three places, first match wins:
    `trial = yes` in onemind.conf on the ESP (the trial image packager writes it), the same line in the
    onemind.conf.applied copy (so a factory reset after setup still knows), and `onemind.trial=1` on the kernel
    command line (a hypervisor setting for anyone who cannot touch the disk). A damaged file or an unknown
    key in it never decides: the box is then simply not marked, and the normal setup path reports the error."""
    for path, name in ((p.esp_conf, "esp"), (p.esp_conf + ".applied", "esp")):
        text = _read(path)
        if text is None:
            continue
        try:
            if parse_conf(text).get("trial", "").strip().lower() in KIOSK_ON:
                return name
        except ConfigError:
            continue
    cmdline = _read(p.cmdline)
    if cmdline and TRIAL_CMDLINE in cmdline.split():
        return "cmdline"
    return None


# The lighter trial profile (L5, founder 2026-12-02): a trial box is a 4 GB / 2 core VM, so the heavy OPTIONAL services stay
# off until the owner turns them on. Each unit below has a drop-in (20-onemind-trial-light.conf) with
# ConditionPathExists=!<trial-light>, so a real box (no such file) starts them exactly as before. Kept running on a trial
# box: the gateway and its database, NATS, the mesh, the dashboard, Market and k3s (apps need them), the firewall,
# mDNS, SSH and the kiosk screen. Turn the rest on: `touch /data/onemind/firstboot/trial-full` and reboot (or remove
# the trial-light file and `systemctl start <unit>` for one service).
TRIAL_LIGHT_UNITS = ("onemind-smb.service", "cups.service", "onemind-ups.service", "onemind-ups-monitor.service",
                     "smartmontools.service", "bluetooth.service")


def trial_profile(p: Paths) -> str | None:
    """Decide the lighter profile on every boot, before the units start: "light" (trial box, owner has not asked for
    everything: the trial-light file exists), "full" (trial box, trial-full exists), or None (a real box: the file
    is never written and a stale one is removed, so a real box can never run light by accident)."""
    try:
        if not os.path.exists(p.trial_flag):
            state = None
        elif os.path.exists(p.trial_full):
            state = "full"
        else:
            state = "light"
        if state == "light":
            os.makedirs(os.path.dirname(p.trial_light), mode=0o755, exist_ok=True)
            write(p.trial_light, "heavy optional services stay off on this trial box; touch trial-full to turn them on\n", 0o644)
        elif os.path.exists(p.trial_light):
            os.unlink(p.trial_light)
    except OSError as exc:  # never blocks boot: worst case everything starts, as on a real box
        log(f"trial profile not applied: {exc.__class__.__name__}")
        return None
    return state


def mark_trial(p: Paths) -> bool:
    """Write the "Trial box" flag at first boot of a trial image. Once only: an existing flag is left alone, so the
    date stays the first boot. The folder is the gateway's to read (0755, the file 0644, no secrets in it).
    A factory reset wipes /data, so the next first boot marks it again from the same source. True when written."""
    if os.path.exists(p.trial_flag):
        return False
    source = trial_source(p)
    if source is None:
        return False
    os.makedirs(os.path.dirname(p.trial_flag), mode=0o755, exist_ok=True)
    write(p.trial_flag, json.dumps({"schema": TRIAL_SCHEMA, "since": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                    "source": source}) + "\n", 0o644)
    return True


def kiosk_default(p: Paths) -> bool:
    """Kiosk on by default (founder 2026-11-28), on a box that is not set up yet and whose image has the
    compositor. Once only: the marker keeps an owner's later "off" off across reboots and updates, and a box set
    up before this change keeps the screen its owner knows. True when it switched the kiosk on."""
    if os.path.exists(p.kiosk_marker) or not os.path.exists(p.compositor):
        return False
    set_kiosk(p, True)
    write(p.kiosk_marker, "kiosk switched on by first boot (default); the owner may turn it off\n", 0o644)
    return True


def configure(p: Paths, cfg: dict, source: str) -> str | None:
    """Write role, secrets and service settings. Returns the owner token (hub) or None.
    state.json is written last: until it exists, the next boot configures again from scratch."""
    role = cfg["role"]
    # /data/onemind/etc is 0711: services running as their own users (onemind-headscale, onemind-nats,
    # the gateway's onemind) may open the files meant for them by name, but nobody can list the dir.
    # Every secret in it stays 0600.
    for d, mode in ((p.etc, 0o711), (p.secrets, 0o700)):
        os.makedirs(d, mode=mode, exist_ok=True)
        os.chmod(d, mode)
    node_id = hashlib.sha256(secrets.token_bytes(32)).hexdigest()[:12]
    write(os.path.join(p.etc, "node-id"), node_id + "\n", 0o644)
    st = {"schema": SCHEMA, "role": role, "name": cfg["name"], "source": source, "node_id": node_id, "mesh": 1}
    if cfg.get("secrets_serial") == "yes":
        st["secrets_serial"] = "yes"       # the owner's opt-in, kept: the box code (presence_serials) follows it later
    owner = None
    if role == "hub":
        box = box_name(socket.gethostname())
        # Before the CA is made: its LAN constraint is the subnet of this address, fixed for the CA's life.
        lan = wait_for_lan(CA_LAN_WAIT_S)
        if lan:
            write(p.lan_file, lan + "\n", 0o644)
        else:
            log(f"no LAN IPv4 address in {CA_LAN_WAIT_S} s: the box CA permits no LAN subnet; the box is reached by name")
        st["box"] = box
        wait_for_clock(p.units)
        st["ca_sha256"] = make_ca(p, box)
        ensure_rescue_tls(p)                # CORE-UPDATE-9: needs the box CA above
        nats_service_keys(p)
        write(os.path.join(p.etc, "nats.conf"), hub_nats_conf(None, jetstream_max_bytes(p)))
        write(os.path.join(p.etc, "onemindd.env"),
              "# Written by onemind-firstboot (contract §1)\n"
              "ONEMIND_NATS_URL=nats://127.0.0.1:4222\n"
              f"ONEMIND_NATS_NKEY_SEED={p.nats_keys}/onemindd.nk\n"
              f"ONEMIND_NODE_ROLE=hub\nONEMIND_NODE_ID={node_id}\nONEMIND_DISK_PATH=/data\n")
        ids = onemind_ids()
        os.makedirs(p.gateway, mode=0o750, exist_ok=True)
        if ids:
            os.chown(p.gateway, *ids)
        if cfg.get("owner_token_sha256"):        # the owner made the token and already has it: nothing to show
            h = cfg["owner_token_sha256"]
            st["owner_token"] = "owner_token_sha256"
        else:
            owner = token()
            h = hashlib.sha256(owner.encode()).hexdigest()
        write(os.path.join(p.gateway, "tokens.yaml"),
              "# OneMind gateway principals (written by onemind-firstboot; only sha256 of each token).\n"
              f"tokens:\n  \"sha256:{h}\": {{id: owner, kind: person, role: owner, retire_on_setup: true}}\n", 0o600, ids)
        ensure_backup(p, st)
        write(os.path.join(p.etc, "gateway.env"), gateway_env(p, st))
        chown_tree(p.gateway, ids)          # BoxCA and natsconf ran as root: the gateway must own its tree
    else:
        # Until the join, onemindd has no bus; `onemind fabric join` points it at the local leaf.
        write(os.path.join(p.etc, "onemindd.env"),
              "# Written by onemind-firstboot (contract §1); `onemind fabric join` updates it\n"
              "ONEMIND_NATS_URL=nats://127.0.0.1:4222\nONEMIND_NODE_ROLE=node\n"
              f"ONEMIND_NODE_ID={node_id}\nONEMIND_DISK_PATH=/data\n")
        # tailscaled trusts /data/onemind/identity/ca.pem (its unit's SSL_CERT_FILE and Condition); the join
        # writes the box CA to $ONEMIND_ETC_DIR/identity/ca.pem before it restarts tailscaled, so this
        # link makes both names one file.
        if not os.path.lexists(p.identity):
            os.symlink(os.path.join("etc", "identity"), p.identity)
        write(p.join_code, cfg["join_code"] + "\n")
        if cfg.get("hub_addr"):
            st["hub_addr"] = cfg["hub_addr"]
        st["hub"] = parse_join_code(cfg["join_code"])["hub"]
    # The desktop is the hub's (it serves the dashboard); a worker or leaf screen shows the text screen, which
    # says to manage it from the hub. On a hub an explicit choice wins; without one the default stays.
    kiosk = cfg.get("kiosk") if role == "hub" else "off"
    if kiosk:
        set_kiosk(p, kiosk == "on")
        st["kiosk"] = kiosk
    write(os.path.join(p.etc, "role"), role + "\n", 0o644)
    # Everything above (helpers from onemind_core wrote some of it) is on the disk before the box says it is
    # configured: state.json is the "done" mark, and a power cut after it must not find empty secrets.
    durable.sync_fs(p.data if os.path.isdir(p.data) else p.root)
    st["configured_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    write(p.state, json.dumps(st, indent=2) + "\n", 0o644)
    return owner


def box_name(hostname: str) -> str:
    from onemind_core.ca import box_name_from_hostname
    return box_name_from_hostname(hostname)


def load_state(p: Paths) -> dict | None:
    text = _read(p.state)
    if not text:
        return None
    try:
        st = json.loads(text)
    except json.JSONDecodeError:
        return None
    return st if isinstance(st, dict) and st.get("role") in ROLES else None


# ------------------------------------------------------------------ side effects on the box
def console(p: Paths, msg: str) -> None:
    """To the console only (the owner token must never land in the journal)."""
    try:
        with open(p.console, "a") as c:
            c.write(msg + "\n")
    except OSError:
        pass


# The owner token and the boot menu password (rv7 OS-03). With `console=tty0 console=ttyS0,115200` (every x86 and
# cloud board) /dev/console IS the serial port, and serial logs are stored where others read them (AWS
# get-console-output, Azure boot diagnostics, Proxmox, QEMU `-serial file:`): the same leak #1118 closed for the disk
# recovery key (data_encrypt.key_terminals). So secrets go only to the screen's own terminals of the kernel console,
# and to /run/onemind (the setup page and the recovery kit read them there). A serial port gets them only when the
# machine booted with the system credential onemind.secrets-serial=yes (SMBIOS type 11 or systemd.set_credential= on
# the kernel command line): set by whoever runs the machine or owns its locked boot menu, never by someone who can
# only read the log. The QEMU battery sets it (test/qemu/CRITERIA-FIRSTBOOT.md section 34); no image does.
SECRETS_SERIAL_CREDENTIAL = "onemind.secrets-serial"
SCREEN_TTY = re.compile(r"^tty\d+$")                          # the screen's virtual terminals (tty0 = the one in front)
SERIAL_TTY = re.compile(r"^(ttyS|ttyAMA|ttyUSB|ttyGS)\d+$")


def secret_terminals(p: Paths, serial: bool = False) -> list[str]:
    """The terminals a secret may be shown on: the kernel console's screen terminals, plus its serial ports only with
    the opt-in credential or `serial` (the owner's `secrets_serial = yes` in onemind.conf or the user-data). Never
    /dev/console, and nothing (the secret is then only in /run) when unknown."""
    names = (_read(p.console_active) or "").split()
    serial_ok = serial or serials_opted_in(p)
    return [os.path.join(p.dev, n) for n in names if SCREEN_TTY.match(n) or (serial_ok and SERIAL_TTY.match(n))]


def serials_opted_in(p: Paths) -> bool:
    """The machine booted with the onemind.secrets-serial credential (set by whoever runs the machine): read from the
    unit's own credentials (ImportCredential=, the only copy a sandboxed unit can see), else the system's."""
    for path in (p.unit_secrets_serial, p.secrets_serial):
        if path and (_read(path) or "").strip().lower() in ("yes", "true", "1", "on"):
            return True
    return False


def show_secret(p: Paths, msg: str, serial: bool = False) -> int:
    """Write one line to every terminal secret_terminals allows; returns how many took it. Never raises, never
    blocks (O_NONBLOCK: a serial port nobody listens on must not hang first boot), never creates a file."""
    n = 0
    for dev in secret_terminals(p, serial):
        try:
            fd = os.open(dev, os.O_WRONLY | os.O_APPEND | os.O_NOCTTY | os.O_NONBLOCK)
        except OSError:
            continue
        try:
            os.write(fd, (msg + "\n").encode("utf-8", "replace"))
            n += 1
        except OSError:
            pass
        finally:
            os.close(fd)
    return n


def presence_serials(p: Paths) -> list[str]:
    """The serial ports among the kernel's system consoles that may show the box confirmation code (D-028: the
    six-digit code that claims an unclaimed box or confirms an approval, #1724). The same rule as the owner token and
    the setup code: only with the onemind.secrets-serial credential or the owner's own secrets_serial = yes (kept in
    state.json), because a serial log is often stored where others read it. The screen's terminals are left out:
    onemind-screen draws the code there itself."""
    st = load_state(p) or {}
    return [d for d in secret_terminals(p, st.get("secrets_serial") == "yes") if SERIAL_TTY.match(os.path.basename(d))]


def write_terminals(devices: list[str], msg: str) -> int:
    """One line to each terminal: never raises, never blocks (O_NONBLOCK), never creates a file, never the journal."""
    n = 0
    for dev in devices:
        try:
            fd = os.open(dev, os.O_WRONLY | os.O_APPEND | os.O_NOCTTY | os.O_NONBLOCK)
        except OSError:
            continue
        try:
            os.write(fd, (msg + "\r\n").encode("utf-8", "replace"))
            n += 1
        except OSError:
            pass
        finally:
            os.close(fd)
    return n


def log(msg: str) -> None:
    print(f"onemind-firstboot: {msg}", flush=True)


def systemctl(*args: str) -> int:
    return subprocess.run(["systemctl", *args], check=False).returncode


def run_cmd(argv: list[str], env: dict | None = None) -> subprocess.CompletedProcess:
    """Run a helper with its output captured (never printed: some of it is a key)."""
    return subprocess.run(argv, capture_output=True, text=True, env=env, check=False)


def run_stream(argv: list[str], env: dict, on_line) -> int:
    """Run a command, handing each output line to on_line as it comes (the join's progress)."""
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
    assert proc.stdout is not None
    for line in proc.stdout:
        on_line(line.rstrip("\n"))
    return proc.wait()


def ensure_files_root(p: Paths) -> None:
    """Make the files root (ONEMIND_FILES_ROOT) before the gateway starts. Its unit lists the folder in
    ReadWritePaths=, and systemd refuses to start a unit whose read-write path is missing (226/NAMESPACE):
    the mount namespace is set up before any ExecStartPre= runs, even a "+" one, so the unit cannot make it
    itself. Only the folder is (re-)owned, never its contents. Every boot, so updated boxes get it too."""
    legacy = pathlib.Path(p.files)
    legacy.parent.mkdir(parents=True, mode=0o755, exist_ok=True)
    ids = onemind_ids()
    try:
        if files_storage.prepare(legacy, pathlib.Path(p.storage), log, ids=ids):
            return  # The canonical directory already has the right ownership and mode.
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        if files_storage.committed(legacy) or legacy.is_symlink():
            raise
        reason = str(exc) if type(exc) is RuntimeError else type(exc).__name__
        log(f"Files migration deferred; using the original tree ({reason})")
    os.makedirs(p.files, mode=0o750, exist_ok=True)
    os.chmod(p.files, 0o750)
    if ids:
        os.chown(p.files, *ids)


def ensure_files_history(p: Paths, ids: tuple[int, int] | None) -> None:
    """Give the gateway read-only access to Snapper once Files uses the storage mount."""
    if ids is None or not os.path.ismount(p.storage):
        return
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        if not os.path.samefile(p.files, os.path.join(p.storage, "files")):
            return  # this slot has not moved Files into the snapshotted tree
        storage = os.open(p.storage, flags)
        try:
            history = os.open(".snapshots", flags, dir_fd=storage)
        finally:
            os.close(storage)
        try:
            info = os.fstat(history)
            if info.st_ino == 256 and info.st_uid == 0:  # root of a root-owned Btrfs subvolume
                os.fchown(history, 0, ids[1])
                os.fchmod(history, 0o750)
        finally:
            os.close(history)
    except FileNotFoundError:
        return  # a disk without Snapper still serves live Files
    except OSError as exc:
        log(f"Files history is unavailable: {exc}")


def ensure_builtin_app_storage(p: Paths, ids: tuple[int, int] | None) -> None:
    apps = os.path.join(p.storage, "apps")
    plain = os.path.join(p.storage, ".onemind-plain-storage")
    if any(os.path.islink(path) for path in (p.storage, apps, plain)):
        log("ONEMIND-FIRSTBOOT: refusing symlink at the built-in app storage path")
        return
    if not os.path.exists(p.storage):
        # Older ext4 images have no @storage mount point. Keep the same data layout on ext4.
        os.makedirs(p.storage, mode=0o755)
        with open(plain, "x", encoding="utf-8"):
            pass
    if not (os.path.isdir(os.path.join(p.storage, ".snapshots")) or os.path.isfile(plain)):
        log("ONEMIND-FIRSTBOOT: built-in apps are waiting for the storage subvolume")
        return
    os.makedirs(apps, mode=0o700, exist_ok=True)
    if ids:
        os.chown(apps, *ids, follow_symlinks=False)


def ensure_pim_dav_root(p: Paths) -> None:
    """Radicale's storage, owned by onemind-pim-dav. That id comes from sysusers.d at image build time
    (gate review #1458), so a later image may pick another one: then everything stored under the old id
    is re-owned. The root goes last, so an interrupted pass is finished on the next boot."""
    if (ids := user_ids("onemind-pim-dav")) is None:
        return
    os.makedirs(p.pim_dav, mode=0o700, exist_ok=True)
    os.chmod(p.pim_dav, 0o700)
    st = os.stat(p.pim_dav)
    if (st.st_uid, st.st_gid) == ids:
        return
    for dirpath, _dirs, files in os.walk(p.pim_dav, topdown=False):  # bottom-up: each folder after its files
        for n in [*(os.path.join(dirpath, f) for f in files), *([dirpath] if dirpath != p.pim_dav else [])]:
            try:
                os.chown(n, *ids, follow_symlinks=False)
            except FileNotFoundError:
                pass
    os.chown(p.pim_dav, *ids)


def ensure_map_storage(p: Paths, ids: tuple[int, int] | None) -> None:
    os.makedirs(p.map_packs, mode=0o755, exist_ok=True)
    # The parent too, on every boot: makedirs makes it under this unit's UMask=0077 (root 0700), and then the gateway
    # cannot reach maps/packs at all (GET /v1/map/packs answered 500 on the alpha lab box). It holds only the packs.
    os.chmod(os.path.dirname(p.map_packs), 0o755)
    os.chmod(p.map_packs, 0o755)
    if ids:
        os.chown(p.map_packs, *ids)
    # Images updated after initial setup already have a gateway.env. Keep explicit settings.
    path = os.path.join(p.etc, "gateway.env")
    if os.path.isfile(path):
        env = _read(path)
        keys = {line.partition("=")[0] for line in env.splitlines()}
        missing = [line for line in map_gateway_env(p).splitlines() if line.partition("=")[0] not in keys]
        if missing:
            write(path, env.rstrip("\n") + "\n" + "\n".join(missing) + "\n")


# The box's voice for Legacy's read-aloud (core/onemind_core/legacy/model.py speech_engine). Debian's espeak-ng ships in
# the x86 image (os/boards/x86_64-efi/packages-debian.txt) and the gateway runs it directly (routers/legacy.py speak).
VOICE_ENV = ("# The box's voice (Debian espeak-ng, shipped in this image): Legacy reads answers aloud. An empty value turns\n"
             "# it off and is kept, as is any other value the owner sets.\n"
             "ONEMIND_LEGACY_SPEECH_ENGINE=espeak-ng\n")


def ensure_voice(p: Paths) -> None:
    """On every hub boot: turn the box's voice on when the image ships espeak-ng and gateway.env does not set it yet.
    The x86 image shipped espeak-ng, but nothing set ONEMIND_LEGACY_SPEECH_ENGINE, so every box said it had no voice.
    An existing line (the owner's, even an empty one that turns the voice off) is never touched; no espeak-ng (the
    Raspberry Pi image), no line, and the gateway says honestly that there is no voice."""
    if os.path.isfile(p.espeak) and os.access(p.espeak, os.X_OK):
        _append_missing(os.path.join(p.etc, "gateway.env"), "ONEMIND_LEGACY_SPEECH_ENGINE", VOICE_ENV)


def ensure_flags_readable(p: Paths) -> None:
    """On every hub boot: let the gateway open the trial flag (ONEMIND_TRIAL_FILE) by name. The folder is made under
    this unit's UMask=0077 (root 0700), and then GET /v1/os/about failed on the alpha lab box. 0711: it may enter,
    not list; every file in it is 0644 or the gateway's to read anyway (state.json, trial.json, the markers)."""
    folder = os.path.dirname(p.trial_flag)
    if os.path.isdir(folder):
        os.chmod(folder, 0o711)


# What k3s writes under its --data-dir. /data/k3s itself and /data/k3s/storage are made on every box by
# onemind-data-layout.service and tmpfiles.d/onemind-backup.conf, so they stay.
K3S_WRITES = ("server", "agent", "data")


def retire_k3s(p: Paths) -> None:
    """An edge (role leaf, #751) never runs a k3s server, yet the image boots one before the box has a role.
    k3s.service skips itself once the role file says leaf (k3s.service.d/20-onemind-leaf.conf); this stops the
    one that ran on the boot the role was picked, and on a later boot, when k3s never started (no /run/k3s, a
    tmpfs), removes what it left on /data: its own server token, certificates and datastore. Never while k3s
    may still hold the folder. Pods it started keep running until the next restart (KillMode=process).
    Only a k3s that is already running is stopped: a stop sent while its start job still waits (for
    network-online.target) would cancel that job, so k3s would never reach its condition and the skip would
    not show (CRITERIA-EDGE.md EG2 found this)."""
    try:
        state = run_cmd(["systemctl", "show", "-p", "ActiveState", "--value", "k3s.service"]).stdout.strip()
    except OSError:
        state = "unknown"                  # no systemctl: never remove anything on a guess
    running = os.path.lexists(p.k3s_run) or state in ("active", "activating", "reloading")
    if running:
        systemctl("stop", "--no-block", "k3s.service")
    left = [os.path.join(p.k3s_data, d) for d in K3S_WRITES if os.path.lexists(os.path.join(p.k3s_data, d))]
    if running or state not in ("inactive", "failed") or not left:
        return
    for d in left:
        shutil.rmtree(d, ignore_errors=True)
    msg = "ONEMIND-FIRSTBOOT: edge: removed the k3s state left from before the role was picked"
    log(msg); console(p, msg)


def start_units(p: Paths, st: dict) -> None:
    role = st["role"]
    if role == "leaf":
        retire_k3s(p)
    if role == "hub":
        ensure_files_root(p)               # before the gateway: its sandbox needs the folder to exist
        ensure_pim_dav_root(p)
        ids = onemind_ids()
        ensure_files_history(p, ids)
        ensure_builtin_app_storage(p, ids)
        ensure_map_storage(p, ids)
        ensure_flags_readable(p)           # the gateway reads the trial flag (GET /v1/os/about)
        ensure_voice(p)                    # before the gateway reads gateway.env: espeak-ng ships, so the box speaks
        ensure_calls_relay(p, ids)         # before the gateway and onemind-turn.service: the relay's per-box secret
        ensure_rescue_tls(p)               # boxes configured before CORE-UPDATE-9 get their pair now
        # uid of "onemind" is fixed in the image (961), but re-own after an update anyway.
        chown_tree(p.gateway, ids)
        ensure_backup(p, st)               # boxes configured before IMG-BACKUP-01 get backups on this boot
        # C-01: boxes configured before the image used the hardened identity; the gateway must bind its role per app.
        _append_missing(os.path.join(p.etc, "gateway.env"), "ONEMIND_SANDBOX_GATEWAY_SA", GATEWAY_SA_ENV)
    units = ROLE_UNITS if st.get("mesh") else LEGACY_ROLE_UNITS
    systemctl("start", "--no-block", *units[role])


def apply(p: Paths) -> int:
    st = load_state(p)
    if st:
        msg = f"ONEMIND-FIRSTBOOT: already configured role={st['role']} node_id={st.get('node_id', '?')}"
        log(msg); console(p, msg)
        if not st.get("mesh"):
            msg = ("ONEMIND-FIRSTBOOT: this box was set up before the mesh (IMG-MESH-01) and keeps running as it is; "
                   "to put it on the mesh, reinstall it (docs/leap/core/IMAGES.md §3)")
            log(msg); console(p, msg)
        if st.get("role") == "hub":
            try:
                ensure_observer_key(p)
            except Exception as exc:   # never blocks boot: the bus stays unwatched, nothing else changes
                log(f"observer key not made: {exc.__class__.__name__}")
        if trial_profile(p) == "light":
            log("trial box: heavy optional services stay off (" + ", ".join(TRIAL_LIGHT_UNITS) + ")")
        start_units(p, st)
        return 0
    if mark_trial(p):
        msg = "ONEMIND-FIRSTBOOT: this is a trial box (first boot from a trial image); the dashboard says so, and a factory reset starts it over"
        log(msg); console(p, msg)
    if trial_profile(p) == "light":
        msg = "ONEMIND-FIRSTBOOT: trial box runs light: file sharing, printing, UPS, disk health and Bluetooth stay off until you turn them on"
        log(msg); console(p, msg)
    if kiosk_default(p):
        msg = "ONEMIND-FIRSTBOOT: a monitor on this box shows the OneMind desktop (kiosk on; `onemind kiosk disable` turns it off)"
        log(msg); console(p, msg)
    try:
        cfg, source = find_config(p)
    except ConfigError as exc:
        msg = f"ONEMIND-FIRSTBOOT: invalid settings ({exc}); waiting for the setup wizard"
        log(msg); console(p, msg)
        systemctl("start", "--no-block", "onemind-setup.service")
        return 0
    if cfg is None:
        msg = "ONEMIND-FIRSTBOOT: not configured; waiting for the setup wizard at http://onemind.local:8080/"
        log(msg); console(p, msg)
        systemctl("start", "--no-block", "onemind-setup.service")
        return 0
    return finish(p, cfg, source)


def join_hint(p: Paths) -> str:
    lan = known_lan(p) or "<this hub's LAN address>"
    return ("ONEMIND-FIRSTBOOT: to join a worker or leaf: on this hub run `onemind fabric ticket` (or Add a device "
            "on the dashboard) for a join code, then put `join_code = <the code>` and "
            f"`hub_addr = {lan}` in onemind.conf on the new box (LAN address of this hub: {lan})")


def finish(p: Paths, cfg: dict, source: str) -> int:
    owner = configure(p, cfg, source)
    if source == "esp":
        try:
            os.replace(p.esp_conf, p.esp_conf + ".applied")
        except OSError:
            pass
    st = load_state(p)
    msg = f"ONEMIND-FIRSTBOOT: configured role={cfg['role']} source={source} node_id={st['node_id']}"
    log(msg); console(p, msg)
    serial = cfg.get("secrets_serial") == "yes"     # the owner's own opt-in (onemind.conf or user-data)
    where = "this box's screen and its serial console" if serial or serials_opted_in(p) else \
        "this box's screen, never on a serial console"
    boot_pw = ensure_boot_lock(p)
    if boot_pw:
        run_dir(p)
        write(os.path.join(p.run, "boot-menu-password"), boot_pw + "\n")   # tmpfs: for the recovery kit, gone at reboot
        show_secret(p, f"ONEMIND BOOT MENU PASSWORD (user {BOOT_USER}, shown once, only its hash is stored): {boot_pw}",
                    serial)
        console(p, f"ONEMIND-FIRSTBOOT: the boot menu password is shown once on {where}; "
                   "until the next reboot it is also in /run/onemind/boot-menu-password")
    advice = firmware_lock_advice(p)    # signed-UKI route: no boot menu password; the firmware's own lock instead
    if advice:
        log(advice); console(p, advice)
    if owner:
        run_dir(p)
        write(os.path.join(p.run, "owner-token"), owner + "\n")  # tmpfs: for the wizard, gone at reboot
        show_secret(p, "ONEMIND-FIRSTBOOT: the owner token below is shown once; only its sha256 is stored.", serial)
        show_secret(p, f"ONEMIND OWNER TOKEN: {owner}", serial)
        console(p, f"ONEMIND-FIRSTBOOT: the owner token is shown once (on the setup page, or on {where}); without a "
                   "screen read it over SSH: sudo cat /run/onemind/owner-token (gone at reboot), or set "
                   "owner_token_sha256 in onemind.conf before the first boot (docs/leap/core/IMAGES.md section 3)")
    elif cfg["role"] == "hub":
        console(p, "ONEMIND-FIRSTBOOT: the owner token is the one whose sha256 you set as owner_token_sha256; "
                   "none was made or shown")
    if cfg["role"] == "hub":
        ca = f"ONEMIND-FIRSTBOOT: box CA sha256 {st.get('ca_sha256', '?')} (https://{st.get('box')}.local/v1/tls/ca.crt)"
        log(ca); console(p, ca)
        hint = join_hint(p)
        log(hint); console(p, hint)
    try:
        os.sync()                           # the boot menu lock on the ESP and the rest: all on disk before the role starts
    except OSError:
        pass
    start_units(p, st)
    return 0


# ------------------------------------------------------------------ hub: the mesh
class MeshError(RuntimeError):
    pass


def _hs(p: Paths, *args: str) -> subprocess.CompletedProcess:
    return run_cmd([HEADSCALE, "-c", p.hs_conf, *args])


def _json(r: subprocess.CompletedProcess, what: str):
    if r.returncode != 0:
        raise MeshError(f"{what} failed (exit {r.returncode})")    # stdout/stderr may hold a key: not logged
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        raise MeshError(f"{what}: output is not JSON") from None


def mesh(p: Paths, sleep=time.sleep) -> int:
    """Hub only, every boot (onemind-mesh-setup.service): what deploy/install.sh does in
    headscale_install, mesh_hub, box_certs (NATS certificate) and nats_install, skipping what is done."""
    st = load_state(p)
    if not st or st["role"] != "hub":
        log("mesh: not a hub; nothing to do")
        return 0
    if not st.get("mesh"):
        log("mesh: this box was set up before the mesh (IMG-MESH-01); reinstall to use it")
        return 0
    try:
        ip = _mesh(p, st, sleep)
    except MeshError as exc:
        msg = f"ONEMIND-FIRSTBOOT: mesh setup failed: {exc}; it is tried again at the next boot (journalctl -u onemind-mesh-setup)"
        log(msg); console(p, msg)
        return 1
    msg = f"ONEMIND-FIRSTBOOT: mesh up: hub {ip} on the mesh, LAN address {known_lan(p)}"
    log(msg); console(p, msg)
    return 0


def _mesh(p: Paths, st: dict, sleep) -> str:
    # 1. The LAN address: read at first boot, or now if the network was not up then.
    lan = known_lan(p)
    if not lan:
        # The box can be "online" before its DHCPv4 lease: an IPv6 router advertisement is enough for
        # network-online.target unless the .network file says otherwise, and DHCP servers can be slow.
        for _ in range(LAN_WAIT_S):
            lan = lan_addr()
            if lan:
                break
            sleep(1)
        else:
            raise MeshError(f"this box got no LAN IPv4 address in {LAN_WAIT_S} s (no default route and no single LAN address), so none for the mesh relay")
        write(p.lan_file, lan + "\n", 0o644)
        log(f"mesh: LAN address {lan}")
    # 2. Headscale's config; its user reads it, nobody else needs it (no secret in it).
    hs_ids = user_ids("onemind-headscale")
    hs_dir = os.path.dirname(p.hs_conf)
    os.makedirs(hs_dir, mode=0o750, exist_ok=True)
    os.chmod(hs_dir, 0o750)
    if hs_ids:
        os.chown(hs_dir, *hs_ids)
    mode, public = reach_mode(st)
    try:
        conf = headscale_config(lan, mode, public)
    except ValueError as exc:
        raise MeshError(f"Headscale config for reach mode {mode}: {exc}") from None
    # The extra-records file must exist before Headscale starts (it refuses a missing one); names come in step 6.
    if not os.path.exists(p.hs_records):
        write(p.hs_records, mesh_extra_records(None), 0o640, hs_ids)
    if write(p.hs_conf, conf, 0o640, hs_ids):
        log(f"mesh: Headscale config written (reach mode {mode})")
        systemctl("restart", "onemind-headscale.service")
    else:
        systemctl("start", "onemind-headscale.service")
    # 3. Wait for its local socket.
    for _ in range(60):
        if os.path.exists(p.hs_sock) and _hs(p, "users", "list", "-o", "json").returncode == 0:
            break
        sleep(1)
    else:
        raise MeshError("Headscale did not start (journalctl -u onemind-headscale)")
    log("mesh: Headscale is up")
    # 4. The coordinator names point at this hub (deploy/install.sh hosts_block 127.0.0.1).
    if set_hosts(p.hosts, "127.0.0.1"):
        log("mesh: /etc/hosts block written")
    # 5. tailscaled, then the hub joins its own coordinator with a key minted over the local socket.
    systemctl("start", "tailscaled.service")
    # A hub that joined before (tailscaled has state) gets its address back by itself; give it time
    # instead of minting a new key, which would register the hub a second time.
    first_wait = "60s" if os.path.exists(p.ts_state) else "5s"
    if run_cmd([ONEMINDD, "mesh", "wait-ip", "--timeout", first_wait]).returncode != 0:
        users = _json(_hs(p, "users", "list", "-o", "json"), "headscale users list") or []
        if not any(u.get("name") == "onemind-machines" for u in users):
            if _hs(p, "users", "create", "onemind-machines").returncode != 0:
                raise MeshError("headscale users create failed")
            users = _json(_hs(p, "users", "list", "-o", "json"), "headscale users list") or []
        uid = next((u.get("id") for u in users if u.get("name") == "onemind-machines"), None)
        if uid is None:
            raise MeshError("Headscale user onemind-machines is missing")
        key = _json(_hs(p, "preauthkeys", "create", "--user", str(uid), "--tags", "tag:onemind-hub,tag:onemind-k3s",
                        "--expiration", "10m", "-o", "json"), "headscale preauthkeys create").get("key", "")
        if not key:
            raise MeshError("Headscale returned no pre-auth key")
        run_dir(p)
        keyfile = os.path.join(p.run, "hub-authkey")
        write(keyfile, key)
        del key
        log("mesh: the hub joins its own coordinator")
        try:
            r = run_cmd([TAILSCALE, "up", "--reset", "--login-server", CONTROL_URL, "--auth-key", f"file:{keyfile}",
                         "--hostname", "hub", "--accept-routes=false", "--accept-dns=false", "--ssh=false",
                         "--timeout", "60s"])
        finally:
            os.remove(keyfile)
        if r.returncode != 0:
            raise MeshError(f"tailscale up failed (exit {r.returncode}): {r.stderr.strip()[-300:]}")
    # 6. The hub's mesh address.
    r = run_cmd([ONEMINDD, "mesh", "wait-ip", "--timeout", "60s"])
    ip = r.stdout.strip().splitlines()[-1] if r.returncode == 0 and r.stdout.strip() else ""
    try:
        if ipaddress.IPv4Address(ip) not in MESH_V4:
            raise ValueError
    except ValueError:
        raise MeshError("the hub did not get a mesh address (tailscale status)") from None
    log(f"mesh: hub is {ip} on the mesh")
    # hub.onemind.internal for every device on the mesh (Headscale reloads the file by itself; NETWORKING §10).
    if write(p.hs_records, mesh_extra_records(ip), 0o640, hs_ids):
        log("mesh: hub.onemind.internal points at the hub's mesh address")
    # 7. The NATS leaf listener's certificate for that address, from the same box CA.
    box_ca(p, st["box"]).ensure_nats_cert(ip)
    chown_tree(p.tls, onemind_ids())
    # 8. The gateway's Headscale API key (approved joins mint node keys with it).
    if not (_read(p.hs_key) or "").strip():
        r = _hs(p, "apikeys", "create", "--expiration", "90d")
        lines = r.stdout.strip().splitlines() if r.returncode == 0 else []
        if not lines or not lines[-1].strip():
            raise MeshError(f"headscale apikeys create failed (exit {r.returncode})")
        write(p.hs_key, lines[-1].strip() + "\n", 0o600, onemind_ids())
        log("mesh: gateway Headscale API key written")
    # 9. NATS gets its leaf listener; the gateway its mesh settings. Restart what changed.
    changed = []
    if write(os.path.join(p.etc, "nats.conf"), hub_nats_conf(ip, jetstream_max_bytes(p))):
        changed.append("onemind-nats.service")
    gw_env = os.path.join(p.etc, "gateway.env")
    if write(gw_env, keep_operator_env(_read(gw_env), gateway_env(p, st, ip))):
        changed.append("onemind-gateway.service")
    if changed:
        log("mesh: restarting " + " ".join(changed))
        systemctl("try-restart", *changed)
    return ip


# ------------------------------------------------------------------ worker / leaf: the join
def join(p: Paths) -> int:
    """`onemind fabric join` with the code from onemind.conf (onemind-fabric-join.service). The code is
    one-use and expires; the owner approves the request on the hub. The CLI reads it from its 0600
    file (--code-file), so it never shows in the process list, the journal or the console."""
    st = load_state(p)
    if not st or st["role"] == "hub":
        return 0
    if os.path.exists(p.fabric_state):
        if os.path.exists(p.join_code):
            os.remove(p.join_code)
        log("join: already joined")
        return 0
    code = (_read(p.join_code) or "").strip()
    if not code:
        log("join: no join code saved; nothing to do")
        return 0
    try:
        parse_join_code(code)
    except ConfigError as exc:
        msg = f"ONEMIND-FIRSTBOOT: the saved join code is not valid ({exc})"
        log(msg); console(p, msg)
        return 1
    argv = [ONEMIND_CLI, "fabric", "join", "--code-file", p.join_code, "--timeout", JOIN_TIMEOUT]
    if st.get("hub_addr"):
        argv += ["--hub-addr", st["hub_addr"]]
    msg = ("ONEMIND-FIRSTBOOT: joining the hub; approve this box on the hub's dashboard (Approvals) "
           f"after checking that the code below matches, within {JOIN_TIMEOUT}")
    log(msg); console(p, msg)
    env = dict(os.environ, ONEMIND_ETC_DIR=p.etc)

    def show(line: str) -> None:
        log("join: " + line)
        console(p, "ONEMIND-JOIN: " + line)

    rc = run_stream(argv, env, show)
    if rc == 0:
        os.remove(p.join_code)
        msg = "ONEMIND-FIRSTBOOT: joined the hub"
        log(msg); console(p, msg)
        return 0
    msg = ("ONEMIND-FIRSTBOOT: the join did not finish. If the owner did not approve in time, or the code "
           "expired or was used, make a new one on the hub (`onemind fabric ticket` or Add a device), write it to "
           "/data/onemind/secrets/join-code (one line, mode 0600) and run `systemctl start onemind-fabric-join`, "
           "or reboot. Details: journalctl -u onemind-fabric-join")
    log(msg); console(p, msg)
    return 1


# ------------------------------------------------------------------ worker, leaf: rejoin without erasing (D-047)
# The simplest safe role change (#2358): a worker or leaf whose hub was reinstalled (a new box CA), or that must join
# another hub, joins again with a new code and keeps everything else on /data. What the last join wrote is set
# aside, never deleted, under /data/onemind/firstboot/left/<time>/, so the next join starts exactly as a first join
# does. Worker <-> leaf (#2359) and promoting a worker to hub (#2362) are not done here.
JOIN_UNITS_STOP = ("onemind-fabric-join.service", "onemind-nats-leaf.service", "tailscaled.service")


def rejoin_paths(p: Paths) -> list[str]:
    """What `onemind fabric join` wrote (internal/fabric/install.go): the identity, the NATS leaf, its local keys and
    fabric.json. tailscaled's state is renamed in place (a bind mount; a rename across it would fail)."""
    return [os.path.join(p.etc, n) for n in ("fabric.json", "identity", "nats", "nats-local")]


def rejoin(p: Paths, code_file: str, hub_addr: str = "", now=None) -> int:
    """`onemind-firstboot rejoin --code-file F [--hub-addr IP]`, as root on the box itself."""
    if p.root == "/" and os.geteuid() != 0:
        print("rejoin: run as root on the box", file=sys.stderr)
        return 2
    st = load_state(p)
    if not st or st["role"] not in ("worker", "leaf"):
        print("rejoin: only a worker or leaf rejoins (this box is "
              f"{st['role'] if st else 'not set up'}; an unassigned box joins from its setup page)", file=sys.stderr)
        return 2
    try:
        code = (_read(code_file) or "").strip()
        t = parse_join_code(code)
        if hub_addr:
            if not _is_ip(hub_addr):
                raise ConfigError("hub_addr: the hub's IP address, or leave it out")
            hub_addr = str(ipaddress.ip_address(hub_addr))
    except ConfigError as exc:
        print(f"rejoin: {exc}; nothing was changed", file=sys.stderr)
        return 1
    if t["role"] and t["role"] != st["role"]:
        print(f"rejoin: this code is for a {t['role']} and this box is a {st['role']}; make a {st['role']} code on the "
              "hub (changing worker and leaf is a separate step); nothing was changed", file=sys.stderr)
        return 1
    for unit in JOIN_UNITS_STOP:
        systemctl("stop", unit)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(now))
    left = os.path.join(p.data, "firstboot", "left", stamp)
    os.makedirs(left, mode=0o700, exist_ok=True)
    moved = []
    for src in rejoin_paths(p):
        if os.path.lexists(src):
            os.rename(src, os.path.join(left, os.path.basename(src)))
            moved.append(os.path.basename(src))
    if os.path.lexists(p.ts_state):
        os.rename(p.ts_state, f"{p.ts_state}.left-{stamp}")
        moved.append("tailscaled.state")
    write(p.join_code, code + "\n", 0o600)
    if hub_addr:
        st["hub_addr"] = hub_addr
    st["rejoined"] = stamp
    write(p.state, json.dumps(st, indent=2) + "\n", 0o644)
    msg = (f"ONEMIND-FIRSTBOOT: rejoin: the last join was set aside in {left} ({', '.join(moved) or 'nothing'}); "
           "joining again: approve this box on the hub's dashboard (Approvals) after checking the code")
    log(msg); console(p, msg)
    systemctl("start", "--no-block", "onemind-fabric-join.service")
    return 0


# ------------------------------------------------------------------ hub: k3s kubeconfig for the gateway
# The gateway's Kubernetes identity (hardening H-03; final review 2, C-01): manifests/onemind-gateway.yaml,
# the same rules as deploy/k8s/gateway-rbac.yaml. With ONEMIND_SANDBOX_GATEWAY_SA set, the executor binds
# onemind-app-deployer in each app-<id> namespace it creates; that binding is all it may do in there.
GATEWAY_SA = "onemind-system/onemind-gateway"
GATEWAY_SA_ENV = ("# The gateway binds its per-app role in each app namespace it makes (H-03, manifests/onemind-gateway.yaml).\n"
                  f"ONEMIND_SANDBOX_GATEWAY_SA={GATEWAY_SA}\n")
K3S_ADMIN = "/run/k3s/k3s.yaml"         # root-only; k3s writes it at every start
TOKEN_TTL = "24h"                       # renewed every 6 hours by onemind-gateway-kube.timer
# Earlier images: the cluster-wide `admin` binding and the never-expiring token Secret. Removed once the
# new kubeconfig is written (deleting the Secret revokes the token the old kubeconfig carried).
LEGACY_RBAC = (["delete", "clusterrolebinding", "onemind-gateway-admin", "--ignore-not-found=true"],
               ["-n", "onemind-system", "delete", "secret", "onemind-gateway-token", "--ignore-not-found=true"])

KUBECONFIG = """apiVersion: v1
kind: Config
clusters: [{{name: k3s, cluster: {{server: "https://127.0.0.1:6443", certificate-authority-data: "{ca}"}}}}]
users: [{{name: onemind-gateway, user: {{token: "{token}"}}}}]
contexts: [{{name: onemind-gateway, context: {{cluster: k3s, user: onemind-gateway}}}}]
current-context: onemind-gateway
"""


KUBECONFIG_POLL_S = 2  # k3s issues the token seconds after the API is up; 10 s polls added up to 10 s


def app_rolebindings(namespaces: dict) -> str:
    """The gateway's RoleBinding (executors.py rolebinding_doc) for every app-<id> namespace in a
    `kubectl get namespaces -o json` list. Apps installed while the image bound `admin` cluster-wide have none."""
    sa_ns, sa_name = GATEWAY_SA.split("/", 1)
    docs = []
    for item in namespaces.get("items") or []:
        meta = item.get("metadata") or {}
        name, app = meta.get("name") or "", (meta.get("labels") or {}).get("onemind.io/app")
        if not name.startswith("app-") or not app:
            continue
        docs.append({"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "RoleBinding",
                     "metadata": {"name": "onemind-gateway", "namespace": name,
                                  "labels": {"onemind.io/app": app, "onemind.io/managed-by": "onemind-gateway"}},
                     "roleRef": {"apiGroup": "rbac.authorization.k8s.io", "kind": "ClusterRole",
                                 "name": "onemind-app-deployer"},
                     "subjects": [{"kind": "ServiceAccount", "name": sa_name, "namespace": sa_ns}]})
    return json.dumps({"apiVersion": "v1", "kind": "List", "items": docs}) if docs else ""


def kubeconfig(p: Paths, timeout: int = 3600, run=subprocess.run, sleep=time.sleep) -> int:
    """Write the gateway's kubeconfig with a fresh 24-hour bound token for its ServiceAccount (hub; at boot and
    every 6 hours). Waits for k3s and for the ServiceAccount (k3s applies manifests/onemind-gateway.yaml shortly
    after its API is up). Then binds the gateway's role in app namespaces that lack it and removes the identity
    of earlier images."""
    dst = os.path.join(p.gateway, "kubeconfig")
    k = ["/usr/local/bin/k3s", "kubectl", "--kubeconfig", os.path.join(p.root, K3S_ADMIN.lstrip("/")),
         "--request-timeout=30s"]
    sa_ns, sa_name = GATEWAY_SA.split("/", 1)
    end = time.time() + timeout
    while True:
        r = run(k + ["-n", sa_ns, "create", "token", sa_name, f"--duration={TOKEN_TTL}"],
                capture_output=True, text=True)
        admin = _read(os.path.join(p.root, K3S_ADMIN.lstrip("/"))) or ""
        ca = re.search(r"certificate-authority-data:\s*\"?([A-Za-z0-9+/=]+)", admin)
        if r.returncode == 0 and r.stdout.strip() and ca:
            break
        if time.time() >= end:
            log("k3s did not issue the gateway's ServiceAccount token in time")
            return 1
        sleep(KUBECONFIG_POLL_S)
    write(dst, KUBECONFIG.format(ca=ca.group(1), token=r.stdout.strip()), 0o600, onemind_ids())
    log(f"gateway kubeconfig written (token valid {TOKEN_TTL})")
    ns = run(k + ["get", "namespaces", "-l", "onemind.io/app", "-o", "json"], capture_output=True, text=True)
    try:
        docs = app_rolebindings(json.loads(ns.stdout)) if ns.returncode == 0 else ""
    except ValueError:
        docs = ""
    if ns.returncode != 0:
        log("could not list app namespaces; their gateway bindings are checked again at the next renewal")
    if docs and run(k + ["apply", "-f", "-"], input=docs, capture_output=True, text=True).returncode != 0:
        log("could not bind the gateway's role in every app namespace; tried again at the next renewal")
    for argv in LEGACY_RBAC:
        if run(k + argv, capture_output=True, text=True).returncode != 0:
            log("could not remove " + " ".join(argv[-3:-1]) + " of an earlier image; tried again at the next renewal")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="onemind-firstboot", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=os.environ.get("ONEMIND_FIRSTBOOT_ROOT", "/"))
    sp = ap.add_subparsers(dest="cmd", required=True)
    handlers = {"apply": apply, "kubeconfig": kubeconfig, "mesh": mesh, "join": join,
                "headscale-configtest": lambda _p: headscale_configtest()}
    for c in handlers:
        sp.add_parser(c)
    r = sp.add_parser("rejoin", help="worker or leaf: join again with a new code, keeping the data (D-047)")
    r.add_argument("--code-file", required=True, help="a file with the new onemind-join:v1?... code (0600)")
    r.add_argument("--hub-addr", default="", help="the hub's LAN IPv4 address, if it is not found by name")
    c = sp.add_parser("configure")
    for k in KEYS:
        c.add_argument("--" + k.replace("_", "-"), required=k == "role")
    a = ap.parse_args(argv)
    p = Paths(a.root)
    if a.cmd in handlers:
        return handlers[a.cmd](p)
    if a.cmd == "rejoin":
        return rejoin(p, a.code_file, a.hub_addr.strip())
    if load_state(p):
        print("already configured", file=sys.stderr)
        return 2
    try:
        cfg = validate({k: getattr(a, k) or "" for k in KEYS})
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return finish(p, cfg, "wizard")


if __name__ == "__main__":
    sys.exit(main())

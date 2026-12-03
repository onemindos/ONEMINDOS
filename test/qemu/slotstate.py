# SPDX-License-Identifier: Apache-2.0
"""Slot state on either boot route, for the QEMU harnesses (Lane S part S-K; CRITERIA.md section 5).

The battery asks the same questions on both routes: is slot A good, is it on trial, which slot boots first. GRUB keeps
the answers in grubenv; the signed-UKI route keeps them in firmware boot entries (RAUC's efi backend). Each Route
says how to read them in the guest and turns the output into one normalised list, so a test can compare
`["A_OK=1", "A_TRY=0", "B_OK=0", "B_TRY=0", "ORDER=A"]` without caring where it came from.

The EFI reading follows the health gate's own (os/gate/gate-slot-env-efi): a slot is good (OK=1) when its entry is
in BootOrder, and on trial (TRY=1) when BootNext points at it. test/unit/test_slotstate.py checks the two agree.

The route of a fixtures directory is the word in its `boot-route` file (test/qemu/mkfixtures.sh writes it). Fixtures
made before that file existed are GRUB-route fixtures.
"""
import os, re
from dataclasses import dataclass
from typing import Callable

ROUTE_FILE = "boot-route"
# Escape sequences the serial console can leave in captured text (run-tests.py ESC_SEQ, #283).
_ESC = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b?\[\?[0-9;]*[A-Za-z]|\x1b\[[0-9;]*[A-Za-z]")


def grub_env(out):
    """`grub-editenv list` output -> the sorted KEY=VALUE lines the battery compares (lab rauc-1152 deviation 4:
    escape fragments split across serial reads can leak into captured text, so only whole lines count)."""
    out = _ESC.sub("", out)
    return sorted(x.strip() for x in re.findall(r"^(?:ORDER=[AB ]+|[AB]_(?:OK|TRY)=\d+)[ \t]*$", out, re.M))


def parse_efi(text):
    """efibootmgr output -> {"BootCurrent", "BootNext", "BootOrder": [...], "A"/"B": boot number, "A_line"/"B_line"}.
    Entry labels are the RAUC bootnames; the label ends at the tab before the device path (as RAUC reads it)."""
    text = _ESC.sub("", text).replace("\r", "")
    st = {"BootCurrent": None, "BootNext": None, "BootOrder": [], "A": None, "B": None, "A_line": "", "B_line": ""}
    for k in ("BootCurrent", "BootNext"):
        m = re.search(rf"^{k}: ([0-9A-Fa-f]{{4}})\s*$", text, re.M)
        st[k] = m.group(1).upper() if m else None
    m = re.search(r"^BootOrder: (\S+)", text, re.M)
    st["BootOrder"] = [x.upper() for x in m.group(1).split(",")] if m else []
    for m in re.finditer(r"^Boot([0-9A-Fa-f]{4})[* ] (.+)$", text, re.M):
        # The label ends at the tab before the device path; a console that expands tabs leaves spaces instead.
        label = re.split(r"\t|\s{2,}|\s+(?=HD\()", m.group(2))[0].strip()
        if label in ("A", "B") and st[label] is None:
            st[label], st[label + "_line"] = m.group(1).upper(), m.group(0).strip()
    return st


def efi_env(out):
    """efibootmgr output -> the same normalised list as grub_env. Empty when no slot entry could be read, so a
    comparison of two unreadable states never passes as "unchanged"."""
    st = parse_efi(out)
    if st["A"] is None and st["B"] is None:
        return []
    env = []
    for s in "AB":
        n = st[s]
        env.append(f"{s}_OK={int(n is not None and n in st['BootOrder'])}")
        env.append(f"{s}_TRY={int(n is not None and st['BootNext'] == n)}")
    env.append("ORDER=" + " ".join(s for n in st["BootOrder"] for s in "AB" if st[s] == n))
    return sorted(env)


@dataclass(frozen=True)
class Route:
    name: str               # "grub" or "efi", the word in the fixtures' boot-route file
    env_cmd: str            # guest command that prints the slot state
    parse: Callable         # its output -> sorted KEY=VALUE list
    trial_boots: int        # boots a new slot gets before the firmware or GRUB falls back
    boot_line: str          # regex of the bootloader's own console line on each boot ("" when it prints none)

    def env(self, vm):
        """The normalised slot state of the running guest (vm: run-tests.py VM with a shell)."""
        return self.parse(vm.run(self.env_cmd)[1])


GRUB = Route("grub", "grub-editenv /boot/efi/EFI/BOOT/grubenv list", grub_env, 3, r"GRUB-RAUC: [^\n]*")
# One trial boot: RAUC sets BootNext, the firmware clears it when it uses it (rauc v1.15.2 src/bootloaders/efi.c).
EFI = Route("efi", "efibootmgr", efi_env, 1, "")
ROUTES = {r.name: r for r in (GRUB, EFI)}


def for_fixtures(fx):
    """The Route of a fixtures (or work) directory: its boot-route file, GRUB when there is none."""
    p = os.path.join(fx, ROUTE_FILE)
    if not os.path.exists(p):
        return GRUB
    with open(p) as f:
        word = f.read().strip()
    if word not in ROUTES:
        raise ValueError(f"{p}: boot route must be one of {sorted(ROUTES)}, not {word!r}")
    return ROUTES[word]


def td3_boots(route, trial_slot, other_slot):
    """The (slot, decision) of each recovery boot TD3 expects: every trial boot on the new slot, then the other slot
    with the fell-back decision (CRITERIA-DATAFAIL.md section 2 on GRUB, section 4 on the UKI route)."""
    return [(trial_slot, "trial")] * route.trial_boots + [(other_slot, "fell-back")]

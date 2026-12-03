# SPDX-License-Identifier: Apache-2.0
"""What the data disk's encryption protects, said plainly, and the TPM re-seal in the audit log (Lane S item G,
rv7 OS-05).

The box writes the facts at every start (os/rootfs/layers/base/usr/lib/onemind/data_encrypt.py):
/run/onemind/data-crypt.json says whether /data is encrypted, whether the TPM is sealed to this boot's state and
whether Secure Boot is on; /run/onemind/tpm-reseal.json says that this boot re-sealed the TPM (no secret in either).
This module turns them into one honest sentence for the security screen and `onemind status`, and copies a
re-seal into the audit log once.

Why Secure Boot decides it: the TPM is sealed to PCR 7, the register that records the Secure Boot state. With
Secure Boot off, any system started on the same box measures the same PCR 7, so the TPM opens the disk for a thief
who has the whole box. A disk taken out of the box still stays locked.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

RESEAL_EVENT = "storage.tpm_resealed"
SECURE_BOOT = ("on", "off", "no-efi", "unknown")
SUMMARY = {
    "nothing": "Not encrypted. Anyone who takes the disk or the box can read your files.",
    "removed-disk": "Encrypted, and the TPM unlocks it with Secure Boot off. This protects a disk taken out of the "
                    "box, not a stolen box: anyone can start another system on it and the TPM opens the disk. "
                    "Turn on Secure Boot to protect a stolen box too.",
    "stolen-box": "Encrypted, and the TPM unlocks it only while Secure Boot is on and unchanged. This protects a "
                  "stolen box as well as a disk taken out of it.",
    "typed-key": "Encrypted, and it opens only with a passphrase or the recovery key typed at each start. This "
                 "protects a stolen box as well as a disk taken out of it.",
    "unknown": "The data disk is not open, so what its encryption protects cannot be shown.",
}
RESEAL_HINT = (" The TPM is not sealed to this start: on the box console run "
               "sudo /usr/lib/onemind/data-encrypt reseal and type the recovery key once.")
FIRMWARE_NOTE = ("Before a BIOS update, or turning Secure Boot on or off, keep the recovery key at hand. The box asks "
                 "for it once at the next start and then re-seals the TPM by itself.")


def read_json(path: Path | None) -> dict | None:
    """The file's JSON object, or None when it is missing, unreadable or not an object."""
    if path is None:
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def view(state: dict | None) -> dict | None:
    """GET /v1/storage `encryption`: the facts plus `protects` (nothing, removed-disk, stolen-box, typed-key,
    unknown) and the plain `summary`. None when the box wrote no state (not a OneMind image, or a dev gateway)."""
    if not isinstance(state, dict) or not isinstance(state.get("state"), str):
        return None
    st = state["state"]
    sb = state.get("secure_boot") if state.get("secure_boot") in SECURE_BOOT else "unknown"
    sealed = state.get("sealed") is True
    if st == "plain":
        protects = "nothing"
    elif st == "encrypted":
        # Anything but a firmware that says "on" counts as off: an unknown state never claims more protection.
        protects = ("stolen-box" if sb == "on" else "removed-disk") if sealed else "typed-key"
    else:
        protects = "unknown"
    summary = SUMMARY[protects]
    if protects == "typed-key" and state.get("tpm2") is True:
        summary += RESEAL_HINT
    out = {"state": st, "secure_boot": sb, "tpm_sealed": sealed, "protects": protects, "summary": summary}
    if sealed:
        out["firmware_change"] = FIRMWARE_NOTE
    if isinstance(state.get("resealed_at"), str):
        out["resealed_at"] = state["resealed_at"]
    return out


def audit_reseal(audit, reseal_file: Path, marker: Path) -> bool:
    """Copy this boot's re-seal record into the audit log once (a restarted gateway does not copy it again: the
    marker holds the last record's id). True when a record was written."""
    rec = read_json(reseal_file)
    if rec is None or not isinstance(rec.get("id"), str):
        return False
    try:
        if marker.read_text().strip() == rec["id"]:
            return False
    except OSError:
        pass
    audit.append(RESEAL_EVENT, None, None, {k: rec.get(k) for k in ("id", "at", "trigger", "ok", "pcrs", "secure_boot")})
    tmp = marker.with_name(marker.name + ".new")
    tmp.write_text(rec["id"] + "\n")
    os.replace(tmp, marker)
    return True

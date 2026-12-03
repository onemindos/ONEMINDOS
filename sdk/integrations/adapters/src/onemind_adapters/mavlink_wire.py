# SPDX-License-Identifier: Apache-2.0
"""The few MAVLink messages the reference adapter needs, written from the open MAVLink spec.

Framing (v1 0xFE and v2 0xFD), the X.25 (CRC-16/MCRF4XX) checksum seeded with each message's
CRC_EXTRA, and the wire layouts of common.xml messages HEARTBEAT, SYS_STATUS, GLOBAL_POSITION_INT,
COMMAND_LONG and COMMAND_ACK. Source: https://mavlink.io/en/guide/serialization.html and
https://mavlink.io/en/messages/common.html (the protocol definitions are MIT licensed). No pymavlink
(LGPL) code is used. Signed v2 frames are parsed but the signature is not checked: the link is the
local one between the adapter and its own autopilot.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

# msgid: (name, CRC_EXTRA, struct layout in wire order, field names)
MESSAGES = {
    0: ("HEARTBEAT", 50, "<IBBBBB", ("custom_mode", "type", "autopilot", "base_mode", "system_status",
                                      "mavlink_version")),
    1: ("SYS_STATUS", 124, "<IIIHHhHHHHHHb", ("sensors_present", "sensors_enabled", "sensors_health", "load",
                                               "voltage_battery", "current_battery", "drop_rate_comm", "errors_comm",
                                               "errors_count1", "errors_count2", "errors_count3", "errors_count4",
                                               "battery_remaining")),
    33: ("GLOBAL_POSITION_INT", 104, "<IiiiihhhH", ("time_boot_ms", "lat", "lon", "alt", "relative_alt",
                                                    "vx", "vy", "vz", "hdg")),
    76: ("COMMAND_LONG", 152, "<fffffffHBBB", ("param1", "param2", "param3", "param4", "param5", "param6",
                                               "param7", "command", "target_system", "target_component",
                                               "confirmation")),
    77: ("COMMAND_ACK", 143, "<HB", ("command", "result")),
}
BY_NAME = {v[0]: k for k, v in MESSAGES.items()}


def x25(data: bytes, crc: int = 0xFFFF) -> int:
    for b in data:
        tmp = (b ^ crc) & 0xFF
        tmp = (tmp ^ (tmp << 4)) & 0xFF
        crc = ((crc >> 8) ^ (tmp << 8) ^ (tmp << 3) ^ (tmp >> 4)) & 0xFFFF
    return crc


@dataclass
class Message:
    name: str
    sysid: int
    compid: int
    fields: dict


def encode(name: str, fields: dict, *, seq: int = 0, sysid: int = 255, compid: int = 190) -> bytes:
    """A MAVLink v2 frame; trailing zero bytes of the payload are cut, as the spec requires."""
    msgid = BY_NAME[name]
    _, extra, layout, names = MESSAGES[msgid]
    payload = struct.pack(layout, *(fields.get(n, 0) for n in names)).rstrip(b"\0") or b"\0"
    header = bytes([len(payload), 0, 0, seq & 0xFF, sysid, compid]) + msgid.to_bytes(3, "little")
    crc = x25(bytes([extra]), x25(header + payload))
    return b"\xfd" + header + payload + struct.pack("<H", crc)


def decode(buf: bytes) -> list[Message]:
    """Every known, checksum-valid message in one datagram (others are skipped)."""
    out, i = [], 0
    while i < len(buf):
        stx = buf[i]
        if stx == 0xFD and i + 10 <= len(buf):
            length, incompat = buf[i + 1], buf[i + 2]
            seq_sys_comp = buf[i + 4:i + 7]
            msgid = int.from_bytes(buf[i + 7:i + 10], "little")
            head_end, sig = i + 10, 13 if incompat & 1 else 0
        elif stx == 0xFE and i + 6 <= len(buf):
            length, seq_sys_comp, msgid = buf[i + 1], buf[i + 2:i + 5], buf[i + 5]
            head_end, sig = i + 6, 0
        else:
            i += 1
            continue
        end = head_end + length + 2
        if end + sig > len(buf):
            break
        known = MESSAGES.get(msgid)
        payload = buf[head_end:head_end + length]
        crc = struct.unpack("<H", buf[head_end + length:end])[0]
        if known and x25(bytes([known[1]]), x25(buf[i + 1:head_end + length])) == crc:
            size = struct.calcsize(known[2])
            values = struct.unpack(known[2], (payload + b"\0" * size)[:size])
            out.append(Message(known[0], seq_sys_comp[1], seq_sys_comp[2], dict(zip(known[3], values))))
            i = end + sig
        else:
            i += 1
    return out

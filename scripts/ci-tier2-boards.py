#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The tier 2 boards and how boards-weekly.yml builds each (founder, 2026-12-08).

Tier 1 is what every pull request tests and every release ships: x86_64-efi and its installer stick
(image.yml, security-nightly.yml). Tier 2 is every other board with a folder under os/boards/. A tier 2
board never gates a merge or a release; boards-weekly.yml builds each one once a week, and one named
board on demand.

RELEASED_APART names the tier 2 boards that every release run (security-nightly.yml) also builds, scans and
tests, in jobs of their own that no x86 job waits for: they never hold x86 back. They stay in the weekly list
as well, so a development image of one can still be asked for by hand.

  ci-tier2-boards.py matrix [--board NAME]   # GitHub output line `matrix=<JSON list>`; all boards, or the named one
  ci-tier2-boards.py check                   # exit 1 unless every os/boards/ folder is tier 1 or listed here

Each row: board, runner (GitHub-hosted: none of these builds needs KVM) and kind:
  image   rootfs for the board, then `make image BOARD=<board>`
  cloud   the shared `cloud` rootfs, then `make cloud-image CLOUD=<name>` (os/cloud/cloud-image.sh)
  jetson  `make jetson-layer` (only the OneMind layer; the Jetson image itself comes from NVIDIA's BSP)
"""
import argparse, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
X86, ARM = "ubuntu-24.04", "ubuntu-24.04-arm"
TIER1 = ("x86_64-efi", "installer-x86_64")
# `cloud` is the rootfs the five cloud images share: it has no image of its own and is built by each of them.
SHARED_ROOTFS = {"cloud": ("cloud-aws", "cloud-azure", "cloud-gcp", "cloud-hetzner", "cloud-proxmox")}
TIER2 = [
    {"board": "arm64-efi", "runner": ARM, "kind": "image"},
    {"board": "rpi5", "runner": ARM, "kind": "image"},
    {"board": "jetson-orin", "runner": ARM, "kind": "jetson"},
    {"board": "vm", "runner": X86, "kind": "image"},
    {"board": "vm-do", "runner": X86, "kind": "image"},
    {"board": "x86_64-efi-nvidia", "runner": X86, "kind": "image"},
    {"board": "x86_64-efi-rt", "runner": X86, "kind": "image"},
    {"board": "cloud-aws", "runner": X86, "kind": "cloud", "cloud": "aws"},
    {"board": "cloud-azure", "runner": X86, "kind": "cloud", "cloud": "azure"},
    {"board": "cloud-gcp", "runner": X86, "kind": "cloud", "cloud": "gcp"},
    {"board": "cloud-hetzner", "runner": X86, "kind": "cloud", "cloud": "hetzner"},
    {"board": "cloud-proxmox", "runner": X86, "kind": "cloud", "cloud": "proxmox"},
]
RELEASED_APART = ("arm64-efi",)      # each needs build-<board> and battery-<board> in security-nightly.yml


def names():
    return [r["board"] for r in TIER2]


def matrix(board=""):
    """Every tier 2 row, or the one named board. `all` and the empty string mean every row."""
    if board in ("", "all"):
        return list(TIER2)
    rows = [r for r in TIER2 if r["board"] == board]
    if not rows:
        raise SystemExit(f"ci-tier2-boards: {board!r} is not a tier 2 board (one of: all, {', '.join(names())})")
    return rows


def unlisted(boards_dir=None):
    """Board folders that are neither tier 1, nor built weekly, nor a shared rootfs of boards that are."""
    boards_dir = boards_dir or os.path.join(ROOT, "os", "boards")
    have = sorted(d for d in os.listdir(boards_dir) if os.path.isfile(os.path.join(boards_dir, d, "board.yaml")))
    known = set(TIER1) | set(names()) | set(SHARED_ROOTFS)
    return [b for b in have if b not in known]


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("matrix")
    m.add_argument("--board", default="")
    sub.add_parser("check")
    a = ap.parse_args(argv)
    if a.cmd == "matrix":
        print("matrix=" + json.dumps(matrix(a.board), separators=(",", ":")))
        return 0
    missing = unlisted()
    if missing:
        print("ci-tier2-boards: os/boards/ folders that are neither tier 1 nor built weekly: " + ", ".join(missing),
              file=sys.stderr)
        return 1
    print(f"ci-tier2-boards: {len(TIER2)} tier 2 boards, every board folder is accounted for")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Measure finished x86 RAUC bundles against the release engineering budget."""
import argparse
from pathlib import Path
import sys

import yaml


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--budget", type=Path, default=Path(__file__).with_name("size-budget.yaml"))
    parser.add_argument("--fixture-bytes", type=int, help="good.raucb inode size from the firstboot fixture")
    parser.add_argument("bundles", type=Path, nargs="*")
    args = parser.parse_args(argv)
    if bool(args.bundles) == (args.fixture_bytes is not None):
        parser.error("provide bundle files or --fixture-bytes")

    try:
        policy = yaml.safe_load(args.budget.read_text())
        warn, maximum = policy["warn_bytes"], policy["max_bytes"]
        if type(warn) is not int or type(maximum) is not int or not 0 < warn < maximum < 2**31:
            raise ValueError("expected 0 < warn_bytes < max_bytes < 2 GiB")
        sizes = []
        for bundle in args.bundles:
            if not bundle.is_file():
                raise ValueError(f"{bundle} is not a regular file")
            sizes.append((bundle.name, bundle.stat().st_size))
        if args.fixture_bytes is not None:
            sizes.append(("firstboot good.raucb", args.fixture_bytes))
        failed = False
        for name, size in sizes:
            if size <= 0:
                raise ValueError(f"{name} has no bundle bytes")
            prefix = "::error::" if size > maximum else "::warning::" if size >= warn else ""
            print(f"{prefix}{name}: {size} bytes, budget {maximum}, headroom {maximum - size} bytes")
            failed |= size > maximum
        return int(failed)
    except (KeyError, OSError, TypeError, ValueError, yaml.YAMLError) as exc:
        print(f"size gate: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

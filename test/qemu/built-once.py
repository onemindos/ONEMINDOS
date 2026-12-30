# SPDX-License-Identifier: Apache-2.0
"""Publish or install exact, same-run CI build outputs (CRITERIA.md section 11)."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

OUT = Path("out")
ROOTS = {
    kind: f"rootfs-debian-{kind.removeprefix('rootfs-')}.tar"
    for kind in ("rootfs-x86_64-efi", "rootfs-arm64-efi")
}
FIXTURES = {
    "fixtures-uki": ("fx-x86_64-efi", "efi", "T5"),
    "fixtures-grub": ("fx-x86_64-efi", "grub", "T1"),
    "secureboot-image": ("secureboot-image", None, None),
}
STAMP = "build-origin.json"
SUMS = "SHA256SUMS"


def digest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{path}: missing or not a regular file")
    checksum = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1024 * 1024), b""):
            checksum.update(block)
    return checksum.hexdigest()


def published(path, expected):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("missing or invalid SHA-256 from producer")
    actual = digest(path)
    if actual != expected:
        raise ValueError(f"{path}: SHA-256 {actual}, producer published {expected}; refusing to use it")
    print(f"built-once: {path.name} matches producer SHA-256 {actual}", flush=True)


def layout(kind):
    directory, route, _ = FIXTURES[kind]
    files = {"disk.img", "bundles.img"}
    if route:
        files |= {"boot-route", "t0.json", "dev-ca.cert.pem"}
    if route != "grub":
        files.add("db.crt")
    return directory, files


def origin(kind):
    return {"kind": kind, "run": os.environ["GITHUB_RUN_ID"], "commit": os.environ["GITHUB_SHA"]}


def check_recipe(directory, kind):
    _, route, upto = FIXTURES[kind]
    if not route:
        return
    t0 = json.loads((directory / "t0.json").read_text())
    if ((directory / "boot-route").read_text() != f"{route}\n"
            or (t0["test"], t0["board"], t0["route"]) != ("T0", "x86_64-efi", route)
            or ("bad-boot.raucb" in t0["bundles"]) != (upto == "T1")):
        raise ValueError(f"{directory}: incompatible {kind} fixture recipe")


def checksums(directory, expected):
    names = set()
    for line in (directory / SUMS).read_text().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9._-]+)", line)
        if not match or match[2] not in expected or match[2] in names:
            raise ValueError(f"{directory}/{SUMS}: unexpected or duplicate checksum entry")
        if digest(directory / match[2]) != match[1]:
            raise ValueError(f"{directory}/{SUMS}: {match[2]} checksum mismatch")
        names.add(match[2])
    if names != expected:
        raise ValueError(f"{directory}/{SUMS}: missing checksums for {sorted(expected - names)}")


def pack(kind, archive):
    name, files = layout(kind)
    directory = OUT / name
    covered = files & {"disk.img", "bundles.img", "db.crt", "dev-ca.cert.pem"}
    existing = files | ({SUMS} if FIXTURES[kind][1] else set())
    if (OUT.is_symlink() or directory.is_symlink() or
            {p.name for p in directory.iterdir() if p.is_file() and not p.is_symlink()} != existing or
            {p.name for p in directory.iterdir()} != existing):
        raise ValueError(f"{directory}: expected exactly {sorted(existing)} as regular files")
    check_recipe(directory, kind)
    if FIXTURES[kind][1]:
        checksums(directory, covered)
    else:
        (directory / SUMS).write_text("".join(f"{digest(directory / f)}  {f}\n" for f in sorted(covered)))
    (directory / STAMP).write_text(json.dumps(origin(kind)))
    archive.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["tar", "--sparse", "--numeric-owner", "-cf", archive, "-C", OUT, name], check=True)
    print(f"sha256={digest(archive)}")


def unpack(kind, archive, expected, output):
    published(archive, expected)
    name, files = layout(kind)
    files |= {SUMS, STAMP}
    paths = {name} | {f"{name}/{f}" for f in files}
    with tarfile.open(archive, "r:") as source:
        seen = set()
        for member in source:
            expected_type = member.isdir() if member.name == name else member.isreg()
            if member.name not in paths or member.name in seen or not expected_type:
                raise ValueError(f"{archive}: unexpected archive member {member.name!r}")
            seen.add(member.name)
        if seen != paths:
            raise ValueError(f"{archive}: missing members {sorted(paths - seen)}")
        with source.extractfile(f"{name}/{STAMP}") as stamp:
            if json.load(stamp) != origin(kind):
                raise ValueError(f"{archive}: incompatible recipe, commit or workflow run")
    # GNU tar restores the sparse disk without writing its holes. Validate in the download
    # directory first, then publish to out/ only after every checksum and recipe check passes.
    with tempfile.TemporaryDirectory(dir=archive.parent) as staging:
        subprocess.run(["tar", "-xf", archive, "--no-same-owner", "--no-same-permissions", "-C", staging], check=True)
        directory = Path(staging) / name
        checksums(directory, files & {"disk.img", "bundles.img", "db.crt", "dev-ca.cert.pem"})
        check_recipe(directory, kind)
        os.rename(directory, output)


def install(kind, directory, expected):
    file = directory / ROOTS.get(kind, f"{kind}.tar")
    if list(directory.iterdir()) != [file]:
        raise ValueError(f"{directory}: expected only {file.name}")
    output = OUT / (file.name if kind in ROOTS else FIXTURES[kind][0])
    if OUT.is_symlink() or output.exists() or output.is_symlink():
        raise ValueError(f"{output}: refusing to overwrite an existing build")
    OUT.mkdir(exist_ok=True)
    if kind in ROOTS:
        published(file, expected)
        os.rename(file, output)
    else:
        unpack(kind, file, expected, output)
        file.unlink()  # the verified sparse disk is installed, no need to keep the download
    print(f"built-once: {output} ready")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("sum", "pack", "install"):
        sub = commands.add_parser(command)
        if command != "sum":
            sub.add_argument("kind", choices=FIXTURES if command == "pack" else ROOTS.keys() | FIXTURES.keys())
        sub.add_argument("path", type=Path)
        if command == "install":
            sub.add_argument("sha256")
    args = parser.parse_args()
    try:
        if args.command == "sum":
            print(f"sha256={digest(args.path)}")
        elif args.command == "pack":
            pack(args.kind, args.path)
        else:
            install(args.kind, args.path, args.sha256)
    except (OSError, ValueError, KeyError, TypeError, tarfile.TarError, subprocess.CalledProcessError) as error:
        print(f"built-once: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

# SPDX-License-Identifier: Apache-2.0
"""Unprivileged runtime assembled only from this job's authenticated Noble archives."""
from pathlib import Path, PurePosixPath
import hashlib
import os
import posixpath
import subprocess
import tarfile

from noble_inputs import BOARD, finish_archive
from setup_fault import category, check, operation

EXTRA = ("qemu-system-gui", "xvfb", "x11-xkb-utils")
GIB = 1 << 30
COMMON = ("usr/lib", "usr/share/qemu", "usr/share/seabios", "usr/share/ipxe",
          "usr/share/OVMF", "usr/share/AAVMF", "usr/share/fonts", "usr/share/X11")
BINARY = {"qemu-img", "qemu-system-x86_64", "qemu-system-aarch64", "Xvfb", "xkbcomp"}


def digest(path):
    with path.open("rb") as source:
        sha = hashlib.sha256()
        for chunk in iter(lambda: source.read(1 << 20), b""):
            sha.update(chunk)
    return sha.hexdigest()


def member_path(name, subject="closure"):
    path = PurePosixPath(name)
    check(not path.is_absolute() and ".." not in path.parts, "runtime-path", subject)
    return path


def selected(path):
    return (path.parent == PurePosixPath("usr/bin") and path.name in BINARY
            or any(path.is_relative_to(base) for base in COMMON))


def symbolic_target(path, link, subject):
    check(bool(link), "runtime-link", subject)
    virtual = posixpath.normpath(link.lstrip("/") if link.startswith("/") else str(path.parent / link))
    return member_path(virtual, subject)


def link_to(path, link, subject="closure"):
    target = symbolic_target(path, link, subject)
    check(selected(target), "runtime-link", subject)
    return posixpath.relpath(target, path.parent)


def unpack(prefix, archives):
    # Defer symlinks until all regular files have been extracted, so no write follows a package link.
    links = {}
    total = 0
    for archive in archives:
        subject = category(archive.stem)
        hardlinks = {}
        regular = set()
        with operation("runtime-operation", subject), subprocess.Popen(
            ["/usr/bin/dpkg-deb", "--fsys-tarfile", str(archive)],
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            stdout=subprocess.PIPE, env={"PATH": "/usr/bin:/bin"},
        ) as proc:
            try:
                with tarfile.open(fileobj=proc.stdout, mode="r|") as contents:
                    for member in contents:
                        total += member.size
                        check(total <= 2 * GIB, "runtime-limit", subject)
                        path = member_path(member.name, subject)
                        if not selected(path) or member.isdir():
                            continue
                        destination = prefix / path
                        check(not destination.exists() and path not in links and path not in hardlinks,
                              "runtime-collision", subject)
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        if member.issym():
                            links[path] = link_to(path, member.linkname, subject)
                        elif member.islnk():
                            # Tar hardlink targets are archive-root relative, unlike symlinks.
                            hardlinks[path] = member_path(member.linkname, subject)
                        else:
                            check(member.isfile(), "runtime-type", subject)
                            with contents.extractfile(member) as source, destination.open("xb") as output:
                                while data := source.read(1 << 20):
                                    output.write(data)
                            check(destination.stat().st_size == member.size, "runtime-size", subject)
                            destination.chmod(0o700 if member.mode & 0o111 else 0o600)
                            regular.add(path)
                finish_archive(proc, subject)
                for path, target in hardlinks.items():
                    check(target in regular, "runtime-link", subject)
                    os.link(prefix / target, prefix / path, follow_symlinks=False)
            finally:
                if proc.poll() is None:
                    proc.terminate()
    for path, link in links.items():
        (prefix / path).symlink_to(link)


def provision(directory, source, receipts, board):
    from link_audit import audit

    prefix = directory / "runtime"
    archives = []
    for record in receipts:
        archive = source / "packages" / f"{record['package']}.deb"
        subject = category(record["package"])
        with operation("runtime-operation", subject):
            check(archive.is_file() and not archive.is_symlink() and archive.stat().st_size == record["size"]
                  and digest(archive) == record["sha256"], "archive-recheck", subject)
        archives.append(archive)
    audit(board, archives, receipts)
    prefix.mkdir(mode=0o700)
    unpack(prefix, archives)


def root_path(prefix, name, subject="closure"):
    with operation("missing-runtime-file", subject):
        item = (prefix / name).resolve(strict=True)
    check(item.is_relative_to(prefix) and item.is_file(), "runtime-file-type", subject)
    return item


def firmware(prefix, board):
    family, suffix = ("OVMF", "_4M") if board == "x86_64-efi" else ("AAVMF", "")
    return tuple(root_path(prefix, f"usr/share/{family}/{family}_{kind}{suffix}.fd", "firmware") for kind in ("CODE", "VARS"))


def executable(prefix, board, name):
    arch, machine, _ = BOARD[board]
    triple = f"{machine}-linux-gnu"
    loader = "ld-linux-x86-64.so.2" if arch == "amd64" else "ld-linux-aarch64.so.1"
    loader = root_path(prefix, f"usr/lib/{triple}/{loader}", "loader")
    subject = tool_category(name)
    program = root_path(prefix, f"usr/bin/{name}", subject)
    check(os.access(loader, os.X_OK), "runtime-mode", "loader")
    check(os.access(program, os.X_OK), "runtime-mode", subject)
    libs = prefix / "usr/lib" / triple
    return [str(loader), "--inhibit-cache", "--library-path", str(libs), str(program)]


def tool_category(name):
    return {"qemu-img": "disk-tool", "Xvfb": "display", "ui-sdl.so": "display-module",
            "xkbcomp": "xkb"}.get(name, "emulator")


def verify_linkage(prefix, command):
    subject = tool_category(Path(command[-1]).name)
    with operation("library-resolution", subject):
        check_linkage(prefix, command, subject)


def check_linkage(prefix, command, subject):
    output = subprocess.check_output(command[:-1] + ["--list", command[-1]],
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}, stderr=subprocess.DEVNULL, timeout=20, text=True)
    linked = 0
    for line in output.splitlines():
        entry = line.strip()
        if entry.startswith("linux-vdso.so.1 "):
            continue
        target = entry.split("=>")[-1].strip().split()[0]
        check(Path(target).is_absolute() and Path(target).resolve(strict=True).is_relative_to(prefix),
              "library-resolution", subject)
        linked += 1
    check(linked > 0, "library-resolution", subject)

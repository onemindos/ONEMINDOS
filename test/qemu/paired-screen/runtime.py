# SPDX-License-Identifier: Apache-2.0
"""Unprivileged runtime assembled only from this job's authenticated Noble archives."""
from pathlib import Path, PurePosixPath
import hashlib
import posixpath
import subprocess
import tarfile

from noble_inputs import BOARD, require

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


def member_path(name):
    path = PurePosixPath(name)
    require(not path.is_absolute() and ".." not in path.parts)
    return path


def selected(path):
    return (path.parent == PurePosixPath("usr/bin") and path.name in BINARY
            or any(path.is_relative_to(base) for base in COMMON))


def link_to(path, link):
    require(bool(link))
    virtual = posixpath.normpath(link.lstrip("/") if link.startswith("/") else str(path.parent / link))
    target = member_path(virtual)
    require(selected(target))
    return posixpath.relpath(target, path.parent)


def unpack(prefix, archives):
    # Defer symlinks until all regular files have been extracted, so no write follows a package link.
    links = {}
    total = 0
    for archive in archives:
        with subprocess.Popen(["/usr/bin/dpkg-deb", "--fsys-tarfile", str(archive)],
                              stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, env={"PATH": "/usr/bin:/bin"}) as proc:
            try:
                with tarfile.open(fileobj=proc.stdout, mode="r|") as contents:
                    for member in contents:
                        total += member.size
                        require(total <= 2 * GIB)
                        path = member_path(member.name)
                        if not selected(path) or member.isdir():
                            continue
                        destination = prefix / path
                        require(not destination.exists() and path not in links)
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        if member.issym():
                            links[path] = link_to(path, member.linkname)
                        else:
                            require(member.isfile())
                            with contents.extractfile(member) as source, destination.open("xb") as output:
                                while data := source.read(1 << 20):
                                    output.write(data)
                            require(destination.stat().st_size == member.size)
                            destination.chmod(0o700 if member.mode & 0o111 else 0o600)
                require(proc.wait(timeout=30) == 0)
            finally:
                if proc.poll() is None:
                    proc.terminate()
    for path, link in links.items():
        (prefix / path).symlink_to(link)


def provision(directory, source, receipts):
    prefix = directory / "runtime"
    prefix.mkdir(mode=0o700)
    archives = []
    for record in receipts:
        archive = source / "packages" / f"{record['package']}.deb"
        require(archive.is_file() and not archive.is_symlink() and archive.stat().st_size == record["size"]
                and digest(archive) == record["sha256"])
        archives.append(archive)
    unpack(prefix, archives)


def root_path(prefix, name):
    item = (prefix / name).resolve(strict=True)
    require(item.is_relative_to(prefix) and item.is_file())
    return item


def firmware(prefix, board):
    family, suffix = ("OVMF", "_4M") if board == "x86_64-efi" else ("AAVMF", "")
    return tuple(root_path(prefix, f"usr/share/{family}/{family}_{kind}{suffix}.fd") for kind in ("CODE", "VARS"))


def executable(prefix, board, name):
    arch, machine, _ = BOARD[board]
    triple = f"{machine}-linux-gnu"
    loader = "ld-linux-x86-64.so.2" if arch == "amd64" else "ld-linux-aarch64.so.1"
    loader = root_path(prefix, f"usr/lib/{triple}/{loader}")
    program = root_path(prefix, f"usr/bin/{name}")
    libs = prefix / "usr/lib" / triple
    return [str(loader), "--inhibit-cache", "--library-path", str(libs), str(program)]


def verify_linkage(prefix, command):
    output = subprocess.check_output(command[:-1] + ["--list", command[-1]],
        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"}, stderr=subprocess.DEVNULL, timeout=20, text=True)
    for line in output.splitlines():
        entry = line.strip()
        if entry.startswith("linux-vdso.so.1 "):
            continue
        target = entry.split("=>")[-1].strip().split()[0]
        require(Path(target).is_absolute() and Path(target).resolve(strict=True).is_relative_to(prefix))

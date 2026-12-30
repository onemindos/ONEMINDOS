"""Offline-only allowlisted archive member staging, after producer identity verification."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import zipfile

CHUNK=1024*1024

def need(ok,reason):
    if not ok:
        raise ValueError(reason)


def check_members(zipped, member, size):
    entries=zipped.infolist()
    need(0<len(entries)<=128,"archive-entry-count")
    seen=set()
    for item in entries:
        name=item.orig_filename
        parts=name.rstrip("/").split("/")
        kind=stat.S_IFMT(item.external_attr>>16)
        need(name==item.filename and len(parts)<=5 and all(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,159}",p)
             for p in parts) and kind in (0, stat.S_IFDIR if item.is_dir() else stat.S_IFREG)
             and not item.flag_bits&1,"unsafe-archive-member")
        normalized=name.rstrip("/").casefold()
        need(normalized not in seen,"duplicate-archive-member")
        seen.add(normalized)
    info=zipped.getinfo(member)
    need(not info.is_dir() and info.file_size==size,"member-size-or-type")
    return info


def write_member(zipped, info, output, expected_sha):
    sha=hashlib.sha256()
    size=info.file_size
    with zipped.open(info) as source, output.open("xb") as stream:
        while size:
            block=source.read(min(size,CHUNK))
            need(bool(block),"short-member")
            size-=len(block)
            sha.update(block)
            stream.write(block)
        need(not source.read(1) and sha.hexdigest()==expected_sha,"member-sha256")


def stage(archive, output, pins):
    fd=os.open(archive,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as source:
        before=os.fstat(source.fileno())
        need(stat.S_ISREG(before.st_mode) and before.st_size==pins["archive_bytes"],"archive-size-or-type")
        digest=hashlib.sha256()
        for block in iter(lambda: source.read(CHUNK),b""):
            digest.update(block)
        need(digest.hexdigest()==pins["archive_sha256"],"archive-sha256")
        source.seek(0)
        with zipfile.ZipFile(source) as carrier:
            info=check_members(carrier,pins["member"],pins["member_bytes"])
            write_member(carrier,info,output,pins["member_sha256"])
        after=os.fstat(source.fileno())
        need((before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==
             (after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns),"archive-changed")


if __name__=="__main__":
    board,archive,output=sys.argv[1:]
    receipt=Path(__file__).with_name("assembled-images.json")
    stage(Path(archive),Path(output),json.loads(receipt.read_text())["boards"][board])
    print("allowlisted-member-verified")

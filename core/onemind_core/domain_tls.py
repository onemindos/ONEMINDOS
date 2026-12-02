# SPDX-License-Identifier: Apache-2.0
"""Operator-provisioned exact-name TLS contexts for approved public app hosts."""

from __future__ import annotations

import ssl
import stat
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from cryptography import x509

SCOPE_DOMAIN_KEY = "onemind.public_domain"


@dataclass(frozen=True)
class _Loaded:
    stamp: tuple[tuple[int, ...], tuple[int, ...]]
    starts: datetime
    expires: datetime
    context: ssl.SSLContext


class DomainCertificates:
    def __init__(self, directory: Path, clock: Callable[[], datetime]):
        self.directory = directory
        self.clock = clock
        self._loaded: dict[str, _Loaded] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _stamp(path: Path, *, key: bool = False) -> tuple[int, ...]:
        info = path.lstat()  # refuse symlinks, directories and devices even if the target is readable
        if not stat.S_ISREG(info.st_mode) or (key and info.st_mode & 0o007):
            raise ValueError("invalid certificate file")
        if not 0 < info.st_size <= 256 * 1024:
            raise ValueError("certificate file is too large or empty")
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

    def context(self, hostname: str) -> ssl.SSLContext | None:
        from .domains import public_hostname

        if public_hostname(hostname) != hostname:
            return None
        cert = self.directory / f"{hostname}.crt"
        key = self.directory / f"{hostname}.key"
        with self._lock:
            try:
                stamp = self._stamp(cert), self._stamp(key, key=True)
                loaded = self._loaded.get(hostname)
                if loaded is None or stamp != loaded.stamp:
                    leaf = x509.load_pem_x509_certificate(cert.read_bytes())
                    san = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
                    if hostname not in (name.lower() for name in san.get_values_for_type(x509.DNSName)):
                        return None
                    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
                    ctx.load_cert_chain(cert, key)
                    if stamp != (self._stamp(cert), self._stamp(key, key=True)):
                        return None
                    loaded = _Loaded(stamp, leaf.not_valid_before_utc, leaf.not_valid_after_utc, ctx)
                    if len(self._loaded) >= 128:
                        self._loaded.pop(next(iter(self._loaded)))
                    self._loaded[hostname] = loaded
                return loaded.context if loaded.starts <= self.clock() < loaded.expires else None
            except (OSError, ValueError, x509.ExtensionNotFound):
                return None

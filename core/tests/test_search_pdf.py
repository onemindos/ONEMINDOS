# SPDX-License-Identifier: Apache-2.0
"""I7: PDF body text in search, through the shared sandboxed runner."""

from __future__ import annotations

import shutil
import time
from functools import partial

import pytest

from onemind_core import sandbox
from onemind_core.search import pdftext

from files_support import ADULT, OWNER, fc, files_root, files_settings, mkdir, ok, upload  # noqa: F401
from test_search import search, titles

needs_pdftotext = pytest.mark.skipif(shutil.which("pdftotext") is None, reason="poppler-utils not installed here")


def make_pdf(words: str) -> bytes:
    """A one-page PDF with `words` as its text; offsets are exact so any reader accepts it."""
    stream = f"BT /F1 12 Tf 72 720 Td ({words}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offs)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)


def test_argv_has_no_network_a_memory_cap_a_time_limit_and_no_shell():
    argv = sandbox.sandbox_argv(pdftext.pdftotext_argv(), memory_max="128M", seconds=7)
    props = {argv[i + 1] for i, a in enumerate(argv) if a == "--property"}
    assert argv[0] == "systemd-run" and "--pipe" in argv and "--wait" in argv
    assert {"PrivateNetwork=yes", "MemoryMax=128M", "RuntimeMaxSec=7", "ProtectSystem=strict", "ProtectHome=yes",
            "NoNewPrivileges=yes", "CapabilityBoundingSet="} <= props
    assert argv[argv.index("--") + 1:] == pdftext.pdftotext_argv()
    assert "sh" not in argv and "-c" not in argv
    with pytest.raises(ValueError):
        sandbox.sandbox_argv([])


def test_a_hostile_stream_that_never_ends_times_out_without_raising():
    started = time.monotonic()
    with pytest.raises(sandbox.SandboxError):
        sandbox.run_sandboxed(["sleep", "30"], b"", seconds=-4, prefix=[])  # timeout = seconds + 5 = 1 s
    assert time.monotonic() - started < 10


def test_extract_returns_none_when_the_runner_fails(monkeypatch):
    def hang(*a, **k):
        raise sandbox.SandboxError("timed out")
    monkeypatch.setattr(sandbox, "run_sandboxed", hang)
    assert pdftext.extract(b"%PDF-1.4 malformed") is None


def test_not_a_pdf_and_oversize_are_skipped_without_running_anything():
    assert pdftext.extract(b"hello") is None
    assert pdftext.extract(b"%PDF-" + b"0" * pdftext.PDF_MAX_BYTES) is None


@needs_pdftotext
def test_extract_reads_the_body_text():
    assert "zebracrossing" in pdftext.extract(make_pdf("the zebracrossing plan"), prefix=[])


@needs_pdftotext
def test_a_malformed_pdf_does_not_break_indexing_and_a_body_only_word_finds_the_good_one(fc):
    mkdir(fc, OWNER, "home:owner", "/Docs")
    ok(upload(fc, OWNER, "home:owner", "/Docs", "plan.pdf", make_pdf("the zebracrossing budget")), 204)
    ok(upload(fc, OWNER, "home:owner", "/Docs", "broken.pdf", b"%PDF-1.4\n garbage \x00\xff"), 204)
    ok(upload(fc, OWNER, "home:owner", "/Docs", "notes.txt", b"an unrelated note"), 204)
    files = fc.app.state.search.providers()[0]
    files.extract_pdf = partial(pdftext.extract, prefix=[])
    assert titles(fc, OWNER, "zebracrossing", types="file") == {"plan.pdf"}
    assert titles(fc, OWNER, "broken", types="file") == {"broken.pdf"}         # still found by name
    # Without a type filter the Actions provider (I8) may add a tool whose text says "broken" (K4 run_selftest).
    assert "broken.pdf" in titles(fc, OWNER, "broken")
    assert titles(fc, ADULT, "zebracrossing") == set()                         # another person's Home stays private
    [hit] = search(fc, OWNER, "zebracrossing")["hits"]
    assert "body" not in hit or not hit["body"]                                # text is searched, never returned


@needs_pdftotext
def test_pdfs_beyond_the_budget_are_read_on_later_refreshes(fc, monkeypatch):
    from onemind_core.search import providers
    monkeypatch.setattr(providers, "TEXT_PER_REFRESH", 1)
    mkdir(fc, OWNER, "home:owner", "/Docs")
    for i, word in enumerate(["alphaword", "betaword", "gammaword"]):
        ok(upload(fc, OWNER, "home:owner", "/Docs", f"f{i}.pdf", make_pdf(word)), 204)
    fc.app.state.search.providers()[0].extract_pdf = partial(pdftext.extract, prefix=[])
    seen = set()
    for _ in range(4):
        for word in ["alphaword", "betaword", "gammaword"]:
            seen |= titles(fc, OWNER, word, types="file")
    assert seen == {"f0.pdf", "f1.pdf", "f2.pdf"}


@needs_pdftotext
def test_document_backfill_keeps_pdf_text_already_in_the_index(fc):
    ok(upload(fc, OWNER, "home:owner", "/", "original.pdf", make_pdf("existingbody")), 204)
    svc = fc.app.state.search
    files = svc.providers()[0]
    files.extract_pdf = partial(pdftext.extract, prefix=[])
    assert titles(fc, OWNER, "existingbody", types="file") == {"original.pdf"}

    # The previous format already indexed this PDF. Only newly supported extensions need backfill.
    with svc.index.writer(files.id) as w:
        w.set_cursor("text-version", None)
        w.set_cursor("text-version:home:owner", None)
    files.extract_pdf = lambda _: ""
    assert titles(fc, OWNER, "existingbody", types="file") == {"original.pdf"}

# SPDX-License-Identifier: Apache-2.0
"""Search document text through the Files revision feed and the normal gateway route."""

import io
from functools import partial
from zipfile import ZIP_DEFLATED, ZipFile

from onemind_core.search import documenttext

from files_support import ADULT, OWNER, fc, files_root, files_settings, ok, upload  # noqa: F401
from test_search import titles


def word_document(body: str) -> bytes:
    data = io.BytesIO()
    with ZipFile(data, "w", ZIP_DEFLATED) as package:
        package.writestr("word/document.xml", f'<w:document xmlns:w="http://schemas.openxmlformats.org/'
                         f'wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')
    return data.getvalue()


def test_document_text_obeys_file_visibility_and_follows_edits(fc):
    provider = fc.app.state.search.providers()[0]
    provider.extract_docx = partial(documenttext.docx, prefix=[])
    doc = word_document("<w:p><w:r><w:t>garden</w:t></w:r><w:r><w:t>path</w:t></w:r></w:p>")
    ok(upload(fc, OWNER, "home:owner", "/", "plan.docx", doc), 204)
    ok(upload(fc, OWNER, "home:owner", "/", "private.txt", b"gardenpath"), 204)
    ok(upload(fc, OWNER, "shared", "/", "public.txt", b"gardenpath"), 204)
    assert titles(fc, OWNER, "gardenpath", types="file") == {"plan.docx", "private.txt", "public.txt"}
    assert titles(fc, ADULT, "gardenpath", types="file") == {"public.txt"}

    ok(upload(fc, OWNER, "shared", "/", "public.txt", b"newdistrict", overwrite=True), 204)
    assert titles(fc, ADULT, "gardenpath", types="file") == set()
    assert titles(fc, ADULT, "newdistrict", types="file") == {"public.txt"}


def test_bad_or_oversized_word_content_falls_back_to_name():
    assert documenttext.docx(b"PK\x03\x04bad document", prefix=[]) is None
    large = word_document("<w:p><w:r><w:t>" + "x" * (4 * 1024 * 1024) + "</w:t></w:r></w:p>")
    assert documenttext.docx(large, prefix=[]) == ""

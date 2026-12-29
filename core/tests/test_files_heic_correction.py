# SPDX-License-Identifier: Apache-2.0

import pytest

from files_support import OWNER, files_root, ok, upload  # noqa: F401
from test_media import mc, media  # noqa: F401


@pytest.mark.parametrize(("brand", "extension"), [
    (b"heic", "jpg"), (b"heix", "jpg"), (b"hevc", "jpg"), (b"hevx", "jpg"),
    (b"mif1", "txt"), (b"msf1", "unknown"),
])
def test_heic_brand_controls_the_picture_viewer_and_sandbox(mc, media, brand, extension):
    name = f"iphone.{extension}"
    data = b"\x00\x00\x00\x14ftyp" + brand + b"\x00\x00\x00\x00" + b"isom"
    ok(upload(mc, OWNER, "shared", "/", name, data), 204)
    params = {"root": "shared", "path": "/" + name}
    preview = ok(mc.get("/v1/files/preview", headers=OWNER, params=params))
    assert (preview["mime"], preview["open_mode"], preview["inline_safe"]) == ("image/heic", "picture", False)
    response = mc.get("/v1/files/thumbnail", headers=OWNER, params={**params, "size": 2048})
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
    assert media.requests[-1][0] == "thumb 2048"
    inline = mc.get("/v1/files/download", headers=OWNER, params={**params, "inline": "true"})
    assert inline.headers["content-disposition"].startswith("attachment;")

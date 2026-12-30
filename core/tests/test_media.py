# SPDX-License-Identifier: Apache-2.0
"""Task I21: thumbnails and photo details in Files and Photos, and location stripped from shared photos.

The tools run in onemind-media@.service on the box; here a fake of its socket (media_support.FakeMedia) answers with the
protocol's own framing, so these tests cover the client, the routes and the sharing rule, and the unit files and the
runner script are covered in test/unit/test_media_*.py."""

from __future__ import annotations

import re
import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from onemind_core.app import create_app
from onemind_core.files.media import MediaRefused, MediaTools, MediaUnavailable, parse_exif, parse_media
from onemind_core.files.settings import FilesSettings
from onemind_core.photos import PhotosSettings

from files_support import ADULT, OWNER, files_root, mkdir, ok  # noqa: F401
from media_support import MEDIAINFO, PLAIN_JPEG, FakeMedia, exif_gps_app1, jpeg_with_gps, mp4
from test_files_shares import make_share, put
from test_photos import Phone, sha

GPS_BYTES = exif_gps_app1()


@pytest.fixture
def media():
    fake = FakeMedia()
    yield fake
    fake.stop()


@pytest.fixture
def mc(settings, clock, executor, files_root, tmp_path, media):
    files = FilesSettings(root=files_root, min_free_bytes=0, media_socket=media.path)
    sections = {**settings.sections, "files": files, "photos": PhotosSettings(enabled=True, dir=tmp_path / "photos")}
    with TestClient(create_app(replace(settings, sections=sections), clock=clock, executor=executor)) as c:
        yield c


# ---- what the tools print, read into plain fields --------------------------------------------------
def test_exiftool_json_becomes_date_camera_and_location():
    tags = [{"SourceFile": "in", "DateTimeOriginal": "2024:05:01 12:30:00", "OffsetTimeOriginal": "-04:00", "Make": "Canon",
             "Model": "EOS R", "GPSLatitude": 40.7128, "GPSLongitude": -74.006, "GPSAltitude": 12.5, "Orientation": 6,
             "ImageWidth": 4000, "ImageHeight": 3000}]
    assert parse_exif(tags) == {
        "taken_at": "2024-05-01T12:30:00-04:00", "camera": {"make": "Canon", "model": "EOS R"}, "width": 4000,
        "height": 3000, "orientation": 6, "gps": {"lat": 40.7128, "lon": -74.006, "alt": 12.5}}


@pytest.mark.parametrize("tags", [
    {"GPSLatitude": 0, "GPSLongitude": 0},            # the no-fix point cameras write
    {"GPSLatitude": 91, "GPSLongitude": 10},
    {"GPSLatitude": "north", "GPSLongitude": 10},
    {"GPSLatitude": 40.1},                            # half a location is none
])
def test_a_missing_or_impossible_location_is_no_location(tags):
    assert parse_exif([tags])["gps"] is None


@pytest.mark.parametrize("data", [None, [], {}, "x", [[]], [{"DateTimeOriginal": "0000:00:00 00:00:00"}]])
def test_unreadable_exif_gives_empty_fields_not_an_error(data):
    out = parse_exif(data)
    assert out["gps"] is None and out["taken_at"] is None and out["camera"] is None


def test_mediainfo_json_becomes_length_size_and_codecs():
    assert parse_media(MEDIAINFO) == {"format": "MPEG-4", "duration_s": 2.0, "width": 640, "height": 480, "fps": 15.0,
                                      "video_codec": "AVC", "audio_codec": "AAC"}
    assert parse_media({"media": None})["format"] is None and parse_media("x")["duration_s"] is None


# ---- the socket client ---------------------------------------------------------------------------------
def test_the_client_sends_a_header_then_the_file_and_checks_the_answer(media, tmp_path):
    f = tmp_path / "a.jpg"
    f.write_bytes(PLAIN_JPEG)
    tools = MediaTools(media.path)
    with open(f, "rb") as fh:
        jpeg = tools.thumbnail(fh.fileno(), len(PLAIN_JPEG), 128)
        assert jpeg.startswith(b"\xff\xd8\xff") and media.requests == [("thumb 128", len(PLAIN_JPEG))]
        media.fail.add("exif")
        with pytest.raises(MediaRefused):
            tools.exif(fh.fileno(), len(PLAIN_JPEG))
        with pytest.raises(MediaRefused):
            tools.thumbnail(fh.fileno(), len(PLAIN_JPEG), 5000)          # never reaches the socket
        with pytest.raises(MediaRefused):
            tools.thumbnail(fh.fileno(), 129 * 1024 * 1024)               # over the cap: refused before sending
    assert [r[0] for r in media.requests] == ["thumb 128", "exif"]


def test_without_the_sandbox_nothing_runs_unsandboxed(tmp_path):
    tools = MediaTools(tmp_path / "nothing.sock")
    with pytest.raises(MediaUnavailable):
        tools.exif(0, 10)


# ---- Files ----------------------------------------------------------------------------------------------
def test_files_thumbnail_and_details(mc, media):
    mkdir(mc, OWNER, "shared", "/Trip")
    put(mc, OWNER, "shared", "/Trip", "beach.jpg", jpeg_with_gps())
    put(mc, OWNER, "shared", "/Trip", "clip.mp4", mp4())
    put(mc, OWNER, "shared", "/Trip", "notes.txt", b"day one")
    q = {"root": "shared", "path": "/Trip/beach.jpg"}
    r = mc.get("/v1/files/thumbnail", params=q, headers=OWNER)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content.startswith(b"\xff\xd8\xff")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert media.requests[-1][0] == "thumb 256"
    mc.get("/v1/files/thumbnail", params={**q, "size": 512}, headers=OWNER)
    assert media.requests[-1][0] == "thumb 512"
    assert mc.get("/v1/files/thumbnail", params={**q, "size": 2048}, headers=OWNER).status_code == 200
    assert media.requests[-1][0] == "thumb 2048"
    assert mc.get("/v1/files/thumbnail", params={**q, "size": 2049}, headers=OWNER).status_code == 422
    assert mc.get("/v1/files/thumbnail", params={**q, "size": 10}, headers=OWNER).status_code == 422
    assert mc.get("/v1/files/thumbnail", params={**q, "path": "/Trip/notes.txt"}, headers=OWNER).status_code == 415
    assert mc.get("/v1/files/thumbnail", params={**q, "path": "/Trip/none.jpg"}, headers=OWNER).status_code == 404

    photo = ok(mc.get("/v1/files/details", params=q, headers=OWNER))
    assert photo["kind"] == "image" and photo["media"] is None
    assert photo["exif"]["gps"] == {"lat": 40.7128, "lon": -74.006, "alt": None}
    assert photo["exif"]["taken_at"] == "2024-05-01T12:30:00" and photo["exif"]["camera"]["model"] == "FP5"
    video = ok(mc.get("/v1/files/details", params={**q, "path": "/Trip/clip.mp4"}, headers=OWNER))
    assert video["media"]["duration_s"] == 2.0 and video["media"]["video_codec"] == "AVC" and video["exif"] is None
    other = ok(mc.get("/v1/files/details", params={**q, "path": "/Trip/notes.txt"}, headers=OWNER))
    assert other["kind"] == "other" and other["exif"] is None and other["media"] is None


def test_files_details_say_so_when_the_sandbox_is_down_or_cannot_read_the_file(mc, media):
    put(mc, OWNER, "shared", "/", "a.jpg", PLAIN_JPEG)
    q = {"root": "shared", "path": "/a.jpg"}
    media.fail.add("exif")
    r = mc.get("/v1/files/details", params=q, headers=OWNER)
    assert r.status_code == 422 and r.json()["error"] == "conflict"
    media.stop()
    r = mc.get("/v1/files/details", params=q, headers=OWNER)
    assert r.status_code == 503 and r.json()["error"] == "unavailable"
    assert mc.get("/v1/files/thumbnail", params=q, headers=OWNER).status_code == 503


# ---- Photos and OneMap pins -----------------------------------------------------------------------------
def test_photo_thumbnail_details_and_map_pins_are_your_own(mc, media):
    phone = Phone(mc, ADULT)
    located, plain, clip = jpeg_with_gps(), PLAIN_JPEG, mp4()
    for name, data in (("IMG_1.JPG", located), ("IMG_2.JPG", plain), ("MOV_3.MP4", clip)):
        phone.upload(phone.key(name), data, name=name)
    library = {i["file_name"]: i["id"] for i in ok(mc.get("/v1/photos/library", headers=ADULT))["items"]}
    one = library["IMG_1.JPG"]

    r = mc.get(f"/v1/photos/assets/{one}/thumbnail", headers=ADULT)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert mc.get(f"/v1/photos/assets/{library['MOV_3.MP4']}/thumbnail", headers=ADULT).status_code == 415
    details = ok(mc.get(f"/v1/photos/assets/{one}/details", headers=ADULT))
    assert details["exif"]["gps"]["lat"] == 40.7128 and details["name"] == "IMG_1.JPG"
    assert ok(mc.get(f"/v1/photos/assets/{library['MOV_3.MP4']}/details", headers=ADULT))["media"]["format"] == "MPEG-4"

    first = mc.get("/v1/photos/pins", headers=ADULT)
    pins = ok(first)
    assert [(p["id"], p["file_name"], p["lat"], p["lon"]) for p in pins] == [(one, "IMG_1.JPG", 40.7128, -74.006)]
    assert "link" not in first.headers                      # one page held everything: no rel=next
    reads = len(media.requests)
    assert ok(mc.get("/v1/photos/pins", headers=ADULT)) == pins
    assert len(media.requests) == reads                    # a photo's location is read once

    paged = mc.get("/v1/photos/pins", params={"limit": 1}, headers=ADULT)       # one library page of one photo
    assert paged.status_code == 200 and re.search(r'</v1/photos/pins\?[^>]*cursor=[^>]+>; rel="next"', paged.headers["link"])
    assert mc.get(f"/v1/photos/assets/{one}/thumbnail", headers=OWNER).status_code == 404   # not the owner's photo
    assert ok(mc.get("/v1/photos/pins", headers=OWNER)) == []


# ---- Sharing: the location stays in the house ------------------------------------------------------------
def test_a_shared_photo_leaves_without_its_location(mc, media, clock):
    located = jpeg_with_gps()
    item = put(mc, OWNER, "shared", "/", "beach.jpg", located)
    token = make_share(mc, OWNER, clock, [item])["one_time"]["token"]
    r = mc.get(f"/v1/share/{token}/items/0")
    assert r.status_code == 200 and GPS_BYTES not in r.content and r.content == PLAIN_JPEG
    assert [h for h, _ in media.requests] == ["strip", "exif"]     # stripped, then checked the copy has no location
    assert mc.get(f"/v1/share/{token}/items/0", headers={"Range": "bytes=0-1"}).content == b"\xff\xd8"
    assert ok(mc.get("/v1/files/details", params={"root": "shared", "path": "/beach.jpg"}, headers=OWNER))["exif"]["gps"]  # the original keeps it


def test_a_photo_with_no_exif_is_shared_as_is_and_a_failed_strip_shares_nothing(mc, media, clock):
    plain = put(mc, OWNER, "shared", "/", "plain.jpg", PLAIN_JPEG)
    located = put(mc, OWNER, "shared", "/", "located.jpg", jpeg_with_gps())
    notes = put(mc, OWNER, "shared", "/", "notes.txt", b"text")
    out = make_share(mc, OWNER, clock, [plain, located, notes])
    token = out["one_time"]["token"]
    assert mc.get(f"/v1/share/{token}/items/0").content == PLAIN_JPEG and mc.get(f"/v1/share/{token}/items/2").content == b"text"
    assert media.requests == []                              # nothing to strip: the sandbox was not asked
    media.fail.add("strip")
    r = mc.get(f"/v1/share/{token}/items/1")
    assert r.status_code == 503 and r.json()["reason"] == "location_not_removed" and GPS_BYTES not in r.content
    media.fail.clear()
    media.fail.add("exif")                                   # a copy that cannot be checked is not served either
    assert mc.get(f"/v1/share/{token}/items/1").status_code == 503
    media.stop()
    assert mc.get(f"/v1/share/{token}/items/1").status_code == 503


def test_a_shared_library_photo_is_stripped_too(mc, media, clock):
    phone = Phone(mc, ADULT)
    data = jpeg_with_gps()
    phone.upload(phone.key("p1"), data, name="IMG_9.JPG")
    token = make_share(mc, ADULT, clock, [{"photo": sha(data)}])["one_time"]["token"]
    r = mc.get(f"/v1/share/{token}/items/0")
    assert r.status_code == 200 and GPS_BYTES not in r.content

# SPDX-License-Identifier: Apache-2.0
"""D-032: CoT XML for the TAK Server link (core/onemind_core/tak/cot.py).

The fixtures are the Go package's (internal/cot/testdata, hand-written in TAK's format) plus the samples below, also
hand-written in the shapes TAK devices and TAK Server send (an ATAK position report with its usual detail, an iTAK
one, a TAK Server ping, GeoChat, the protocol-version offer and a tasking message). None is copied from TAK's GPL-3.0
repositories. Both codecs read the same files, so the Go side and this one cannot drift apart unnoticed.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from onemind_core import subjects
from onemind_core.tak import cot
from onemind_core.tak.bridge import asset_id, marker_datapoint

GO_FIXTURES = Path(__file__).resolve().parents[2] / "internal" / "cot" / "testdata"
NOW = datetime(2026, 11, 26, 15, 0, 30, tzinfo=UTC)

# An ATAK position report as ATAK writes it on a TAK Server stream: precision location, the Droid uid, battery.
ATAK_PLI = b"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?><event version="2.0" uid="ANDROID-589520ccfcd20f01" type="a-f-G-U-C" time="2026-11-26T15:00:10.123Z" start="2026-11-26T15:00:10.123Z" stale="2026-11-26T15:06:10.123Z" how="h-e"><point lat="38.8977" lon="-77.0365" hae="23.4" ce="4.9" le="9999999.0"/><detail><takv os="34" version="5.2.0.6 (b7c0e2b4).1725000000-CIV" device="SAMSUNG SM-S928U" platform="ATAK-CIV"/><contact endpoint="*:-1:stcp" phone="" callsign="HAWK"/><uid Droid="HAWK"/><precisionlocation altsrc="GPS" geopointsrc="GPS"/><__group role="Team Lead" name="Cyan"/><status battery="71"/><track course="92.5" speed="0.0"/></detail></event>"""
# iTAK: the same report kind from an iPhone, with a six-nines unknown (the protobuf comment's convention).
ITAK_PLI = b"""<?xml version="1.0"?><event version="2.0" uid="E1B3C5D7-0000-4000-8000-00000000ABCD" type="a-f-G-U-C" how="m-g" time="2026-11-26T15:00:20Z" start="2026-11-26T15:00:20Z" stale="2026-11-26T15:02:20Z"><point lat="38.8895" lon="-77.0353" hae="999999" ce="12" le="999999"/><detail><contact callsign="OWL" endpoint="*:-1:stcp"/><__group name="Cyan" role="Team Member"/><takv platform="iTAK" device="iPhone" os="18.1" version="2.12.0"/><track speed="1.4" course="181"/></detail></event>"""
PING = b"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?><event version="2.0" uid="takPing" type="t-x-c-t" how="h-g-i-g-o" time="2026-11-26T15:00:25.000Z" start="2026-11-26T15:00:25.000Z" stale="2026-11-26T15:00:45.000Z"><point lat="0.0" lon="0.0" hae="0.0" ce="9999999" le="9999999"/><detail/></event>"""
GEOCHAT = b"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?><event version="2.0" uid="GeoChat.ANDROID-589520ccfcd20f01.All Chat Rooms.1" type="b-t-f" how="h-g-i-g-o" time="2026-11-26T15:00:26Z" start="2026-11-26T15:00:26Z" stale="2026-11-27T15:00:26Z"><point lat="38.8977" lon="-77.0365" hae="9999999.0" ce="9999999.0" le="9999999.0"/><detail><remarks source="BAO.F.ATAK.ANDROID-589520ccfcd20f01" to="All Chat Rooms" time="2026-11-26T15:00:26Z">on my way</remarks></detail></event>"""
PROTO_OFFER = b"""<event version="2.0" uid="protouid" type="t-x-takp-v" how="m-g" time="2026-11-26T15:00:00Z" start="2026-11-26T15:00:00Z" stale="2026-11-26T15:01:00Z"><point lat="0.0" lon="0.0" hae="0.0" ce="999999" le="999999"/><detail><TakControl><TakProtocolSupport version="1"/></TakControl></detail></event>"""
TASKING = b"""<event version="2.0" uid="task-1" type="t-k-d" how="h-e" time="2026-11-26T15:00:00Z" start="2026-11-26T15:00:00Z" stale="2026-11-26T16:00:00Z"><point lat="38.9" lon="-77.0" hae="9999999.0" ce="9999999.0" le="9999999.0"/><detail><remarks>go here</remarks></detail></event>"""


def test_every_go_fixture_decodes_here_too():
    files = sorted(GO_FIXTURES.glob("*.xml"))
    assert {f.name for f in files} >= {"sa-team-member.xml", "spot-marker.xml", "unknown-detail.xml"}
    sa = cot.decode((GO_FIXTURES / "sa-team-member.xml").read_bytes())
    assert (sa.uid, sa.type, sa.how, sa.callsign, sa.endpoint) == ("ANDROID-0000000000000001", "a-f-G-U-C", "h-e", "RIVER-1", "*:-1:stcp")
    assert (sa.lat, sa.lon, sa.hae, sa.ce, sa.le) == (40.689247, -74.044502, 12.5, 9.9, cot.UNKNOWN)
    assert (sa.group_name, sa.group_role, sa.course, sa.speed, sa.battery) == ("Cyan", "Team Member", 270.0, 1.2, "88")
    assert sa.takv == {"device": "Example Phone", "platform": "ATAK-CIV", "os": "34", "version": "5.0"}
    spot = cot.decode((GO_FIXTURES / "spot-marker.xml").read_bytes())
    assert spot.remarks == "Meet here & wait" and spot.links == [{"uid": "ANDROID-0000000000000001", "type": "a-f-G-U-C", "relation": "p-p"}]
    assert spot.time == datetime(2026, 11, 26, 15, 1, tzinfo=UTC)  # fractions are optional
    odd = cot.decode((GO_FIXTURES / "unknown-detail.xml").read_bytes())
    assert odd.callsign == "Unknown truck" and odd.lat == -33.856784


def test_the_go_fuzz_regression_seed_is_refused_cleanly():
    raw = (GO_FIXTURES / "fuzz" / "FuzzDecode" / "dd92c6661774d4f1").read_text().splitlines()[1]
    data = raw[len('[]byte("'):-len('")')].encode().decode("unicode_escape").encode()
    with pytest.raises(cot.CotError):
        cot.decode(data)


def test_tak_device_reports_decode_as_markers():
    atak = cot.decode(ATAK_PLI, NOW)
    assert (atak.callsign, atak.group_role, atak.battery, atak.course) == ("HAWK", "Team Lead", "71", 92.5)
    assert atak.takv["platform"] == "ATAK-CIV" and atak.time.microsecond == 123000
    m = cot.from_event(atak, NOW)
    assert (m.callsign, m.hae, m.accuracy, m.group, cot.kind_of(atak)) == ("HAWK", 23.4, 4.9, "Cyan", "marker")
    itak = cot.from_event(cot.decode(ITAK_PLI, NOW), NOW)
    assert itak.hae is None and itak.accuracy == 12.0  # 999999 is unknown too
    assert cot.kind_of(cot.decode(PING, NOW)) == "tasking"  # t-*: never acted on
    assert cot.kind_of(cot.decode(TASKING, NOW)) == "tasking"
    assert cot.kind_of(cot.decode(GEOCHAT, NOW)) == "chat"
    assert cot.kind_of(cot.decode(PROTO_OFFER, NOW)) == "tasking"


@pytest.mark.parametrize("bad", [
    b'<?xml version="1.0"?><!DOCTYPE event [<!ENTITY x "y">]><event/>',
    b'<!doctype event><event/>',
    b'<?xml version="1.0"?><! ENTITY lol "lol"><event/>',
])
def test_declarations_are_refused_before_parsing(bad):
    with pytest.raises(cot.CotError) as e:
        cot.decode(bad)
    assert e.value.reason == "doctype"


def test_size_caps():
    big = ATAK_PLI.replace(b"<detail>", b"<detail><remarks>" + b"x" * cot.MAX_EVENT_BYTES + b"</remarks>")
    with pytest.raises(cot.CotError) as e:
        cot.decode(big)
    assert e.value.reason == "too_large"
    ev = cot.decode(ATAK_PLI, NOW)
    ev.remarks = "y" * cot.MAX_SEND_BYTES
    with pytest.raises(cot.CotError) as e:
        cot.encode(ev)
    assert e.value.reason == "too_large"


@pytest.mark.parametrize("data, why", [
    (ATAK_PLI.replace(b"<event ", b'<e:event xmlns:e="urn:x" ').replace(b"</event>", b"</e:event>"), "namespaced"),
    (b'<point lat="1" lon="1"/>', "root element"),
    (ATAK_PLI + b"<event/>", "well-formed"),
    (ATAK_PLI.replace(b'version="2.0" uid', b'version="1.0" uid'), "version"),
    (ATAK_PLI.replace(b'type="a-f-G-U-C"', b'type="A F"'), "type"),
    (ATAK_PLI.replace(b'how="h-e"', b'how="H"'), "how"),
    (ATAK_PLI.replace(b'lat="38.8977"', b'lat="NaN"'), "NaN"),
    (ATAK_PLI.replace(b'lat="38.8977"', b'lat="91"'), "out of range"),
    (ATAK_PLI.replace(b'ce="4.9"', b'ce="-1"'), "negative"),
    (ATAK_PLI.replace(b'course="92.5"', b'course="400"'), "course"),
    (ATAK_PLI.replace(b'time="2026-11-26T15:00:10.123Z"', b'time="1999-12-31T23:59:59Z"'), "after 2000"),
    (ATAK_PLI.replace(b'stale="2026-11-26T15:06:10.123Z"', b'stale="2026-11-26T14:00:00Z"'), "before start"),
    (ATAK_PLI.replace(b'stale="2026-11-26T15:06:10.123Z"', b'stale="2028-11-26T15:00:00Z"'), "a year"),
    (ATAK_PLI.replace(b'time="2026-11-26T15:00:10.123Z"', b'time="2026-11-26 15:00"'), "zone"),
    (ATAK_PLI.replace(b'<point lat="38.8977" lon="-77.0365" hae="23.4" ce="4.9" le="9999999.0"/>', b""), "point"),
])
def test_hostile_or_broken_events_are_refused(data, why):
    with pytest.raises(cot.CotError) as e:
        cot.decode(data, NOW)
    assert why in str(e.value)


def test_a_clock_far_in_the_future_is_refused_only_against_now():
    future = ATAK_PLI.replace(b"2026-11-26T15:00:10.123Z", b"2026-11-26T15:30:00.000Z").replace(
        b"2026-11-26T15:06:10.123Z", b"2026-11-26T15:36:00.000Z")
    assert cot.decode(future).uid  # no clock given: only the other checks
    with pytest.raises(cot.CotError, match="future"):
        cot.decode(future, NOW)


def test_numbers_are_written_in_plain_decimal_form():
    ev = cot.decode(ATAK_PLI, NOW)
    ev.lat, ev.hae, ev.ce, ev.course, ev.speed = 0.00001, cot.UNKNOWN, cot.UNKNOWN, 1e-7, 123456789.5
    out = cot.encode(ev).decode()
    point = out.split("<point", 1)[1].split("/>", 1)[0]
    track = out.split("<track", 1)[1].split("/>", 1)[0]
    assert 'lat="0.00001"' in point and 'hae="9999999.0"' in point and 'ce="9999999.0"' in point
    assert 'course="0.0000001"' in track and 'speed="123456789.5"' in track
    for part in (point, track):
        assert "e+" not in part and "e-" not in part and "E" not in part


def test_hostile_text_cannot_break_out_of_the_event():
    ev = cot.decode(ATAK_PLI, NOW)
    ev.callsign = 'A"<>&\'\x00\x1b]]></remarks></detail></event><event>'
    ev.remarks = "</remarks><event version='2.0'/>\x07\ud800ok"
    out = cot.encode(ev)
    back = cot.decode(out, NOW)
    assert back.callsign == 'A"<>&\']]></remarks></detail></event><event>'
    assert back.remarks == "</remarks><event version='2.0'/>ok"
    assert out.count(b"<event") == 1


def test_round_trip_keeps_the_modelled_fields_and_drops_the_rest():
    ev = cot.decode(ATAK_PLI, NOW)
    again = cot.decode(cot.encode(ev), NOW)
    assert again == ev
    assert b"precisionlocation" not in cot.encode(ev) and b"<uid " not in cot.encode(ev)


def test_onemind_positions_become_events_and_people_have_no_kind():
    t = datetime(2026, 11, 26, 15, 0, tzinfo=UTC)
    ev = cot.to_event(cot.Position("machine", "machine-m1", "machine m1", 40.7, -74.0, t, accuracy=3.0), box="home")
    assert (ev.uid, ev.type, ev.how, ev.callsign) == ("onemind-home-machine-machine-m1", "a-f-G-E", "m-g", "machine m1")
    assert ev.stale - ev.start == timedelta(minutes=2) and ev.ce == 3.0 and ev.hae == cot.UNKNOWN
    assert cot.to_event(cot.Position("hub", "home", "HOME", 40.7, -74.0, t), box="home").type == "a-f-G-I"
    assert cot.to_event(cot.Position("camera", "c1", "", 40.7, -74.0, t), box="home").type == "a-f-G-E-S"
    for kind in ("person", "marker", "child"):
        with pytest.raises(cot.CotError) as e:
            cot.to_event(cot.Position(kind, "x", "x", 40.7, -74.0, t), box="home")
        assert e.value.reason == "not_shareable"
    with pytest.raises(cot.CotError, match="0,0"):
        cot.to_event(cot.Position("machine", "m1", "m1", 0, 0, t), box="home")


def test_inbound_echoes_stale_events_and_missing_fixes_never_reach_the_map():
    t = NOW - timedelta(seconds=10)
    own = cot.to_event(cot.Position("machine", "m1", "m1", 40.7, -74.0, t), box="home")
    with pytest.raises(cot.CotError, match="echo"):
        cot.from_event(own, NOW)
    with pytest.raises(cot.CotError, match="stale"):
        cot.from_event(cot.decode(ATAK_PLI), NOW + timedelta(hours=1))
    with pytest.raises(cot.CotError, match="0,0"):
        cot.from_event(cot.decode(PING), NOW)


def test_the_stream_framer_splits_on_end_of_event_and_drops_floods():
    f = cot.Framer()
    stream = ATAK_PLI + b"\n" + ITAK_PLI
    out = []
    for i in range(0, len(stream), 37):
        out += f.feed(stream[i:i + 37])
    assert [cot.decode(m, NOW).uid for m in out] == ["ANDROID-589520ccfcd20f01", "E1B3C5D7-0000-4000-8000-00000000ABCD"]
    assert f.feed(b"<event " + b"a" * (cot.MAX_EVENT_BYTES + 1)) == [] and f.oversize == 1
    assert [cot.decode(m, NOW).uid for m in f.feed(PING)] == ["takPing"]  # it picks up again after a flood


def test_an_inbound_marker_is_a_valid_datapoint_on_a_tak_asset_subject():
    m = cot.from_event(cot.decode(ATAK_PLI, NOW), NOW)
    subject = f"onemind.asset.tak.{asset_id(m.uid)}.position"
    dp = marker_datapoint(m, subject)
    reg = subjects.load()
    assert reg.check(subject, "gateway").ok
    assert reg.envelope_problems("onemind.datapoint/v1", dp) == []
    assert dp["position"] == {"lat": 38.8977, "lon": -77.0365, "alt_m": 23.4, "accuracy_m": 4.9, "heading_deg": 92.5}
    assert dp["value"]["callsign"] == "HAWK" and dp["source"] == {"kind": "gateway", "id": "tak"}
    odd = asset_id("GeoChat.ANDROID-1.All Chat Rooms")
    assert reg.check(f"onemind.asset.tak.{odd}.position", "gateway").ok and odd == asset_id("GeoChat.ANDROID-1.All Chat Rooms")

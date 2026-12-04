# SPDX-License-Identifier: Apache-2.0
"""Move to OneMind (movein/): real-format exports, honest numbers, the backup cut and the clean-up lock."""

from dataclasses import replace
from datetime import datetime, timezone

from conftest import ADULT, AGENT, GUEST, OWNER
from onemind_core.movein.parsers import read_icalendar, read_vcards
from test_backups import bk, notes_app  # noqa: F401 - pytest fixtures

# An Android (vCard 2.1, quoted-printable), an iCloud (3.0, folded, grouped) and a 4.0 card, plus one
# with nothing to call it by. Written the way those exports write them.
VCF = (
    "BEGIN:VCARD\r\nVERSION:2.1\r\nN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:Mu=C3=B1oz;Jos=C3=A9;;;\r\n"
    "FN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:Jos=C3=A9 Mu=C3=B1oz\r\nTEL;CELL:+1 555 0100\r\n"
    "TEL;HOME:+1 555 0101\r\nPHOTO;ENCODING=BASE64;JPEG:/9j/4AAQSkZJRgABAQ\r\n AAAQABAAD\r\n\r\nEND:VCARD\r\n"
    "BEGIN:VCARD\r\nVERSION:3.0\r\nPRODID:-//Apple Inc.//iPhone OS 18.0//EN\r\nN:Lee;Ana;;;\r\nFN:Ana Lee\r\n"
    "ORG:Field Crew;\r\nitem1.EMAIL;type=INTERNET;type=pref:ana@example\r\n"
    "item2.ADR;type=HOME;type=pref:;;1 Long Road\\, Unit 2;Springfield;IL;62701;United States\r\n"
    "NOTE:Met at the trail\\nbring maps\r\nUID:ana-lee-0001\r\nEND:VCARD\r\n"
    "BEGIN:VCARD\r\nVERSION:4.0\r\nFN:Sam Ortiz\r\nTEL;VALUE=uri;TYPE=cell:tel:+1-555-0102\r\nEMAIL:sam@exa\r\n"
    " mple\r\nEND:VCARD\r\n"
    "BEGIN:VCARD\r\nVERSION:3.0\r\nNOTE:only a note\r\nEND:VCARD\r\n"
)

ICS = (
    "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Google Inc//Google Calendar 70.9054//EN\r\n"
    "BEGIN:VEVENT\r\nUID:utc-1@google\r\nDTSTART:20261203T150000Z\r\nDTEND:20261203T160000Z\r\n"
    "SUMMARY:Seed order call\r\nLOCATION:Barn\r\nBEGIN:VALARM\r\nACTION:DISPLAY\r\nTRIGGER:-PT10M\r\n"
    "END:VALARM\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:zone-2@icloud\r\nDTSTART;TZID=America/New_York:20261204T090000\r\n"
    "DURATION:PT1H30M\r\nSUMMARY:Weekly check\r\nRRULE:FREQ=WEEKLY;BYDAY=FR\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:allday-3@google\r\nDTSTART;VALUE=DATE:20261225\r\nSUMMARY:Holiday\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:float-4@example\r\nDTSTART:20261205T080000\r\nDTEND:20261205T090000\r\n"
    "SUMMARY:Floating\r\nEND:VEVENT\r\n"
    "BEGIN:VEVENT\r\nUID:win-5@outlook\r\nDTSTART;TZID=Eastern Standard Time:20261206T080000\r\n"
    "DTEND;TZID=Eastern Standard Time:20261206T090000\r\nSUMMARY:From Outlook\r\nEND:VEVENT\r\n"
    "END:VCALENDAR\r\n"
)


def start(client, headers=OWNER):
    r = client.post("/v1/move/jobs", headers=headers)
    assert r.status_code in (200, 201), r.text
    return r.json()


def photos_off(client):
    """The owner has switched Photos off (it is on by default, #1317): the phone path must say so."""
    photos = client.app.state.move_in.photos
    photos.settings = replace(photos.settings, enabled=False)


def kind(job, name):
    return next(k for k in job["kinds"] if k["kind"] == name)


def test_vcard_reader_keeps_every_card_and_says_why_one_cannot_come():
    cards = read_vcards(VCF)
    assert [c.label for c in cards] == ["José Muñoz", "Ana Lee", "Sam Ortiz", "Unnamed contact"]
    jose, ana, sam, nobody = cards
    assert jose.fields["phone"] == "+1 555 0100" and "Phone: +1 555 0101" in jose.fields["notes"]
    assert jose.note and "did not come over" in jose.note and "9j" not in jose.fields["notes"]
    assert ana.source_id == "ana-lee-0001" and ana.fields["email"] == "ana@example"
    assert ana.fields["address"] == "1 Long Road, Unit 2, Springfield, IL, 62701, United States"
    assert ana.fields["notes"].startswith("Met at the trail\nbring maps") and "Organization: Field Crew" in ana.fields["notes"]
    assert sam.fields["email"] == "sam@example" and sam.fields["phone"] == "tel:+1-555-0102"
    assert nobody.problem and nobody.problem.startswith("This card has no name")
    assert read_vcards(VCF)[0].source_id == jose.source_id  # no UID: the same card keys the same way


def test_icalendar_reader_never_guesses_a_time_zone():
    events = {e.source_id: e for e in read_icalendar(ICS)}
    assert events["utc-1@google"].fields["starts_at"] == datetime(2026, 12, 3, 15, tzinfo=timezone.utc)
    assert "Location: Barn" in events["utc-1@google"].fields["notes"]
    weekly = events["zone-2@icloud"]
    assert weekly.fields["starts_at"].utcoffset().total_seconds() == -5 * 3600
    assert (weekly.fields["ends_at"] - weekly.fields["starts_at"]).seconds == 5400 and "repeats" in weekly.note
    assert events["allday-3@google"].problem == "An all-day event needs your device's time zone"
    assert events["float-4@example"].problem == "The time has no time zone"
    assert "is not known" in events["win-5@outlook"].problem
    with_zone = {e.source_id: e for e in read_icalendar(ICS, "America/Chicago")}
    holiday = with_zone["allday-3@google"]
    assert holiday.problem is None and str(holiday.fields["starts_at"].tzinfo) == "America/Chicago"
    assert (holiday.fields["ends_at"] - holiday.fields["starts_at"]).days == 1
    assert with_zone["float-4@example"].fields["starts_at"].utcoffset().total_seconds() == -6 * 3600


def test_kinds_are_honest_and_move_is_for_people_with_a_home(client):
    kinds = {k["kind"]: {p["path"]: p for p in k["paths"]} for k in client.get("/v1/move/kinds", headers=OWNER).json()}
    assert kinds["contacts"]["phone"]["state"] == "ready" and kinds["calendar"]["file"]["state"] == "ready"
    assert kinds["photos"]["phone"] == {"path": "phone", "state": "ready", "reason": None}  # on by default
    photos_off(client)
    kinds = {k["kind"]: {p["path"]: p for p in k["paths"]} for k in client.get("/v1/move/kinds", headers=OWNER).json()}
    assert kinds["photos"]["phone"] == {"path": "phone", "state": "unavailable", "reason": "Photos is not turned on on this box"}
    assert kinds["calendar"]["connector"]["state"] == "unavailable"
    assert kinds["passwords"]["file"]["state"] == "ready" and kinds["notes"]["file"]["state"] == "coming"
    for headers in (GUEST, AGENT):
        assert client.get("/v1/move/kinds", headers=headers).status_code == 403
        assert client.post("/v1/move/jobs", headers=headers).status_code == 403
    assert client.get("/v1/move/kinds").status_code == 401


def test_each_person_has_one_move_and_cannot_see_another(client):
    r = client.post("/v1/move/jobs", headers=OWNER)
    assert r.status_code == 201 and r.json()["kinds"] == [] and r.json()["banner"] is None
    again = client.post("/v1/move/jobs", headers=OWNER)
    assert again.status_code == 200 and again.json()["id"] == r.json()["id"]
    adults = start(client, ADULT)
    assert adults["id"] != r.json()["id"]
    assert client.get(f"/v1/move/jobs/{adults['id']}", headers=OWNER).status_code == 404
    assert [j["id"] for j in client.get("/v1/move/jobs", headers=ADULT).json()] == [adults["id"]]


def test_export_file_import_counts_only_what_was_read_back_and_never_copies_twice(client):
    job = start(client)
    r = client.post(f"/v1/move/jobs/{job['id']}/files", headers=OWNER,
                    json={"kind": "contacts", "file_name": "contacts.vcf", "text": VCF})
    assert r.status_code == 200, r.text
    c = kind(r.json(), "contacts")
    assert (c["path"], c["found"], c["verified"], c["failed"], c["in_verified_backup"]) == ("file", 4, 3, 1, 0)
    reasons = {p["label"]: p for p in c["problems"]}
    assert reasons["Unnamed contact"]["problem"].startswith("This card has no name")
    assert "did not come over" in reasons["José Muñoz"]["note"]
    assert c["cleanup"]["locked"] and c["cleanup"]["reason"] == "4 of 4 are not in a verified backup yet."
    svc = client.app.state.move_in
    svc.s = replace(svc.s, records_unit="")  # a box whose backup copies no records folder says so
    plain = kind(client.get(f"/v1/move/jobs/{job['id']}", headers=OWNER).json(), "contacts")
    assert plain["cleanup"]["locked"] and "does not include" in plain["cleanup"]["reason"]
    listed = client.get("/v1/builtin-apps/contacts/records", headers=OWNER).json()
    assert sorted(x["title"] for x in listed) == ["Ana Lee", "José Muñoz", "Sam Ortiz"]
    again = client.post(f"/v1/move/jobs/{job['id']}/files", headers=OWNER, json={"kind": "contacts", "text": VCF})
    assert kind(again.json(), "contacts")["found"] == 4
    assert len(client.get("/v1/builtin-apps/contacts/records", headers=OWNER).json()) == 3
    # Nothing in the audit log carries what the file said.
    assert "Met at the trail" not in client.app.state.gateway.settings.audit_path.read_text()
    bad = client.post(f"/v1/move/jobs/{job['id']}/files", headers=OWNER, json={"kind": "contacts", "text": "hello"})
    assert bad.status_code == 422 and bad.json()["reason"] == "empty_file"


def test_calendar_file_uses_the_device_zone_and_lists_what_cannot_come(client):
    job = start(client)
    r = client.post(f"/v1/move/jobs/{job['id']}/files", headers=OWNER,
                    json={"kind": "calendar", "text": ICS, "time_zone": "America/New_York"})
    cal = kind(r.json(), "calendar")
    assert (cal["found"], cal["verified"], cal["failed"]) == (5, 4, 1)
    assert [p["problem"] for p in cal["problems"] if p["problem"]] == ["Time zone 'Eastern Standard Time' is not known"]
    titles = {x["title"] for x in client.get("/v1/builtin-apps/calendar/records", headers=OWNER).json()}
    assert titles == {"Seed order call", "Weekly check", "Holiday", "Floating"}


def test_phone_items_with_the_phones_own_count(client):
    job = start(client, ADULT)
    body = {"kind": "contacts", "found": 3, "contacts": [
        {"source_id": "android:1", "name": "Ana Lee", "phones": ["+1 555 0100", "+1 555 0109"], "emails": ["ana@example"]},
        {"source_id": "android:2", "name": "", "organization": "Feed store"},
    ]}
    r = client.post(f"/v1/move/jobs/{job['id']}/items", headers=ADULT, json=body)
    assert r.status_code == 200, r.text
    c = kind(r.json(), "contacts")
    assert (c["path"], c["found"], c["verified"], c["failed"]) == ("phone", 3, 1, 1)
    owner_sees = client.get("/v1/builtin-apps/contacts/records", headers=OWNER).json()
    assert all(x["title"] != "Ana Lee" for x in owner_sees)  # each person's records stay their own
    cal = client.post(f"/v1/move/jobs/{job['id']}/items", headers=ADULT, json={"kind": "calendar", "events": [
        {"source_id": "cal:9", "title": "Backwards", "starts_at": "2026-12-03T10:00:00Z", "ends_at": "2026-12-03T09:00:00Z"}]})
    assert kind(cal.json(), "calendar")["failed"] == 1
    photos_off(client)
    found = client.put(f"/v1/move/jobs/{job['id']}/found", headers=ADULT,
                       json={"kind": "photos", "path": "phone", "found": 10})
    assert found.status_code == 409 and found.json()["reason"] == "unavailable"


def test_a_copy_changed_on_the_box_is_not_counted_as_the_sources(client):
    job = start(client)
    one = {"kind": "contacts", "contacts": [{"source_id": "p:1", "name": "Ana Lee", "phones": ["+1 555 0100"]}]}
    first = client.post(f"/v1/move/jobs/{job['id']}/items", headers=OWNER, json=one).json()
    assert kind(first, "contacts")["verified"] == 1
    rec = client.get("/v1/builtin-apps/contacts/records", headers=OWNER).json()[0]
    edit = client.put(f"/v1/builtin-apps/contacts/records/{rec['id']}", headers=OWNER,
                      json={"kind": "contact", "title": "Ana L.", "body": rec["body"], "version": rec["version"]})
    assert edit.status_code == 200, edit.text
    moved = client.post(f"/v1/move/jobs/{job['id']}/items", headers=OWNER, json=one).json()
    c = kind(moved, "contacts")
    assert c["verified"] == 0 and c["failed"] == 1 and "differs from the source" in c["problems"][0]["problem"]


def test_only_a_verified_snapshot_taken_after_the_import_unlocks_clean_up(client, bk, clock):  # noqa: F811
    svc = client.app.state.move_in
    assert svc.s.records_unit == "system"  # the image's system unit copies /data/storage (firstboot)
    job = start(client)
    client.post(f"/v1/move/jobs/{job['id']}/files", headers=OWNER, json={"kind": "contacts", "text": VCF})
    view = lambda: kind(client.get(f"/v1/move/jobs/{job['id']}", headers=OWNER).json(), "contacts")  # noqa: E731
    assert view()["in_verified_backup"] == 0
    clock.advance(60)
    client.post("/v1/backups/runs", headers=OWNER, json={"approve": True})
    assert view()["in_verified_backup"] == 0  # backed up, not yet restore-checked
    r = client.post("/v1/backups/verify", headers=OWNER, json={})
    assert client.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER,
                       json={"plan_sha256": r.json()["plan_sha256"]}).status_code == 200
    c = view()
    assert c["verified"] == 3 and c["in_verified_backup"] == 3
    assert c["cleanup"]["locked"] and c["cleanup"]["reason"] == "1 of 4 are not in a verified backup yet."
    # A snapshot that is pruned no longer protects anything.
    snap = svc.repo.cut("system")
    assert snap is not None
    client.app.state.gateway.events.publish_event("backup", "snapshot.removed",
                                                  {"snapshot_ids": [s["id"] for s in bk.agent.snaps]})
    assert view()["in_verified_backup"] == 0
    # A verify for a snapshot no run recorded changes nothing.
    client.app.state.gateway.events.publish_event("backup", "verify.finished",
                                                  {"result": "pass", "passed": [{"unit": "system", "snapshot_id": "nope"}]})
    assert view()["in_verified_backup"] == 0


def test_clean_up_unlocks_only_when_all_are_safe_and_never_in_a_trial(client, bk, clock):  # noqa: F811
    svc = client.app.state.move_in
    job = start(client)
    good = {"kind": "contacts", "found": 1, "contacts": [{"source_id": "p:1", "name": "Ana Lee"}]}
    client.post(f"/v1/move/jobs/{job['id']}/items", headers=OWNER, json=good)
    clock.advance(60)
    client.post("/v1/backups/runs", headers=OWNER, json={"approve": True})
    r = client.post("/v1/backups/verify", headers=OWNER, json={})
    client.post(f"/v1/actions/{r.json()['id']}/approve", headers=OWNER, json={"plan_sha256": r.json()["plan_sha256"]})
    c = kind(client.get(f"/v1/move/jobs/{job['id']}", headers=OWNER).json(), "contacts")
    assert c["cleanup"]["locked"] is False and c["cleanup"]["safe_to_remove"] == 1
    assert "OneMind deletes nothing there" in c["cleanup"]["reason"]
    svc.s = replace(svc.s, trial_box=True)
    trial = client.get(f"/v1/move/jobs/{job['id']}", headers=OWNER).json()
    assert trial["trial"] and trial["banner"].startswith("Trial box")
    assert kind(trial, "contacts")["cleanup"]["locked"] and "trial box" in kind(trial, "contacts")["cleanup"]["reason"]
    # There is no route that deletes anything, anywhere.
    for method in ("delete", "patch"):
        assert getattr(client, method)(f"/v1/move/jobs/{job['id']}", headers=OWNER).status_code in (404, 405)

# SPDX-License-Identifier: Apache-2.0
"""Photos learns "in a backup" and "in a verified backup" from the backup service itself (PHOTOS.md §5).

No event is written by hand here. The gateway's own backup service does a run or a restore check, records it
and sends what it sends; only the agent (onemindd backup) is a stand-in. Tests that wrote the events
themselves kept passing while the two sides had stopped understanding each other.

`box` runs each rule with both ways the photo folder can be copied: inside the `system` unit, with the
settings the image's own first-boot code writes, and as a `photos` unit of its own.
Runs on SQLite, and on PostgreSQL with ONEMIND_TEST_DB_URL.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import OWNER
from onemind_core.app import create_app
from onemind_core.backups.settings import BackupsSettings
from onemind_core.photos import PhotosSettings
from onemind_core.sections import load_section
from test_photos import (Phone, add_place, back_up, backups_on, blob, photos_settings, places, remove_place,
                         restore_check)


class Box:
    """A gateway with its backups on, and one phone. `unit` is the backup unit that copies the photo folder."""

    def __init__(self, c: TestClient, clock, unit: str):
        self.c, self.clock, self.unit = c, clock, unit
        self.agent = backups_on(c, clock, *sorted({"system", "k3s", unit}))
        self.phone = Phone(c, OWNER)
        self.names: dict[str, str] = {}

    def store(self, name: str) -> None:
        key = self.phone.key(name)
        self.names[key] = name
        self.phone.upload(key, blob(len(self.names), 900), name=name)
        self.clock.advance(60)

    def back_up(self, place: str | None = None) -> dict:
        run = back_up(self.c, place)
        self.clock.advance(60)
        return run

    def check(self, **body) -> str:
        ended = restore_check(self.c, **body)
        self.clock.advance(60)
        return ended

    def levels(self) -> dict[str, str]:
        """{photo: level}, as the phone is told and as the library shows it, which must agree."""
        told = {self.names[i["client_key"]]: i["level"] for i in self.phone.levels()["items"]}
        shown = self.c.get("/v1/photos/library", headers=OWNER).json()["items"]
        assert told == {i["file_name"]: i["level"] for i in shown}
        cov = self.phone.coverage()
        assert cov["verified"] == sum(level == "in_verified_backup" for level in told.values())
        assert cov["backed_up"] == sum(level != "on_box" for level in told.values())
        return told


def image_settings(settings, tmp_path, monkeypatch, **env):
    """The Photos and Backups settings a box from the image has: written by its own first-boot code."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "os/rootfs/layers/onemind/usr/lib/onemind"))
    import onemind_firstboot as fb

    paths = fb.Paths(str(tmp_path / "box"))
    lines = fb.builtin_backup_env(paths).splitlines()
    env = {**dict(line.split("=", 1) for line in lines if not line.startswith("#")),
           "ONEMIND_DATA_DIR": paths.gateway, **env}
    return replace(settings, sections={**settings.sections, "photos": load_section(PhotosSettings, env),
                                       "backups": load_section(BackupsSettings, env)})


@pytest.fixture
def image_box(settings, clock, tmp_path, monkeypatch):
    with TestClient(create_app(image_settings(settings, tmp_path, monkeypatch), clock=clock)) as c:
        yield Box(c, clock, "system")


@pytest.fixture(params=["system", "photos"])
def box(request, settings, clock, tmp_path):
    if request.param == "system":
        yield request.getfixturevalue("image_box")
        return
    with TestClient(create_app(photos_settings(settings, tmp_path / "photos"), clock=clock)) as c:
        yield Box(c, clock, "photos")


# ---- a backup, then a passed restore check ------------------------------------------------------

def test_a_backup_and_then_a_passed_check_move_the_earlier_photos(box):
    box.store("early")
    assert box.levels() == {"early": "on_box"}
    assert box.back_up()["state"] == "succeeded"
    box.store("late")
    assert box.levels() == {"early": "in_backup", "late": "on_box"}
    assert box.check() == "succeeded"
    assert box.levels() == {"early": "in_verified_backup", "late": "on_box"}
    box.back_up()  # the next backup holds both, and the earlier check still counts for the earlier photo
    assert box.levels() == {"early": "in_verified_backup", "late": "in_backup"}
    box.check()
    assert box.levels() == {"early": "in_verified_backup", "late": "in_verified_backup"}


def test_a_photo_stored_while_the_backup_runs_stays_on_the_box(box):
    """The copy may have passed its folder already, so only what was stored before the run started counts."""
    box.store("before")

    def copying():
        box.clock.advance(5)
        box.store("during")

    box.agent.while_copying = copying
    assert box.back_up()["state"] == "succeeded"
    assert box.levels() == {"before": "in_backup", "during": "on_box"}
    box.check()
    assert box.levels() == {"before": "in_verified_backup", "during": "on_box"}


# ---- which unit holds the photo folder: what the run recorded, never a guess --------------------

@pytest.mark.parametrize("where", ["development", "another-disk"])
def test_a_photo_folder_no_unit_copies_stays_on_the_box(where, settings, clock, tmp_path, monkeypatch):
    """The `system` unit is copied and restores fine, but the folder is not in it: in development nothing
    says it is, and on a box the owner can move it (ONEMIND_PHOTOS_DIR) to where the agent does not look."""
    s = (photos_settings(settings, tmp_path / "photos") if where == "development" else
         image_settings(settings, tmp_path, monkeypatch, ONEMIND_PHOTOS_DIR=str(tmp_path / "disk-2" / "photos")))
    with TestClient(create_app(s, clock=clock)) as c:
        box = Box(c, clock, "system")
        box.store("a")
        assert box.back_up()["state"] == "succeeded"
        assert box.check() == "succeeded"
        assert box.levels() == {"a": "on_box"}


def test_a_run_that_could_not_record_its_folders_changes_nothing(image_box, monkeypatch):
    def full(*a, **k):
        raise OSError("No space left on device")

    image_box.store("a")
    with monkeypatch.context() as m:
        m.setattr("onemind_core.backups.service.write_export", full)
        run = image_box.back_up()
    assert run["state"] == "partial" and {"system", "k3s"} == {u["unit"] for u in run["units"] if u["state"] == "succeeded"}
    image_box.check()
    assert image_box.levels() == {"a": "on_box"}


# ---- a backup place that was removed ------------------------------------------------------------

def test_a_removed_place_stops_counting(box):
    """The owner removes the only place, for example to swap the disk. The box then says it has no backup place,
    and Photos must not call a photo safe. The new disk counts once a backup to it has run."""
    box.store("a")
    box.back_up()
    box.check()
    assert box.levels() == {"a": "in_verified_backup"}
    (only,) = places(box.c)
    remove_place(box.c, only["id"])
    assert box.levels() == {"a": "on_box"}  # levels() also compares the phone's coverage: 0 and 0
    assert add_place(box.c, "New disk") != only["id"]
    assert box.levels() == {"a": "on_box"}
    box.back_up()
    assert box.levels() == {"a": "in_backup"}


@pytest.mark.parametrize("removed", ["first", "second"])
def test_with_two_places_exactly_what_the_other_one_holds_still_counts(box, removed):
    (first,) = [d["id"] for d in places(box.c)]
    second = add_place(box.c, "Second disk")
    box.store("early")
    assert box.back_up(first)["destination_id"] == first
    box.check()
    box.store("late")
    assert box.back_up(second)["destination_id"] == second  # holds both photos, not checked yet
    assert box.levels() == {"early": "in_verified_backup", "late": "in_backup"}
    if removed == "first":
        remove_place(box.c, first)
        assert box.levels() == {"early": "in_backup", "late": "in_backup"}
        box.check()
        assert box.levels() == {"early": "in_verified_backup", "late": "in_verified_backup"}
    else:
        remove_place(box.c, second)
        assert box.levels() == {"early": "in_verified_backup", "late": "on_box"}


@pytest.mark.parametrize("other", [False, True], ids=["only-place", "two-places"])
def test_a_place_removed_while_its_backup_runs_counts_for_nothing(box, other):
    """The removal is announced before the run is recorded, so hearing about it is not enough."""
    (first,) = [d["id"] for d in places(box.c)]
    box.store("early")
    if other:
        box.back_up(add_place(box.c, "Second disk"))
    box.store("late")
    box.agent.while_copying = lambda: remove_place(box.c, first)
    run = box.back_up(first)
    assert (run["state"], run["destination_id"]) == ("succeeded", first)
    assert box.levels() == {"early": "in_backup" if other else "on_box", "late": "on_box"}
    box.check()  # reads back the removed place's snapshot, the newest one the stand-in knows
    assert box.levels() == {"early": "in_backup" if other else "on_box", "late": "on_box"}


# ---- what must change nothing -------------------------------------------------------------------

def test_a_failed_run_changes_nothing(box):
    box.store("a")
    box.agent.run_state = "failed"  # as a whole, whatever its units say
    assert box.back_up()["state"] == "failed"
    assert box.levels() == {"a": "on_box"}
    box.agent.fail["backup.run"] = "the backup disk is gone"
    assert box.back_up()["state"] == "failed"
    assert box.levels() == {"a": "on_box"}


def test_a_copy_that_missed_files_changes_nothing(box):
    """The agent keeps such a snapshot and names it, but its unit failed: some files are not in it. That the
    rest reads back in a check does not make it whole."""
    box.store("a")
    box.agent.incomplete = {box.unit}
    run = box.back_up()
    assert run["state"] == "partial"
    assert [u["state"] for u in run["units"] if u["unit"] == box.unit and u["snapshot_id"]] == ["failed"]
    assert box.levels() == {"a": "on_box"}
    assert box.check() == "succeeded"
    assert box.levels() == {"a": "on_box"}


def test_a_failed_check_changes_nothing(box):
    box.store("a")
    box.back_up()
    box.agent.unrestorable = {box.unit}
    assert box.check() == "failed"
    assert box.levels() == {"a": "in_backup"}
    box.agent.unrestorable = set()
    box.agent.fail["backup.verify"] = "the backup disk is gone"
    assert box.check() == "failed"
    assert box.levels() == {"a": "in_backup"}
    del box.agent.fail["backup.verify"]
    assert box.check(mode="check") == "succeeded"  # reads the repository; restores no snapshot
    assert box.levels() == {"a": "in_backup"}


def test_only_the_unit_that_holds_the_photos_counts(box):
    box.store("a")
    box.agent.incomplete = {"k3s"}
    assert box.back_up()["state"] == "partial"  # another unit failed; the one with the photos is whole
    assert box.levels() == {"a": "in_backup"}
    assert box.check(units=["k3s"]) == "succeeded"
    assert box.levels() == {"a": "in_backup"}
    box.agent.unrestorable = {"k3s"}
    assert box.check() == "failed"  # as a whole, but the snapshot with the photos was read back
    assert box.levels() == {"a": "in_verified_backup"}


def test_a_snapshot_photos_never_saw_changes_nothing(box):
    """A newer snapshot that no run of this gateway made, for example after its database was put back."""
    box.store("a")
    box.back_up()
    box.agent.snaps.append({**box.agent.snaps[-1], "unit": box.unit, "id": "e" * 64, "run_id": "bkr_elsewhere"})
    assert box.check() == "succeeded"
    assert box.levels() == {"a": "in_backup"}

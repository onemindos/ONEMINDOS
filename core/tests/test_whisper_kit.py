# SPDX-License-Identifier: Apache-2.0
"""Whisper worker kit (I14): pins agree everywhere, a bad model hash stops the worker, the first-boot check works."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import httpx
import pytest
import yaml

from onemind_core.builtin_apps.recorder.check import check, main

ROOT = Path(__file__).resolve().parents[2]
LOCK = yaml.safe_load((ROOT / "os" / "versions.lock.yaml").read_text())["whisper"]
COMPOSE = yaml.safe_load((ROOT / "deploy" / "recorder" / "compose.yaml").read_text())
FIXTURE = ROOT / "deploy" / "recorder" / "fixtures" / "jfk.wav"
FILES = {**{m["file"]: m for m in LOCK["models"].values()}, LOCK["vad"]["file"]: LOCK["vad"]}


def test_lock_compose_and_sha_list_agree():
    whisper = COMPOSE["services"]["whisper"]
    assert whisper["image"] == f"{LOCK['image']}@{LOCK['digest']}"
    listed = dict(line.split("  ")[::-1] for line in (ROOT / "deploy" / "recorder" / "models.sha256").read_text().splitlines())
    assert listed == {name: m["sha256"] for name, m in FILES.items()}
    assert all(re.fullmatch(r"[0-9a-f]{64}", m["sha256"]) and m["size"] > 0 for m in FILES.values())
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", LOCK["digest"]) and LOCK["version"] == "v1.9.6"
    assert set(LOCK["models"]) == {"base.en", "small-q5_1", "large-v3-turbo-q5_0"}


def test_worker_has_no_egress_and_read_only_models():
    whisper = COMPOSE["services"]["whisper"]
    assert whisper["networks"] == ["local"] and COMPOSE["networks"]["local"] == {"internal": True}
    assert whisper["read_only"] is True and whisper["cap_drop"] == ["ALL"] and "ports" not in whisper
    assert all(v["read_only"] is True for v in whisper["volumes"])
    assert COMPOSE["services"]["proxy"]["ports"] == ["127.0.0.1:8094:8080"]


def run_worker(tmp_path, model, *, tamper=None, omit=None, extra=None):
    """Run the compose start script with its two paths moved to tmp_path and a fake whisper-server."""
    models, etc, bin_ = tmp_path / "models", tmp_path / "etc", tmp_path / "bin"
    for d in (models, etc, bin_):
        d.mkdir()
    for name in (f"ggml-{model}.bin", LOCK["vad"]["file"]):
        (models / name).write_bytes(b"model bytes " + name.encode())
    listed = []
    for name in sorted(FILES):
        data = (models / name).read_bytes() if (models / name).exists() else b""
        listed.append(f"{hashlib.sha256(data).hexdigest()}  {name}")
    (etc / "models.sha256").write_text("\n".join(listed) + "\n")
    if omit:
        (models / omit).unlink()
    if tamper:
        (models / tamper).write_bytes(b"tampered")
    (bin_ / "whisper-server").write_text('#!/bin/sh\necho "STARTED $@"\n')
    (bin_ / "whisper-server").chmod(0o755)
    script = COMPOSE["services"]["whisper"]["command"][0].replace("$$", "$")
    script = script.replace("cd /models", f"cd {models}").replace("/etc/whisper/", f"{etc}/").replace(" /models/", f" {models}/").replace('"/models/', f'"{models}/')
    env = {"PATH": f"{bin_}:/usr/bin:/bin:/sbin", "WHISPER_MODEL": model, **(extra or {})}
    return subprocess.run(["/bin/sh", "-ec", script], env=env, capture_output=True, text=True)


@pytest.mark.skipif(shutil.which("sha256sum") is None, reason="needs sha256sum")
@pytest.mark.parametrize("model,lang", [("base.en", "en"), ("small-q5_1", "auto"), ("large-v3-turbo-q5_0", "auto")])
def test_each_model_starts_when_its_hash_matches(tmp_path, model, lang):
    r = run_worker(tmp_path, model)
    assert r.returncode == 0, r.stderr
    assert f"--language {lang}" in r.stdout and f"ggml-{model}.bin" in r.stdout and "--vad" in r.stdout and "0.0.0.0" in r.stdout


@pytest.mark.skipif(shutil.which("sha256sum") is None, reason="needs sha256sum")
@pytest.mark.parametrize("model", ["base.en", "small-q5_1", "large-v3-turbo-q5_0"])
def test_a_wrong_model_or_vad_hash_stops_the_worker(tmp_path, model):
    for bad in (f"ggml-{model}.bin", LOCK["vad"]["file"]):
        sub = tmp_path / bad
        sub.mkdir()
        r = run_worker(sub, model, tamper=bad)
        assert r.returncode != 0 and "STARTED" not in r.stdout and "FAILED" in r.stderr + r.stdout


@pytest.mark.skipif(shutil.which("sha256sum") is None, reason="needs sha256sum")
def test_unknown_model_and_missing_file_refuse(tmp_path):
    r = run_worker(tmp_path, "tiny")
    assert r.returncode == 64 and "unknown whisper model" in r.stderr and "STARTED" not in r.stdout
    for name in (f"ggml-small-q5_1.bin", LOCK["vad"]["file"]):
        sub = tmp_path / name
        sub.mkdir()
        r = run_worker(sub, "small-q5_1", omit=name)
        assert r.returncode != 0 and "STARTED" not in r.stdout                  # a missing file is as bad as a wrong one


def transport(text):
    def handle(request):
        body = request.read()
        assert request.url.path == "/inference" and b"RIFF" in body              # the fixture WAV went out as multipart audio
        return httpx.Response(200, json={"text": text})
    return httpx.MockTransport(handle)


def test_fixture_is_the_pinned_public_domain_sample():
    assert hashlib.sha256(FIXTURE.read_bytes()).hexdigest() == "59dfb9a4acb36fe2a2affc14bacbee2920ff435cb13cc314a08c13f66ba7860e"


def test_first_boot_check_passes_on_the_right_words_and_fails_on_wrong_ones():
    said = " And so, my fellow Americans: ask not what your country can do for you."
    assert check("http://127.0.0.1:8094", FIXTURE, ["Ask not what your country can do for you"], transport(said)) == said.strip()
    with pytest.raises(AssertionError, match="does not contain"):
        check("http://127.0.0.1:8094", FIXTURE, ["restart nextcloud now"], transport(said))
    with pytest.raises(ValueError):
        check("http://example.com:8094", FIXTURE, ["x"], transport(said))


def test_first_boot_check_exit_codes(capsys):
    assert main(["--origin", "http://127.0.0.1:9", "--fixture", str(FIXTURE), "--expect", "anything"]) == 1   # nothing listens
    assert "check failed" in capsys.readouterr().err

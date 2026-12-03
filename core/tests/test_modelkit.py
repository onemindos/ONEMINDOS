# SPDX-License-Identifier: Apache-2.0
"""Offline model kit (I11): the manifest, hash refusal, local-only loading and Legacy's context settings."""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import httpx
import pytest
import yaml

from onemind_core.legacy.model import LegacySettings, Ollama
from onemind_core.legacy.modelkit import OPEN_LICENCES, KitError, check_url, install, load_manifest, main, verify

MANIFEST = Path(__file__).resolve().parents[2] / "apps" / "ollama" / "models" / "models.yaml"


def make_kit(tmp_path, *, tamper=False, spdx="Apache-2.0"):
    files = {"a.gguf": b"alpha" * 10, "b.gguf": b"beta" * 10, "e.gguf": b"embed" * 10}
    models = []
    for (name, data), (mid, role) in zip(files.items(), [("one", "legacy-default"), ("two", "legacy-fallback"), ("emb", "embed")]):
        models.append({"id": mid, "role": role, "tag": f"onemind/{mid}", "file": name, "size": len(data), "spdx": spdx,
                       "sha256": hashlib.sha256(data).hexdigest(), "card_url": "https://example.test/card", "parameters": {}})
        (tmp_path / name).write_bytes(data + (b"x" if tamper and name == "b.gguf" else b""))
    (tmp_path / "t.tmpl").write_text("TEMPLATE")
    path = tmp_path / "models.yaml"
    path.write_text(yaml.safe_dump({"format": "onemind.model-kit/v1", "template_file": "t.tmpl", "models": models}))
    return path


def test_shipped_manifest_is_valid_and_open_licensed():
    kit = load_manifest(MANIFEST)
    assert {m.role for m in kit.models} == {"legacy-default", "legacy-fallback", "embed"}
    assert all(m.spdx in OPEN_LICENCES for m in kit.models)
    assert "legacy-qwen3-4b" in {m.id for m in kit.models} and kit.template and "<tool_call>" in kit.template
    assert all(m.parameters.get("num_ctx", 8192) == 8192 for m in kit.models)


def test_licence_must_be_on_the_open_list(tmp_path):
    with pytest.raises(KitError, match="open list"):
        load_manifest(make_kit(tmp_path, spdx="LicenseRef-Proprietary"))


def test_hash_mismatch_refuses_before_ollama_is_touched(tmp_path):
    path = make_kit(tmp_path, tamper=True)
    calls = []
    transport = httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(200, json={}))
    with pytest.raises(KitError, match="b.gguf"):
        install(load_manifest(path), tmp_path, "http://127.0.0.1:11434", transport)
    assert calls == []
    assert main(["--models-dir", str(tmp_path)]) == 1


def test_same_size_wrong_content_is_a_hash_mismatch(tmp_path):
    kit = load_manifest(make_kit(tmp_path))
    (tmp_path / "a.gguf").write_bytes(b"Alpha" * 10)
    with pytest.raises(KitError, match="sha256 mismatch"):
        verify(kit.models[0], tmp_path)


def test_install_uploads_blobs_then_creates_from_files(tmp_path):
    kit = load_manifest(make_kit(tmp_path))
    seen = []

    def handle(request):
        seen.append((request.url.path, request.read() if request.url.path == "/api/create" else b""))
        return httpx.Response(200, json={"status": "success"})

    made = install(kit, tmp_path, "http://127.0.0.1:11434", httpx.MockTransport(handle))
    assert made == ["onemind/one", "onemind/two", "onemind/emb"]
    expected = []
    for m in kit.models:
        expected += ["/api/blobs/sha256:" + m.sha256, "/api/create"]
    assert [p for p, _ in seen] == expected
    first = json.loads(seen[1][1])
    assert first["files"] == {"a.gguf": "sha256:" + kit.models[0].sha256} and first["template"] == "TEMPLATE"
    assert "template" not in json.loads(seen[5][1])        # the embedding model has no chat template


@pytest.mark.parametrize("url", ["http://example.com:11434", "https://127.0.0.1:11434", "http://10.0.0.5:11434", "http://127.0.0.1:11434/x"])
def test_kit_loads_only_into_a_local_ollama(url):
    with pytest.raises(KitError, match="local"):
        check_url(url)
    assert check_url("http://ollama.app-ollama.svc.cluster.local:11434/") == "http://ollama.app-ollama.svc.cluster.local:11434"


def test_adapter_sends_num_ctx_keep_alive_and_threads(monkeypatch):
    bodies = []

    def handle(request):
        bodies.append(json.loads(request.read()))
        return httpx.Response(200, content=b'{"message":{"role":"assistant","content":"hi"},"done":true}\n')

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handle), **kw))

    async def run():
        settings = LegacySettings(model="onemind/legacy-qwen3-4b", num_thread=4)
        return [m async for m in Ollama(settings).stream([{"role": "user", "content": "x"}], [])]

    assert asyncio.run(run())[0]["content"] == "hi"
    [body] = bodies
    assert body["options"] == {"num_predict": 512, "num_ctx": 8192, "num_thread": 4} and body["keep_alive"] == "5m"


def test_legacy_settings_defaults_and_bounds():
    LegacySettings().validate()
    assert (LegacySettings().num_ctx, LegacySettings().keep_alive, LegacySettings().num_thread) == (8192, "5m", None)
    for bad in ({"num_ctx": 10}, {"keep_alive": "forever"}, {"num_thread": 0}):
        with pytest.raises(ValueError):
            LegacySettings(**bad).validate()

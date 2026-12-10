"""Idle memory guards (#2313): models and route field validators built on first use, no pydantic.v1.

perf-smoke measures the gateway's idle memory on main against test/perf/budget.json (150 MiB). These
tests keep the savings from coming undone in an ordinary PR, without the perf VM.
"""

import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, TypeAdapter

from onemind_core import lazyfields
from onemind_core.app import create_app

CORE = Path(__file__).resolve().parents[1]


def _gateway_models() -> list[type[BaseModel]]:
    found: dict[int, type[BaseModel]] = {}
    stack = list(BaseModel.__subclasses__())
    while stack:
        cls = stack.pop()
        if id(cls) in found:
            continue
        found[id(cls)] = cls
        stack.extend(cls.__subclasses__())
    return [c for c in found.values() if c.__module__.startswith("onemind_core.")]


def test_create_app_installs_the_deferred_fields():
    assert lazyfields.installed()
    assert BaseModel.model_config.get("defer_build") is True  # onemind_core/__init__.py


def test_every_gateway_model_still_builds(settings, clock):
    """Models build on first use, so CI builds every one: a model pydantic cannot build fails here."""
    create_app(settings, clock=clock)  # imports every router module and its models
    models = _gateway_models()
    assert len(models) > 500
    for model in models:
        model.model_rebuild(force=True, raise_errors=True)
        assert model.__pydantic_complete__, model


def test_registering_routes_builds_no_validator(settings, clock):
    app = create_app(settings, clock=clock)
    adapters = [field._type_adapter for field in lazyfields.route_fields(app)]
    assert len(adapters) > 500, "the gateway should have hundreds of route fields"
    assert all(isinstance(a, lazyfields.DeferredTypeAdapter) for a in adapters)
    assert not any(a.built for a in adapters), "a route field validator was built at registration"


def test_every_route_field_still_builds(settings, clock):
    """Startup no longer builds the validators, so CI builds them all: a bad annotation fails here."""
    app = create_app(settings, clock=clock)
    assert lazyfields.build_all(app) > 500
    assert lazyfields.build_all(app) == 0  # all built now


@pytest.mark.filterwarnings("error::pydantic.warnings.UnsupportedFieldAttributeWarning")
def test_deferred_fields_validate_and_serialize_like_before():
    class Item(BaseModel):
        name: str
        count: int = 1

    app = FastAPI()

    @app.post("/items/{item_id}", response_model=Item)
    def put_item(item_id: int, item: Item, q: int = 0) -> Item:
        return Item(name=f"{item.name}-{item_id}-{q}", count=item.count)

    route = next(r for r in app.routes if getattr(r, "path", "") == "/items/{item_id}")
    assert not route.response_field._type_adapter.built
    client = TestClient(app)
    ok = client.post("/items/7?q=2", json={"name": "a", "count": "3"})
    assert ok.status_code == 200 and ok.json() == {"name": "a-7-2", "count": 3}
    bad = client.post("/items/x?q=y", json={"count": "z"})
    assert bad.status_code == 422
    assert {tuple(e["loc"]) for e in bad.json()["detail"]} == {
        ("path", "item_id"), ("query", "q"), ("body", "name"), ("body", "count"),
    }
    assert isinstance(route.response_field._type_adapter, TypeAdapter)  # built on first use, then kept
    schema = app.openapi()["components"]["schemas"]["Item"]
    assert schema["required"] == ["name"] and set(schema["properties"]) == {"name", "count"}


def test_concurrent_first_use_builds_one_adapter():
    class Item(BaseModel):
        name: str

    app = FastAPI()

    @app.post("/one")
    def one(item: Item) -> Item:
        return item

    field = next(r for r in app.routes if getattr(r, "path", "") == "/one").body_field
    deferred = field._type_adapter
    seen = []
    threads = [threading.Thread(target=lambda: seen.append(deferred.build())) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len({id(a) for a in seen}) == 1
    assert field._type_adapter is seen[0]  # FastAPI's field now holds the real adapter


def test_pydantic_v1_models_are_still_refused():
    """The pydantic.v1 shortcut answers only while pydantic.v1 is not imported; then FastAPI's check runs."""
    import warnings

    from fastapi.exceptions import FastAPIError

    lazyfields.install_v1_guard()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from pydantic import v1

    class Old(v1.BaseModel):
        name: str

    app = FastAPI()
    with pytest.raises(FastAPIError, match="pydantic.v1"):

        @app.get("/old", response_model=Old)
        def old():  # pragma: no cover - never registered
            return {}


def test_gateway_startup_stays_lean(tmp_path):
    """A fresh interpreter builds the whole gateway app: it must not load the legacy pydantic.v1
    package, and must leave almost every model unbuilt (#2313; about 970 models, a few used at startup)."""
    fixtures = CORE / "tests" / "fixtures"
    env = {
        **os.environ,
        "ONEMIND_TOKENS_FILE": str(CORE / "examples" / "tokens.example.yaml"),
        "ONEMIND_DATA_DIR": str(tmp_path),
        "ONEMIND_DB_URL": f"sqlite:///{tmp_path / 'onemind.db'}",
        "ONEMIND_AUDIT_PATH": str(tmp_path / "audit.jsonl"),
        "ONEMIND_APPS_DIR": str(fixtures / "apps"),
        "ONEMIND_DASHBOARD_DIST": str(fixtures / "dist"),
        "ONEMIND_EXECUTOR": "noop",
    }
    env.pop("ONEMIND_TEST_DB_URL", None)
    code = (
        "import json, sys\n"
        "from onemind_core.app import create_app\n"
        "app = create_app()\n"
        "from pydantic import BaseModel\n"
        "from pydantic._internal._mock_val_ser import MockValSer\n"
        "seen, stack = set(), list(BaseModel.__subclasses__())\n"
        "while stack:\n"
        "    c = stack.pop()\n"
        "    if c not in seen: seen.add(c); stack.extend(c.__subclasses__())\n"
        "ours = [c for c in seen if c.__module__.startswith('onemind_core.')]\n"
        "built = [c for c in ours if not isinstance(c.__dict__.get('__pydantic_validator__'), MockValSer)]\n"
        "print(json.dumps({'v1': 'pydantic.v1' in sys.modules, 'routes': len(app.routes),\n"
        "                  'models': len(ours), 'built': len(built)}))\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120, check=True,
    )
    result = json.loads(out.stdout.strip().splitlines()[-1])
    assert result["routes"] > 500
    assert result["v1"] is False
    assert result["models"] > 500
    assert result["built"] <= result["models"] // 10, result

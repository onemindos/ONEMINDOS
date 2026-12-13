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


# --- Upgrade guard: the FastAPI and pydantic hook points this relies on ----------------------------
# If a FastAPI, Starlette or pydantic upgrade moves any of these, the savings would silently vanish
# (install() returns False) or a deferred build could misbehave. These fail loudly instead.


def test_fastapi_hook_points_still_exist():
    import inspect

    from fastapi import encoders
    from fastapi._compat import shared, v2

    # ModelField is a dataclass whose __post_init__ builds `_type_adapter` with pydantic's TypeAdapter,
    # and every validate/serialize goes through that attribute.
    assert lazyfields._original_post_init is not None
    source = inspect.getsource(lazyfields._original_post_init)
    assert "self._type_adapter" in source and "TypeAdapter(" in source
    for method in ("validate", "serialize", "serialize_json"):
        assert "self._type_adapter." in inspect.getsource(getattr(v2.ModelField, method)), method
    assert v2.TypeAdapter is TypeAdapter
    # The pydantic.v1 checks FastAPI calls while registering routes and encoding responses.
    for module, name in ((shared, "is_pydantic_v1_model_class"), (shared, "is_pydantic_v1_model_instance"),
                         (encoders, "is_pydantic_v1_model_instance")):
        check = getattr(module, name)
        assert hasattr(check, "__wrapped__"), f"{module.__name__}.{name} is not guarded"
    assert "is_pydantic_v1_model_class(" in inspect.getsource(shared.annotation_is_pydantic_v1)
    assert lazyfields.install() is True and lazyfields.install_v1_guard() is True


def test_pydantic_hook_points_still_exist():
    # defer_build inherited from BaseModel's config, and a deferred TypeAdapter that can be finished.
    class Later(BaseModel):
        x: int

    assert Later.__pydantic_complete__ is False
    assert Later.model_validate({"x": "2"}).x == 2
    assert Later.__pydantic_complete__ is True
    adapter = TypeAdapter(Later)
    assert hasattr(adapter, "pydantic_complete") and callable(adapter.rebuild)


def test_an_included_router_serves_its_routes_lazily():
    """The gateway's shape: routes on an APIRouter, included in the app, all fields built on first use."""
    from fastapi import APIRouter, Depends, Header, Query
    from fastapi.routing import APIRoute

    class Note(BaseModel):
        text: str
        tags: list[str] = []

    def caller(x_who: str = Header(...)) -> str:
        return x_who

    router = APIRouter(prefix="/notes")

    @router.post("/{note_id}", response_model=Note, status_code=201)
    def make(note_id: int, note: Note, who: str = Depends(caller), limit: int = Query(5, le=10)) -> Note:
        return Note(text=f"{who}:{note_id}:{limit}:{note.text}", tags=note.tags)

    @router.get("", response_model=list[Note])
    def listing() -> list[Note]:
        return [Note(text="a"), Note(text="b", tags=["t"])]

    app = FastAPI()
    app.include_router(router)
    routes = [r for r in router.routes if isinstance(r, APIRoute)]
    fields = lazyfields.route_fields(app)
    assert len(routes) == 2 and len(fields) >= 6
    assert not any(f._type_adapter.built for f in fields if isinstance(f._type_adapter, lazyfields.DeferredTypeAdapter))
    client = TestClient(app)
    made = client.post("/notes/3?limit=7", json={"text": "hi", "tags": ["x"]}, headers={"x-who": "zeus"})
    assert made.status_code == 201 and made.json() == {"text": "zeus:3:7:hi", "tags": ["x"]}
    assert client.get("/notes").json() == [{"text": "a", "tags": []}, {"text": "b", "tags": ["t"]}]
    refused = client.post("/notes/3?limit=11", json={"text": "hi"})
    assert refused.status_code == 422
    assert {tuple(e["loc"]) for e in refused.json()["detail"]} == {("query", "limit"), ("header", "x-who")}
    spec = app.openapi()
    assert set(spec["paths"]) == {"/notes/{note_id}", "/notes"}
    assert spec["paths"]["/notes/{note_id}"]["post"]["parameters"][1]["schema"]["maximum"] == 10

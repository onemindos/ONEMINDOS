# SPDX-License-Identifier: Apache-2.0
"""Build FastAPI's per-field pydantic validators on first use, not at route registration (#2313).

FastAPI wraps every route parameter, request body and response model in a `ModelField`, and each
`ModelField` builds a `pydantic.TypeAdapter` straight away: a core schema plus a native validator
and serializer. The gateway has about 690 routes, so registering them built about 3,600 adapters,
about 14 MiB of private memory that stays for good, although an idle box only ever calls a handful
of routes (perf-smoke `idle_memory_mib.gateway`, budget 150 MiB in test/perf/budget.json).

`install()` makes `ModelField.__post_init__` store a `DeferredTypeAdapter` instead: a stand-in that
runs FastAPI's own `__post_init__` the first time anything asks it for something (`validate_python`,
`dump_json`, `core_schema`, ...), so the annotation wrapper and the adapter are built only then.
Requests, responses and the OpenAPI document are unchanged: they all go through the real adapter.
Only the moment it is built moves, so an annotation pydantic cannot handle would fail on the first
request instead of at startup; tests/test_lazyfields.py builds every route's adapters, which keeps
that failure in CI. The same idea for pydantic models is in onemind_core/__init__.py, and
`install_v1_guard()` (below) keeps FastAPI from importing the legacy pydantic.v1 package.
"""

from __future__ import annotations

import sys
import threading
import warnings
from typing import Any

from pydantic import TypeAdapter

__all__ = ["DeferredTypeAdapter", "build_all", "install", "install_v1_guard", "installed", "route_fields"]

_lock = threading.RLock()


class DeferredTypeAdapter:
    """Stands in for a FastAPI `ModelField`'s `TypeAdapter` until something first asks it for anything.

    The first attribute access runs FastAPI's own `ModelField.__post_init__` (the original), which
    builds the real adapter exactly as FastAPI always did (same annotation, metadata, config and
    warning filter) and stores it on the field; later calls go straight to the real adapter.
    """

    __slots__ = ("_adapter", "_field")

    def __init__(self, field: Any) -> None:
        self._field: Any = field
        self._adapter: Any = None

    def build(self) -> Any:
        adapter = self._adapter
        if adapter is not None:
            return adapter
        with _lock:
            if self._adapter is None:
                field = self._field
                with warnings.catch_warnings():
                    _quiet_field_metadata_warning()
                    _original_post_init(field)  # sets field._type_adapter to the real TypeAdapter
                    adapter = field._type_adapter
                    if not isinstance(adapter, TypeAdapter):  # pragma: no cover - FastAPI changed
                        raise RuntimeError("FastAPI's ModelField.__post_init__ did not build a TypeAdapter")
                    if not adapter.pydantic_complete:
                        # A model type defers its own build (onemind_core/__init__.py), and then so does
                        # its TypeAdapter. Finish it here, under FastAPI's warning filter, as pydantic's
                        # own deferred path would on first use (rebuild without raising).
                        adapter.rebuild(raise_errors=False)
                self._adapter = adapter
                self._field = None
            return self._adapter

    @property
    def built(self) -> bool:
        return self._adapter is not None

    def __getattr__(self, name: str) -> Any:
        # Only names not found on this class arrive here: everything of the real adapter. Dunder
        # probes (copy, pickle) and an unset slot never build it (and never recurse into build()).
        if name.startswith("__") or name in DeferredTypeAdapter.__slots__:
            raise AttributeError(name)
        return getattr(self.build(), name)


_original_post_init: Any = None


def _quiet_field_metadata_warning() -> None:
    """The filter FastAPI's ModelField.__post_init__ sets around its TypeAdapter (pydantic >= 2.12
    warns about field metadata a bare type ignores); a deferred build happens outside it otherwise."""
    try:
        from pydantic.warnings import UnsupportedFieldAttributeWarning
    except ImportError:  # pragma: no cover - pydantic < 2.12 has no such warning
        return
    warnings.simplefilter("ignore", category=UnsupportedFieldAttributeWarning)


def _deferred_post_init(self: Any) -> None:
    self._type_adapter = DeferredTypeAdapter(self)


def _model_field() -> Any:
    try:
        from fastapi._compat.v2 import ModelField
    except ImportError:  # pragma: no cover - a FastAPI without the pydantic-v2 field module
        return None
    return ModelField if callable(getattr(ModelField, "__post_init__", None)) else None


def install() -> bool:
    """Make FastAPI build field adapters lazily. Idempotent; False if this FastAPI has no such hook."""
    global _original_post_init
    model_field = _model_field()
    if model_field is None:
        return False  # pragma: no cover
    if model_field.__post_init__ is not _deferred_post_init:
        _original_post_init = model_field.__post_init__
        model_field.__post_init__ = _deferred_post_init
    return True


def installed() -> bool:
    model_field = _model_field()
    return model_field is not None and model_field.__post_init__ is _deferred_post_init


def route_fields(app: Any) -> list[Any]:
    """Every FastAPI `ModelField` of the app's routes: response, body, and each dependant's parameters.

    Walks included routers too: FastAPI >= 0.16x keeps an `include_router()` as one nested node whose
    original routes, and the per-include copies it builds from them, each carry their own fields.
    """
    fields: list[Any] = []
    seen: set[int] = set()

    def walk_dependant(dependant: Any) -> None:
        if dependant is None or id(dependant) in seen:
            return
        seen.add(id(dependant))
        for name in ("path_params", "query_params", "header_params", "cookie_params", "body_params"):
            fields.extend(getattr(dependant, name, None) or ())
        for sub in getattr(dependant, "dependencies", None) or ():
            walk_dependant(sub)

    def walk_route(route: Any) -> None:
        if route is None or id(route) in seen:
            return
        seen.add(id(route))
        original_router = getattr(route, "original_router", None)
        if original_router is not None:  # an included router
            for child in getattr(original_router, "routes", ()):
                walk_route(child)
            candidates = getattr(route, "effective_candidates", None)
            for child in candidates() if callable(candidates) else ():
                walk_route(child)
            return
        for name in ("response_field", "body_field"):
            if getattr(route, name, None) is not None:
                fields.append(getattr(route, name))
        fields.extend((getattr(route, "response_fields", None) or {}).values())
        walk_dependant(getattr(route, "dependant", None))

    for route in app.routes:
        walk_route(route)
    return [f for f in fields if hasattr(f, "_type_adapter")]


def build_all(app: Any) -> int:
    """Build every still-deferred adapter of the app's routes now; returns how many (tests, CI)."""
    count = 0
    for field in route_fields(app):
        adapter = getattr(field, "_type_adapter", None)
        if isinstance(adapter, DeferredTypeAdapter) and not adapter.built:
            adapter.build()
            count += 1
    return count


# --- pydantic.v1 checks --------------------------------------------------------------------------
# FastAPI refuses pydantic.v1 models, and to check it imports the whole legacy `pydantic.v1` package
# (about 1.5 MiB, plus an ABC cache entry for every annotation class it tests). No object can be a
# pydantic.v1 model while `pydantic.v1` was never imported, so until something imports it the answer
# is False without importing it; once it is imported, FastAPI's own check runs unchanged.


def _v1_guard(check: Any) -> Any:
    def guarded(obj: Any) -> bool:
        if "pydantic.v1" not in sys.modules:
            return False
        return check(obj)

    guarded.__wrapped__ = check  # type: ignore[attr-defined]
    guarded.__name__ = getattr(check, "__name__", "guarded")
    return guarded


def install_v1_guard() -> bool:
    """Skip FastAPI's pydantic.v1 import while no pydantic.v1 model can exist. Idempotent."""
    try:
        from fastapi import encoders
        from fastapi._compat import shared
    except ImportError:  # pragma: no cover
        return False
    done = False
    for module, name in ((shared, "is_pydantic_v1_model_class"), (shared, "is_pydantic_v1_model_instance"),
                         (encoders, "is_pydantic_v1_model_instance")):
        check = getattr(module, name, None)
        if callable(check) and not hasattr(check, "__wrapped__"):
            setattr(module, name, _v1_guard(check))
            done = True
        elif callable(check):
            done = True
    return done

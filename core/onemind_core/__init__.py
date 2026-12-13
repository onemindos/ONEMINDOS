"""OneMind OS Core gateway (v0). See core/README.md and sdk/contracts/poc-v0.md section 3."""

__version__ = "0.1.0"

# Idle memory (#2313): every pydantic model defined after this point builds its validator and
# serializer the first time it is used, not when its class is defined. The gateway defines about
# 970 models and an idle box uses a handful, so building them all up front cost about 13 MiB of
# its 150 MiB budget (perf-smoke, test/perf/budget.json). Models inherit this from BaseModel's
# config; validation, serialization and JSON schemas are the same, only built later.
# tests/test_lazyfields.py builds every model, so a model pydantic cannot build still fails in CI.
# Stdlib-only users of this package (sdk/tools/subject-lint, the image's first-boot helpers) run
# on a Python without pydantic: for them there are no models, so nothing to defer.
try:
    from pydantic import BaseModel as _BaseModel
except ImportError:  # pragma: no cover - exercised by test/unit (system python3, no pydantic)
    pass
else:
    _BaseModel.model_config["defer_build"] = True
    del _BaseModel

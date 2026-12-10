"""OneMind OS Core gateway (v0). See core/README.md and sdk/contracts/poc-v0.md section 3."""

from pydantic import BaseModel as _BaseModel

__version__ = "0.1.0"

# Idle memory (#2313): every pydantic model defined after this line builds its validator and
# serializer the first time it is used, not when its class is defined. The gateway defines about
# 970 models and an idle box uses a handful, so building them all up front cost about 13 MiB of
# its 150 MiB budget (perf-smoke, test/perf/budget.json). Models inherit this from BaseModel's
# config; validation, serialization and JSON schemas are the same, only built later.
# tests/test_lazyfields.py builds every model, so a model pydantic cannot build still fails in CI.
_BaseModel.model_config["defer_build"] = True

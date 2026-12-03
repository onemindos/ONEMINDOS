# SPDX-License-Identifier: Apache-2.0
"""Mode effects use the persisted hub setting and only narrow standing approvals."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, text

from onemind_core.auth import Principal
from onemind_core.errors import ApiError

from onemind_core.mode_effects import ModeEffects, PROFILES, workload_defaults


def store(now):
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE desktop_mode_state (id text, mode text, previous_mode text, expires_at text)"))
        conn.execute(text("INSERT INTO desktop_mode_state VALUES ('hub', 'omni', 'night', :expires)"),
                     {"expires": now.isoformat()})
    app = SimpleNamespace(state=SimpleNamespace(
        automation=SimpleNamespace(policies=SimpleNamespace()), notify=SimpleNamespace(),
    ))
    gw = SimpleNamespace(db=SimpleNamespace(engine=engine), executor=None, on_startup=lambda _: None,
                         on_shutdown=lambda _: None)
    return app.state, ModeEffects(app, gw)


def test_omni_expiry_restores_the_previous_profile_once():
    now = datetime(2026, 12, 1, tzinfo=UTC)
    app, modes = store(now)
    assert modes.current(now - timedelta(seconds=1))[0] == "omni"
    assert app.notify.mode_allows_external("info", now - timedelta(seconds=1))
    mode, expiry, expired = modes.current(now)
    assert expired and mode == "night"
    assert not app.notify.mode_allows_external("warning", now)
    assert app.notify.mode_allows_external("critical", now)
    assert app.notify.mode_allows_external("emergency", now)
    assert app.automation.policies.mode_allowed("backup.verify", now)
    assert not app.automation.policies.mode_allowed("other", now)
    assert modes.expire_omni(mode, expiry)
    assert not modes.expire_omni(mode, expiry)
    assert modes.current(now) == ("night", None, False)


def test_workload_profile_sets_only_undefined_quantities_and_priority():
    app = {"name": "app", "resources": {"requests": {"cpu": "50m"}}}
    sidecar = {"name": "sidecar"}
    pod = {"containers": [app, sidecar]}
    docs = [{"kind": "Deployment", "spec": {"template": {"spec": pod}}}, {"kind": "Service", "spec": {}}]
    workload_defaults(docs, PROFILES["focus"])
    assert pod["priorityClassName"] == "onemind-background"
    assert app["resources"] == {"requests": {"cpu": "50m", "memory": "64Mi"}, "limits": {"memory": "1Gi"}}
    assert sidecar["resources"] == {"requests": {"cpu": "25m", "memory": "64Mi"}, "limits": {"cpu": "1", "memory": "1Gi"}}
    assert docs[1]["spec"] == {}


def test_the_initial_setup_token_cannot_activate_omni(client):
    identity = client.app.state.identity
    with pytest.raises(ApiError) as denied:
        identity.require_step_up(None, Principal("owner", "person", "owner"), "activate Omni",
                                 op="instance.mode.set", body={"mode": "omni"})
    assert denied.value.status == 401
    assert denied.value.reason == "step_up_required"

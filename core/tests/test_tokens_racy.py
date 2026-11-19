# SPDX-License-Identifier: Apache-2.0
"""#363: a token revoked by rewriting the tokens file stops working at once.

TokenStore used to reload only when the file's float mtime changed. Linux stamps mtime from a coarse
clock tick (4 ms on Debian arm64), so a same-size rewrite within one tick kept the same mtime and the
revoked token kept working until the next edit. It now uses filesig.cache_signature: a file whose
ctime is younger than the racy window is read again on every use, and only a settled file is cached.

The "same tick" is made deterministic by writing the same size and setting mtime back to the old
value (what a same-tick rewrite looks like to stat). ctime cannot be set from user space, which is
exactly why the signature trusts only ctime.
"""

import os
import time

import pytest
import yaml
from onemind_core import auth, filesig
from onemind_core.auth import TokenStore

OWNER = "owner-token-aaaaaaaaaaaa"
AGENT = "agent-token-bbbbbbbbbbbb"
OTHER = "agent-token-cccccccccccc"  # same length as AGENT, so the rewrite keeps the file size


def write(p, tokens):
    p.write_text(yaml.safe_dump({"tokens": tokens}, sort_keys=True))


def entries(agent_token):
    return {OWNER: {"id": "owner", "kind": "person", "role": "owner"},
            agent_token: {"id": "agent-1", "kind": "agent", "role": "agent"}}


def same_tick_rewrite(p, tokens):
    """Rewrite with the same size and the old mtime, as a rewrite inside one kernel tick looks."""
    st = p.stat()
    write(p, tokens)
    assert p.stat().st_size == st.st_size
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert p.stat().st_mtime_ns == st.st_mtime_ns


def test_same_size_same_tick_revoke_is_seen_at_once(tmp_path):
    p = tmp_path / "tokens.yaml"
    write(p, entries(AGENT))
    store = TokenStore(p)
    assert store.lookup(AGENT) is not None
    same_tick_rewrite(p, entries(OTHER))      # revoke AGENT, add OTHER
    assert store.lookup(AGENT) is None         # the old mtime-only check kept it working
    assert store.lookup(OTHER) is not None
    assert store.lookup(OWNER).is_owner


def test_a_settled_file_is_parsed_once(tmp_path, monkeypatch):
    monkeypatch.setattr(filesig, "RACY_WINDOW_NS", 50_000_000)
    p = tmp_path / "tokens.yaml"
    write(p, entries(AGENT))
    time.sleep(0.1)                            # older than the (shortened) racy window
    loads = []
    real = auth.yaml.safe_load
    monkeypatch.setattr(auth.yaml, "safe_load", lambda s: (loads.append(1), real(s))[1])
    store = TokenStore(p)
    for _ in range(5):
        assert store.lookup(AGENT) is not None
    assert len(loads) == 1


def test_a_fresh_file_is_reread_until_it_settles(tmp_path, monkeypatch):
    p = tmp_path / "tokens.yaml"
    write(p, entries(AGENT))
    loads = []
    real = auth.yaml.safe_load
    monkeypatch.setattr(auth.yaml, "safe_load", lambda s: (loads.append(1), real(s))[1])
    store = TokenStore(p)                       # ctime is fresh: no trusted signature yet
    store.lookup(AGENT)
    store.lookup(AGENT)
    assert len(loads) == 3


@pytest.mark.parametrize("bad", ["tokens: [unclosed", "tokens: 7"])
def test_a_broken_same_tick_rewrite_keeps_the_last_good_set(tmp_path, bad):
    p = tmp_path / "tokens.yaml"
    write(p, entries(AGENT))
    store = TokenStore(p)
    p.write_text(bad)
    assert store.lookup(AGENT) is not None     # no exception; last good principals kept


def test_an_unreadable_file_gives_no_principals(tmp_path):
    p = tmp_path / "tokens.yaml"
    write(p, entries(AGENT))
    store = TokenStore(p)
    p.unlink()
    assert store.lookup(AGENT) is None
    write(p, entries(AGENT))
    assert store.lookup(AGENT) is not None

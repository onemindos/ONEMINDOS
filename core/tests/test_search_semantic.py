# SPDX-License-Identifier: Apache-2.0
"""GET /v1/search?semantic=true: FTS5 stays primary, a local embedding model re-ranks by meaning (I12)."""

from __future__ import annotations

import json

import httpx
import pytest

from onemind_core.search.embed import Embedder, EmbedError, check_embed_settings, normalize
from onemind_core.search.index import match_any_expression
from onemind_core.search.service import SearchSettings

from files_support import ADULT, OWNER, fc, files_root, files_settings, mkdir, ok, upload  # noqa: F401

CONCEPTS = {"money": ("tax", "invoice", "government", "refund"), "food": ("recipe", "pasta", "dinner", "cook"),
            "trip": ("flight", "hotel", "holiday", "travel")}


def vec(text: str) -> list[float]:
    low = text.lower()
    v = [float(sum(w in low for w in words)) for words in CONCEPTS.values()]
    return normalize([*v, 0.01])                  # a small 4th axis keeps text with no concept from being a zero vector


class FakeEmbedder:
    """Stands in for Ollama: one axis per concept, and a record of every text it was asked to embed."""

    model = "fake-embed"

    def __init__(self):
        self.seen: list[str] = []
        self.down = False

    def query_text(self, q):
        return q

    def doc_text(self, title, subtitle, body):
        return "\n".join(p for p in (title, subtitle or "", body) if p)

    def embed(self, texts):
        if self.down:
            raise EmbedError("down")
        self.seen += texts
        return [vec(t) for t in texts]


def seed(c):
    mkdir(c, OWNER, "home:owner", "/Docs")
    for name in ("tax-return-2025.txt", "pasta-recipe.txt", "holiday-flight-booking.txt", "notes-about-taxes.txt"):
        ok(upload(c, OWNER, "home:owner", "/Docs", name, b"x"), 204)


def ask(c, headers, q, **params):
    r = c.get("/v1/search", headers=headers, params={"q": q, **params})
    return r, [h["title"] for h in r.json()] if r.status_code == 200 else []


@pytest.fixture
def sem(fc):
    fc.app.state.search.embedder = emb = FakeEmbedder()
    fc.app.state.search.min_cosine = 0.5
    seed(fc)
    return fc, emb


def test_a_meaning_only_query_finds_the_right_file(sem):
    c, emb = sem
    r, plain = ask(c, OWNER, "government refund")
    assert plain == [] and r.headers["OneMind-Search-Mode"] == "keyword"      # words alone find nothing
    r, titles = ask(c, OWNER, "government refund", semantic="true")
    assert r.headers["OneMind-Search-Mode"] == "semantic"
    assert "tax-return-2025.txt" in titles and "pasta-recipe.txt" not in titles and "holiday-flight-booking.txt" not in titles


def test_ranking_changes_when_meaning_is_added(sem):
    c, emb = sem
    _, keyword = ask(c, OWNER, "tax OR refund")                                # not a word query: control
    r, before = ask(c, OWNER, "tax")
    assert before[0] in ("notes-about-taxes.txt", "tax-return-2025.txt")
    _, after = ask(c, OWNER, "tax government", semantic="true")
    assert set(after[:2]) == {"tax-return-2025.txt", "notes-about-taxes.txt"}  # both money files lead, ahead of anything else
    assert len(after) == len(set(after))


def test_semantic_off_without_a_model_is_an_honest_503(fc):
    seed(fc)
    assert fc.app.state.search.embedder is None
    r = fc.get("/v1/search", headers=OWNER, params={"q": "tax", "semantic": "true"})
    assert r.status_code == 503 and r.json().get("reason") == "semantic_off"
    assert ask(fc, OWNER, "tax")[0].headers["OneMind-Search-Mode"] == "keyword"   # plain search is untouched


def test_embedder_down_falls_back_to_keyword_results(sem):
    c, emb = sem
    emb.down = True
    r, titles = ask(c, OWNER, "tax", semantic="true")
    assert r.status_code == 200 and r.headers["OneMind-Search-Mode"] == "keyword"
    assert {"tax-return-2025.txt", "notes-about-taxes.txt"} <= set(titles)


def test_private_items_are_never_embedded_for_another_persons_query(sem):
    c, emb = sem
    r, titles = ask(c, ADULT, "government refund", semantic="true")
    assert r.status_code == 200 and "tax-return-2025.txt" not in titles
    assert not any("tax-return" in t or "pasta-recipe" in t or "holiday-flight" in t for t in emb.seen)
    ask(c, OWNER, "government refund", semantic="true")                           # the owner may see them: now they are embedded
    assert any("tax-return" in t for t in emb.seen)
    r, titles = ask(c, ADULT, "government refund", semantic="true")               # stored vectors do not leak to the other person
    assert "tax-return-2025.txt" not in titles


def test_vectors_are_stored_once_and_dropped_when_an_item_goes(sem):
    c, emb = sem
    ask(c, OWNER, "government refund", semantic="true")
    first = len([t for t in emb.seen if "tax-return" in t])
    ask(c, OWNER, "government refund", semantic="true")
    assert len([t for t in emb.seen if "tax-return" in t]) == first == 1
    idx = c.app.state.search.index
    assert idx.conn().execute("SELECT COUNT(*) FROM embeddings").fetchone()[0] >= 3
    ok(c.post("/v1/files/ops", headers=OWNER, json={"op": "trash", "root": "home:owner", "path": "/Docs/tax-return-2025.txt"}))
    ask(c, OWNER, "tax", semantic="true")
    orphans = idx.conn().execute("SELECT COUNT(*) FROM embeddings WHERE rowid NOT IN (SELECT rowid FROM items)").fetchone()[0]
    assert orphans == 0


def test_a_query_embeds_at_most_its_budget(sem, monkeypatch):
    c, emb = sem
    monkeypatch.setattr("onemind_core.search.service.EMBED_BUDGET", 2)
    ask(c, OWNER, "government refund", semantic="true")
    assert len(emb.seen) == 3                                                    # the query plus two items


def test_embedder_checks_the_reply_and_the_endpoint():
    def reply(body, status=200):
        return Embedder("http://127.0.0.1:11434", "nomic-embed-text", httpx.MockTransport(lambda r: httpx.Response(status, json=body)))

    sent = []
    e = Embedder("http://127.0.0.1:11434", "onemind/embed-nomic",
                 httpx.MockTransport(lambda r: sent.append(json.loads(r.read())) or httpx.Response(200, json={"embeddings": [[3, 4]]})))
    assert e.embed([e.query_text("hi")]) == [[0.6, 0.8]]
    assert sent[0]["input"] == ["search_query: hi"] and sent[0]["model"] == "onemind/embed-nomic"
    assert e.doc_text("T", None, "b") == "search_document: T\nb"
    for bad in ({"embeddings": []}, {"embeddings": [[0, 0]]}, {"embeddings": [["a"]]}, {"nope": 1}, {"embeddings": [[1], [1, 2]]}):
        with pytest.raises(EmbedError):
            reply(bad).embed(["x"] if len(bad.get("embeddings", [1])) < 2 else ["x", "y"])
    with pytest.raises(EmbedError):
        reply({}, 500).embed(["x"])
    for url in ("http://example.com:11434", "https://127.0.0.1:11434", "http://127.0.0.1:11434/x"):
        with pytest.raises(ValueError):
            check_embed_settings(url, "m")
    with pytest.raises(ValueError):
        check_embed_settings("http://127.0.0.1:11434", "qwen-cloud")


def test_settings_from_env_and_any_word_expression():
    assert SearchSettings.from_env({}).embed_model is None
    s = SearchSettings.from_env({"ONEMIND_SEARCH_EMBED_MODEL": "onemind/embed-nomic", "ONEMIND_SEARCH_EMBED_MIN_COSINE": "0.6"})
    s.validate()
    assert (s.embed_model, s.embed_min_cosine) == ("onemind/embed-nomic", 0.6)
    with pytest.raises(ValueError):
        SearchSettings(embed_min_cosine=2).validate()
    assert match_any_expression("tax refund!") == '"tax"* OR "refund"*' and match_any_expression("!!") is None

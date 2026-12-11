from collections import Counter


def test_zz_no_duplicate_fastapi_routes(client):
    counts = Counter()
    for r in client.app.routes:
        for m in (getattr(r, "methods", None) or {"*"}):
            counts[(m, getattr(r, "path", repr(r)))] += 1
    dups = sorted(k for k, n in counts.items() if n > 1 and k[0] != "HEAD")
    assert not dups, dups

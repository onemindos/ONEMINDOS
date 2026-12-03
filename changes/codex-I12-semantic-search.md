---
pr: pending
branch: codex/I12-semantic-search
---
Adds optional semantic re-rank to search: GET /v1/search?semantic=true and onemind search --semantic re-order the best word matches by meaning using the box's own Ollama embedding model (loopback only), fusing the word rank and the cosine rank. FTS5 stays primary; it is off unless ONEMIND_SEARCH_EMBED_MODEL names a model (answers 503 semantic_off otherwise) and falls back to keyword results when the embedder is down. Vectors live in a new embeddings table in the search cache, and an item is only embedded for a query when the asker is allowed to see it.

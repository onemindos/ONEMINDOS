---
pr: pending
branch: codex/i6-search-graph
---
Search index format 2 keeps relation edges next to the items: a record's place, box and tags become links, and the new GET /v1/graph (search.graph) returns the neighbourhood of one item or tag, one or two hops out, up to 300 nodes. Only items the caller may open are drawn: a hidden record adds no node, link or count and never bridges two visible ones. This is the base for the command bar and the relation graph screen. An older index file is rebuilt on first use.

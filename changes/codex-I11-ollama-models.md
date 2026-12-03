---
pr: pending
branch: codex/I11-ollama-models
---
Adds an offline model kit for the Ollama Market app: apps/ollama/models/models.yaml pins Qwen3-4B (Legacy default), Qwen3-1.7B (fallback) and nomic-embed-text by size, sha256, open licence and model card, and a loader (python -m onemind_core.legacy.modelkit) hashes every file, refuses the whole load on one bad file, then makes the models in a local Ollama from local blobs with no registry pull. Legacy now sends num_ctx 8192, keep_alive and an optional num_thread to Ollama, and the Ollama pin moves to v0.40.19.

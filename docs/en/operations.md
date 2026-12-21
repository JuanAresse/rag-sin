# Operations summary (English)

This is an English summary of [Operación del RAG del SIN](../operacion-sin.md). The Spanish document is the operational source of truth.

## Local run

Requirements: Docker Desktop or Docker Engine with Compose v2.17+, network access for the first image/model download, and a DeepSeek API key for generated answers.

1. Copy `.env.example` to `.env` and set `DEEPSEEK_API_KEY` in that ignored local file.
2. Run `docker compose up --build -d`.
3. Follow the index log with `docker compose logs -f index`. The initializer reconstructs the closed revision from the versioned corpus snapshot and prepares the local dense index; it can take several minutes on the first run.
4. Check `docker compose ps` and `http://localhost:8080/salud`.
5. Open `http://localhost:8080` and query the inventory. It must list 61 documents.

Named volumes preserve Qdrant storage, the preparation cache and the MiniLM model cache. Stop the stack with `docker compose stop`.

## Security and delivery

- Only nginx publishes a port, bound to `127.0.0.1`; FastAPI and Qdrant stay on the internal Compose network.
- nginx enforces rate limits (5 requests/minute per IP with burst 2, 30/minute global with burst 5) and four concurrent queries. Excess requests receive HTTP 429.
- The API key stays server-side in the local environment. The runtime image runs as a non-root user, pins base images by digest and does not include tests or evaluation banks.
- `docker compose logs -f api` emits JSON events for startup, retrieval, generation and queries, including durations, revision, error class and token usage when the provider reports it. Questions and secrets are not logged.
- CI installs pinned dependencies (including the `[mcp]` extra), runs `ruff`, `mypy`, the 188-test suite with an 80% coverage floor, JavaScript syntax checks, Compose validation and a real local stack smoke test through the gateway with the 61-document inventory. It also validates the optional `eval` Compose profile and builds the non-root MCP image. The manual *Release image* workflow builds and publishes the image tagged with the commit SHA to GHCR.

## Reproducing the evaluation

The delivery configuration uses the physical revision `sin_judicial_fc6504b8a67a5cc9311bce2c`, multilingual MiniLM, DeepSeek Flash without reasoning, multi-stage retrieval and at most five passages.

With a clean checkout, Docker and a local `.env` containing `DEEPSEEK_API_KEY`:

```sh
python -X utf8 scripts/evaluar_final_compose_sin.py
```

The launcher checks that the Git working tree is clean, starts the local Compose index and Qdrant services, runs the frozen historical v3 evaluation (dev/regression open benchmark, not a blind holdout) inside the `eval` profile and writes `.data/cierre-sin/evaluacion-final-v3.json`. It uses the published open banks and makes real provider calls, so it incurs variable API cost. Run one frozen evaluation per configuration; resume an interrupted run with the same commit, parameters and output file.

For the manual host-process workflow and the legacy configuration details, see [Operación del RAG del SIN](../operacion-sin.md). The Spanish [final v3 report](../evaluacion-final-v3-sin.md) records metrics, failures, service interruptions and recovery. The main limitations are summarized in [Evaluation summary](evaluation.md).

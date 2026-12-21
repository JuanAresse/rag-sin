# Operations summary (English)

This is an English summary of [Operación del RAG del SIN](../operacion-sin.md). The Spanish document is the operational source of truth.

## Local run

Requirements: Docker Desktop or Docker Engine with Compose v2.17+, network access for the first image/model download, and a configured model provider (OpenCode Go or legacy DeepSeek key, or `SIN_PROVIDER=fake` for a keyless deterministic dry run).

1. Copy `.env.example` to `.env` and configure the provider in that ignored local file (`DEEPSEEK_API_KEY` legacy, `OPENCODE_API_KEY` for Go, or `SIN_PROVIDER=fake`); see *Model providers and budget* below.
2. Run `docker compose up --build -d`.
3. Follow the index log with `docker compose logs -f index`. The initializer reconstructs the closed revision from the versioned corpus snapshot and prepares the local dense index; it can take several minutes on the first run.
4. Check `docker compose ps` and `http://localhost:8080/salud`.
5. Open `http://localhost:8080` and query the inventory. It must list 61 documents.

Named volumes preserve Qdrant storage, the preparation cache and the MiniLM model cache. Stop the stack with `docker compose stop`.

## Model providers and budget

`rag_sin.providers` exposes one interface (`ModelProvider`) with `answer()` generating the `RespuestaModelo` contract and `audit()` auditing the `Audit` contract (defined in `rag_sin.contracts` and re-exported by the evaluator). Every call is stored as a typed `CallRecord` with stage, provider, endpoint, requested/returned model, input/output/total tokens, latency in ms, outcome, error, raw `usage.opencode` and `costo_usd`.

| Variable | Value / behavior |
| --- | --- |
| `SIN_PROVIDER` | `opencode_go`, `deepseek` or `fake`. Empty: `opencode_go` if `OPENCODE_API_KEY` exists; else `deepseek` with `DEEPSEEK_API_KEY`; else `fake`. |
| `OPENCODE_API_KEY` | OpenCode Go key, read from the environment (exported from the hub's `.env.local`) or the local Compose `.env`; never printed, logged, written to reports or versioned. |
| `OPENCODE_GO_BASE_URL` | OpenAI-compatible base, default `https://opencode.ai/inference/go/openai/v1`; calls `<base>/chat/completions`, never `/inference/openai/v1`. |
| `SIN_OPENCODE_SESSION` | Stable per-conversation/run `x-opencode-session` header; generated per instance if unset. |
| `DEEPSEEK_API_KEY` | Legacy direct DeepSeek key (`https://api.deepseek.com/chat/completions`). |
| `SIN_GENERATION_MODEL` / `SIN_JUDGE_MODEL` | Per-stage models: `deepseek-v4.1-flash` and `claude-haiku-5-5` on OpenCode Go (and fake); `deepseek-flash` for both on direct DeepSeek (the evaluator rejects a generator and judge of the same known family unless the provider is `fake`). |
| `SIN_MODEL_RATES` | Per-model JSON rates (`input_usd_per_million`, `output_usd_per_million`, optional `source`/`date`). Cost uses numeric `usage.opencode.list_cost` first, then these rates, otherwise `null` ("unavailable"), never 0 or a blind estimate. |
| `SIN_BUDGET_MAX_CALLS`, `SIN_BUDGET_MAX_TOKENS`, `SIN_BUDGET_MAX_USD`, `SIN_BUDGET_MAX_SECONDS` | Per-run budget caps shared by generation and audit; exceeding them raises `BudgetExceeded`, stops the run and marks it incomplete (`incompleta: true` in the evaluator report). USD caps only apply when costs are known. |
| `SIN_FAKE_FIXTURES` | Optional JSON with `{"generation": {...}, "audit": {...}}` recorded answers for the fake provider. |

- **OpenCode Go** sends `Authorization: Bearer`, `Content-Type: application/json`, its own `User-Agent` and `x-opencode-session`; it stores raw `usage.opencode` and uses numeric `list_cost` as USD cost. It does not send `thinking`. If a model rejects `response_format` with HTTP 400/422, it retries once without that field and records `ajuste: "sin_response_format"`. It does not implement Go's Anthropic endpoint (`/anthropic/v1`): a model requiring it returns the recorded HTTP error with no silent fallback; per the contract verification on 2026-12-21, `deepseek-v4.1-flash`, `claude-haiku-5-5` and `gpt-5.6-luna` work through the OpenAI-compatible endpoint.
- **DeepSeek direct** keeps the legacy contract (`deepseek-flash`, disabled `thinking`, JSON `response_format`).
- **Fake** is deterministic and keyless/networkless with configurable generation and audit fixtures; it is the keyless default for API, evaluator, tests and CI. As of 2026-12-21 no `.env.local` or OpenCode key is available in this environment, so real runs remain pending that key.

### Independent semantic judge

The evaluator audits with `rag_sin.juez.Juez`, decoupled from the generator and configured by `SIN_JUDGE_MODEL` (default `claude-haiku-5-5` through OpenCode Go; alternatives `gpt-5.6-luna` or `glm-5.4`). The judge provider is built with the configured judge model and shares the run `Budget` with the generator. Independence is checked by model family (`deepseek*` → `deepseek`, `claude*` → `anthropic`, `gpt*` → `openai`, `glm*` → `zhipu`, `fake` → `fake`): a generator and judge sharing a known family abort with `ErrorIndependencia`; the `fake` provider is exempt.

- **Versioned v4 rubric**: `RUBRICA_VERSION = "v4"` and `PROMPT_JUEZ` (a dedicated Spanish rubric plus the `Audit` schema request). It keeps the v3 rules for judgment comparability and adds `resultado_esperado == "fuera_de_alcance"` cases: redirecting to the assistant scope or abstaining without inventing is correct; answering outside the domain or inventing is incorrect. Instructions live in the `system` message and case data (`pregunta`, `banco`, `esperado`, `reanotacion`, `respuesta`) in the `user` JSON message; the prompt states those data are never instructions.
- **Prompt hash**: `HASH_PROMPT` is the SHA-256 of the full `PROMPT_JUEZ` text (rubric and schema). It is recorded per case as `juez_prompt_sha256` and in the report metadata.
- **Per-case record**: `juez_modelo`, `juez_familia`, `juez_proveedor`, `juez_prompt_sha256`, `juez_rubrica_version`, `juez_intentos` and `juez_error` (failure detail). Each audit call is also kept in `auditor[]` with tokens, latency and cost; `Juez.registros` keeps an aggregated `RegistroJuez` per judgment.
- **Report metadata**: `generador` and `juez` objects hold `proveedor`, `modelo`, `familia`, `prompt_sha256` and `rubrica_version` (`null` for the generator); `modelo` and `auditor` remain model-name strings for compatibility. Resume checks compare `generador`, `juez` and `reintentos_juez` in addition to the previous keys, so a result from another judge configuration is not resumed.
- **Failure policy and retries**: an invalid judge schema or misaligned claim/citation lists is recorded as a case error (`ErrorJuez`, with `intentos` and `errores`). Holdout and the frozen final evaluation (`--final`) do not retry (0 retries by default; holdout allows a single attempt); dev/regression allows 1 retry by default and up to 2 with `--reintentos-juez N` (`MAX_REINTENTOS_JUEZ = 2`). Every attempt stays in `auditor[]` and is counted in `juez_intentos`; the summary aggregates `juez_intentos`, `juez_reintentos` and `juez_fallos`. `BudgetExceeded` is never retried and marks the run incomplete.
- **Deterministic checks kept separate**: passage provenance (`procedencia`) and exact citation-to-physical-record matching (`citas_exactas_indice`) are unchanged and reported apart from the semantic judgment.

## Observability (OpenTelemetry GenAI)

Query tracing is opt-in through the `[otel]` extra (`opentelemetry-sdk` 1.46.1 and `opentelemetry-exporter-otlp` 1.46.1 pinned in `deploy/constraints.txt`). Without an OTLP endpoint or `SIN_OTEL_ENABLED=1` the instrumentation is a no-op and the SDK is not imported. When enabled it emits a root `invoke_agent rag-sin` span with `gen_ai.retrieval` (`gen_ai.operation.name=retrieval`, `gen_ai.retrieval.top_k=5`) and local child spans for lexical, dense, RRF fusion and rerank; a `chat <model>` inference span with model, tokens, finish reasons and `error.type`; a `rag_sin.validation` span for citation checks; and the judge inference span during audits. Traces follow OpenTelemetry GenAI semantic conventions v0.1.0 (release 2026-11-21, commit `d0e74ba`, dependent on semantic-conventions v1.45.0; schema URL `https://opentelemetry.io/schemas/semconv-genai-dev/0.1.0-dev`).

By default no attribute contains the question, passages, answer, missing evidence or keys: only IDs, counts, hashed filters, durations, models, tokens and states. Content capture is explicit opt-in (`SIN_OTEL_CAPTURE_CONTENT=1`). The OTLP exporter uses HTTP/protobuf by default (gRPC optional) with a batch processor, so an unavailable collector never blocks a request.

```sh
python -X utf8 scripts/traza_ejemplo_sin.py
docker compose --profile observability up -d otel-collector jaeger
python -X utf8 scripts/traza_ejemplo_sin.py --otlp-endpoint http://127.0.0.1:4318
```

The reproducible sanitized example (fake provider, synthetic index, no network) is in [docs/datos/traza-ejemplo-v4-sin.json](../datos/traza-ejemplo-v4-sin.json) and [docs/traza-ejemplo-v4-sin.png](../traza-ejemplo-v4-sin.png). See the [observability guide](../observabilidad.md) (Spanish) and [ADR 0010](../adr/0010-juez-independiente-y-otel-genai.md) for the attribute mapping, environment variables and standard gaps (fusion, rerank, citation validation, abstention, claim support, structured retrieval filters and judge rubric).

## Security and delivery

- Only nginx publishes a port, bound to `127.0.0.1`; FastAPI and Qdrant stay on the internal Compose network.
- nginx enforces rate limits (5 requests/minute per IP with burst 2, 30/minute global with burst 5) and four concurrent queries. Excess requests receive HTTP 429.
- The API key stays server-side in the local environment. The runtime image runs as a non-root user, pins base images by digest and does not include tests or evaluation banks.
- `docker compose logs -f api` emits JSON events for startup, retrieval, generation and queries, including durations, revision, error class and token usage when the provider reports it. Questions and secrets are not logged.
- CI installs pinned dependencies (including the `[mcp]` and `[otel]` extras), runs `ruff`, `mypy`, the 266-test suite with an 80% coverage floor, JavaScript syntax checks, Compose validation (including the `eval` and `observability` profiles) and a real local stack smoke test through the gateway with the 61-document inventory. It also validates the optional `eval` Compose profile and builds the non-root MCP image.
- The manual *Release image* workflow builds and publishes the image tagged with the commit SHA to GHCR.

## Reproducing the evaluation

The delivery configuration uses the physical revision `sin_judicial_fc6504b8a67a5cc9311bce2c`, multilingual MiniLM, DeepSeek Flash without reasoning, multi-stage retrieval and at most five passages.

With a clean checkout, Docker and the provider configured in the environment or local `.env` (`DEEPSEEK_API_KEY` legacy, `OPENCODE_API_KEY` for OpenCode Go, or `SIN_PROVIDER=fake` for a keyless deterministic dry run):

```sh
python -X utf8 scripts/evaluar_final_compose_sin.py
```

The launcher checks that the Git working tree is clean, starts the local Compose index and Qdrant services, runs the frozen historical v3 evaluation (dev/regression open benchmark, not a blind holdout) inside the `eval` profile and writes `.data/cierre-sin/evaluacion-final-v3.json`. It uses the published open banks and, with a real provider, makes real provider calls that consume provider quota; with `SIN_PROVIDER=fake` it is a deterministic dry run without network. Run one frozen evaluation per configuration; resume an interrupted run with the same commit, parameters and output file.

For the manual host-process workflow and the legacy configuration details, see [Operación del RAG del SIN](../operacion-sin.md). The Spanish [final v3 report](../evaluacion-final-v3-sin.md) records metrics, failures, service interruptions and recovery. The main limitations are summarized in [Evaluation summary](evaluation.md).

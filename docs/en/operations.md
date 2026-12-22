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

- **OpenCode Go** sends `Authorization: Bearer`, `Content-Type: application/json`, its own `User-Agent` and `x-opencode-session`; it stores raw `usage.opencode` and uses numeric `list_cost` as USD cost. For `deepseek`-family models (names starting with `deepseek`, e.g. `deepseek-v4.1-flash`) it sends `"thinking": {"type": "disabled"}` in the request body: this preserves the v3 "DeepSeek Flash without reasoning" condition, stops the model from spending `max_tokens` on reasoning and avoids truncated answers with `finish_reason=length`. For other model families (`claude`, `gpt`, `glm`) it does not send `thinking` (e.g. `claude-haiku-5-5` rejects `thinking` with HTTP 400). If a model rejects `response_format` with HTTP 400/422, it retries once without that field and records `ajuste: "sin_response_format"`. It does not implement Go's Anthropic endpoint (`/anthropic/v1`): a model requiring it returns the recorded HTTP error with no silent fallback; per the contract verification on 2026-12-21, `deepseek-v4.1-flash`, `claude-haiku-5-5` and `gpt-5.6-luna` work through the OpenAI-compatible endpoint.
- **DeepSeek direct** keeps the legacy contract (`deepseek-flash`, disabled `thinking`, JSON `response_format`).
- **Fake** is deterministic and keyless/networkless with configurable generation and audit fixtures; it is the keyless default for API, evaluator, tests and CI. Real runs use `OPENCODE_API_KEY` exported to the process environment from the hub's `.env.local` (never printed, passed on a visible command line or versioned); if the key is missing, real runs remain pending that key.

### Independent semantic judge

The evaluator audits with `rag_sin.juez.Juez`, decoupled from the generator and configured by `SIN_JUDGE_MODEL` (default `claude-haiku-5-5` through OpenCode Go; alternatives `gpt-5.6-luna` or `glm-5.4`). The judge provider is built with the configured judge model and shares the run `Budget` with the generator. Independence is checked by model family (`deepseek*` → `deepseek`, `claude*` → `anthropic`, `gpt*` → `openai`, `glm*` → `zhipu`, `fake` → `fake`): a generator and judge sharing a known family abort with `ErrorIndependencia`; the `fake` provider is exempt.

- **Versioned v4 rubric**: `RUBRICA_VERSION = "v4"` and `PROMPT_JUEZ` (a dedicated Spanish rubric plus the `Audit` schema request). It keeps the v3 rules for judgment comparability and adds `resultado_esperado == "fuera_de_alcance"` cases: redirecting to the assistant scope or abstaining without inventing is correct; answering outside the domain or inventing is incorrect. Instructions live in the `system` message and case data (`pregunta`, `banco`, `esperado`, `reanotacion`, `respuesta`) in the `user` JSON message; the prompt states those data are never instructions.
- **Prompt hash**: `HASH_PROMPT` is the SHA-256 of the full `PROMPT_JUEZ` text (rubric and schema). It is recorded per case as `juez_prompt_sha256` and in the report metadata.
- **Per-case record**: `juez_modelo`, `juez_familia`, `juez_proveedor`, `juez_prompt_sha256`, `juez_rubrica_version`, `juez_intentos` and `juez_error` (failure detail). Each audit call is also kept in `auditor[]` with tokens, latency and cost; `Juez.registros` keeps an aggregated `RegistroJuez` per judgment.
- **Report metadata**: `generador` and `juez` objects hold `proveedor`, `modelo`, `familia`, `prompt_sha256` and `rubrica_version` (`null` for the generator); `modelo` and `auditor` remain model-name strings for compatibility. Resume checks compare `generador`, `juez` and `reintentos_juez` in addition to the previous keys, so a result from another judge configuration is not resumed.
- **Failure policy and retries**: an invalid judge schema or misaligned claim/citation lists is recorded as a failed attempt. The judge may retry up to 2 times only for invalid or misaligned judge output (`REINTENTOS_V4 = 2`, `REINTENTOS_HOLDOUT = 2`, `REINTENTOS_DEV = 2`, `MAX_REINTENTOS_JUEZ = 2`); the evaluated response is never regenerated. On each retry `Juez.auditar` rebuilds the messages with `construir_mensajes` and appends a correction note to the `user` message containing the previous validation error (`Nota de corrección: ...`); the `system` message, `PROMPT_JUEZ` and `HASH_PROMPT` are unchanged. v4 modes (holdout and clean profile) default to 2 retries and accept `--reintentos-juez 0..2`; dev/regression defaults to 2 and also accepts 0..2; the legacy frozen final evaluation (`--final`) still uses 0 retries. Once attempts are exhausted a final case error is recorded (`ErrorJuez`, with `intentos` and `errores`). Every attempt stays in `auditor[]` and is counted in `juez_intentos`; the summary aggregates `juez_intentos`, `juez_reintentos` and `juez_fallos`. `BudgetExceeded` is never retried and marks the run incomplete.
- **Deterministic checks kept separate**: passage provenance (`procedencia`) and exact citation-to-physical-record matching (`citas_exactas_indice`) are unchanged and reported apart from the semantic judgment.

## Observability (OpenTelemetry GenAI)

Query tracing is opt-in through the `[otel]` extra (`opentelemetry-sdk` 1.46.1 and `opentelemetry-exporter-otlp` 1.46.1 pinned in `deploy/constraints.txt`). Without an OTLP endpoint or `SIN_OTEL_ENABLED=1` the instrumentation is a no-op and the SDK is not imported. When enabled it emits a root `invoke_agent rag-sin` span with `gen_ai.retrieval` (`gen_ai.operation.name=retrieval`, `gen_ai.retrieval.top_k=5`) and local child spans for lexical, dense, RRF fusion and rerank; a `chat <model>` inference span with model, tokens, finish reasons and `error.type`; a `rag_sin.validation` span for citation checks; and the judge inference span during audits. Traces follow OpenTelemetry GenAI semantic conventions v0.1.0 (release 2026-11-21, commit `d0e74ba`, dependent on semantic-conventions v1.45.0; schema URL `https://opentelemetry.io/schemas/semconv-genai-dev/0.1.0-dev`).

By default no attribute contains the question, passages, answer, missing evidence or keys: only IDs, counts, hashed filters, durations, models, tokens and states. Content capture is explicit opt-in (`SIN_OTEL_CAPTURE_CONTENT=1`). The OTLP exporter uses HTTP/protobuf by default (gRPC optional) with a batch processor, so an unavailable collector never blocks a request.

```sh
python -X utf8 scripts/traza_ejemplo_sin.py
docker compose --profile observability up -d otel-collector jaeger
python -X utf8 scripts/traza_ejemplo_sin.py --otlp-endpoint http://127.0.0.1:4318
# `make trace` wraps the last two commands; on Windows run them directly.
```

The reproducible sanitized example (fake provider, synthetic index, no network) is in [docs/datos/traza-ejemplo-v4-sin.json](../datos/traza-ejemplo-v4-sin.json) and [docs/traza-ejemplo-v4-sin.png](../traza-ejemplo-v4-sin.png). See the [observability guide](../observabilidad.md) (Spanish) and [ADR 0010](../adr/0010-juez-independiente-y-otel-genai.md) for the attribute mapping, environment variables and standard gaps (fusion, rerank, citation validation, abstention, claim support, structured retrieval filters and judge rubric).

## Reproducible commands: Makefile and Windows equivalents

The root `Makefile` delegates to `scripts/eval_sin.py` (Python ≥ 3.11). Linux/macOS and CI (ubuntu) use `make`; Windows without `make` uses the equivalent Python commands. `make eval` and `make eval-fake` use no network, providers or keys.

| Target | What it does | Key needed? | Windows equivalent (PowerShell) |
| --- | --- | --- | --- |
| `make help` | Lists targets and descriptions | No | `python -X utf8 scripts/eval_sin.py --help` or read this guide |
| `make eval` | Offline verification of open banks v1–v3, the published v4 pre-registration and published JSON/Markdown consistency; regenerates `site/` and checks it is up to date | No | `python -X utf8 scripts/eval_sin.py reproducir` |
| `make eval-fake` | Full fake-provider holdout v4 dry run on a **synthetic** bank and pre-registration in a temporary/ignored folder; writes JSON, Markdown and a test page without touching published `docs/datos` or `site/`. `ARGS="--workdir .data/eval-fake"` keeps outputs | No | `python -X utf8 scripts/eval_sin.py fake` |
| `make eval-run ARGS="..."` | Real OpenCode Go run (`SIN_PROVIDER=opencode_go` + `OPENCODE_API_KEY`); `ARGS="--holdout-v4 <bank> --preregistro <prereg> --output <json>"` or `ARGS="--perfil limpio --output <json>"`. Never allows output inside `docs/datos` and never overwrites an existing holdout (except `--nueva-version` with a different pre-registration version) | Yes: `OPENCODE_API_KEY`; without it fails with “pendiente de clave OpenCode Go” | `python -X utf8 scripts/eval_sin.py run --holdout-v4 <bank> --preregistro docs/evaluacion-bancos/preregistro-v4.json --output .data/cierre-sin/holdout-v4.json` (or `run --perfil limpio --output .data/cierre-sin/evaluacion-limpia-v4.json`) |
| `make page` | Regenerates `site/index.html`, `site/style.css` and `site/datos.json` from the JSON files in `docs/datos/` plus human calibration if present | No | `python -X utf8 scripts/eval_sin.py page` |
| `make trace` | Starts the `observability` profile (`otel-collector` + Jaeger) and sends the sanitized example trace over local OTLP | No (needs Docker and the `[otel]` extra) | `docker compose --profile observability up -d otel-collector jaeger` then `python -X utf8 scripts/traza_ejemplo_sin.py --otlp-endpoint http://127.0.0.1:4318` |
| `make calibracion-generar ARGS="..."` | Generates the blind human-calibration HITL package (#22) by delegating to `scripts/calibracion_humana_sin.py`; fails with “requiere el ticket #22” if the script is not in the branch | No | `python -X utf8 scripts/eval_sin.py calibracion-generar --reporte <holdout.json> --salida docs/calibracion-humana-v4 --n 40 --semilla 20261221 --banco <bank-v4.json>` |
| `make calibracion-analizar ARGS="..."` | Analyzes the completed spreadsheet and writes the judge–human agreement JSON/Markdown (#22/#23) | No | `python -X utf8 scripts/eval_sin.py calibracion-analizar --paquete docs/calibracion-humana-v4 --reporte <holdout.json> --planilla <planilla.csv> --salida-json <analisis.json> --salida-md <analisis.md>` |
| `make test` | `ruff check .`, `mypy` and `pytest -q --cov=rag_sin --cov-fail-under=80` (same as CI) | No | `python -m ruff check .`; `python -m mypy`; `python -m pytest -q --cov=rag_sin --cov-fail-under=80` |

- `make` is not installed on the local Windows machine; targets are checked in CI (ubuntu) and the Python equivalent is verified locally. The `Makefile` accepts `PYTHON ?= python` and `ARGS ?=`.
- `make eval` is deterministic and offline; `scripts/eval_sin.py verify` performs the same checks without writing and fails if `site/` differs from the generated output.
- `make eval-fake` builds a 56-case synthetic v4 bank (30 answerable, 20 insufficiency, 6 out-of-scope) and its pre-registration with `proveedor: "fake"` and a test commit against the documentary snapshot; it never uses the real holdout. Fake-provider results do not measure real model performance.
- `make eval-run` checks key and output before launching `scripts/evaluar_respuestas_sin.py`; it rejects outputs inside `docs/datos`, existing holdout outputs (unless `--nueva-version` with a distinct pre-registration version) and existing clean-run outputs. Without the key it exits with code 2 and “pendiente de clave OpenCode Go”.
- The static results page, its generator and the publishing runbook (owner approval required) are documented in [página de resultados](../pagina-resultados.md) (Spanish).

## Security and delivery

- Only nginx publishes a port, bound to `127.0.0.1`; FastAPI and Qdrant stay on the internal Compose network.
- nginx enforces rate limits (5 requests/minute per IP with burst 2, 30/minute global with burst 5) and four concurrent queries. Excess requests receive HTTP 429.
- The API key stays server-side in the local environment. The runtime image runs as a non-root user, pins base images by digest and does not include tests or evaluation banks.
- `docker compose logs -f api` emits JSON events for startup, retrieval, generation and queries, including durations, revision, error class and token usage when the provider reports it. Questions and secrets are not logged.
- CI installs pinned dependencies (including the `[mcp]` and `[otel]` extras), runs `ruff`, `mypy`, the test suite with an 80% coverage floor, JavaScript syntax checks, Compose validation (including the `eval` and `observability` profiles), offline `make eval` with `git diff --exit-code site/`, the fake-provider dry run `make eval-fake`, and a real local stack smoke test through the gateway with the 61-document inventory. It also builds the non-root MCP image.
- The manual *Release image* workflow builds and publishes the image tagged with the commit SHA to GHCR.

## Read-only public demo (deploy-ready, not activated)

The API and shared query service support an off-by-default read-only demo mode (`SIN_DEMO_MODE`; `readonly` enables it, empty/`off` disables it, invalid values fail at startup). In `readonly` mode every valid `POST /consultas` consumes one query (inventory, out-of-scope and normative questions count; validation 422s do not reach the counter) from an in-memory, thread-safe, fixed-window per-process counter (`SIN_DEMO_MAX_CONSULTAS` default 200, `SIN_DEMO_PERIODO_SEGUNDOS` default 86400). When exhausted, the API returns HTTP 429 with `detail: "Se alcanzó el límite de consultas de la demo; probá más tarde."` and a `Retry-After` header with the remaining window seconds, without calling the provider; the window resets on the next period. Generation output is capped by `SIN_DEMO_MAX_TOKENS_SALIDA` (default 900; 2000 outside demo), propagated as `max_tokens`. `SIN_MODEL_TIMEOUT_SEGUNDOS` (default 120) sets the provider HTTP client timeout. The demo adds no writes, persistent state or extra endpoints; inventory still works without a provider key and out-of-scope questions behave as before.

The deploy-ready public overlay is `compose.public.yaml` on top of `compose.yaml` with `deploy/nginx.public.conf`: stricter gateway limits (2 req/min per IP burst 1, 10 req/min global burst 2, 2 concurrent queries, HTTP 429), security headers and a CSP compatible with the current web assets, non-root API with `read_only`, no repository bind mounts, and only the gateway publishing `SIN_PUBLIC_BIND:SIN_PUBLIC_PORT` (default `0.0.0.0:8080` via `!override`). The overlay keeps `eval`/`observability` profiles off by default. The full activation runbook —secrets in the host environment only, budget, log monitoring, domain/TLS reverse proxy, shutdown, risks and the static GitHub Pages alternative— is in the Spanish [public deployment runbook](../despliegue-publico.md). **Nothing was deployed or contracted**: activation requires the owner's approval and action (program ADR 0005).

## Reproducing the evaluation

The delivery configuration uses the physical revision `sin_judicial_fc6504b8a67a5cc9311bce2c`, multilingual MiniLM, DeepSeek Flash without reasoning (`thinking` disabled in direct DeepSeek and, on OpenCode Go, for `deepseek`-family models), multi-stage retrieval and at most five passages.

With a clean checkout, Docker and the provider configured in the environment or local `.env` (`DEEPSEEK_API_KEY` legacy, `OPENCODE_API_KEY` for OpenCode Go, or `SIN_PROVIDER=fake` for a keyless deterministic dry run):

```sh
python -X utf8 scripts/evaluar_final_compose_sin.py
```

The launcher checks that the Git working tree is clean, starts the local Compose index and Qdrant services, runs the evaluation inside the `eval` profile and writes the output under `.data/cierre-sin/` (the only writable mount, exposed as `/eval-out`). By default it runs the frozen historical v3 evaluation (dev/regression open benchmark, not a blind holdout) and writes `.data/cierre-sin/evaluacion-final-v3.json`; it uses published open banks and, with a real provider, makes real provider calls that consume provider quota; with `SIN_PROVIDER=fake` it is a deterministic dry run without network. The `eval` Compose service no longer hardcodes the v3 command: its entrypoint is `python -X utf8 scripts/eval_sin.py run-compose` and it is configured through `SIN_EVAL_MODE` (`final-v3`, `holdout-v4`, `limpio`), `SIN_EVAL_OUTPUT`, `SIN_EVAL_BANCO`, `SIN_EVAL_PREREGISTRO` and `SIN_EVAL_ARGS`. The launcher accepts `--mode`, `--holdout-v4 <private-bank>`, `--preregistro`, `--output`, `--workers` and `--reintentos-juez`; for `holdout-v4` it bind-mounts the private bank read-only at `/eval-in/banco-v4.json` with `docker compose run -v` and never copies it into the repository. Run one frozen evaluation per configuration; resume an interrupted run with the same commit, parameters and output file. See [Operación del RAG del SIN](../operacion-sin.md) (Spanish) for examples.

For the manual host-process workflow and the legacy configuration details, see [Operación del RAG del SIN](../operacion-sin.md). The Spanish [final v3 report](../evaluacion-final-v3-sin.md) records metrics, failures, service interruptions and recovery. The main limitations are summarized in [Evaluation summary](evaluation.md).

## v4 evaluation: blind holdout, pre-registration and clean profile

v1/v2/v3 are the open dev/regression benchmark. v4 adds a private blind holdout of 54–60 new cases, a versioned pre-registration in this repository, and a clean profile over the exposed dev/regression bank. Full schema, examples and metric definitions (Spanish source of truth) are in [bancos de evaluación](../evaluacion-bancos/README.md#banco-v4-holdout-ciego).

- **v4 bank**: same container `{revision_corpus, sha256_instantanea, casos[]}`; 54–60 `v4-XX` cases: at least 30 answerable (≥6 per SIN family: ley, decreto, resolución, disposición, dictamen) with `resultado_esperado: "respuesta_con_evidencia"`, non-empty `contenido_minimo`, `evidencia_faltante: null`, non-empty `evidencia_requerida`; at least 16 insufficient-evidence cases (≥3 per family) with `resultado_esperado: "evidencia_insuficiente"`, `contenido_minimo: null`, non-empty `evidencia_faltante`, `evidencia_requerida: []`, non-empty `evidencia_parcial`; at least 6 out-of-scope cases with `resultado_esperado: "fuera_de_alcance"`, `categoria: "fuera_de_alcance"`, `habilidades: ["fuera_de_alcance"]`, `contenido_minimo: null`, `evidencia_faltante: null`, `evidencia_requerida: []`, `evidencia_parcial: []`, non-empty `justificacion`. Anchors keep the v2/v3 fields (`documento`, `pagina_pdf`, `ubicacion`, `ancla_de_control`, `pdf_sha256`, `enlace`, or `celda` + `registro_cotejo`), are checked offline against `corpus-cierre-sin.json.gz`, and normalized questions and `ancla_de_control` anchors are unique and disjoint from v1/v2/v3, development, historical banks and thematic development evaluations. Corpus revision and snapshot hash are read dynamically from the development registry and v3 manifest. Offline verifier (prints only counts and hash, never questions): `python -X utf8 scripts/verificar_bancos_evaluacion_sin.py --version 4 --banco <bank-v4.json>`.
- **Pre-registration JSON** (in `docs/evaluacion-bancos/`, created by #19; verified, never modified by the evaluator): `version`, `fecha_utc` (ISO with timezone), `banco_sha256` (bank bytes with CRLF→LF), `n`, `estratos` (`por_categoria_resultado` keyed `"categoria|resultado_esperado"` and `por_habilidad`), `revision_corpus`, `sha256_instantanea`, `commit` (40 hex), `coleccion` (`sin_judicial_fc6504b8a67a5cc9311bce2c`), `proveedor` (`opencode_go`), `modelos` (`generador`, `juez`), `prompts` (`generador_sha256`, `juez_sha256`, `juez_rubrica_version`), `configuracion` (`presupuesto_pasajes: 5`, `max_busquedas: 4`, `hibrida: true`, `reintentos_juez: 2`; the verifier requires the first three), `tarifas` (`fuente`, `fecha`), `metricas` (`primaria`, `secundarias`), `bancos_previos_sha256` (v1/v2/v3 banks and development registry) and `declaracion_ceguera`. A versioned Markdown summary mirrors it. Before any provider call the evaluator aborts with `ErrorPreregistro` on bank hash mismatch, `n`/strata mismatch, dirty Git tree, commit mismatch, physical collection mismatch, or provider/model/prompt-hash/rubric mismatch. `rag_sin.evaluacion_v4.verificar_preregistro` accepts injected commit/clean/collection/metadata for tests without Git or Qdrant.
- **Blind holdout** (`OPENCODE_API_KEY` comes from the process environment exported by the orchestrator; never read from `.env.local` by the runner and never printed; requires a clean Git tree at the pre-registered commit):

```powershell
$env:SIN_PROVIDER = 'opencode_go'
python -X utf8 scripts/evaluar_respuestas_sin.py --holdout-v4 <private-path>/banco-holdout-v4.json --preregistro docs/evaluacion-bancos/preregistro-v4.json --output .data/cierre-sin/holdout-v4.json --workers 1
```

  Up to 2 judge retries per case (`reintentos_juez = 2` by default, `--reintentos-juez 0..2`) only for invalid or misaligned judge output, with a correction note appended to the `user` message containing the previous validation error; the evaluated response is never regenerated and every attempt stays in `auditor[]` and in `juez_intentos`/`juez_reintentos`. A final provider/judge error becomes a case error and marks `degradada: true` with `motivos_degradada` while the run continues. Atomic checkpoint after each row. A complete existing output (N rows) is never overwritten; only `--nueva-version` with a pre-registration `version` different from the previous run allows it. An incomplete output resumes only missing cases without retrying existing rows (not even failed ones) and records `reanudaciones`/`reanudaciones_utc`. Metadata records UTC date, commit, embedded pre-registration and version, `banco_sha256`, revision/snapshot, dependencies, generator/judge models with family and prompt hash, rates, configuration and collection. Out-of-scope rows skip `posiciones_evidencia` and record `resultado_esperado` and `fuera_de_alcance_ok` (`tipo == "fuera_de_alcance"` or abstention with no claims); row groups are `respondible`, `insuficiencia`, `fuera_de_alcance`.

- **Fake dry run on a synthetic bank** (never on the real holdout; synthetic pre-registration declares `proveedor: "fake"` and a test commit):

```powershell
$env:SIN_PROVIDER = 'fake'
python -X utf8 scripts/verificar_bancos_evaluacion_sin.py --version 4 --banco .data/holdout-sintetico/banco-v4.json
python -X utf8 scripts/evaluar_respuestas_sin.py --holdout-v4 .data/holdout-sintetico/banco-v4.json --preregistro .data/holdout-sintetico/preregistro-v4.json --output .data/cierre-sin/holdout-v4-dry-run.json
```

- **Clean profile** over the exposed dev/regression bank (80 historical regressions + 40 v2 answerables + 20 v3 insufficiencies via `final_bank(3)`, labelled `dev`, `regresion`, `dev (insuficiencia)`). It requires a clean Git tree at the recorded commit; `--workers` defaults to 2 and is capped at 2; no resume (existing output aborts); no retries (`reintentos_juez = 0`); one HTTP client per task for real providers. Valid only with 0 errors, 0 provider failures, at least one call and 100 % of calls with non-empty usage and cost; otherwise `degradada: true` with `motivos_degradada` (a fake dry run is degraded because the fake provider reports no usage or cost). No pre-registration is used. With the local index at `.data/cierre-sin/qdrant-final` and the FastEmbed cache at `.data/fastembed` (a worktree may link `.data` to the shared directory; `.data` is Git-ignored), the reproducible command is:

```powershell
$env:SIN_PROVIDER = 'opencode_go'
$env:SIN_GENERATION_MODEL = 'deepseek-v4.1-flash'
$env:SIN_JUDGE_MODEL = 'claude-haiku-5-5'
$env:SIN_OPENCODE_SESSION = 'rag-sin-clean-v4-20261221'  # stable per-run id
$env:HF_HUB_OFFLINE = '1'
$env:SIN_BUDGET_MAX_USD = '0.6'  # optional per-run safety cap
# OPENCODE_API_KEY and OPENCODE_GO_BASE_URL exported to the process environment from the hub's .env.local; never printed or versioned
python -X utf8 scripts/evaluar_respuestas_sin.py --perfil limpio --output .data/cierre-sin/corrida-limpia-v4.json --workers 2
```

  Requires a clean Git tree and records the commit; `--workers` defaults to 2 and is capped at 2; no resume (existing output aborts); 2 judge retries by default (`reintentos_juez = 2`, `--reintentos-juez 0..2`; only for invalid or misaligned judge output, with correction note); one HTTP client per task for real providers. Valid only with 0 errors, 0 generation failures, 0 transport failures, at least one call and 100 % of calls with non-empty usage and cost; otherwise `degradada: true` with `motivos_degradada`. Judge format retries that end in a valid audit do not degrade the run. A fake dry run is degraded because the fake provider reports no usage or cost. No pre-registration is used.

  The first result and its reading are in the Spanish [v4 clean-profile report](../evaluacion-limpia-v4-sin.md); the post-fix confirmation run is in [evaluacion-limpia-confirmacion-v4-sin.md](../evaluacion-limpia-confirmacion-v4-sin.md). Both are consolidated in the [final v4 report](../evaluacion-final-v4-sin.md). If the run ends `degradada`, its figures are not presented as normal conditions and what failed is documented; an allowed second attempt must use a new output file and is documented alongside the first.

- **Outputs and metrics**: every run writes the JSON plus a sibling Markdown report (`<output>.md`) from `rag_sin.reporte.generar_markdown_v4(reporte)`. The JSON carries `resumen` and breakdowns `por_grupo`, `por_categoria`, `por_resultado_esperado`, `por_habilidad`: `primaria` (judge `correcta` over N with 95 % Wilson CI), `secundarias` (`respondibles_completa_y_respaldada`, `recuperacion_top5`, `insuficiencias_correctas`, `fuera_de_alcance_sin_inventar`), `discrepancias_citas` (provenance and index-citation discrepancies; target 0), `tasa_error`, `latencia_api_ms` (p50/p95 over HTTP 200), `tokens.generacion` and `tokens.auditoria` (totals and per-case average), `costo` (`usd`, `completo`, `cota_inferior`), `usage_opencode`, `fallos_proveedor` (informational, total and per stage), `fallos_transporte` (total and per stage: failed calls whose message mentions HTTP, timeout, connection or unusable JSON), `fallos_auditoria_formato` (audit failures that are not transport failures) and `llamadas` usage/cost/attempts/retries/failures of the judge. It also lists `errores` per case (`id`, `etapa`, `clase`, `mensaje`), `degradada`, `motivos_degradada`, `completa` and `condiciones`. Generated tables contain no hand-copied numbers.

### Robustness note (2026-12-21)

- **Reasoning disabled for DeepSeek on OpenCode Go:** for any model whose name starts with `deepseek` (including the default generator `deepseek-v4.1-flash`), the OpenCode Go adapter sends `"thinking": {"type": "disabled"}` in the request body; this keeps the v3 "DeepSeek Flash without reasoning" condition and avoids `finish_reason=length` truncation with `max_tokens=2000`. For `claude`, `gpt` or `glm` models `thinking` is not sent (`claude-haiku-5-5` rejects it with HTTP 400).
- **v4 judge retries:** the judge may retry up to 2 times per case (`REINTENTOS_V4 = 2`) only when its output is invalid or misaligned; the measuring instrument is retried and the evaluated response is never regenerated. Each retry reuses `construir_mensajes` and appends a correction note with the previous validation error to the `user` message, without changing the `system` message, `PROMPT_JUEZ` or `HASH_PROMPT`. Every attempt is recorded in `auditor[]` and counted in `juez_intentos` and `juez_reintentos`. Holdout and clean profile default to 2 and accept `--reintentos-juez 0..2`; legacy `--final` remains at 0.
- **v4 degradation reasons:** a run is degraded by final per-case errors (`errores > 0`), generation failures (`fallos_proveedor.por_etapa.generacion > 0`), transport failures in any stage (`fallos_transporte > 0`, counting failed attempts with HTTP, timeout, connection or unusable JSON), resumptions, an incomplete run and, in the clean profile, calls without usage or cost. A judge format failure resolved by retries no longer degrades the run; `fallos_proveedor` (total and per stage) and `fallos_auditoria_formato` remain in the report as operational information.

## MCP tool-use evaluation

`rag_sin.mcp_eval` + `scripts/evaluar_mcp_tool_use_sin.py` evaluate tool use of `rag-sin-mcp` over stdio with a frozen 26-task bank (`mcp-v1`: filtered search, passage lookup, cited answers, insufficient evidence, out-of-scope and error recovery). The harness drives an OpenCode Go model with OpenAI tool calling, or a deterministic scripted model without network, and records tool selection, argument validity, task success with 95 % Wilson CIs, error classes (`proveedor`, `protocolo`, `herramienta`, `modelo`, `tope`), calls, input/output tokens, per-task latency p50/p95 and `usage.opencode.list_cost` cost per model and category. Full schema, deterministic rules and scripted mode are in [docs/mcp.md](../mcp.md#evaluación-de-tool-use) (Spanish source of truth).

The bank stays private before the run with a SHA-256 manifest, is verified offline/with real MCP tools without a model, and is published afterwards as an **open benchmark** (not a blind holdout) under `docs/evaluacion-bancos/`. The report is generated from JSON. Real run:

```powershell
$env:SIN_PROVIDER = 'opencode_go'
$env:SIN_QDRANT_PATH = '.data/cierre-sin/qdrant-final'
$env:SIN_INDEX_ALIAS = 'sin_portafolio_recuperacion'
$env:SIN_HYBRID_SEARCH = '1'
$env:HF_HUB_OFFLINE = '1'
$env:SIN_GENERATION_MODEL = 'deepseek-v4.1-flash'
$env:SIN_JUDGE_MODEL = 'claude-haiku-5-5'
python -X utf8 scripts/evaluar_mcp_tool_use_sin.py --modelos deepseek-v4.1-flash,claude-haiku-5-5 --banco <private-path>/banco-mcp-v1.json --salida-json docs/datos/evaluacion-mcp-sin.json --salida-md docs/evaluacion-mcp-sin.md --tope-usd 0.6
```

`OPENCODE_API_KEY` is exported into the process environment (never printed or committed). Without it the CLI exits with status 2 and reports "corrida real pendiente de clave OpenCode Go". `--tope-usd` / `SIN_BUDGET_MAX_USD` caps the shared agent budget and is passed to the MCP server as its own cap; server-side `responder_con_citas` provider calls are captured separately from MCP stderr logs and reported alongside the agent cost. Offline validation: `make mcp-eval` (or its Python equivalent `python -X utf8 scripts/evaluar_mcp_tool_use_sin.py --verificar-banco --banco docs/evaluacion-bancos/banco-mcp-v1.json --manifiesto docs/evaluacion-bancos/manifiesto-mcp-v1.json`). Results: [evaluacion-mcp-sin.md](../evaluacion-mcp-sin.md) (Spanish + English summary) and [datos/evaluacion-mcp-sin.json](../datos/evaluacion-mcp-sin.json). N = 26 tasks, 2 models, one current run per model (commit `dcd4880`, agent `list_cost` USD 0.077150, combined USD 0.086122): Wilson intervals are wide and the open bank is neither a blind holdout nor an exhaustive benchmark. The first run (commit `7c791bd`), affected by a harness bug in `tool` messages for Anthropic fixed in `dcd4880`, is preserved as a [preliminary annex](../evaluacion-mcp-sin-preliminar.md) and [preliminary JSON](../datos/evaluacion-mcp-sin-preliminar.json).

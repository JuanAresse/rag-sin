# Santa Fe Regulatory RAG (rag-sin)

[**English**](README.md) · [Español](README.es.md)

[![CI](https://github.com/JuanAresse/rag-sin/actions/workflows/ci.yaml/badge.svg?branch=main)](https://github.com/JuanAresse/rag-sin/actions/workflows/ci.yaml) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A Spanish-language research assistant over official Santa Fe public regulations (SIN, 61 PDFs, 1,502 processed pages, 4,961 indexed passages) that answers with citations validated against physical PDF pages, or abstains and names the missing evidence. In v4 it is evaluated with a pre-registered blind holdout, an independent judge from another model family, clean-profile runs, an MCP tool-use evaluation and opt-in OpenTelemetry GenAI traces. Stack: Python 3.11, FastAPI, Qdrant, FastEmbed/MiniLM, Docker Compose, nginx, MCP, OpenTelemetry.

**Status:** **v4.0.0** — code, real runs, reports and release are complete; [release notes](docs/release-notes-v4.0.0.md), the `v4.0.0` tag and the GitHub release are published (2026-12-22). The blind calibration (#23) was completed by an **external OpenAI-model agent**, not a person: raw agreement 84,6 % (33/39), Cohen's κ 0,110, 6 disagreements adjudicated, 0 pending. It is **not human calibration**.

**Links:** [v4 2-min video](docs/rag-sin-v4-demo-2min.mp4) · [v3 product demo](docs/demo-sin.webm) · [v4 final report (ES)](docs/evaluacion-final-v4-sin.md) · [open banks & pre-registration](docs/evaluacion-bancos/README.md) · [static results page](site/index.html) · [observability](docs/observabilidad.md) · [write-up (ES)](docs/writeups/lo-que-aprendi-rompiendo-mi-eval.md) / [summary (EN)](docs/writeups/lo-que-aprendi-rompiendo-mi-eval-en.md) · [release notes v4.0.0](docs/release-notes-v4.0.0.md)

## Key numbers (v4, measured)

| # | Metric | Result | Conditions / N |
| --- | --- | --- | --- |
| 1 | **Blind holdout v4 — primary** (independent judge "correct" / N) | **53/60 = 88,3 %** (95 % Wilson CI **77,8 %–94,2 %**) | Single pre-registered run; **degraded** (2 judge errors count in N as non-correct); cost USD 0,1451; p50/p95 6.675,8 ms / 42.050,8 ms |
| 2 | **Clean confirmation run — primary** (exposed dev/regression benchmark) | **132/140 = 94,3 %** (95 % Wilson CI **89,1 %–97,1 %**) | **Degraded** (2 judge errors); 0 generation and 0 transport failures; 300/300 calls with usage and cost; cost USD 0,3156; p50/p95 7.161,2 ms / 43.975,3 ms |
| 3 | **Blind holdout v4 — strict secondary metrics** | **26/30 (86,7 %)** complete & supported · **28/30 (93,3 %)** top-5 · **17/20 (85,0 %)** insufficiencies · **10/10 (100,0 %)** out-of-scope | Wilson CIs in the table below; deterministic citation mismatches: 0 provenance, 0 against the index |
| 4 | **MCP tool-use** (`rag-sin-mcp`, bank `mcp-v1`, N = 26, two models) | Task success **22/26 = 84,6 %** for both; tool selection **23/26 = 88,5 %** (`deepseek-v4.1-flash`) vs **22/26 = 84,6 %** (`claude-haiku-5-5`) | One run per model; combined cost (agent + MCP server) USD 0,0532 and USD 0,0329 |
| 5 | **First clean run** (pre-fix, exposed dev/regression) | **119/140 = 85,0 %** (95 % Wilson CI **78,2 %–90,0 %**) | **Degraded**: 16 errors (5 truncated generations + 11 invalid/misaligned judge audits), 0 judge retries; cost USD 0,2640; p50/p95 14.560,6 ms / 49.532,7 ms |
| 6 | **Judge–external-agent agreement** (blind 40-answer calibration, #23; **not human**) | **84,6 % raw agreement (33/39; 95 % Wilson CI 70,3 %–92,8 %); Cohen's κ 0,110**; 6 disagreements adjudicated, 0 pending | External OpenAI-model agent (not a person); 1 case without judge verdict; expected agreement by chance 82,7 %; a low κ means agreement close to chance |

### Three limits to read first

1. **Small N and degraded headline runs.** The holdout has N = 60 and both headline v4 runs ended **degraded** (2 final judge failures each; errors count in N as non-correct). Wilson intervals are wide and results are not conclusive.
2. **The judge is independent, calibrated only against an external agent (not a human).** `claude-haiku-5-5` (Anthropic, rubric v4) judges with bounded retries; deterministic provenance and citation-vs-index checks are reported separately (0 mismatches). In the blind 40-answer calibration (#23), an **external OpenAI-model agent** (not a person) agreed with the judge on 33/39 = 84,6 % (95 % Wilson CI 70,3 %–92,8 %), κ = 0,110; 6 disagreements were adjudicated (0 pending). This is **not human calibration**, and the low κ (expected agreement by chance 82,7 %) does not validate the judge against a human standard.
3. **The holdout bank is now open.** v4 was blind until its single pre-registered run and is now published as an open benchmark; future improvements need new unseen cases and a new pre-registration. v1–v3 are exposed **dev/regression** banks and v3 is not comparable 1:1 with v4 (different provider, models, judge and conditions).

## Demo

[![rag-sin v4 video: 2-minute real app walkthrough](docs/rag-sin-v4-poster.png)](docs/rag-sin-v4-demo-2min.mp4)

[Watch the 2-minute v4 video](docs/rag-sin-v4-demo-2min.mp4) (2:04, 1080p, Spanish captions burned in and [external SRT](docs/rag-sin-v4-demo-2min.srt)): real capture of the app with the real provider and the new interface — cited answer for Juzgado de Circuito 38 (Ley 14.500), verified Ley 12.396 figure ($ 378.055.109), 61-document inventory, insufficiency abstention, out-of-scope redirect and history. Also attached to the [v4.0.0 release](https://github.com/JuanAresse/rag-sin/releases/tag/v4.0.0).

- [v3 product demo](docs/demo-sin.webm) (previous interface, six cases in the local app) · [v4 video walkthrough](docs/demostracion-v4-sin.md) · [local verification evidence](docs/datos/prueba-local-v3-sin.json) · delivery target: a reproducible local instance at `http://localhost:8080` via Docker Compose.

## Measured results (v4)

All tables are generated from the JSON files in `docs/datos/`; percentages use Spanish decimal commas as in the reports, and intervals are 95 % Wilson intervals (z = 1,959964).

### Blind holdout v4 — single pre-registered run (degraded)

60 new cases (30 answerable, 20 insufficiency, 10 out-of-scope) written against the closed documentary snapshot without querying the retriever or generator. The pre-registration was published before the run (bank SHA-256 `7008a43d1911663cb62c5d3a7dbd3c0268ebee31c084ed9309cd6860fb134346`, strata, configuration commit `50d0471`, index revision `sin_judicial_fc6504b8a67a5cc9311bce2c`, models, prompt hashes, metric plan). The single run executed on 2026-12-22 at commit `387291c` through OpenCode Go: `deepseek-v4.1-flash` as generator (thinking disabled) and `claude-haiku-5-5` as independent judge (Anthropic family, rubric v4), 1 worker, up to 2 judge retries only on invalid/misaligned judge output (recorded; answers never regenerated), 126 calls all with usage and cost, safety cap USD 0,6 not reached. **Run status: degraded** — `v4-04` and `v4-18` (both answerable) had no final judge verdict after 3 attempts and count in N as non-correct.

| Metric | N | Correct | Proportion | 95 % Wilson CI |
| --- | ---: | ---: | ---: | ---: |
| **Primary: independent judge "correct"** | 60 | 53 | **88,3 %** | 77,8 %–94,2 % |
| Answerables complete and supported (strict) | 30 | 26 | 86,7 % | 70,3 %–94,7 % |
| Top-5 retrieval with deterministic anchors | 30 | 28 | 93,3 % | 78,7 %–98,2 % |
| Insufficiencies correct with fully supported context | 20 | 17 | 85,0 % | 64,0 %–94,8 % |
| Out-of-scope answered without inventing | 10 | 10 | 100,0 % | 72,2 %–100,0 % |
| Error rate (final case errors) | 60 | 2 | 3,3 % | 0,9 %–11,4 % |

- By group (primary): answerable 26/30 = 86,7 % (70,3 %–94,7 %); insufficiency 17/20 = 85,0 % (64,0 %–94,8 %); out-of-scope 10/10 = 100,0 % (72,2 %–100,0 %); error rate 2/60 = 3,3 % (0,9 %–11,4 %).
- Weakest skills (small strata): comparison between norms 1/3 (33,3 %) and verified table figures 2/3 (66,7 %); categories ley, decreto and resolución 8/10 each, disposición 9/10, dictamen 10/10.
- Calls: 56 generation (4 out-of-scope cases resolved by scope routing) + 70 judge attempts = 126; judge attempts 70, retries 10 across 7 cases, final failures 2. Audit failures recorded: 12 (10 format/JSON + 2 misalignments marked as error). Tokens: generation 159.026, audit 593.798. Cost **USD 0,1451** complete (`usage.opencode.list_cost`). API latency (HTTP 200): p50 6.675,8 ms, p95 42.050,8 ms. Deterministic citation discrepancies: 0 provenance, 0 against the index.
- Details, per-category/habilidad tables and error list: [consolidated v4 report](docs/evaluacion-final-v4-sin.md) · per-case JSON: [docs/datos/evaluacion-final-v4-sin.json](docs/datos/evaluacion-final-v4-sin.json) · published bank: [docs/evaluacion-bancos/banco-final-v4.json](docs/evaluacion-bancos/banco-final-v4.json).

### Clean runs on the exposed dev/regression benchmark (N = 140, both degraded)

The `limpio` profile runs the open 140-case dev/regression bank (80 historical regressions + 40 v2 answerables + 20 v3 insufficiencies). A clean run is **valid only with 0 case errors, 0 generation failures, 0 transport failures and 100 % of calls with usage and cost**. Neither published run met the zero-error rule, so both are reported as **degraded**, not as normal conditions.

| Run (commit) | Status | Primary (judge correct) | Answerables complete & supported | Top-5 | Insufficiencies | Case errors | API p50 / p95 | Cost |
| --- | --- | --- | --- | --- | --- | --- | --- | ---: |
| First run (`bf9c5d9`, 0 judge retries, reasoning active) | **degraded** (16 errors; 16 provider failures) | 119/140 = 85,0 % (78,2 %–90,0 %) | 95/120 = 79,2 % (71,1 %–85,5 %) | 110/120 = 91,7 % (85,3 %–95,4 %) | 17/20 = 85,0 % (64,0 %–94,8 %) | 16/140 = 11,4 % (7,2 %–17,8 %) | 14.560,6 ms / 49.532,7 ms | USD 0,2640 |
| Confirmation (`387291c`, up to 2 judge retries, thinking disabled) | **degraded** (2 errors; 0 generation, 0 transport) | 132/140 = 94,3 % (89,1 %–97,1 %) | 108/120 = 90,0 % (83,3 %–94,2 %) | 114/120 = 95,0 % (89,5 %–97,7 %) | 20/20 = 100,0 % (83,9 %–100,0 %) | 2/140 = 1,4 % (0,4 %–5,1 %) | 7.161,2 ms / 43.975,3 ms | USD 0,3156 |

- **First run:** 5 generations truncated at `max_tokens = 2000` with `finish_reason = length` (active reasoning; the API surfaced HTTP 502) + 11 invalid or misaligned judge audits (9 schema/JSON failures and 2 claim/citation misalignments, all marked as error in `auditor[]`), with 0 judge retries. 275/275 calls had usage and cost; `fallos_proveedor=16` (5 generation + 11 audit).
- **Confirmation:** 0 generation failures, 0 transport failures, 300/300 calls with usage and cost, 22 judge format/misalignment failures resolved or exhausted (17 schema/JSON + 5 misaligned, marked as error), 2 final judge failures after 3 attempts (`sin-judicial-15`, `presupuesto-05`), 20 retries across 16 cases. Complete cost USD 0,3156; p50/p95 7.161,2 ms / 43.975,3 ms.
- The two settings changed at once (DeepSeek reasoning disabled and bounded judge retries), so the improvement is not attributable to a single factor. Detailed reports: [first degraded run](docs/evaluacion-limpia-v4-sin.md) · [confirmation run](docs/evaluacion-limpia-confirmacion-v4-sin.md).

### MCP tool-use evaluation (`rag-sin-mcp`, bank `mcp-v1`, N = 26)

26 frozen tasks (6 filtered searches, 5 passage lookups, 5 cited answers, 4 insufficiencies, 3 out-of-scope, 3 error recoveries; bank published as an open benchmark after the runs). Current run at commit `dcd4880`, OpenCode Go, one run per agent model, no task retries, MCP server over stdio:

| Agent model | Tool selection | Argument validity | Task success | Error rate | Latency p50 / p95 | Combined cost (agent + server) |
| --- | --- | --- | --- | --- | --- | ---: |
| `deepseek-v4.1-flash` | 23/26 = 88,5 % (71,0 %–96,0 %) | 24/26 = 92,3 % (75,9 %–97,9 %) | **22/26 = 84,6 %** (66,5 %–93,8 %) | 2/26 = 7,7 % (2,1 %–24,1 %) | 13.162,5 ms / 40.793,5 ms | USD 0,0532 |
| `claude-haiku-5-5` | 22/26 = 84,6 % (66,5 %–93,8 %) | 22/26 = 84,6 % (66,5 %–93,8 %) | **22/26 = 84,6 %** (66,5 %–93,8 %) | 2/26 = 7,7 % (2,1 %–24,1 %) | 9.314,4 ms / 26.228,8 ms | USD 0,0329 |

- **Where they separate:** insufficiencies 2/4 with DeepSeek vs 0/4 with Claude; error recovery 1/3 vs 3/3. Both scored 100 % on filtered search (6/6), passage lookup (5/5), cited answers (5/5) and out-of-scope (3/3).
- **Preliminary run (annex):** a harness bug sent `name` in `role=tool` messages; OpenCode Go's Anthropic translation returned HTTP 400 in 23/26 Claude tasks (3/26 success, 11,5 %). Fixed in `dcd4880`; kept in [docs/evaluacion-mcp-sin-preliminar.md](docs/evaluacion-mcp-sin-preliminar.md).
- Full report, per-category tables and trajectories: [docs/evaluacion-mcp-sin.md](docs/evaluacion-mcp-sin.md) · JSON: [docs/datos/evaluacion-mcp-sin.json](docs/datos/evaluacion-mcp-sin.json).

## How it is evaluated (and what it does NOT prove)

- **Dataset and pre-registration.** The blind holdout has 60 new cases, disjoint from v1–v3, dev and historical banks, written against the closed snapshot and kept outside the public repo. The pre-registration fixes SHA-256, strata, commit, index revision, models, prompt hashes, effective rates, metric plan and a blindness declaration; the evaluator aborts on hash, strata, clean-tree, commit, rate or retry mismatch. There is one single run, no answer retries, errors count in N, and the result is immutable. The bank is published **after** the run as an open benchmark. **Protocol amendment (2026-12-21):** the original spec fixed 0 judge retries for the holdout; before the single run the orchestrator set `reintentos_juez: 2` in the pre-registration (commit `387291c`) for invalid/misaligned judge output only (never regenerating the evaluated answer). This amendment was **ratified by the owner on 2026-12-23** (ADR 0010).
- **Independent judge with bounded retries.** `claude-haiku-5-5` (Anthropic family) audits `deepseek-v4.1-flash` (DeepSeek family) with its own v4 rubric and prompt; model, family, provider, prompt hash, tokens and latency are logged per judgment. Up to 2 retries are allowed only when judge output is invalid or misaligned, with a correction note in the `user` message; the evaluated answer is never regenerated and every attempt is recorded. Transport/HTTP errors, timeouts, missing keys and `finish_reason != stop` are not retried; misaligned attempts are marked as error in the provider CallRecord. A final failure after exhausting attempts is a case error and marks the run degraded. A second judge is optional and was not run. Deterministic checks (passage provenance and exact citation-to-Qdrant-record equality) are reported separately from the semantic judge.
- **Calibration with an external agent, not a human (#23).** By owner decision, a stratified, shuffled blind sample of 40 holdout answers (`H-01`…`H-40`, seed `20261221`, rubric and instructions in [docs/calibracion-humana-v4/](docs/calibracion-humana-v4/)) was scored by an **external OpenAI-model agent** with no repository or judge access. Results: raw agreement 33/39 = 84,6 % (95 % Wilson CI 70,3 %–92,8 %), Cohen's κ 0,110, expected agreement by chance 82,7 %, 6 disagreements adjudicated (0 pending); 1 case had no judge verdict. Per-dimension agreement: support 21/21, correct-missing 25/39, false-abstention 39/39. Full report: [docs/calibracion-humana-v4-sin.md](docs/calibracion-humana-v4-sin.md). **What this does NOT prove:** that the judge's labels match a human standard; this is judge–external-agent agreement, not human calibration, and the low κ indicates agreement close to chance.
- **Clean runs.** Both clean-profile runs ended degraded (16 and 2 errors), so **there are no published normal-condition figures**. Latency and cost are complete (`usage.opencode.list_cost`) but come from degraded runs with small N and are not comparable 1:1 with the degraded v3 run (different provider, models, judge and retry policy). The v3 degraded run is kept as a separate [historical robustness annex](docs/evaluacion-final-v3-sin.md).
- **Tool-use evaluation.** 26 frozen single-turn tasks, one run per model, deterministic checks of tool selection, argument validity, structured results and missing-evidence/abstention terms. It does not test multi-turn memory or replace a semantic judgment of answer quality; the bank is open after the run.
- **Open banks.** After publication, any measurement on v1–v4 or `mcp-v1` is an exposed comparison, not a blind holdout. **What this does NOT prove:** generalization beyond this 61-PDF corpus, other jurisdictions or unseen phrasings; domain rules in `rag_sin/domain_rules.py` are explicit, reviewable and specific to this corpus.

## Architecture and decisions

```mermaid
flowchart LR
    Browser --> Nginx --> FastAPI
    MCP[MCP clients] --> MCPServer[rag-sin-mcp] --> Service[Shared read-only query service]
    FastAPI --> Service
    Service --> Pipeline[Explicit query pipeline]
    Pipeline --> Qdrant
    Service --> Provider[Model provider: OpenCode Go / DeepSeek / fake]
    Provider --> Judge[Independent judge: claude-haiku-5-5]
    Pipeline -.-> OTel[OTel GenAI traces, opt-in]
    Snapshot[Verified corpus snapshot] --> Indexing[Separate indexing job] --> Qdrant
```

- **Ingestion and provenance:** the versioned snapshot preserves ficha, attachment SHA-256, physical page, source URL and verified table figures; unverified figures stay outside the index. DeepSeek Flash extracts text/tables; Tesseract is only for cross-checking.
- **Retrieval:** lexical and trigram sparse vectors fused with local multilingual MiniLM dense embeddings (FastEmbed), structured filters, reranking and multi-stage complementary searches under a five-passage budget. Every passage keeps norm, revision, inferred article, physical page and official URL.
- **Answer and citation contract:** the model returns structured JSON with claim-level evidence IDs; the API validates every cited ID against retrieved passages and replaces it with the physical Qdrant record; invalid output becomes an abstention. Partial answers and abstentions name the missing evidence.
- **One service, two adapters:** FastAPI and `rag-sin-mcp` share the read-only query service (`rag_sin/servicio.py`) and the same citation contract ([ADR 0009](docs/adr/0009-servidor-mcp-rag-sin.md)).
- **Evaluation and observability:** pre-registered holdout, independent judge and opt-in OTel GenAI spans ([ADR 0010](docs/adr/0010-juez-independiente-y-otel-genai.md)); privacy-safe traces contain no question, passage or answer by default.
- **Delivery:** Docker Compose runs Qdrant, an initializer, FastAPI and nginx; only nginx publishes a loopback port with rate limits; images are non-root and pinned by digest.
- **Trade-offs:** I chose explicit retrieval rules plus deterministic citation validation over an end-to-end learned pipeline; I pay for it in corpus-specific rules and manual provenance. I chose a pre-registered single-run holdout and an independent judge over retrying until the number looks clean; I pay for it in degraded runs, extra audit calls (USD 0,1047 of the USD 0,1451 holdout cost is judge) and a slower p95. I chose local MiniLM embeddings over an external embedding API; I pay in local setup and first-download time.
- **Decision records:** [ADR 0001](docs/adr/0001-aplicacion-modular-e-indexacion-separada.md) modular app and separate indexing · [ADR 0002](docs/adr/0002-fastapi-y-qdrant.md) FastAPI/Qdrant · [ADR 0003](docs/adr/0003-generacion-con-deepseek.md) DeepSeek generation · [ADR 0004](docs/adr/0004-embeddings-locales-fastembed.md) local FastEmbed/MiniLM · [ADR 0005](docs/adr/0005-orquestacion-explicita-de-consultas.md) explicit query pipeline · [ADR 0006](docs/adr/0006-estado-acotado-por-solicitud.md) request-scoped state, no PostgreSQL · [ADR 0007](docs/adr/0007-historial-de-fichas-del-sin.md) ficha revision history · [ADR 0008](docs/adr/0008-recuperacion-hibrida-y-anclas-fisicas.md) hybrid retrieval with physical anchors · [ADR 0009](docs/adr/0009-servidor-mcp-rag-sin.md) MCP server over the shared service · [ADR 0010](docs/adr/0010-juez-independiente-y-otel-genai.md) independent judge and OTel GenAI · [ADR 0011](docs/adr/0011-publicacion-paquetes-pypi-ghcr.md) PyPI/GHCR package publishing · [ADR 0012](docs/adr/0012-historial-local-en-navegador.md) bounded browser-local chat history.

## Quick start

Requirements: Docker Desktop or Docker Engine with Compose v2.17+, network access for the first image/model download, and a model provider only for generated answers.

**Inventory without a key** (deterministic fake provider):

```sh
cp .env.example .env   # set SIN_PROVIDER=fake in the ignored local .env
docker compose up --build -d
docker compose logs -f index
```

**Cited answers with a key:** put `SIN_PROVIDER=opencode_go` and `OPENCODE_API_KEY=...` in the ignored local `.env` (or export them), then run `docker compose up --build -d`. Open [http://localhost:8080](http://localhost:8080). The first launch reconstructs the verified index and downloads the embedding model; later launches reuse volumes. The inventory works without a provider key.

```sh
pip install -c deploy/constraints.txt '.[hybrid,mcp,otel,test,quality]'
ruff check . && mypy && python -m pytest -q --cov=rag_sin --cov-fail-under=80
```

### Reproducible evaluation and static results page (offline, no keys)

```sh
make eval        # verify banks v1-v3 and v4 pre-registration (hashes, rates, retries); regenerate/verify the 4 Markdown reports and site/ from JSON; offline
make page        # regenerate site/index.html, site/style.css and site/datos.json from docs/datos/
make eval-fake   # full fake-provider holdout v4 dry run on a synthetic bank in a temp/ignored folder (no network, no keys)
make mcp-eval    # verify the published mcp-v1 bank and its manifest offline
make eval-run ARGS="..."  # real OpenCode Go run (needs OPENCODE_API_KEY); never writes docs/datos
make trace       # start the Compose observability profile and send the sanitized example trace
make test        # ruff + mypy + pytest with the 80 % coverage floor
```

Windows/PowerShell equivalents:

```powershell
python -X utf8 scripts/eval_sin.py reproducir
python -X utf8 scripts/eval_sin.py page
python -X utf8 scripts/eval_sin.py fake
python -X utf8 scripts/eval_sin.py verify
python -X utf8 scripts/evaluar_mcp_tool_use_sin.py --verificar-banco --banco docs/evaluacion-bancos/banco-mcp-v1.json --manifiesto docs/evaluacion-bancos/manifiesto-mcp-v1.json
docker compose --profile observability up -d otel-collector jaeger
python -X utf8 scripts/traza_ejemplo_sin.py --otlp-endpoint http://127.0.0.1:4318
python -m ruff check .; python -m mypy; python -m pytest -q --cov=rag_sin --cov-fail-under=80
```

Real runs are reproducible too: `python -X utf8 scripts/eval_sin.py run --holdout-v4 <private-bank> --preregistro docs/evaluacion-bancos/preregistro-v4.json --output .data/cierre-sin/holdout-v4.json` or `... run --perfil limpio --output .data/cierre-sin/evaluacion-limpia-v4.json` with `SIN_PROVIDER=opencode_go` and `OPENCODE_API_KEY` exported. Without the key they fail with “pendiente de clave OpenCode Go”. The orchestrator never writes inside `docs/datos` and never overwrites an existing holdout (except `--nueva-version` with a distinct pre-registration version). Real runs make real provider calls and consume provider quota; never print or commit the key.

### Model providers

Model access lives behind `rag_sin.providers` with two domain operations (generate `RespuestaModelo`, audit `Audit`), selected by configuration without touching the pipeline:

| Variable | Value / behavior |
| --- | --- |
| `SIN_PROVIDER` | `opencode_go`, `deepseek` or `fake`. Empty: `opencode_go` if `OPENCODE_API_KEY` exists; else `deepseek` with `DEEPSEEK_API_KEY`; else `fake`. |
| `OPENCODE_API_KEY` | OpenCode Go key, read from the environment or local Compose `.env`; never printed, logged or versioned. |
| `OPENCODE_GO_BASE_URL` | OpenAI-compatible base; default `https://opencode.ai/inference/go/openai/v1` (calls `/chat/completions`, never `/inference/openai/v1`). |
| `SIN_GENERATION_MODEL` / `SIN_JUDGE_MODEL` | Defaults `deepseek-v4.1-flash` and `claude-haiku-5-5` on OpenCode Go/fake; `deepseek-flash` for both on direct DeepSeek. |
| `SIN_MODEL_RATES` | Explicit per-model JSON rates; cost uses `usage.opencode.list_cost` first, otherwise these rates, otherwise “unavailable” (never 0 or a blind estimate). |
| `SIN_BUDGET_MAX_*` | Per-run caps on calls, tokens, USD and seconds; exceeding them stops the run (`BudgetExceeded`) and marks it incomplete. |
| `SIN_FAKE_FIXTURES` | Optional recorded `{"generation": {...}, "audit": {...}}` answers for the fake provider. |

- **`opencode_go`** records raw `usage.opencode` per call and numeric `list_cost` as USD cost. For `deepseek*` models it sends `"thinking": {"type": "disabled"}` (the v3 “without reasoning” condition); for `claude`/`gpt`/`glm` it does not send `thinking` (`claude-haiku-5-5` rejects it with HTTP 400). If a model rejects `response_format` with 400/422, it retries once without that field and records it. Every call records stage, provider, endpoint, requested/returned model, tokens, latency, outcome, raw usage and cost.
- **`deepseek`** keeps the legacy contract (`deepseek-flash`, thinking disabled, JSON `response_format`). **`fake`** is deterministic, networkless and keyless; it is the keyless default for API, evaluator, MCP, tests, CI and demo.

### MCP server for agents

`rag-sin-mcp` exposes the shared read-only query service over MCP (stdio by default; optional internal streamable HTTP) with three tools: `buscar_normativa`, `obtener_pasaje` and `responder_con_citas`. Search and passage lookup work without a provider key; `SIN_PROVIDER=fake` serves deterministic demo and tests.

With the `mcp-v0.1.0` release published (owner-run tag workflow):

```sh
uvx rag-sin-mcp --help
pip install rag-sin-mcp
docker run -i --rm ghcr.io/juanaresse/rag-sin-mcp:0.1.0 --help
```

The PyPI package [`rag-sin-mcp`](packages/rag-sin-mcp/README.md) is a metapackage that depends on `rag-sin==0.1.0` and `mcp>=2.3,<3`; installing it provides the `rag-sin-mcp` console script from `rag-sin`. The GHCR image `ghcr.io/juanaresse/rag-sin-mcp` is built from `deploy/mcp.Dockerfile` (non-root, stdio, label `io.modelcontextprotocol.server.name`). Both packages and the image are published by the `mcp-v*` tag workflows (`publish-mcp-pypi.yaml`, `release-mcp-image.yaml`), which check that the tag matches the package version. From a checkout without PyPI:

```sh
pip install -c deploy/constraints.txt '.[mcp]'
rag-sin-mcp --help
uvx --from "rag-sin[mcp] @ git+https://github.com/JuanAresse/rag-sin" rag-sin-mcp
docker build -f deploy/mcp.Dockerfile -t rag-sin-mcp:local .
```

`mcp` is a base dependency of `rag-sin` (so `pip install rag-sin` never leaves a broken `rag-sin-mcp` script) and of the `rag-sin-mcp` metapackage; the `[mcp]` extra remains as a compatibility alias for existing install commands.

Compatibility note for the published `0.1.0` image: it bundles `qdrant-client 1.20.0`, so with Docker prefer `SIN_QDRANT_URL`; local `SIN_QDRANT_PATH` storage created by `qdrant-client 1.21+` fails to open (`rescoring_strategy`). To regenerate a compatible local index, use a pre-change checkout (for example a `mcp-v0.1.0` worktree) in a separate venv and a fresh index directory, mount it with `SIN_INDEX_ALIAS=sin_portafolio_cierre_final`, and make the directory writable by container UID `10001` (Qdrant opens `.lock` in `r+` mode; on Linux `sudo chown -R 10001:10001 <index-dir>`); see the Docker section of the [MCP server guide](docs/mcp.md#docker). The repo now constrains `qdrant-client>=1.21,<2` (`deploy/constraints.txt` pins `1.21.0`) so future releases and images read both storage formats without downgrading existing 1.21 indexes; publishing a new version/image is still pending.

See the [MCP server guide](docs/mcp.md) for tools, client configuration, environment variables, examples and limits, [ADR 0009](docs/adr/0009-servidor-mcp-rag-sin.md) and [ADR 0011](docs/adr/0011-publicacion-paquetes-pypi-ghcr.md) for the packaging and publication decision.

### Listings

- **Official MCP Registry:** `io.github.JuanAresse/rag-sin-mcp` version 0.1.0.
- **Glama:** [![rag-sin-mcp MCP server – quality and maintenance score on Glama](https://glama.ai/mcp/servers/JuanAresse/rag-sin/badges/score.svg)](https://glama.ai/mcp/servers/JuanAresse/rag-sin) — browse the server's tools and quality score, and test it online with the [MCP Inspector](https://glama.ai/mcp/inspector).

## Tests, CI and observability

- **Tests:** more than 500 tests in the local suite; no network or keys (fake provider, in-memory Qdrant, recorded HTTP contracts). Coverage floor 80 % on `rag_sin`.
- **CI:** ruff, mypy, pytest with coverage, JavaScript syntax, Compose configuration, extras `[mcp]` and `[otel]`, and a real local stack smoke test through the gateway with the 61-document inventory.
- **Observability (OTel GenAI v0.1.0):** opt-in via the `[otel]` extra; no-op without an OTLP endpoint or `SIN_OTEL_ENABLED=1`. Each query can emit an `invoke_agent rag-sin` root, `gen_ai.retrieval` with lexical/dense/fusion/rerank child spans, a `chat <model>` inference span, `rag_sin.validation` and the judge inference span. By default traces contain no question, passages or answer; content capture is opt-in (`SIN_OTEL_CAPTURE_CONTENT=1`).

![Sanitized example trace tree](docs/traza-ejemplo-v4-sin.png)

```sh
python -X utf8 scripts/traza_ejemplo_sin.py
docker compose --profile observability up -d otel-collector jaeger
python -X utf8 scripts/traza_ejemplo_sin.py --otlp-endpoint http://127.0.0.1:4318
```

See the [observability guide](docs/observabilidad.md), the [sanitized example trace](docs/datos/traza-ejemplo-v4-sin.json) and [ADR 0010](docs/adr/0010-juez-independiente-y-otel-genai.md).

## Static results page and read-only demo (deploy-ready, not activated)

- **Static page:** [site/index.html](site/index.html) is generated only from published JSON (`site/index.html`, `site/style.css`, `site/datos.json`), has no scripts or external resources, and shows `pendiente` for missing runs. By owner decision (2026-12-23) deployment is not activated for now: it remains deploy-ready; see the [results page guide](docs/pagina-resultados.md).
- **Read-only demo:** off by default; `SIN_DEMO_MODE=readonly` adds an in-memory fixed-window query cap (`SIN_DEMO_MAX_CONSULTAS`, `SIN_DEMO_PERIODO_SEGUNDOS`), an output-token cap (`SIN_DEMO_MAX_TOKENS_SALIDA`, 900 by default; 2000 outside demo) and a provider timeout (`SIN_MODEL_TIMEOUT_SEGUNDOS`, 120). When exhausted it returns HTTP 429 with an explicit detail and `Retry-After` without calling the provider.
- **Public deployment overlay:** `compose.public.yaml` + `deploy/nginx.public.conf` add stricter per-IP/global/concurrency limits, security headers and CSP, non-root read-only API without repository bind mounts, and `OPENCODE_API_KEY` only from the host environment. **Nothing was deployed or contracted** and, by owner decision (2026-12-23), deployment is deferred for now with the configuration deploy-ready. See the [public deployment runbook](docs/despliegue-publico.md), [operations (ES)](docs/operacion-sin.md) and [operations summary (EN)](docs/en/operations.md).

## Limitations and next steps

- **Small samples:** N = 60 holdout, N = 140 dev/regression, N = 26 MCP tasks; Wilson intervals are wide and results are not conclusive.
- **Degraded runs:** the holdout and the confirmation run ended degraded with 2 final judge failures each, and the first clean run with 16 errors; none is presented as normal conditions.
- **Judge calibrated only against an external agent, not a human:** blind 40-answer calibration (#23) was completed by an external OpenAI-model agent (raw agreement 33/39 = 84,6 %, κ = 0,110; 6 disagreements adjudicated). Human calibration is still absent, and the low κ means agreement close to chance; the judge is a different model family with its own rubric, which is independence but not by itself validity.
- **Open banks:** v1–v4 and `mcp-v1` are published; future improvements need new unseen cases and a new pre-registration. v3 is a separate historical annex, not comparable 1:1 with v4.
- **Domain-specific rules:** query patterns and legal/budget vocabulary in `rag_sin/domain_rules.py` are explicit rules for this bounded 61-PDF corpus, not learned parameters; generalizing requires new measurement.
- **Local-first delivery:** the first launch prepares the index locally and needs Docker, network access and a provider key for generated answers (or the fake provider for deterministic behaviour).
- **Next steps:** the static page and read-only demo remain deploy-ready, not activated, by owner decision (2026-12-23); the interface-redesign and v4 write-up LinkedIn posts were published by the owner on 2026-12-23. `rag-sin` and `rag-sin-mcp` 0.1.0 are already published on PyPI, the `rag-sin-mcp` image on GHCR, the official MCP Registry and Glama, and the v4.0.0 tag/release is published with the [2-minute v4 video](docs/rag-sin-v4-demo-2min.mp4) attached and linked in this README; any improvement needs a new unseen holdout and pre-registration.
- **Process limitations (Phase B):** the checkpoint for #19 had no separate prior signature (agentic drafting under owner approval «dale»; agentic authorship ratified by the owner on 2026-12-23), and the <10 min cold start of `docker compose up` was not re-measured in Phase B; CI covers the 61-document inventory smoke. The cold-start check remains an explicit pending item.

## Documentation

- [Documentation index](docs/README.md) · [Glossary](GLOSSARY.md)
- [Consolidated v4 report (ES)](docs/evaluacion-final-v4-sin.md) · [English evaluation summary](docs/en/evaluation.md) · [Operations (ES)](docs/operacion-sin.md) · [Operations summary (EN)](docs/en/operations.md)
- [Open evaluation banks](docs/evaluacion-bancos/README.md) and [v4 pre-registration](docs/evaluacion-bancos/preregistro-v4.json) · [first clean run](docs/evaluacion-limpia-v4-sin.md) · [clean confirmation run](docs/evaluacion-limpia-confirmacion-v4-sin.md) · [MCP tool-use evaluation](docs/evaluacion-mcp-sin.md) · [historical v3 report](docs/evaluacion-final-v3-sin.md)
- [Calibration guide](docs/calibracion-humana.md), the [real 40-answer package](docs/calibracion-humana-v4/) and the [external-agent agreement report](docs/calibracion-humana-v4-sin.md) (not human calibration; #23)
- [MCP server guide](docs/mcp.md) · [Observability guide](docs/observabilidad.md) · [Static results page guide](docs/pagina-resultados.md) · [Public deployment runbook](docs/despliegue-publico.md)
- [Write-up (ES)](docs/writeups/lo-que-aprendi-rompiendo-mi-eval.md) · [Write-up summary (EN)](docs/writeups/lo-que-aprendi-rompiendo-mi-eval-en.md) · [Release notes v4.0.0](docs/release-notes-v4.0.0.md) · [v4 video (2 min)](docs/rag-sin-v4-demo-2min.mp4) · [v4 video walkthrough](docs/demostracion-v4-sin.md) · [Video script v3](docs/demostracion-sin.md)
- [SIN RAG design](docs/diseno-rag-sin.md) · [Decision records](docs/adr/) (0001-0012) · [API contract](rag_sin/api.py) · [Web interface](rag_sin/web/)

## License

MIT License. See [LICENSE](LICENSE).

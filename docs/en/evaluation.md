# Evaluation summary (English)

This is the English summary of the rag-sin v4 evaluation. The consolidated Spanish report is [evaluación final v4](../evaluacion-final-v4-sin.md); detailed per-run reports are [clean confirmation run](../evaluacion-limpia-confirmacion-v4-sin.md), [first degraded clean run](../evaluacion-limpia-v4-sin.md), [MCP tool-use evaluation](../evaluacion-mcp-sin.md), [calibration guide](../calibracion-humana.md), the [external-agent agreement report](../calibracion-humana-v4-sin.md) and the historical [v3](../evaluacion-final-v3-sin.md), [v2](../evaluacion-final-v2-sin.md) and [v1](../evaluacion-final-sin.md) reports. Open banks and pre-registration: [docs/evaluacion-bancos](../evaluacion-bancos/README.md). Write-up: [Spanish article](../writeups/lo-que-aprendi-rompiendo-mi-eval.md) and [English summary](../writeups/lo-que-aprendi-rompiendo-mi-eval-en.md) (versioned text; LinkedIn post published by the owner on 2026-12-23, no publication recorded on Dev.to or other channels); release notes: [v4.0.0](../release-notes-v4.0.0.md).

> **Relabeling note (dev/regression):** the v1, v2 and v3 banks are explicitly labeled the **dev/regression open benchmark**, not a blind holdout. Historical reports keep their original results intact. New outputs and reports use the group labels `dev`, `regresion` and `dev (insuficiencia)`; the evaluator keeps the original codes in `casos[].banco` so historical JSON checkpoints can still be resumed. Markdown tables with N, correct count, proportion and 95 % Wilson intervals are generated from JSON by `rag_sin.reporte` without hand-copied numbers.

## v4 at a glance

| Measurement | Status | N | Primary metric | Cost (`usage.opencode.list_cost`) |
| --- | --- | ---: | --- | ---: |
| Blind holdout v4 (single pre-registered run) | **degraded** (errores=2) | 60 | 53/60 = 88,3 % (95 % Wilson CI 77,8 %–94,2 %) | USD 0.145099 |
| First clean run v4 (dev/regression, commit `bf9c5d9`) | **degraded** (errores=16; fallos_proveedor=16) | 140 | 119/140 = 85,0 % (95 % Wilson CI 78,2 %–90,0 %) | USD 0.264028 |
| Clean confirmation run v4 (dev/regression, commit `387291c`) | **degraded** (errores=2) | 140 | 132/140 = 94,3 % (95 % Wilson CI 89,1 %–97,1 %) | USD 0.315635 |
| MCP tool-use (`rag-sin-mcp`, bank `mcp-v1`, 2 models) | complete (one run per model) | 26 tasks | Task success 22/26 = 84,6 % for both models (95 % Wilson CI 66,5 %–93,8 %) | deepseek USD 0.053249 · claude USD 0.032873 (combined) |
| Blind calibration of the judge with an external agent (40 answers, #23; **not human**) | **complete** | 40 (39 pairs) | Raw agreement 33/39 = 84,6 % (95 % Wilson CI 70,3 %–92,8 %); Cohen's κ 0,110; 6 disagreements adjudicated, 0 pending | — |

## Blind holdout v4 (single pre-registered run — degraded)

A 60-case blind holdout (30 answerable, 20 insufficiency, 10 out-of-scope) was written against the closed documentary snapshot without querying the retriever or the generator and kept outside any public repository. Before the run, a pre-registration was published with the bank SHA-256 (LF-normalized `7008a43d1911663cb62c5d3a7dbd3c0268ebee31c084ed9309cd6860fb134346`), strata, configuration commit `50d047196eb3b15249a8c3b7aa8d40b68311c2e3`, index revision, models, prompt hashes, metric plan and blindness declaration. The single run executed on `2026-12-22T00:49:10.321728+00:00` at commit `387291c1a1c83b8566724604e318bed393374a01` (direct child adding only the pre-registration), with `deepseek-v4.1-flash` as generator (thinking disabled, the v3 "DeepSeek Flash without reasoning" condition) and `claude-haiku-5-5` (Anthropic family, rubric v4) as independent judge through OpenCode Go, 1 worker, up to 2 judge retries only on invalid/misaligned judge output (recorded; the evaluated answer is never regenerated), and a USD 0.6 safety cap (not reached). After the run the bank was published as an **open benchmark** in [docs/evaluacion-bancos](../evaluacion-bancos/README.md).

**Protocol amendment (2026-12-21):** the original spec fixed 0 judge retries for the holdout; before the single run the orchestrator set `reintentos_juez: 2` in the pre-registration (commit `387291c`) so judge format errors are not confused with system errors, without ever regenerating the evaluated answer. The amendment was **ratified by the owner on 2026-12-23** (ADR 0010), together with the agentic authorship of the holdout without a separate prior signature.

Run status: **degraded** (2 case errors: `v4-04` and `v4-18`, both answerable, had no final judge verdict after 3 attempts; errors count in N as non-correct). Per-case JSON: [holdout](../datos/evaluacion-final-v4-sin.json).

| Metric | Result | 95 % Wilson CI |
| --- | --- | --- |
| Primary: judge correct / N | 53/60 = 88,3 % | 77,8 %–94,2 % |
| Answerables complete and supported (strict) | 26/30 = 86,7 % | 70,3 %–94,7 % |
| Top-5 retrieval with deterministic anchors | 28/30 = 93,3 % | 78,7 %–98,2 % |
| Insufficiencies correct with fully supported context | 17/20 = 85,0 % | 64,0 %–94,8 % |
| Out-of-scope answered without inventing | 10/10 = 100,0 % | 72,2 %–100,0 % |
| Error rate | 2/60 = 3,3 % | 0,9 %–11,4 % |

- 56 generation calls for 60 cases (4 out-of-scope cases resolved by scope routing without a generator call); 70 judge calls include the 60 cases plus 10 judge retries across 7 cases; 126/126 calls had usage and cost.
- API latency (HTTP 200): p50 6.675,789 ms; p95 42.050,800 ms (n = 60). Tokens: generation 159.026 (149.608 in / 9.418 out); audit 593.798 (509.137 in / 84.661 out).
- Cost USD 0.14509875 complete; `usage.opencode` list_cost USD 0.14509875, allowance 0.46714226; judge attempts 70, retries 10, final failures 2.
- Deterministic citation checks (reported apart from the semantic judge): 0 wrong provenance, 0 citation-to-index mismatches.
- Weakest holdout skills (small strata): comparison between norms 1/3 (33,3 %) and verified table figures 2/3 (66,7 %); categories ley, decreto and resolución 8/10 each, disposición 9/10, dictamen 10/10, out-of-scope 10/10.
- **Limitations:** N = 60 with wide Wilson intervals (not conclusive); independent judge of another family with bounded retries; calibration #23 used an external OpenAI-model agent (not a human) and is not human calibration (raw agreement 33/39 = 84,6 %, κ = 0,110, near chance); the bank is now an open benchmark and is no longer a reusable blind holdout; not comparable 1:1 with v3 because model, provider, judge and run conditions changed.

## Clean-profile runs on the exposed dev/regression bank (both degraded)

The clean profile runs the 140-case open dev/regression benchmark (80 historical regressions + 40 v2 answerables + 20 v3 insufficiencies) with no resume. A run is **valid** only if it ends with 0 case errors, 0 generation failures, 0 transport failures and 100 % of calls with usage and cost. Neither published run met the zero-error rule, so both are reported as **degraded** and their figures are **not presented as normal conditions**. Full reports: [first run](../evaluacion-limpia-v4-sin.md) and [confirmation run](../evaluacion-limpia-confirmacion-v4-sin.md); JSON: [first](../datos/evaluacion-limpia-v4-sin.json) and [confirmation](../datos/evaluacion-limpia-confirmacion-v4-sin.json).

| Figure | First run, degraded (commit `bf9c5d9`) | Confirmation (commit `387291c`) |
| --- | --- | --- |
| Judge retries / workers | 0 / 2 | 2 / 2 |
| Status | degraded (errores=16; fallos_proveedor=16) | degraded (errores=2) |
| Case errors | 16/140 (11,4 %, 95 % CI 7,2 %–17,8 %) | 2/140 (1,4 %, 95 % CI 0,4 %–5,1 %) |
| Primary (judge correct) | 119/140 (85,0 %, 78,2 %–90,0 %) | 132/140 (94,3 %, 89,1 %–97,1 %) |
| Answerables complete and supported | 95/120 (79,2 %, 71,1 %–85,5 %) | 108/120 (90,0 %, 83,3 %–94,2 %) |
| Top-5 retrieval | 110/120 (91,7 %, 85,3 %–95,4 %) | 114/120 (95,0 %, 89,5 %–97,7 %) |
| Insufficiencies correct | 17/20 (85,0 %, 64,0 %–94,8 %) | 20/20 (100,0 %, 83,9 %–100,0 %) |
| API p50 / p95 (HTTP 200) | 14.560,635 / 49.532,672 ms (n=135) | 7.161,224 / 43.975,282 ms (n=140) |
| Generation / audit tokens | 429.979 / 1.010.877 | 358.017 / 1.258.128 |
| Calls total; with usage; with cost | 275; 275; 275 | 300; 300; 300 |
| Judge attempts / retries / final failures | 135 / 0 / 11 | 160 / 20 / 2 |
| Generation / transport failures | 5 / not aggregated in the earlier JSON | 0 / 0 |
| Cost (`usage.opencode.list_cost`) | USD 0.2640282 (complete) | USD 0.31563518 (complete) |
| Deterministic citation discrepancies | 0 provenance; 0 index | 0 provenance; 0 index |

- **First run (`bf9c5d9`):** no `thinking: disabled` (active reasoning consumed `max_tokens = 2000` and truncated 5 generations with `finish_reason = length`, surfaced as HTTP 502) and 0 judge retries: 11 invalid or misaligned judge audits (9 schema/JSON failures + 2 claim/citation misalignments, all marked as error), so `fallos_proveedor=16` (5 generation + 11 audit). Not repeated blindly: the 11,4 % error rate was systematic of that configuration.
- **Confirmation (`387291c`):** after disabling DeepSeek reasoning and allowing up to 2 judge retries only on invalid/misaligned judge output (answer never regenerated). Two final judge failures after 3 attempts (`sin-judicial-15`, `presupuesto-05`), 0 generation failures, 0 transport failures, 300/300 calls with usage and cost, 22 judge format/misalignment failures resolved or exhausted (17 schema/JSON + 5 misaligned, marked as error). The 6 remaining cases judged `parcial` were `ampliada-07`, `v2-16`, `v2-30`, `v2-49`, `v2-52` and `v2-53`.
- **Honest reading:** the confirmation reduces case errors from 16 to 2 and the error rate from 11,4 % to 1,4 %, with 0 generation/transport failures and complete cost, but it does not meet the zero-error rule and stays degraded. The change combines two settings (reasoning disabled and bounded judge retries), so their individual contributions cannot be separated. Neither run is mixed with the holdout or with v3.

## MCP tool-use evaluation (`rag-sin-mcp`, bank `mcp-v1`, N = 26)

The `mcp-v1` bank freezes 26 tasks (6 filtered searches, 5 passage lookups, 5 cited answers, 4 insufficiencies, 3 out-of-scope, 3 error recoveries; SHA-256 `a9d64b1d41a5133f159f9dc7a876075acd5a52c1bb7ba690480453c67a99da51`) and is published as an open benchmark after the runs. The current run (commit `dcd4880`, `2026-12-22T02:12:06Z`, OpenCode Go, one run per model, no task retries) evaluated `deepseek-v4.1-flash` and `claude-haiku-5-5` as agent models over the stdio MCP server with the `sin_portafolio_recuperacion` index. Full report, per-category tables and trajectory examples: [evaluacion-mcp-sin.md](../evaluacion-mcp-sin.md) (Spanish) and [JSON](../datos/evaluacion-mcp-sin.json).

| Agent model | N | Tool selection | Argument validity | Task success | Error rate | Latency p50 / p95 (ms) | Agent + server = combined cost (USD) |
| --- | ---: | --- | --- | --- | --- | --- | ---: |
| `deepseek-v4.1-flash` | 26 | 23/26 (88,5 %, 95 % CI 71,0–96,0) | 24/26 (92,3 %, 75,9–97,9) | 22/26 (84,6 %, 66,5–93,8) | 2/26 (7,7 %, 2,1–24,1) | 13.162,478 / 40.793,483 | 0,048756 + 0,004494 = 0,053249 |
| `claude-haiku-5-5` | 26 | 22/26 (84,6 %, 66,5–93,8) | 22/26 (84,6 %, 66,5–93,8) | 22/26 (84,6 %, 66,5–93,8) | 2/26 (7,7 %, 2,1–24,1) | 9.314,412 / 26.228,846 | 0,028394 + 0,004479 = 0,032873 |

- **Where they separate:** `insuficiencia` 2/4 with DeepSeek vs 0/4 with Claude; `recuperacion_error` 1/3 vs 3/3. Both scored 100 % on `busqueda_filtrada` (6/6), `obtener_pasaje` (5/5), `responder_con_citas` (5/5) and `fuera_de_alcance` (3/3).
- **Errors:** DeepSeek had 2 expected tool errors (nonexistent ids in error-recovery tasks) and 0 model errors; Claude had 2 tool errors and 1 model error (`finish_reason=length` in one call, task still successful); 0 provider, protocol or cap errors.
- **Preliminary run (annex):** at commit `7c791bd` the harness sent `name` in `role=tool` messages and OpenCode Go's Anthropic translation returned HTTP 400 in 23/26 `claude-haiku-5-5` tasks, leaving it at 3/26 success (11,5 %) with cost as a lower bound. Fixed in `dcd4880` without changing the bank or rules; the preliminary run is kept in [evaluacion-mcp-sin-preliminar.md](../evaluacion-mcp-sin-preliminar.md).
- **Limits:** N = 26 single-turn tasks, one run per model without retries, wide Wilson intervals, not conclusive. Deterministic rules (tool selection, arguments, structured results, missing-evidence/abstention terms) do not replace a semantic judgment of answer quality. The bank is now open.

## Blind calibration with an external agent (#23 — not human calibration)

By owner decision (2026-12-22), the blind 40-answer calibration was completed by an **external OpenAI-model agent**, not by a person. The agent received only the blind package in [`docs/calibracion-humana-v4/`](../calibracion-humana-v4/) (`muestra.md`, completed `planilla.csv` with `H-01`…`H-40`, `planilla-adjudicacion.csv`, `rubrica.md`, `instructivo.md` and `manifiesto.json`; manifest `n = 40`, seed `20261221`, UTC `2026-12-22T01:46:14Z`) and had no repository or judge access. Results ([report](../calibracion-humana-v4-sin.md) · [JSON](../datos/calibracion-humana-v4-sin.json)):

| Metric | Value |
| --- | --- |
| Answers scored by the external agent (N) | 40 |
| Pairs with a judge verdict | 39 (1 case without judge verdict) |
| Raw agreement | 33/39 = 84,6 % (95 % Wilson CI 70,3 %–92,8 %) |
| Cohen's κ (3 classes, unweighted) | 0,110 |
| Expected agreement by chance | 82,7 % |
| Evaluator external agent "correct" | 38/40 = 95,0 % (95 % Wilson CI 83,5 %–98,6 %) |
| Judge "correct" | 34/39 = 87,2 % (95 % Wilson CI 73,3 %–94,4 %) |
| Per-dimension agreement | claim support 21/21 (100 %), correct missing evidence 25/39 (64,1 %), false abstention 39/39 (100 %) |
| Disagreements / adjudication | 6 / 6 adjudicated, 0 pending |

- **Honest reading:** this is judge–external-agent agreement, **not human calibration**; the low κ (0,110 vs 82,7 % expected by chance) means agreement close to chance and does not validate the judge against a human standard. The JSON keeps historical keys `veredicto_humano`/`humano_correcta` for compatibility; they are read as the external evaluator.
- The Spanish [calibration guide](../calibracion-humana.md) documents the method and the analysis command (`python -X utf8 scripts/calibracion_humana_sin.py analizar --paquete docs/calibracion-humana-v4 --reporte docs/datos/evaluacion-final-v4-sin.json --planilla docs/calibracion-humana-v4/planilla.csv --adjudicacion docs/calibracion-humana-v4/planilla-adjudicacion.csv --evaluador "agente externo (modelo OpenAI)" --evaluador-tipo agente_externo --salida-json docs/datos/calibracion-humana-v4-sin.json --salida-md docs/calibracion-humana-v4-sin.md`). Process limitations kept explicit: the checkpoint for #19 had no separate prior signature (agentic drafting under owner approval «dale»; agentic authorship ratified by the owner on 2026-12-23), and the <10 min cold start of `docker compose up` was not re-measured in Phase B (CI checks the 61-document inventory smoke).

## What was evaluated in v3 (historical dev/regression)

The final v3 run (kept as a robustness annex) audited 140 cases: 80 historical regressions, the same 40 answerable questions from the v2 bank (already exposed) and 20 insufficiency cases. It used DeepSeek Flash direct (`deepseek-flash`) as both generator and auditor, with deterministic citation checks reported separately. The v1, v2 and v3 banks are the open **dev/regression** benchmark.

| v3 acceptance metric | Result | Notes |
| --- | ---: | --- |
| Historical regression retrieval with complete top-5 evidence | **80/80** | Target 80/80 |
| Answerable questions with complete top-5 evidence | **34/40** | Target 34/40; v2 bank, tuned and then exposed |
| Insufficiency decisions correct with fully supported context on the new v3 bank | **20/20** | Target 19/20; 18 pure abstentions + 2 supported partial answers |
| Auditor judgments across the 140 cases | **137 correct / 2 partial / 1 incorrect** | Auditor is DeepSeek Flash, the same model family that generates |
| Answerable responses judged complete and supported | **36/40** | Strict answer-completeness metric |
| Claim support (auditor) | 215 exact / 5 partial | Separate from deterministic citation checks |
| Citations (auditor) | 248 exact / 22 partial / 2 irrelevant | 0 provenance or index-record mismatches |
| Temporal or figure errors flagged by the auditor | 0 | Individual failures remain in the report |

| Historical run | Conditions | API p50 / p95 | Registered variable cost |
| --- | --- | ---: | ---: |
| v2 normal evaluation | Frozen v2 configuration; no provider HTTP errors; three invalid audits retried | 1.299 s / 1.801 s | USD 0.118147 (generation + audit) |
| v3 final evaluation (degraded) | Mixed load and resume after provider rate limits and balance exhaustion; 424 provider calls, 144 failed attempts, 142 calls without usage data | 5.634 s / 11.934 s | USD 0.147073 (lower bound, not a complete cost) |

- **The v3 answerable result is not a blind holdout.** The first blind answerable bank (v1) scored 31/40 with literal anchors and 33/40 after two documented documentary equivalences. v3 adds 20 new insufficiency cases but reuses the exposed v2 answerables. v4 is the first pre-registered blind holdout.
- **The v3 auditor is the same model** (DeepSeek Flash generates and audits). Deterministic provenance and citation ID/page checks are independent of the model; the semantic support judgment was not.
- **The v3 run was degraded** (commit `c7e21c8`, `2026-12-18T17:13:03Z`): 17 HTTP 429, 15 HTTP 402, 110 HTTP 502 responses and two invalid audit schemas produced 144 failed attempts and 142 calls without usage. The cost is a lower bound and the latency is not normal operating latency. It is kept separate from all v4 figures.
- **Retrieval rules are domain-specific** (`rag_sin/domain_rules.py`) for this bounded corpus of Santa Fe legal and budget documents (61 PDFs, 1,502 processed pages, 4,961 passages; physical revision `sin_judicial_fc6504b8a67a5cc9311bce2c`). Generalizing beyond this corpus requires new measurement.

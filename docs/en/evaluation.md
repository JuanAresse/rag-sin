# Evaluation summary (English)

This is an English summary of the final evaluation. The Spanish documents [evaluación final v3](../evaluacion-final-v3-sin.md), [v2](../evaluacion-final-v2-sin.md), [v1](../evaluacion-final-sin.md) and [open evaluation banks](../evaluacion-bancos/README.md) contain the full protocol, per-case outputs, failures and adjudications.

> **Relabeling note (dev/regression):** the v1, v2 and v3 banks are explicitly labeled the **dev/regression open benchmark**, not a blind holdout. Historical reports keep their original results intact. New outputs and reports use the group labels `dev`, `regresion` and `dev (insuficiencia)`; the evaluator keeps the original codes in `casos[].banco` so historical JSON checkpoints can still be resumed. Markdown tables with N, correct count, proportion and 95 % Wilson intervals are generated from JSON by `rag_sin.reporte` without hand-copied numbers.

## v4 clean-profile run (dev/regression)

The Spanish [v4 clean-profile report](../evaluacion-limpia-v4-sin.md) records the real run of the v4 `--perfil limpio` over the exposed dev/regression benchmark (80 historical regressions + 40 v2 answerables + 20 v3 insufficiencies) through OpenCode Go with `deepseek-v4.1-flash` generating and the independent `claude-haiku-5-5` judge auditing. The run ended **degraded** (16 case errors: 5 generations truncated at `max_tokens = 2000` and 11 invalid or misaligned judge outputs), so its figures are documented with 95 % Wilson intervals, API p50/p95 latency, generation/audit tokens, error rate and complete cost from `usage.opencode.list_cost`, but they are **not presented as normal-condition figures**. The document also keeps the degraded v3 run in a separate robustness annex. Ticket #27 will consolidate this content into the final v4 report.

## What was evaluated

The final configuration uses the physical Qdrant revision `sin_judicial_fc6504b8a67a5cc9311bce2c` (61 PDFs, 1,502 processed pages, 4,961 passages), multilingual MiniLM embeddings run locally with FastEmbed, lexical/dense fusion, structured filters, reranking and multi-stage retrieval with a five-passage budget and up to four logical searches. DeepSeek Flash without reasoning generates answers and also audits their completeness and claim/citation support. Citation provenance and equality with the physical Qdrant record are checked deterministically by the evaluator.

The final v3 run audited 140 cases: 80 historical regression questions, the same 40 answerable questions from the v2 bank (already exposed), and 20 new insufficiency cases frozen before tuning the final generation configuration.

## Final results

| Acceptance metric | Result | Notes |
| --- | ---: | --- |
| Historical regression retrieval with complete top-5 evidence | **80/80** | Target 80/80 |
| Answerable questions with complete top-5 evidence | **34/40** | Target 34/40; measured on the v2 bank, tuned before that bank was exposed |
| Insufficiency decisions resolved correctly with fully supported context on the new v3 bank | **20/20** | Target 19/20; 18 pure abstentions + 2 partial answers with supported context |
| Auditor judgments across the 140 cases | **137 correct / 2 partial / 1 incorrect** | Auditor is DeepSeek Flash, the same model family that generates |
| Answerable responses judged complete and supported | **36/40** | Strict answer-completeness metric |
| Claim support (auditor) | 215 exact / 5 partial | Separate from deterministic citation checks |
| Citations (auditor) | 248 exact / 22 partial / 2 irrelevant | 0 provenance or index-record mismatches; citation validation against Qdrant is deterministic |
| Temporal or figure errors flagged by the auditor | 0 | Individual completeness/support failures remain in the report |

The report also documents individual failures, including a regression answer that omitted an incise about freight, answerable cases where the original/consolidated version or a second source page was missing, and two dictamen cases answered from a primary source but missing the annotated dictamen anchors.

## Cost and latency: two different runs

| Run | Conditions | API p50 / p95 | Registered variable cost |
| --- | --- | ---: | ---: |
| v2 normal evaluation | Frozen v2 configuration; no provider HTTP errors; three invalid audits retried | 1.299 s / 1.801 s | USD 0.118147 (generation + audit) |
| v3 final evaluation | Mixed load and resume after provider rate limits and balance exhaustion; 424 provider calls, 144 failed attempts, 142 calls without usage data | 5.634 s / 11.934 s | USD 0.147073 (lower bound, not a complete cost) |

The v3 latency is not directly comparable to the v2 run and is not presented as normal operating latency. The v3 registered cost excludes calls that returned no usage information. Generation and audit are tracked separately. The complete v2 normal-run figures are in the [v2 report](../evaluacion-final-v2-sin.md) and the v3 run details, including 17 HTTP 429, 15 HTTP 402, 110 HTTP 502 responses and two invalid audit schemas, are in the [v3 report](../evaluacion-final-v3-sin.md).

## Explicit limitations

- **The v3 answerable result is not a blind holdout.** The 40 answerable questions come from the v2 bank, which was adjusted and then exposed. The first blind answerable bank (v1, frozen before retrieval tuning) scored 31/40 with literal anchors and 33/40 after two documented documentary equivalences, below the 34/40 target. v3 adds 20 genuinely new independent insufficiency cases, but there is **no final blind holdout of answerable questions**. The v1, v2 and v3 banks are labeled dev/regression; the v2/v3 answerable figures are exposed comparisons.
- **The auditor is the same model.** DeepSeek Flash both generates and audits; there is no independent human adjudication or second-model agreement study in the final v3 run. Deterministic provenance and citation ID/page checks are independent of the model, while the semantic support judgment is not.
- **The v3 run was degraded.** Provider failures and interruptions produced 144 failed attempts and 142 calls without usage data. The registered cost is a lower bound and the latency is not comparable with a clean run. A clean run was not fabricated or claimed after the final benchmark was already exposed.
- **The benchmark is now open.** The v1, v2 and v3 banks form the open **dev/regression** benchmark published in [docs/evaluacion-bancos](../evaluacion-bancos/README.md) for reproducibility and regression. They are no longer hidden holdout data; future improvements require new unseen cases. Historical reports are not rewritten.
- **Retrieval rules are domain-specific.** The explicit vocabulary and query patterns in `rag_sin/domain_rules.py` target this bounded corpus of Santa Fe legal and budget documents. The inferred article identifier is a location aid, not an authoritative parser output; the final answer relies on passage text, title and physical page.
- **Reproducing the evaluation costs provider calls.** The frozen command verifies the benchmarks offline first, but generated answers and audits call DeepSeek and require an API key and balance.

## v4: blind holdout and clean confirmation run

v4 adds a pre-registered 60-case blind holdout judged by an independent model family (`claude-haiku-5-5`, Anthropic, rubric v4) and a clean profile on the open dev/regression benchmark. Both runs went through OpenCode Go with `deepseek-v4.1-flash` as generator (thinking disabled, the v3 "DeepSeek Flash without reasoning" condition) and the judge above, with up to 2 judge retries only on invalid or misaligned judge output (recorded; answers are never regenerated). Full Spanish reports: [blind holdout v4](../evaluacion-final-v4-sin.md) and [clean confirmation run](../evaluacion-limpia-confirmacion-v4-sin.md); per-case JSON: [holdout](../datos/evaluacion-final-v4-sin.json) and [clean confirmation](../datos/evaluacion-limpia-confirmacion-v4-sin.json).

| v4 run | Status | N | Primary metric (judge correct) | Secondary metrics: complete & supported / top-5 / insufficiencies / out-of-scope |
| --- | --- | ---: | --- | --- |
| Blind holdout v4 (single pre-registered run; commit `387291c`) | degraded (errores=2) | 60 | 53/60 (88,3 %, 95 % Wilson CI 77,8 %–94,2 %) | 26/30 (86,7 %, 95 % Wilson CI 70,3 %–94,7 %); 28/30 (93,3 %, 95 % Wilson CI 78,7 %–98,2 %); 17/20 (85,0 %, 95 % Wilson CI 64,0 %–94,8 %); 10/10 (100,0 %, 95 % Wilson CI 72,2 %–100,0 %) |
| Clean confirmation run (exposed dev/regression; commit `387291c`) | degraded (errores=2) | 140 | 132/140 (94,3 %, 95 % Wilson CI 89,1 %–97,1 %) | 108/120 (90,0 %, 95 % Wilson CI 83,3 %–94,2 %); 114/120 (95,0 %, 95 % Wilson CI 89,5 %–97,7 %); 20/20 (100,0 %, 95 % Wilson CI 83,9 %–100,0 %); 0/0 (—, 95 % Wilson CI —) |

- Holdout v4 (`2026-12-22T00:49:10.321728+00:00`, configuration commit `50d047196eb3b15249a8c3b7aa8d40b68311c2e3`, run commit `387291c1a1c83b8566724604e318bed393374a01`): **degraded** (errores=2): two answerable cases (`v4-04`, `v4-18`) have no final judge verdict after 3 attempts and count in N as non-correct. Primary 53/60 (88,3 %, 95 % Wilson CI 77,8 %–94,2 %). API latency (HTTP 200) p50 6675.789 ms / p95 42050.8 ms. Tokens: generation 159026, audit 593798. Cost USD 0.14509875 complete; usage.opencode list_cost 0.14509875, allowance 0.46714226. Calls 126 (100 % with usage and cost); judge attempts 70, retries 10, judge failures 2. Deterministic citation discrepancies: 0 provenance, 0 citation/index mismatches.
- Clean confirmation run (`2026-12-22T01:10:43.401432+00:00`, commit `387291c1a1c83b8566724604e318bed393374a01`): **degraded** (errores=2): 2 judge failures after 3 attempts (`sin-judicial-15`, `presupuesto-05`), 0 generation failures, 0 transport failures, 300/300 calls with usage and cost. Primary 132/140 (94,3 %, 95 % Wilson CI 89,1 %–97,1 %); by group: dev 35/40 (87,5 %, 95 % Wilson CI 73,9 %–94,5 %); regresion 77/80 (96,2 %, 95 % Wilson CI 89,5 %–98,7 %); dev (insuficiencia) 20/20 (100,0 %, 95 % Wilson CI 83,9 %–100,0 %). API latency p50 7161.224 ms / p95 43975.282 ms. Tokens: generation 358017, audit 1258128. Cost USD 0.31563518 complete; usage.opencode list_cost 0.31563518, allowance 0.99366297; judge attempts 160, retries 20, judge failures 2.
- **Limitations:** N = 60 for the holdout (wide 95 % Wilson intervals; not conclusive); the independent judge's human calibration of 40 holdout answers is pending (#23); the v4 bank is now published as an open benchmark and is no longer a reusable blind holdout (future improvements need new unseen cases); neither v4 run is comparable 1:1 with v3 because model, provider, judge and run conditions changed; both runs remain degraded under the pre-registered validity rules and are reported as such. Ticket #27 consolidates the final v4 report.

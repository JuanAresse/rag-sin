# What I learned by breaking my own eval: holdout, independent judge and 3 uncomfortable results

*English summary. LinkedIn post published by the owner on 2026-12-23; repository version only, not Dev.to/other channels.*

In v3 rag-sin looked strong (80/80 regressions, 34/40 answerables, 20/20 insufficiencies), but the answerable bank was exposed, the generator audited itself, and the run was degraded (144 failed attempts, 142 calls without usage). For v4 I changed how I measure it.

I froze a 60-case blind holdout outside the repo, published a pre-registration (hash, strata, commit, models, prompts, metrics) and ran it once. A different model family (`claude-haiku-5-5`, rubric v4) judged with bounded retries; deterministic citation checks stayed separate. I also ran two clean-profile attempts on the exposed 140-case dev/regression bank and a 26-task MCP tool-use evaluation (two models). Calibration of 40 blind answers (#23) used an external OpenAI-model agent, not a human: raw agreement 33/39 = 84,6 %, κ 0,110 (near chance).

Three uncomfortable results: (1) clean confirmation scored 132/140 (94,3 %) on exposed data vs 53/60 (88,3 %, 95 % Wilson CI 77,8 %–94,2 %) on the blind holdout; (2) neither clean run reached zero errors — 16/140, then 2/140 — and both headline v4 runs ended degraded by judge format failures; (3) both models succeeded on 22/26 MCP tasks, yet insufficiencies were 2/4 vs 0/4, and a harness bug had produced a misleading 3/26 (11,5 %) preliminary run.

Article (ES): <https://github.com/JuanAresse/rag-sin/blob/main/docs/writeups/lo-que-aprendi-rompiendo-mi-eval.md> · Report (ES): <https://github.com/JuanAresse/rag-sin/blob/main/docs/evaluacion-final-v4-sin.md> · Calibration report (ES): <https://github.com/JuanAresse/rag-sin/blob/main/docs/calibracion-humana-v4-sin.md> · Banks and pre-registration: <https://github.com/JuanAresse/rag-sin/blob/main/docs/evaluacion-bancos/README.md>

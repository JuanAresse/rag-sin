# Santa Fe Regulatory RAG

A Spanish-language research assistant for the public regulatory documents of Santa Fe, Argentina. It retrieves official passages and answers with citations to the original PDF pages. The corpus is a bounded version of the Sistema de Información de Normativa (SIN): 61 PDFs, 1,502 extracted pages and 4,961 passages in the delivery index. The assistant identifies missing evidence when a question cannot be fully resolved.

## Architecture

```mermaid
flowchart LR
    Browser --> Nginx --> FastAPI
    FastAPI --> LangGraph
    LangGraph --> Qdrant
    LangGraph --> DeepSeek
    Snapshot[Verified corpus snapshot] --> Indexing[Separate indexing job] --> Qdrant
```

The offline pipeline preserves document revision, article, physical page and source URL. Table figures are admitted after PDF verification. Retrieval uses lexical and multilingual MiniLM dense candidates, structured filters, fusion, reranking and multi-stage evidence selection within a five-passage budget. DeepSeek Flash composes Spanish answers from the retrieved evidence. The API validates citation IDs and returns complete, partial or abstention states.

## Run locally

Requirements: Docker Compose v2, network access for image and embedding model downloads, and a DeepSeek API key for generated answers.

Set the key in your shell or a local, ignored `.env` file, then run:

```sh
docker compose up --build -d
docker compose logs -f index
```

Open [http://localhost:8080](http://localhost:8080). The first launch reconstructs the verified index from the versioned corpus snapshot and downloads the embedding model. Subsequent launches reuse persistent Qdrant storage and the model cache. The inventory endpoint works without a provider key.

The public-facing gateway limits query rates and concurrency. Qdrant and FastAPI are on the internal Compose network. By default the gateway binds to localhost. For public deployment, configure a hosting platform with HTTPS and set `SIN_BIND=0.0.0.0` when the platform's network configuration requires it. Configure `DEEPSEEK_API_KEY` as a platform secret. Deployment details and verification steps are in [operations](docs/operacion-sin.md).

## Measured development results

The published development evaluation used collection `sin_judicial_fc6504b8a67a5cc9311bce2c`, real DeepSeek Flash generation and exact citation checks against Qdrant.

| Metric | Development result |
| --- | ---: |
| Audited questions | 134 |
| Correct / partial / incorrect | 127 / 2 / 5 |
| Complete evidence among five passages | 114 |
| Incorrect citation provenance | 0 |
| API p50 / p95 | 1.37 s / 2.42 s |
| Generation and audit variable cost | USD 0.129 |

These are development results from [ticket #7](docs/evaluacion-respuestas-sin.md).

## Final evaluation

The frozen evaluation used 80 historical regressions and 60 reserved questions.

| Acceptance metric | Result | Target |
| --- | ---: | ---: |
| Regression retrieval within five passages | 80/80 | 80/80 |
| Reserved answerable retrieval, after evidence review | 33/40 | 34/40 |
| Correct insufficient-evidence decisions, after audit review | 19/20 | 19/20 |

Final API p50 / p95 were 1.27 s / 1.85 s in the original configuration. Recorded variable generation and audit cost was USD 0.10814. See the [initial evaluation](docs/evaluacion-final-sin.md) for its failures and documented adjudications.

The updated retrieval configuration reached **80/80 regressions and 34/40 answerable questions with complete top-five evidence** on a new independently frozen bank. The original, now exposed bank retained 31/40 literal anchors (33/40 with the prior equivalents). The new evaluation identified the correct missing evidence in 19/20 cases and obtained 18/20 strict abstentions with fully supported context. The new API p50/p95 were 1.30 s / 1.80 s, with USD 0.11815 recorded generation and audit cost. See the [second evaluation](docs/evaluacion-final-v2-sin.md) and [development comparisons](docs/recuperacion-complementaria-v2-sin.md) for the remaining limitations.

The instance is prepared for local use at [http://localhost:8080](http://localhost:8080). Public hosting is pending.

## Reproduce and explore

- [Corpus closure and provenance](docs/cierre-corpus-sin.md)
- [Retrieval experiments](docs/recuperacion-semantica-sin.md) and [multi-stage retrieval](docs/recuperacion-multietapa-sin.md)
- [Answer evaluation and failure diagnoses](docs/evaluacion-respuestas-sin.md)
- [Demo walkthrough](docs/demostracion-sin.md) and [recorded demonstration](docs/demo-sin.webm)
- [API contract](rag_sin/api.py)

Run the automated regression suite with `pip install '.[hybrid,test]'` and `python -m pytest -q`.

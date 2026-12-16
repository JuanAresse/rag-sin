## Agent skills

Before starting or resuming any task in this repository, follow the [Matt skill selection guide](.agents/skills/rag-skills-matt/SKILL.md) and use at least one relevant Matt Pocock skill.

### Issue tracker

Use GitHub Issues for specs and tickets. Read [issue tracker conventions](docs/agents/issue-tracker.md) before publishing a spec or updating tickets.

### Triage labels

Read the [triage label mapping](docs/agents/triage-labels.md) when triaging or routing a ticket.

### Domain docs

The project has a single domain context. Read the [domain documentation guide](docs/agents/domain.md) before designing or changing domain behavior.

### Advanced RAG

Read the [Santa Fe SIN RAG skill](.agents/skills/rag-sin-recuperacion-avanzada/SKILL.md) before designing, implementing, running, or evaluating inventory, extraction, indexing, or retrieval for this project.

For SIN ingestion, use DeepSeek Flash for text and table extraction from the first pass. Use Tesseract only for cross-checking. Before indexing any table figure, verify its exact value, row, column, and physical page against the original PDF. Keep unverified figures pending outside the index. Follow the [ingestion and provenance contract](docs/diseno-rag-sin.md#ingesta-y-procedencia).

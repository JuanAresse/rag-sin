# Makefile — rag-sin v4: evaluación reproducible, página estática y pruebas.
# En Windows sin `make`, usar los equivalentes documentados en docs/operacion-sin.md
# (todos delegan en scripts/eval_sin.py con `python -X utf8`).

PYTHON ?= python
ARGS ?=

.DEFAULT_GOAL := help
.PHONY: help eval eval-fake mcp-eval eval-run page trace calibracion-generar calibracion-analizar test

help: ## Muestra esta ayuda
	@echo "Targets de rag-sin:"
	@awk 'BEGIN {FS = ":.*## "}; /^[a-zA-Z0-9_-]+:.*## / {printf "  %-24s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

eval: ## Verificación offline de bancos, pre-registro y reportes + regenera/verifica informes Markdown y site/ (sin red ni claves)
	$(PYTHON) -X utf8 scripts/eval_sin.py reproducir

eval-fake: ## Dry-run completo con proveedor falso y banco holdout v4 sintético (sin red ni claves)
	$(PYTHON) -X utf8 scripts/eval_sin.py fake $(ARGS)

mcp-eval: ## Verifica banco MCP publicado y su manifiesto (offline, sin red ni claves)
	$(PYTHON) -X utf8 scripts/evaluar_mcp_tool_use_sin.py --verificar-banco --banco docs/evaluacion-bancos/banco-mcp-v1.json --manifiesto docs/evaluacion-bancos/manifiesto-mcp-v1.json

eval-run: ## Corrida real con OpenCode Go: ARGS="--holdout-v4 <banco> --preregistro <prereg> --output <.data/...json>" o ARGS="--perfil limpio --output <.data/...json>"
	$(PYTHON) -X utf8 scripts/eval_sin.py run $(ARGS)

page: ## Regenera site/index.html, site/style.css y site/datos.json desde los JSON publicados
	$(PYTHON) -X utf8 scripts/eval_sin.py page

trace: ## Levanta colector OTLP + Jaeger (perfil observability) y envía la traza de ejemplo
	docker compose --profile observability up -d otel-collector jaeger
	$(PYTHON) -X utf8 scripts/traza_ejemplo_sin.py --otlp-endpoint http://127.0.0.1:4318

calibracion-generar: ## Genera el paquete HITL de calibración humana (requiere #22); usar ARGS="--reporte ... --salida ..."
	$(PYTHON) -X utf8 scripts/eval_sin.py calibracion-generar $(ARGS)

calibracion-analizar: ## Analiza la planilla de calibración humana (requiere #22); usar ARGS="--paquete ... --reporte ... --planilla ... --salida-json ... --salida-md ..."
	$(PYTHON) -X utf8 scripts/eval_sin.py calibracion-analizar $(ARGS)

test: ## Corre ruff + mypy + pytest con piso de cobertura del 80 % (como CI)
	$(PYTHON) -m ruff check .
	$(PYTHON) -m mypy
	$(PYTHON) -m pytest -q --cov=rag_sin --cov-fail-under=80

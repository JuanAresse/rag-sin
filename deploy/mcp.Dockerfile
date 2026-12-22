FROM python:3.11-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 HOME=/home/app
WORKDIR /app

RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --create-home --home-dir /home/app --shell /usr/sbin/nologin app

COPY --chown=app:app pyproject.toml README.md LICENSE ./
COPY --chown=app:app rag_sin ./rag_sin
COPY --chown=app:app deploy/constraints.txt ./constraints.txt
RUN pip install --no-cache-dir -c constraints.txt '.[mcp]'

USER app
EXPOSE 8000
LABEL io.modelcontextprotocol.server.name="io.github.JuanAresse/rag-sin-mcp" \
      org.opencontainers.image.source="https://github.com/JuanAresse/rag-sin" \
      org.opencontainers.image.licenses="MIT"
# Transporte stdio por defecto (JSON-RPC por stdin/stdout, logs a stderr).
# HTTP interno opcional: -e SIN_MCP_TRANSPORT=streamable-http -e SIN_MCP_HOST=0.0.0.0
ENTRYPOINT ["rag-sin-mcp"]

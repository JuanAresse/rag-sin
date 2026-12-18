FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY pyproject.toml ./
COPY rag_sin ./rag_sin
COPY deploy/constraints.txt ./constraints.txt
RUN pip install --no-cache-dir -c constraints.txt '.[hybrid,test]'
COPY scripts ./scripts
COPY docs/datos ./docs/datos
COPY tests ./tests
RUN mkdir -p .data/fastembed
EXPOSE 8000
CMD ["uvicorn", "rag_sin.api:app", "--host", "0.0.0.0", "--port", "8000"]


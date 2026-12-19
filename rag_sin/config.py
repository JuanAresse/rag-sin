"""Retrieval and index configuration shared by the application and scripts."""

ALIAS = "sin_judicial_activo"
DEMO_ALIAS = "sin_judicial_demo"
LAYOUT = "lexica-local-v6"
VECTOR_FIELDS = ("lexica", "trigramas")
CANDIDATE_LIMIT = 20
SEMANTIC_RERANK_LIMIT = 16

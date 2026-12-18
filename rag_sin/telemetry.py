from contextlib import contextmanager
import json
import logging
from time import perf_counter

logger = logging.getLogger("uvicorn.error")


def event(stage: str, **fields) -> None:
    logger.info(json.dumps({"etapa": stage, **fields}, ensure_ascii=False))


@contextmanager
def measure(stage: str):
    start = perf_counter()
    error = None
    try:
        yield
    except Exception as exc:
        error = type(exc).__name__
        raise
    finally:
        event(stage, duracion_ms=round((perf_counter() - start) * 1000, 2), error=error)

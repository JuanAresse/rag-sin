from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import httpx

from .telemetry import event

FLASH = "deepseek-flash"
PROMPTS = Path(__file__).with_name("prompts")


def _prompt(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


EXTRACT_PROMPT = _prompt("extract_es.txt")
ANSWER_PROMPT = _prompt("answer_es.txt")


class ProviderError(RuntimeError):
    """An upstream provider failed or produced an unusable contract."""


class Providers:
    def __init__(self, client: httpx.Client):
        self.client = client

    def _post(self, body: dict) -> dict:
        key = os.environ.get("DEEPSEEK_API_KEY")
        if not key:
            raise ProviderError("Falta configurar DEEPSEEK_API_KEY")
        try:
            response = self.client.post(
                "https://api.deepseek.com/chat/completions", json=body,
                headers={"Authorization": f"Bearer {key}"},
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            raise ProviderError(f"El proveedor devolvió HTTP {exc.response.status_code}") from None
        except (httpx.RequestError, ValueError):
            raise ProviderError("El proveedor no devolvió una respuesta JSON utilizable") from None

    def _flash(self, messages: list[dict], limit: int) -> tuple[dict, dict]:
        response = self._post(
            {
                "model": FLASH,
                "thinking": {"type": "disabled"},
                "max_tokens": limit,
                "response_format": {"type": "json_object"},
                "messages": messages,
            },
        )
        try:
            first = response["choices"][0]
            if first["finish_reason"] != "stop":
                raise ProviderError("DeepSeek devolvió una respuesta incompleta")
            data = json.loads(first["message"]["content"])
            if not isinstance(data, dict):
                raise TypeError
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("DeepSeek devolvió un formato inesperado") from None
        usage = response.get("usage") or {}
        event("proveedor", modelo=FLASH, tokens_entrada=usage.get("prompt_tokens"),
              tokens_salida=usage.get("completion_tokens"), tokens_total=usage.get("total_tokens"))
        return data, usage

    def extract(self, image: bytes, limit: int) -> tuple[dict, dict]:
        encoded = base64.b64encode(image).decode("ascii")
        return self._flash(
            [{"role": "user", "content": [
                {"type": "text", "text": EXTRACT_PROMPT},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}},
            ]}],
            limit,
        )

    def answer(self, question: str, evidence: list[dict]) -> dict:
        documentary_evidence = [
            {key: passage[key] for key in ("id", "norma", "pagina_pdf", "fragmento") if key in passage}
            for passage in evidence
        ]
        data, _ = self._flash(
            [
                {"role": "system", "content": ANSWER_PROMPT},
                {"role": "user", "content": json.dumps(
                    {"consulta": question, "evidencia": documentary_evidence}, ensure_ascii=False,
                )},
            ],
            2000,
        )
        return data

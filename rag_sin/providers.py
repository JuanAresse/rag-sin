from __future__ import annotations

import base64
import copy
import json
import math
import os
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any, Literal, cast
from uuid import uuid4

import httpx
from pydantic import BaseModel, Field, ValidationError

from .contracts import Audit
from .observabilidad import anotar_span, nombre_proveedor_genai, trazar
from .telemetry import event

FLASH = "deepseek-flash"
PROMPTS = Path(__file__).with_name("prompts")
OPENCODE_GO_DEFAULT_BASE_URL = "https://opencode.ai/inference/go/openai/v1"
DEEPSEEK_ENDPOINT = "https://api.deepseek.com/chat/completions"
DEFAULT_GO_GENERATION_MODEL = "deepseek-v4.1-flash"
DEFAULT_JUDGE_MODEL = "claude-haiku-5-5"
FAKE_ENDPOINT = "fake://local"
USER_AGENT = "rag-sin/0.1.0"
DEFAULT_OUTPUT_TOKENS = 2000
DEFAULT_MODEL_TIMEOUT_SECONDS = 120.0


def timeout_proveedor(env: Mapping[str, str] | None = None) -> float:
    """Timeout HTTP del cliente del proveedor según SIN_MODEL_TIMEOUT_SEGUNDOS (default 120 s)."""
    source = os.environ if env is None else env
    raw = source.get("SIN_MODEL_TIMEOUT_SEGUNDOS", "").strip()
    if not raw:
        return DEFAULT_MODEL_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        raise ValueError("SIN_MODEL_TIMEOUT_SEGUNDOS debe ser un número positivo de segundos") from None
    if not math.isfinite(value) or value <= 0:
        raise ValueError("SIN_MODEL_TIMEOUT_SEGUNDOS debe ser un número positivo de segundos")
    return value


def _prompt(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


EXTRACT_PROMPT = _prompt("extract_es.txt")
ANSWER_PROMPT = _prompt("answer_es.txt")


class ProviderError(RuntimeError):
    """An upstream provider failed or produced an unusable contract."""


class ErrorFormatoSalida(ProviderError):
    """El proveedor respondió, pero la salida del modelo no es un JSON válido del contrato."""


class BudgetExceeded(ProviderError):
    """The configured run budget was exhausted."""


class _InvalidResponse(Exception):
    def __init__(
        self,
        message: str,
        completion: _Completion | None = None,
        *,
        formato: bool = False,
    ):
        super().__init__(message)
        self.completion = completion
        self.formato = formato


class ModelRate(BaseModel):
    input_usd_per_million: float = Field(ge=0)
    output_usd_per_million: float = Field(ge=0)
    source: str | None = None
    date: str | None = None


@dataclass(frozen=True)
class BudgetLimits:
    max_calls: int | None = None
    max_tokens: int | None = None
    max_usd: float | None = None
    max_seconds: float | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> BudgetLimits:
        def parse_int(name: str) -> int | None:
            raw = env.get(name, "").strip()
            if not raw:
                return None
            try:
                value = int(raw)
            except ValueError:
                raise ValueError(f"{name} debe ser un entero no negativo") from None
            if value < 0:
                raise ValueError(f"{name} debe ser un entero no negativo")
            return value

        def parse_float(name: str) -> float | None:
            raw = env.get(name, "").strip()
            if not raw:
                return None
            try:
                value = float(raw)
            except ValueError:
                raise ValueError(f"{name} debe ser un número no negativo") from None
            if value < 0 or value != value:
                raise ValueError(f"{name} debe ser un número no negativo")
            return value

        return cls(
            max_calls=parse_int("SIN_BUDGET_MAX_CALLS"),
            max_tokens=parse_int("SIN_BUDGET_MAX_TOKENS"),
            max_usd=parse_float("SIN_BUDGET_MAX_USD"),
            max_seconds=parse_float("SIN_BUDGET_MAX_SECONDS"),
        )


class Budget:
    """Tope de llamadas, tokens, costo y tiempo compartido por una corrida."""

    def __init__(
        self,
        limits: BudgetLimits | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.limits = limits or BudgetLimits()
        self._clock = clock
        self._started = clock()
        self._lock = threading.Lock()
        self.calls = 0
        self.tokens = 0
        self.usd = 0.0
        self.exceeded_reason: str | None = None

    @property
    def exceeded(self) -> bool:
        return self.exceeded_reason is not None

    @property
    def incomplete(self) -> bool:
        return self.exceeded

    @property
    def elapsed_seconds(self) -> float:
        return max(0.0, self._clock() - self._started)

    def message(self, reason: str) -> str:
        detail = {
            "max_calls": f"límite de {self.limits.max_calls} llamadas",
            "max_tokens": f"límite de {self.limits.max_tokens} tokens",
            "max_usd": f"límite de USD {self.limits.max_usd}",
            "max_seconds": f"límite de {self.limits.max_seconds} segundos",
        }.get(reason, reason)
        return f"Presupuesto de la corrida agotado ({reason}: {detail})"

    def check(self) -> None:
        with self._lock:
            reason = self.exceeded_reason
            if reason is None:
                limits = self.limits
                if limits.max_calls is not None and self.calls >= limits.max_calls:
                    reason = "max_calls"
                elif limits.max_tokens is not None and self.tokens >= limits.max_tokens:
                    reason = "max_tokens"
                elif limits.max_usd is not None and self.usd >= limits.max_usd:
                    reason = "max_usd"
                elif limits.max_seconds is not None and self._clock() - self._started >= limits.max_seconds:
                    reason = "max_seconds"
                if reason is not None:
                    self.exceeded_reason = reason
            if reason is not None:
                raise BudgetExceeded(self.message(reason))

    def record(self, *, tokens: int | None = None, cost_usd: float | None = None) -> str | None:
        with self._lock:
            self.calls += 1
            if tokens is not None:
                self.tokens += max(tokens, 0)
            if cost_usd is not None:
                self.usd += max(cost_usd, 0.0)
            limits = self.limits
            if self.exceeded_reason is None:
                if limits.max_tokens is not None and self.tokens > limits.max_tokens:
                    self.exceeded_reason = "max_tokens"
                elif limits.max_usd is not None and self.usd > limits.max_usd + 1e-12:
                    self.exceeded_reason = "max_usd"
            return self.exceeded_reason

    def snapshot(self) -> dict[str, Any]:
        return {
            "limites": {
                "max_calls": self.limits.max_calls,
                "max_tokens": self.limits.max_tokens,
                "max_usd": self.limits.max_usd,
                "max_seconds": self.limits.max_seconds,
            },
            "llamadas": self.calls,
            "tokens": self.tokens,
            "usd": round(self.usd, 9),
            "segundos": round(self.elapsed_seconds, 3),
            "incompleta": self.incomplete,
            "motivo": self.exceeded_reason,
        }


@dataclass(frozen=True)
class CallRecord:
    etapa: str
    proveedor: str
    endpoint: str
    modelo_solicitado: str
    modelo_devuelto: str | None
    tokens_entrada: int | None
    tokens_salida: int | None
    tokens_total: int | None
    latencia_ms: float
    resultado: str
    error: str | None
    usage: dict[str, Any] | None = None
    usage_opencode: dict[str, Any] | None = None
    costo_usd: float | None = None
    costo_origen: str | None = None
    tarifa_fuente: str | None = None
    tarifa_fecha: str | None = None
    finish_reason: str | None = None
    ajuste: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "etapa": self.etapa,
            "proveedor": self.proveedor,
            "endpoint": self.endpoint,
            "modelo_solicitado": self.modelo_solicitado,
            "modelo_devuelto": self.modelo_devuelto,
            "tokens_entrada": self.tokens_entrada,
            "tokens_salida": self.tokens_salida,
            "tokens_total": self.tokens_total,
            "latencia_ms": self.latencia_ms,
            "resultado": self.resultado,
            "error": self.error,
            "usage": copy.deepcopy(self.usage),
            "usage_opencode": copy.deepcopy(self.usage_opencode),
            "costo_usd": self.costo_usd,
            "costo_origen": self.costo_origen,
            "tarifa_fuente": self.tarifa_fuente,
            "tarifa_fecha": self.tarifa_fecha,
            "finish_reason": self.finish_reason,
            "ajuste": self.ajuste,
        }


@dataclass(frozen=True)
class ProviderConfig:
    provider: Literal["opencode_go", "deepseek", "fake"]
    opencode_base_url: str
    generation_model: str
    judge_model: str
    opencode_session: str
    rates: dict[str, ModelRate]
    budget: BudgetLimits
    fake_fixtures: Path | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> ProviderConfig:
        source = os.environ if env is None else env
        explicit = source.get("SIN_PROVIDER", "").strip().lower()
        if explicit and explicit not in {"opencode_go", "deepseek", "fake"}:
            raise ValueError("SIN_PROVIDER debe ser opencode_go, deepseek o fake")
        provider_name: Literal["opencode_go", "deepseek", "fake"]
        if explicit:
            provider_name = cast(Literal["opencode_go", "deepseek", "fake"], explicit)
        elif source.get("OPENCODE_API_KEY", "").strip():
            provider_name = "opencode_go"
        elif source.get("DEEPSEEK_API_KEY", "").strip():
            provider_name = "deepseek"
        else:
            provider_name = "fake"
        provider = provider_name

        base_url = source.get("OPENCODE_GO_BASE_URL", "").strip() or OPENCODE_GO_DEFAULT_BASE_URL
        base_url = base_url.rstrip("/")
        if "/inference/openai" in base_url:
            raise ValueError("OPENCODE_GO_BASE_URL debe usar el endpoint /inference/go/... de OpenCode Go")

        generation_default = FLASH if provider == "deepseek" else DEFAULT_GO_GENERATION_MODEL
        judge_default = FLASH if provider == "deepseek" else DEFAULT_JUDGE_MODEL
        generation_model = source.get("SIN_GENERATION_MODEL", "").strip() or generation_default
        judge_model = source.get("SIN_JUDGE_MODEL", "").strip() or judge_default
        session = source.get("SIN_OPENCODE_SESSION", "").strip() or f"rag-sin-{uuid4().hex}"

        raw_rates = source.get("SIN_MODEL_RATES", "").strip()
        rates: dict[str, ModelRate] = {}
        if raw_rates:
            try:
                parsed = json.loads(raw_rates)
                if not isinstance(parsed, dict):
                    raise ValueError
                rates = {str(model): ModelRate.model_validate(rate) for model, rate in parsed.items()}
            except (ValueError, ValidationError):
                raise ValueError("SIN_MODEL_RATES debe ser un objeto JSON de tarifas por modelo") from None

        fixtures_raw = source.get("SIN_FAKE_FIXTURES", "").strip()
        return cls(
            provider=provider,
            opencode_base_url=base_url,
            generation_model=generation_model,
            judge_model=judge_model,
            opencode_session=session,
            rates=rates,
            budget=BudgetLimits.from_env(source),
            fake_fixtures=Path(fixtures_raw) if fixtures_raw else None,
        )

    @property
    def required_key_env(self) -> str | None:
        if self.provider == "opencode_go":
            return "OPENCODE_API_KEY"
        if self.provider == "deepseek":
            return "DEEPSEEK_API_KEY"
        return None


@dataclass
class _Completion:
    data: dict[str, Any] | None = None
    usage: dict[str, Any] | None = None
    usage_opencode: dict[str, Any] | None = None
    model: str | None = None
    finish_reason: str | None = None
    ajuste: str | None = None


def _token_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _token_counts(usage: dict[str, Any] | None) -> tuple[int | None, int | None, int | None]:
    if not isinstance(usage, dict):
        return None, None, None
    sources: list[dict[str, Any]] = [usage]
    opencode = usage.get("opencode")
    if isinstance(opencode, dict):
        sources.append(opencode)
        if isinstance(opencode.get("tokens"), dict):
            sources.append(opencode["tokens"])
    if isinstance(usage.get("tokens"), dict):
        sources.append(usage["tokens"])
    input_tokens = next(
        (value for source in sources for key in ("prompt_tokens", "input_tokens")
         if (value := _token_int(source.get(key))) is not None),
        None,
    )
    output_tokens = next(
        (value for source in sources for key in ("completion_tokens", "output_tokens")
         if (value := _token_int(source.get(key))) is not None),
        None,
    )
    total_tokens = next(
        (value for source in sources if (value := _token_int(source.get("total_tokens"))) is not None),
        None,
    )
    if total_tokens is None and input_tokens is not None and output_tokens is not None:
        total_tokens = input_tokens + output_tokens
    return input_tokens, output_tokens, total_tokens


class ModelProvider:
    """Interfaz única: generar respuestas y auditar con registro por llamada."""

    provider_name: str = "base"
    label: str = "Proveedor"
    endpoint: str = ""

    def __init__(
        self,
        *,
        generation_model: str,
        judge_model: str,
        rates: Mapping[str, ModelRate] | None = None,
        budget: Budget | None = None,
    ):
        self.generation_model = generation_model
        self.judge_model = judge_model
        self.rates = dict(rates or {})
        self.budget = budget or Budget()
        self.calls: list[CallRecord] = []
        self._lock = threading.Lock()

    def _request(self, etapa: str, model: str, messages: list[dict], limit: int) -> _Completion:
        raise NotImplementedError

    def _cost(
        self,
        usage: dict[str, Any] | None,
        usage_opencode: dict[str, Any] | None,
        returned_model: str | None,
        requested_model: str,
    ) -> tuple[float | None, str | None, str | None, str | None]:
        if isinstance(usage_opencode, dict):
            list_cost = usage_opencode.get("list_cost")
            if isinstance(list_cost, (int, float)) and not isinstance(list_cost, bool):
                return float(list_cost), "list_cost", None, None
        input_tokens, output_tokens, _ = _token_counts(usage)
        if usage is None or (input_tokens is None and output_tokens is None):
            return None, None, None, None
        rate = self.rates.get(returned_model or "") or self.rates.get(requested_model)
        if rate is None:
            return None, None, None, None
        cost = ((input_tokens or 0) * rate.input_usd_per_million
                + (output_tokens or 0) * rate.output_usd_per_million) / 1_000_000
        return round(cost, 9), "tarifas", rate.source, rate.date

    def _execute(self, etapa: str, messages: list[dict], limit: int) -> dict[str, Any]:
        model = self.generation_model if etapa in {"generacion", "extraccion"} else self.judge_model
        atributos = {
            "gen_ai.operation.name": "chat",
            "gen_ai.provider.name": nombre_proveedor_genai(self.provider_name, model),
            "gen_ai.request.model": model,
            "gen_ai.output.type": "json",
            "rag_sin.call.etapa": etapa,
            "rag_sin.provider.adapter": self.provider_name,
        }
        with trazar(f"chat {model}", atributos, tipo="CLIENT") as span:
            self.budget.check()
            started = perf_counter()
            completion: _Completion | None = None
            data: dict[str, Any] | None = None
            error: str | None = None
            error_formato = False
            try:
                completion = self._request(etapa, model, messages, limit)
                data = completion.data
                if etapa == "auditoria":
                    try:
                        data = Audit.model_validate(data).model_dump()
                    except (ValidationError, TypeError):
                        raise _InvalidResponse(
                            f"{self.label} devolvió una auditoría con formato inesperado",
                            completion,
                            formato=True,
                        ) from None
            except _InvalidResponse as exc:
                completion = exc.completion
                error = str(exc)
                error_formato = exc.formato
            except ProviderError as exc:
                error = str(exc)
            latency_ms = round((perf_counter() - started) * 1000, 3)
            usage = completion.usage if completion else None
            usage_opencode = completion.usage_opencode if completion else None
            input_tokens, output_tokens, total_tokens = _token_counts(usage)
            returned_model = completion.model if completion else None
            cost_usd, cost_origen, rate_source, rate_date = self._cost(
                usage, usage_opencode, returned_model, model,
            )
            record = CallRecord(
                etapa=etapa,
                proveedor=self.provider_name,
                endpoint=self.endpoint,
                modelo_solicitado=model,
                modelo_devuelto=returned_model,
                tokens_entrada=input_tokens,
                tokens_salida=output_tokens,
                tokens_total=total_tokens,
                latencia_ms=latency_ms,
                resultado="error" if error else "ok",
                error=error,
                usage=copy.deepcopy(usage),
                usage_opencode=copy.deepcopy(usage_opencode),
                costo_usd=cost_usd,
                costo_origen=cost_origen,
                tarifa_fuente=rate_source,
                tarifa_fecha=rate_date,
                finish_reason=completion.finish_reason if completion else None,
                ajuste=completion.ajuste if completion else None,
            )
            with self._lock:
                self.calls.append(record)
            exceeded = self.budget.record(tokens=total_tokens, cost_usd=cost_usd)
            event(
                "proveedor",
                etapa=etapa,
                proveedor=self.provider_name,
                modelo=returned_model or model,
                tokens_entrada=input_tokens,
                tokens_salida=output_tokens,
                tokens_total=total_tokens,
                latencia_ms=latency_ms,
                resultado=record.resultado,
                error=error,
                costo_usd=cost_usd,
            )
            anotar_span(span, {
                "gen_ai.response.model": returned_model,
                "gen_ai.usage.input_tokens": input_tokens,
                "gen_ai.usage.output_tokens": output_tokens,
                "gen_ai.response.finish_reasons": [record.finish_reason] if record.finish_reason else None,
            })
            if error:
                if error_formato:
                    raise ErrorFormatoSalida(error) from None
                raise ProviderError(error) from None
            if exceeded is not None:
                raise BudgetExceeded(self.budget.message(exceeded))
            if data is None:
                raise ProviderError(f"{self.label} devolvió un formato inesperado")
            return data

    def answer(
        self,
        question: str,
        evidence: list[dict],
        limit: int = DEFAULT_OUTPUT_TOKENS,
    ) -> dict[str, Any]:
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit debe ser un entero positivo")
        documentary_evidence = [
            {key: passage[key] for key in ("id", "norma", "pagina_pdf", "fragmento") if key in passage}
            for passage in evidence
        ]
        return self._execute(
            "generacion",
            [
                {"role": "system", "content": ANSWER_PROMPT},
                {"role": "user", "content": json.dumps(
                    {"consulta": question, "evidencia": documentary_evidence}, ensure_ascii=False,
                )},
            ],
            limit,
        )

    def audit(self, messages: list[dict], limit: int = 3500) -> dict[str, Any]:
        return self._execute("auditoria", messages, limit)


def _fake_payload(messages: list[dict]) -> dict[str, Any]:
    for message in reversed(messages):
        if message.get("role") != "user":
            continue
        content = message.get("content")
        if isinstance(content, str):
            texto = content.split("\n\nNota de corrección:", 1)[0]
            try:
                parsed = json.loads(texto)
            except ValueError:
                return {}
            return parsed if isinstance(parsed, dict) else {}
    return {}


class FakeProvider(ModelProvider):
    """Proveedor falso determinista, sin red ni claves, con fixtures opcionales."""

    provider_name = "fake"
    label = "Proveedor falso"
    endpoint = FAKE_ENDPOINT

    def __init__(
        self,
        *,
        generation_model: str | None = None,
        judge_model: str | None = None,
        responses: Mapping[str, dict[str, Any]] | None = None,
        audits: Mapping[str, dict[str, Any]] | None = None,
        fixtures_path: Path | None = None,
        rates: Mapping[str, ModelRate] | None = None,
        budget: Budget | None = None,
        usage: Mapping[str, Any] | None = None,
    ):
        super().__init__(
            generation_model=generation_model or os.environ.get("SIN_GENERATION_MODEL") or DEFAULT_GO_GENERATION_MODEL,
            judge_model=judge_model or os.environ.get("SIN_JUDGE_MODEL") or DEFAULT_JUDGE_MODEL,
            rates=rates,
            budget=budget,
        )
        self._usage = copy.deepcopy(dict(usage)) if usage is not None else None
        file_responses: dict[str, dict[str, Any]] = {}
        file_audits: dict[str, dict[str, Any]] = {}
        if fixtures_path is not None:
            try:
                raw = json.loads(Path(fixtures_path).read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    raise ValueError
                loaded_responses = raw.get("generation", {})
                loaded_audits = raw.get("audit", {})
                if not isinstance(loaded_responses, dict) or not isinstance(loaded_audits, dict):
                    raise ValueError
                file_responses = loaded_responses
                file_audits = loaded_audits
            except (OSError, ValueError):
                raise ProviderError("No se pudieron leer los fixtures del proveedor falso") from None
        self._responses = {**file_responses, **dict(responses or {})}
        self._audits = {**file_audits, **dict(audits or {})}

    def _request(self, etapa: str, model: str, messages: list[dict], limit: int) -> _Completion:
        payload = _fake_payload(messages)
        if etapa == "generacion":
            question = payload.get("consulta", "")
            fixture = self._responses.get(str(question)) or self._responses.get("default")
            if fixture is not None:
                data = copy.deepcopy(fixture)
            else:
                evidence = payload.get("evidencia") or []
                if evidence:
                    data = {
                        "estado": "completa",
                        "afirmaciones": [{
                            "texto": "Respuesta simulada por el proveedor falso.",
                            "evidencias": [evidence[0]["id"]],
                        }],
                        "evidencia_faltante": None,
                    }
                else:
                    data = {
                        "estado": "abstencion",
                        "afirmaciones": [],
                        "evidencia_faltante": "El proveedor falso no tiene evidencia para responder.",
                    }
            return _Completion(
                data=data, model=model, finish_reason="stop", usage=copy.deepcopy(self._usage),
            )
        if etapa == "auditoria":
            question = payload.get("pregunta", "")
            fixture = self._audits.get(str(question)) or self._audits.get("default")
            if fixture is not None:
                return _Completion(
                    data=copy.deepcopy(fixture), model=model, finish_reason="stop",
                    usage=copy.deepcopy(self._usage),
                )
            response = payload.get("respuesta")
            claims = response.get("afirmaciones") if isinstance(response, dict) else None
            audits = []
            for claim in claims if isinstance(claims, list) else []:
                citations = claim.get("citas") if isinstance(claim, dict) else None
                audits.append({
                    "respaldo": "exacto",
                    "citas": ["exacta"] * (len(citations) if isinstance(citations, list) else 0),
                    "error_temporal": False,
                    "error_cifra": False,
                    "motivo": "Afirmación simulada por el proveedor falso.",
                })
            missing = isinstance(response, dict) and bool(response.get("evidencia_faltante"))
            data = {
                "correccion": "correcta",
                "faltante_correcto": missing,
                "falsa_abstencion": False,
                "afirmaciones": audits,
                "motivo": "Auditoría simulada por el proveedor falso.",
            }
            return _Completion(
                data=data, model=model, finish_reason="stop", usage=copy.deepcopy(self._usage),
            )
        raise ProviderError("El proveedor falso no implementa extracción")


def _body_text(response: httpx.Response) -> str:
    try:
        return response.text[:1000].lower()
    except Exception:  # pragma: no cover - respuesta sin cuerpo legible
        return ""


class _OpenAICompatibleProvider(ModelProvider):
    provider_name = "openai_compatible"
    label = "Proveedor"
    api_key_env = ""

    def __init__(
        self,
        client: httpx.Client,
        *,
        endpoint_url: str,
        generation_model: str,
        judge_model: str,
        api_key: str | None = None,
        rates: Mapping[str, ModelRate] | None = None,
        budget: Budget | None = None,
    ):
        super().__init__(
            generation_model=generation_model,
            judge_model=judge_model,
            rates=rates,
            budget=budget,
        )
        self.client = client
        self.endpoint = endpoint_url
        self._api_key_value = api_key
        self._closes_client = False

    def close(self) -> None:
        if self._closes_client:
            self.client.close()

    def _api_key(self) -> str:
        key = self._api_key_value if self._api_key_value is not None else os.environ.get(self.api_key_env)
        if not key:
            raise ProviderError(f"Falta configurar {self.api_key_env}")
        return key

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key()}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        }

    def _send(self, body: dict[str, Any], headers: dict[str, str]) -> httpx.Response:
        try:
            return self.client.post(self.endpoint, json=body, headers=headers)
        except httpx.TimeoutException:
            raise ProviderError("El proveedor agotó el tiempo de espera") from None
        except httpx.RequestError:
            raise ProviderError("No se pudo conectar con el proveedor") from None

    def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        headers = self._headers()
        response = self._send(body, headers)
        if response.status_code >= 400:
            raise ProviderError(f"El proveedor devolvió HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError:
            raise ProviderError("El proveedor no devolvió una respuesta JSON utilizable") from None
        if not isinstance(payload, dict):
            raise ProviderError("El proveedor no devolvió una respuesta JSON utilizable")
        return payload

    def _usage_opencode(self, usage: dict[str, Any] | None) -> dict[str, Any] | None:
        return None

    def _complete_from_response(
        self, response: httpx.Response, ajuste: str | None = None,
    ) -> _Completion:
        if response.status_code >= 400:
            raise ProviderError(f"{self.label} devolvió HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError:
            raise ProviderError("El proveedor no devolvió una respuesta JSON utilizable") from None
        if not isinstance(payload, dict):
            raise ProviderError("El proveedor no devolvió una respuesta JSON utilizable")
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else None
        model = payload.get("model") if isinstance(payload.get("model"), str) else None
        choices = payload.get("choices")
        first = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else None
        finish_reason = first.get("finish_reason") if first and isinstance(first.get("finish_reason"), str) else None
        message = first.get("message") if first and isinstance(first.get("message"), dict) else None
        content = message.get("content") if message else None
        completion = _Completion(
            usage=copy.deepcopy(usage),
            usage_opencode=copy.deepcopy(self._usage_opencode(usage)),
            model=model,
            finish_reason=finish_reason,
            ajuste=ajuste,
        )
        if first is None or not isinstance(content, str):
            raise _InvalidResponse(f"{self.label} devolvió un formato inesperado", completion, formato=True)
        if finish_reason != "stop":
            raise _InvalidResponse(f"{self.label} devolvió una respuesta incompleta", completion)
        try:
            data = json.loads(content)
        except (TypeError, ValueError):
            raise _InvalidResponse(
                f"{self.label} devolvió un formato inesperado", completion, formato=True
            ) from None
        if not isinstance(data, dict):
            raise _InvalidResponse(f"{self.label} devolvió un formato inesperado", completion, formato=True)
        completion.data = data
        return completion

    def extract(self, image: bytes, limit: int) -> tuple[dict[str, Any], dict[str, Any]]:
        encoded = base64.b64encode(image).decode("ascii")
        data = self._execute(
            "extraccion",
            [{"role": "user", "content": [
                {"type": "text", "text": EXTRACT_PROMPT},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}},
            ]}],
            limit,
        )
        usage = next((call.usage for call in reversed(self.calls) if call.etapa == "extraccion"), None)
        return data, dict(usage or {})


class OpenCodeGoProvider(_OpenAICompatibleProvider):
    provider_name = "opencode_go"
    label = "OpenCode Go"
    api_key_env = "OPENCODE_API_KEY"

    def __init__(
        self,
        client: httpx.Client,
        *,
        base_url: str | None = None,
        generation_model: str | None = None,
        judge_model: str | None = None,
        session: str | None = None,
        api_key: str | None = None,
        rates: Mapping[str, ModelRate] | None = None,
        budget: Budget | None = None,
    ):
        resolved_base = (
            base_url or os.environ.get("OPENCODE_GO_BASE_URL") or OPENCODE_GO_DEFAULT_BASE_URL
        ).strip().rstrip("/")
        if "/inference/openai" in resolved_base:
            raise ValueError("OPENCODE_GO_BASE_URL debe usar el endpoint /inference/go/... de OpenCode Go")
        resolved_session = (session or os.environ.get("SIN_OPENCODE_SESSION") or "").strip()
        self.session_id = resolved_session or f"rag-sin-{uuid4().hex}"
        super().__init__(
            client,
            endpoint_url=f"{resolved_base}/chat/completions",
            generation_model=(
                generation_model or os.environ.get("SIN_GENERATION_MODEL") or DEFAULT_GO_GENERATION_MODEL
            ),
            judge_model=judge_model or os.environ.get("SIN_JUDGE_MODEL") or DEFAULT_JUDGE_MODEL,
            api_key=api_key,
            rates=rates,
            budget=budget,
        )

    def _headers(self) -> dict[str, str]:
        headers = super()._headers()
        headers["x-opencode-session"] = self.session_id
        return headers

    def _body(
        self, model: str, messages: list[dict], limit: int, *, include_response_format: bool,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"model": model, "messages": messages, "max_tokens": limit}
        nombre = model.strip().lower().rsplit("/", 1)[-1]
        if nombre.startswith("deepseek"):
            body["thinking"] = {"type": "disabled"}
        if include_response_format:
            body["response_format"] = {"type": "json_object"}
        return body

    def _usage_opencode(self, usage: dict[str, Any] | None) -> dict[str, Any] | None:
        if isinstance(usage, dict) and isinstance(usage.get("opencode"), dict):
            return usage["opencode"]
        return None

    def _request(self, etapa: str, model: str, messages: list[dict], limit: int) -> _Completion:
        headers = self._headers()
        body = self._body(model, messages, limit, include_response_format=True)
        response = self._send(body, headers)
        ajuste = None
        if response.status_code in {400, 422} and "response_format" in _body_text(response):
            ajuste = "sin_response_format"
            body = self._body(model, messages, limit, include_response_format=False)
            response = self._send(body, headers)
        return self._complete_from_response(response, ajuste=ajuste)


class DeepSeekProvider(_OpenAICompatibleProvider):
    provider_name = "deepseek"
    label = "DeepSeek"
    api_key_env = "DEEPSEEK_API_KEY"

    def __init__(
        self,
        client: httpx.Client,
        *,
        generation_model: str | None = None,
        judge_model: str | None = None,
        api_key: str | None = None,
        rates: Mapping[str, ModelRate] | None = None,
        budget: Budget | None = None,
    ):
        super().__init__(
            client,
            endpoint_url=DEEPSEEK_ENDPOINT,
            generation_model=generation_model or os.environ.get("SIN_GENERATION_MODEL") or FLASH,
            judge_model=judge_model or os.environ.get("SIN_JUDGE_MODEL") or FLASH,
            api_key=api_key,
            rates=rates,
            budget=budget,
        )

    def _request(self, etapa: str, model: str, messages: list[dict], limit: int) -> _Completion:
        headers = self._headers()
        body = {
            "model": model,
            "thinking": {"type": "disabled"},
            "max_tokens": limit,
            "response_format": {"type": "json_object"},
            "messages": messages,
        }
        return self._complete_from_response(self._send(body, headers))


Providers = DeepSeekProvider


def create_provider(
    client: httpx.Client | None = None,
    *,
    config: ProviderConfig | None = None,
    budget: Budget | None = None,
    env: Mapping[str, str] | None = None,
) -> ModelProvider:
    resolved = config or ProviderConfig.from_env(env)
    shared_budget = budget or Budget(resolved.budget)
    source_env = os.environ if env is None else env
    timeout = timeout_proveedor(source_env)
    if resolved.provider == "fake":
        return FakeProvider(
            generation_model=resolved.generation_model,
            judge_model=resolved.judge_model,
            fixtures_path=resolved.fake_fixtures,
            rates=resolved.rates,
            budget=shared_budget,
        )
    session_client = client or httpx.Client(timeout=timeout)
    if resolved.provider == "opencode_go":
        provider: ModelProvider = OpenCodeGoProvider(
            session_client,
            base_url=resolved.opencode_base_url,
            generation_model=resolved.generation_model,
            judge_model=resolved.judge_model,
            session=resolved.opencode_session,
            api_key=source_env.get("OPENCODE_API_KEY") or None,
            rates=resolved.rates,
            budget=shared_budget,
        )
    else:
        provider = DeepSeekProvider(
            session_client,
            generation_model=resolved.generation_model,
            judge_model=resolved.judge_model,
            api_key=source_env.get("DEEPSEEK_API_KEY") or None,
            rates=resolved.rates,
            budget=shared_budget,
        )
    if client is None and isinstance(provider, _OpenAICompatibleProvider):
        provider._closes_client = True
    return provider

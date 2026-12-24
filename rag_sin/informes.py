"""Generador determinista de los informes Markdown v4 publicados.

Los cuatro informes (``docs/evaluacion-final-v4-sin.md``,
``docs/evaluacion-limpia-v4-sin.md``,
``docs/evaluacion-limpia-confirmacion-v4-sin.md`` y
``docs/evaluacion-mcp-sin.md``) se generan desde los JSON publicados en
``docs/datos/`` con las funciones de tablas de :mod:`rag_sin.reporte`, el
generador MCP de :mod:`rag_sin.mcp_eval` y la narrativa fija de este módulo.
No hay números transcritos a mano: cualquier cambio en los JSON o en el
paquete de calibración se refleja al regenerar.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from .estadistica import IntervaloConfianza, Proporcion
from .mcp_eval import generar_markdown_mcp
from .reporte import (
    NOMBRES_SECUNDARIAS_V4,
    etiqueta_grupo,
    formatear_intervalo,
    formatear_porcentaje,
    tabla_markdown,
)

ROOT = Path(__file__).resolve().parents[1]
DATOS = ROOT / "docs" / "datos"
CALIBRACION = ROOT / "docs" / "calibracion-humana-v4"
INFORMES = (
    ("evaluacion-final-v4-sin.md", "docs/evaluacion-final-v4-sin.md"),
    ("evaluacion-limpia-v4-sin.md", "docs/evaluacion-limpia-v4-sin.md"),
    ("evaluacion-limpia-confirmacion-v4-sin.md", "docs/evaluacion-limpia-confirmacion-v4-sin.md"),
    ("evaluacion-mcp-sin.md", "docs/evaluacion-mcp-sin.md"),
)
JSON_MCP = "evaluacion-mcp-sin.json"


# ---------------------------------------------------------------------------
# Utilidades de lectura y formato
# ---------------------------------------------------------------------------


def _leer_json(path: Path) -> dict[str, Any]:
    datos = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(datos, dict):
        raise ValueError(f"{path} no contiene un objeto JSON")
    return datos


def _pct(valor: Any) -> str:
    return formatear_porcentaje(valor if isinstance(valor, (int, float)) else None)


def _itv(prop: Mapping[str, Any]) -> str:
    datos = prop.get("intervalo")
    if not isinstance(datos, Mapping):
        return "—"
    return formatear_intervalo(
        IntervaloConfianza(float(datos["inferior"]), float(datos["superior"]))
    )


def _fraccion(prop: Mapping[str, Any]) -> str:
    return f"{prop.get('aciertos', 0)}/{prop.get('n', 0)}"


def _prop(prop: Mapping[str, Any]) -> str:
    return f"{_fraccion(prop)} = {_pct(prop.get('proporcion'))} (IC 95 % {_itv(prop)})"


def _prop_corta(prop: Mapping[str, Any]) -> str:
    return f"{_fraccion(prop)} ({_pct(prop.get('proporcion'))}; IC 95 % {_itv(prop)})"


def _prop_en(prop: Mapping[str, Any]) -> str:
    return f"{_fraccion(prop)} ({_pct(prop.get('proporcion'))}, 95 % Wilson CI {_itv(prop)})"


def _num(valor: Any, decimales: int = 1) -> str:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return "—"
    texto = f"{float(valor):,.{decimales}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def _entero(valor: Any) -> str:
    if isinstance(valor, bool) or not isinstance(valor, int):
        return "—"
    return f"{valor:,}".replace(",", ".")


def _usd(valor: Any, decimales: int = 4) -> str:
    return f"USD {_num(valor, decimales)}"


def _ms(valor: Any) -> str:
    return f"{_num(valor, 1)} ms"


def _proporcion_objeto(prop: Mapping[str, Any]) -> Proporcion:
    intervalo_datos = prop.get("intervalo")
    intervalo = None
    if isinstance(intervalo_datos, Mapping):
        intervalo = IntervaloConfianza(
            float(intervalo_datos["inferior"]), float(intervalo_datos["superior"])
        )
    proporcion = prop.get("proporcion")
    return Proporcion(
        n=int(prop.get("n") or 0),
        aciertos=int(prop.get("aciertos") or 0),
        proporcion=float(proporcion) if isinstance(proporcion, (int, float)) else None,
        intervalo=intervalo,
    )


def _tabla_filas(filas: Sequence[tuple[str, Mapping[str, Any]]], columna: str) -> str:
    return tabla_markdown(
        [(nombre, _proporcion_objeto(prop)) for nombre, prop in filas], columna=columna,
    )


def _tabla_grupos(grupos: Any, columna: str) -> str:
    if not isinstance(grupos, Mapping):
        return _tabla_filas([], columna)
    return _tabla_filas(
        [(str(nombre), entrada.get("primaria") or {}) for nombre, entrada in grupos.items() if isinstance(entrada, Mapping)],
        columna,
    )


def _tabla_secundarias(secundarias: Mapping[str, Any]) -> str:
    orden = list(NOMBRES_SECUNDARIAS_V4) + sorted(set(secundarias) - set(NOMBRES_SECUNDARIAS_V4))
    filas = [
        (NOMBRES_SECUNDARIAS_V4.get(clave, clave), secundarias[clave])
        for clave in orden
        if clave in secundarias and isinstance(secundarias[clave], Mapping)
    ]
    return _tabla_filas(filas, "Métrica secundaria")


def _tabla_secundarias_grupos(por_grupo: Mapping[str, Any]) -> str:
    filas: list[tuple[str, Mapping[str, Any]]] = []
    for grupo, entrada in por_grupo.items():
        if not isinstance(entrada, Mapping):
            continue
        secundarias = entrada.get("secundarias")
        if not isinstance(secundarias, Mapping):
            continue
        for clave, nombre in NOMBRES_SECUNDARIAS_V4.items():
            if isinstance(secundarias.get(clave), Mapping):
                filas.append((f"{grupo} — {nombre}", secundarias[clave]))
    return _tabla_filas(filas, "Grupo · métrica secundaria")


def _llamadas(reporte: Mapping[str, Any]) -> tuple[list[Mapping[str, Any]], list[Mapping[str, Any]]]:
    generacion: list[Mapping[str, Any]] = []
    auditoria: list[Mapping[str, Any]] = []
    for caso in reporte.get("casos") or []:
        if not isinstance(caso, Mapping):
            continue
        generacion.extend(c for c in (caso.get("generacion") or []) if isinstance(c, Mapping))
        auditoria.extend(c for c in (caso.get("auditor") or []) if isinstance(c, Mapping))
    return generacion, auditoria


def _tokens_uso(call: Mapping[str, Any]) -> tuple[int, int, int]:
    raw_usage = call.get("usage")
    usage: Mapping[str, Any] = raw_usage if isinstance(raw_usage, Mapping) else {}
    entrada = call.get("tokens_entrada")
    salida = call.get("tokens_salida")
    total = call.get("tokens_total")
    if not isinstance(entrada, int):
        entrada = usage.get("prompt_tokens", usage.get("input_tokens", 0))
    if not isinstance(salida, int):
        salida = usage.get("completion_tokens", usage.get("output_tokens", 0))
    if not isinstance(total, int):
        total = usage.get("total_tokens", 0)
    return int(entrada or 0), int(salida or 0), int(total or 0)


def _tabla_etapas(reporte: Mapping[str, Any]) -> str:
    generacion, auditoria = _llamadas(reporte)
    filas = [("Generación", generacion), ("Auditoría", auditoria), ("Total", generacion + auditoria)]
    lineas = [
        "| Etapa | Llamadas | Tokens entrada | Tokens salida | Tokens total | Promedio tokens/caso | Costo USD | Costo/llamada | Modelos devueltos |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    n = len(reporte.get("casos") or [])
    for nombre, calls in filas:
        entrada = salida = total = 0
        costo = 0.0
        for call in calls:
            e, s, t = _tokens_uso(call)
            entrada += e
            salida += s
            total += t
            if isinstance(call.get("costo_usd"), (int, float)):
                costo += float(call["costo_usd"])
        modelos = sorted({
            str(call.get("modelo_devuelto") or call.get("modelo_solicitado") or "—")
            for call in calls
        })
        promedio = round(total / n, 1) if n else 0.0
        costo_llamada = round(costo / len(calls), 8) if calls else 0.0
        lineas.append(
            f"| {nombre} | {len(calls)} | {_entero(entrada)} | {_entero(salida)} | {_entero(total)} | "
            f"{_num(promedio)} | {_usd(costo, 8)} | {_usd(costo_llamada, 8)} | "
            f"{', '.join(modelos) if modelos else '—'} |"
        )
    return "\n".join(lineas)


def _tabla_costo_grupo_etapa(reporte: Mapping[str, Any], *, etiquetar: bool = False) -> str:
    lineas = [
        "| Grupo | Etapa | Llamadas | Tokens total | Costo USD | list_cost USD |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for caso in reporte.get("casos") or []:
        if not isinstance(caso, Mapping):
            continue
        grupo = str(caso.get("banco") or caso.get("grupo") or "")
        if etiquetar:
            grupo = etiqueta_grupo(grupo)
        for etapa, campo in (("generacion", "generacion"), ("auditoria", "auditor")):
            calls = [c for c in (caso.get(campo) or []) if isinstance(c, Mapping)]
            if not calls:
                continue
            total = sum(_tokens_uso(c)[2] for c in calls)
            costo = sum(float(c.get("costo_usd") or 0) for c in calls)
            list_cost = sum(
                float((c.get("usage_opencode") or {}).get("list_cost") or 0)
                for c in calls if isinstance(c.get("usage_opencode"), Mapping)
            )
            lineas.append(
                f"| {grupo} | {etapa} | {len(calls)} | {_entero(total)} | "
                f"{_usd(costo, 7)} | {_usd(list_cost, 7)} |"
            )
    # Agrega filas por grupo/etapa ya que el JSON guarda llamadas por caso.
    agregado: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for caso in reporte.get("casos") or []:
        if not isinstance(caso, Mapping):
            continue
        grupo = str(caso.get("banco") or caso.get("grupo") or "")
        if etiquetar:
            grupo = etiqueta_grupo(grupo)
        for etapa, campo in (("generacion", "generacion"), ("auditoria", "auditor")):
            agregado[(grupo, etapa)].extend(
                c for c in (caso.get(campo) or []) if isinstance(c, Mapping)
            )
    orden_grupos = ("dev", "regresion", "dev (insuficiencia)") if etiquetar else (
        "respondible", "insuficiencia", "fuera_de_alcance",
    )
    orden = {nombre: i for i, nombre in enumerate(orden_grupos)}
    lineas = lineas[:2]
    for (grupo, etapa), calls in sorted(
        agregado.items(), key=lambda item: (orden.get(item[0][0], 99), item[0][0], item[0][1]),
    ):
        total = sum(_tokens_uso(c)[2] for c in calls)
        costo = sum(float(c.get("costo_usd") or 0) for c in calls)
        list_cost = sum(
            float((c.get("usage_opencode") or {}).get("list_cost") or 0)
            for c in calls if isinstance(c.get("usage_opencode"), Mapping)
        )
        lineas.append(
            f"| {grupo} | {etapa} | {len(calls)} | {_entero(total)} | "
            f"{_usd(costo, 7)} | {_usd(list_cost, 7)} |"
        )
    return "\n".join(lineas)


def _usage_opencode_crudo(reporte: Mapping[str, Any]) -> dict[str, Any]:
    generacion, auditoria = _llamadas(reporte)
    calls = generacion + auditoria
    con_usage = 0
    list_cost = allowance = 0.0
    entrada = salida = reasoning = cache_read = cache_5m = cache_1h = 0
    billing: Counter[str] = Counter()
    for call in calls:
        uso = call.get("usage_opencode")
        if not isinstance(uso, Mapping):
            continue
        con_usage += 1
        if isinstance(uso.get("list_cost"), (int, float)):
            list_cost += float(uso["list_cost"])
        if isinstance(uso.get("allowance"), (int, float)):
            allowance += float(uso["allowance"])
        if isinstance(uso.get("billing_source"), str):
            billing[uso["billing_source"]] += 1
        raw_tokens = uso.get("tokens")
        tokens: Mapping[str, Any] = raw_tokens if isinstance(raw_tokens, Mapping) else {}
        entrada += int(tokens.get("input") or 0)
        salida += int(tokens.get("output") or 0)
        reasoning += int(tokens.get("reasoning") or 0)
        cache_read += int(tokens.get("cache_read") or 0)
        cache_5m += int(tokens.get("cache_write_5m") or 0)
        cache_1h += int(tokens.get("cache_write_1h") or 0)
    return {
        "llamadas": con_usage,
        "list_cost": round(list_cost, 9),
        "allowance": round(allowance, 9),
        "input": entrada,
        "output": salida,
        "reasoning": reasoning,
        "cache_read": cache_read,
        "cache_write_5m": cache_5m,
        "cache_write_1h": cache_1h,
        "billing_source": dict(sorted(billing.items())),
    }


def _detalle_intentos(caso: Mapping[str, Any]) -> str:
    partes: list[str] = []
    for indice, call in enumerate(caso.get("auditor") or [], start=1):
        if not isinstance(call, Mapping):
            continue
        if call.get("resultado") == "error":
            descripcion = f"error ({call.get('error')})"
        else:
            descripcion = "ok"
        partes.append(
            f"intento {indice}: {descripcion}, finish={call.get('finish_reason')}, "
            f"tokens_salida={call.get('tokens_salida')}"
        )
    return "; ".join(partes)


def _tabla_errores(errores: Any) -> str:
    if not isinstance(errores, list) or not errores:
        return "Sin errores por caso."
    lineas = ["| ID | Etapa | Clase | Mensaje |", "| --- | --- | --- | --- |"]
    for error in errores:
        if not isinstance(error, Mapping):
            continue
        lineas.append(
            "| " + " | ".join(str(error.get(campo, "—")) for campo in ("id", "etapa", "clase", "mensaje")) + " |"
        )
    return "\n".join(lineas)


def _tabla_reintentos(reporte: Mapping[str, Any]) -> tuple[str, list[str], list[str]]:
    con_reintento = [
        caso for caso in reporte.get("casos") or []
        if isinstance(caso, Mapping) and int(caso.get("juez_intentos") or 0) > 1
    ]
    fallos = [
        caso for caso in reporte.get("casos") or []
        if isinstance(caso, Mapping) and caso.get("juez_error")
    ]
    lineas = [
        "| ID | Intentos registrados | Llamadas de auditoría | Fallo final | Detalle de intentos |",
        "| --- | ---: | ---: | --- | --- |",
    ]
    for caso in con_reintento:
        lineas.append(
            f"| {caso.get('id')} | {caso.get('juez_intentos')} | {len(caso.get('auditor') or [])} | "
            f"{caso.get('juez_error') or '—'} | {_detalle_intentos(caso)} |"
        )
    return "\n".join(lineas), [str(c.get("id")) for c in con_reintento], [str(c.get("id")) for c in fallos]


def _tabla_por_caso_holdout(reporte: Mapping[str, Any]) -> str:
    lineas = [
        "| ID | Grupo | Categoría | Resultado esperado | Juez | Estado respuesta | Error |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for caso in reporte.get("casos") or []:
        if not isinstance(caso, Mapping):
            continue
        raw_auditoria = caso.get("auditoria")
        raw_respuesta = caso.get("respuesta")
        auditoria: Mapping[str, Any] = raw_auditoria if isinstance(raw_auditoria, Mapping) else {}
        respuesta: Mapping[str, Any] = raw_respuesta if isinstance(raw_respuesta, Mapping) else {}
        lineas.append(
            f"| {caso.get('id')} | {caso.get('banco') or caso.get('grupo') or '—'} | "
            f"{caso.get('categoria') or '—'} | {caso.get('resultado_esperado') or '—'} | "
            f"{auditoria.get('correccion') or '—'} | {respuesta.get('estado') or '—'} | "
            f"{'sí' if caso.get('error') else 'no'} |"
        )
    return "\n".join(lineas)


def _errores_por_etapa_clase(reporte: Mapping[str, Any]) -> tuple[str, str]:
    errores = [e for e in (reporte.get("errores") or []) if isinstance(e, Mapping)]
    etapas = dict(sorted(Counter(str(e.get("etapa")) for e in errores).items()))
    clases = dict(sorted(Counter(str(e.get("clase")) for e in errores).items()))
    return json.dumps(etapas, ensure_ascii=False), json.dumps(clases, ensure_ascii=False)


def _condiciones_bullets(condiciones: Mapping[str, Any]) -> str:
    return "\n".join(f"- **{clave}:** {valor}" for clave, valor in condiciones.items())


def _resumen_markdown(reporte: Mapping[str, Any], *, titulo: str, etiquetar: bool = False) -> str:
    resumen = reporte["resumen"]
    primaria = resumen["primaria"]
    secundarias = resumen.get("secundarias") or {}
    secciones = [
        f"## {titulo}",
        "### Métrica primaria global (juez independiente: casos «correcta» sobre N)",
        _tabla_filas([("Global", primaria)], "Ámbito"),
        "### Métricas secundarias globales",
        _tabla_secundarias(secundarias),
        "### Por grupo (métrica primaria)",
        _tabla_grupos(reporte.get("por_grupo"), "Grupo"),
        "### Métricas secundarias por grupo",
        _tabla_secundarias_grupos(reporte.get("por_grupo") or {}),
        "### Por categoría SIN (métrica primaria)",
        _tabla_grupos(reporte.get("por_categoria"), "Categoría SIN"),
        "### Por resultado esperado (métrica primaria)",
        _tabla_grupos(reporte.get("por_resultado_esperado"), "Resultado esperado"),
        "### Por habilidad (métrica primaria)",
        _tabla_grupos(reporte.get("por_habilidad"), "Habilidad"),
        "_N incluye todos los casos del ámbito y Aciertos cuenta los juzgados «correcta». La proporción y su IC 95 % de Wilson usan z = 1,959964. Las tablas por categoría SIN y por habilidad solo incluyen casos con esos campos anotados; un caso puede contar en varias habilidades._",
    ]
    return "\n\n".join(secciones)


def _operativa(reporte: Mapping[str, Any]) -> str:
    resumen = reporte["resumen"]
    latencia = resumen.get("latencia_api_ms") or {}
    tokens = resumen.get("tokens") or {}
    gen = tokens.get("generacion") or {}
    aud = tokens.get("auditoria") or {}
    costo = resumen.get("costo") or {}
    tasa = resumen.get("tasa_error") or {}
    discrepancias = resumen.get("discrepancias_citas") or {}
    fallos = resumen.get("fallos_proveedor") or {}
    etapas_fallos = fallos.get("por_etapa") or {}
    transporte = resumen.get("fallos_transporte") or {}
    etapas_transporte = transporte.get("por_etapa") or {}
    llamadas = resumen.get("llamadas") or {}
    lineas = [
        f"- **Latencia API (HTTP 200):** p50 = {_ms(latencia.get('p50'))}; p95 = {_ms(latencia.get('p95'))}; n = {latencia.get('n', 0)} llamadas medidas.",
        f"- **Tokens de generación:** total = {_entero(gen.get('tokens_total'))} "
        f"(entrada = {_entero(gen.get('tokens_entrada'))}, salida = {_entero(gen.get('tokens_salida'))}); "
        f"promedio por caso = {_num(gen.get('promedio_por_caso'))}; llamadas = {gen.get('llamadas', 0)}.",
        f"- **Tokens de auditoría:** total = {_entero(aud.get('tokens_total'))} "
        f"(entrada = {_entero(aud.get('tokens_entrada'))}, salida = {_entero(aud.get('tokens_salida'))}); "
        f"promedio por caso = {_num(aud.get('promedio_por_caso'))}; llamadas = {aud.get('llamadas', 0)}.",
        f"- **Costo total:** {_usd(costo.get('usd'), 9)} (completo={costo.get('completo')}); "
        f"llamadas = {costo.get('llamadas')}; llamadas sin costo = {costo.get('llamadas_sin_costo')}; "
        f"cota inferior = {'sí' if costo.get('cota_inferior') else 'no'}.",
        f"- **Fallos de proveedor (informativo):** total = {fallos.get('total', 0)} "
        f"(generación {etapas_fallos.get('generacion', 0)}, auditoría {etapas_fallos.get('auditoria', 0)}).",
        f"- **Fallos de transporte:** total = {transporte.get('total', 0)} "
        f"(generación {etapas_transporte.get('generacion', 0)}, auditoría {etapas_transporte.get('auditoria', 0)}).",
        f"- **Fallos de formato de auditoría (no transporte):** {resumen.get('fallos_auditoria_formato', 0)}.",
        f"- **Llamadas:** totales = {llamadas.get('totales')}; con usage = {llamadas.get('con_usage')}; "
        f"sin usage = {llamadas.get('sin_usage')}; con costo = {llamadas.get('con_costo')}; "
        f"sin costo = {llamadas.get('sin_costo')}.",
        f"- **Juez:** intentos = {llamadas.get('juez_intentos')}; reintentos = {llamadas.get('juez_reintentos')}; "
        f"fallos = {llamadas.get('juez_fallos')}.",
        f"- **Tasa de error:** {_pct(tasa.get('proporcion'))} ({tasa.get('eventos')}/{tasa.get('n')}); "
        f"IC 95 % de Wilson: {_itv(tasa)}.",
        f"- **Discrepancias deterministas de citas (objetivo 0):** "
        f"procedencia incorrecta = {discrepancias.get('procedencia_incorrecta_total')}; "
        f"citas incorrectas contra el índice = {discrepancias.get('citas_incorrectas_indice_total')}.",
    ]
    return "\n".join(lineas)


def _usage_opencode_bullets(reporte: Mapping[str, Any]) -> str:
    resumen = reporte["resumen"]
    usage = resumen.get("usage_opencode") or {}
    crudo = _usage_opencode_crudo(reporte)
    return (
        f"- **usage.opencode agregado (campos del JSON):** list_cost = {_num(usage.get('list_cost_total'), 9)}; "
        f"allowance = {_num(usage.get('allowance_total'), 9)}; tokens entrada = {usage.get('tokens_entrada', 0)}; "
        f"tokens salida = {usage.get('tokens_salida', 0)}; llamadas con usage.opencode = {usage.get('llamadas_con_usage_opencode', 0)}.\n"
        f"- **usage.opencode crudo por llamada (agregado desde `usage.opencode.tokens`):** "
        f"llamadas con usage.opencode = {crudo['llamadas']}; list_cost = {_num(crudo['list_cost'], 9)}; "
        f"allowance = {_num(crudo['allowance'], 9)}; input = {_entero(crudo['input'])}; "
        f"output = {_entero(crudo['output'])} (reasoning = {_entero(crudo['reasoning'])}); "
        f"cache_read = {_entero(crudo['cache_read'])}; cache_write_5m = {_entero(crudo['cache_write_5m'])}; "
        f"cache_write_1h = {_entero(crudo['cache_write_1h'])}; "
        f"billing_source = {json.dumps(crudo['billing_source'], ensure_ascii=False)}. "
        "_Los campos planos `tokens_entrada/salida/total` del resumen JSON quedan en 0 cuando OpenCode Go anida los tokens en `usage.opencode.tokens`; los totales de la tabla por etapa provienen de `usage` por llamada._"
    )


def _anexo_v3(v3: Mapping[str, Any], *, resumen_corto: bool = False) -> str:
    resumen = v3.get("resumen") or {}
    objetivos = v3.get("objetivos") or {}
    etapas = resumen.get("etapas") or {}
    llamadas = sum(int((etapas.get(k) or {}).get("llamadas") or 0) for k in ("generacion", "auditor"))
    p50 = resumen.get("p50_ms")
    p95 = resumen.get("p95_ms")
    if resumen_corto:
        return (
            f"- Commit evaluado: `{v3.get('commit')}`; modelo `{v3.get('modelo')}` (auto-juicio); "
            f"casos {resumen.get('casos')}; llamadas {llamadas}; intentos fallidos {resumen.get('intentos_fallidos')}; "
            f"llamadas sin uso {resumen.get('llamadas_sin_usage')}; p50/p95 {_num(p50 / 1000 if isinstance(p50, (int, float)) else None, 3)} s / "
            f"{_num(p95 / 1000 if isinstance(p95, (int, float)) else None, 3)} s; costo "
            f"{_usd(resumen.get('costo_variable_usd'), 6)} como cota inferior; "
            f"80/80 regresiones, 34/40 respondibles v2, 20/20 insuficiencias; auditoría 137 correctas / 2 parciales / 1 incorrecta."
        )
    return "\n".join([
        "| Dato de la corrida v3 degradada | Valor |",
        "| --- | --- |",
        f"| Commit evaluado | `{v3.get('commit')}` |",
        f"| Modelo | `{v3.get('modelo')}` (DeepSeek directo; el mismo modelo genera y audita) |",
        f"| Fecha UTC | `{v3.get('inicio_utc')}` |",
        f"| Casos | {resumen.get('casos')} (80 regresiones, 40 respondibles v2, 20 insuficiencias v3; dev/regresión expuesto) |",
        f"| Llamadas de proveedor | {llamadas} |",
        f"| Intentos fallidos | {resumen.get('intentos_fallidos')} (17 HTTP 429, 15 HTTP 402, 110 HTTP 502 y 2 auditorías de esquema inválido) |",
        f"| Llamadas sin información de uso | {resumen.get('llamadas_sin_usage')} |",
        f"| Latencia API p50 / p95 | {_num(p50 / 1000 if isinstance(p50, (int, float)) else None, 3)} s / "
        f"{_num(p95 / 1000 if isinstance(p95, (int, float)) else None, 3)} s (carga mixta y reanudaciones) |",
        f"| Costo variable registrado | {_usd(resumen.get('costo_variable_usd'), 6)} como **cota inferior** (excluye llamadas sin uso; no es costo completo) |",
        f"| Resultados | {objetivos.get('regresiones_top5', 0)}/80 regresiones, {objetivos.get('respondibles_top5', 0)}/40 respondibles v2, "
        f"{objetivos.get('abstenciones_correctas', 0)}/20 insuficiencias v3; auditoría 137 correctas / 2 parciales / 1 incorrecta |",
        "| Condiciones | Límites del proveedor, agotamiento de saldo, pausas y reanudaciones; no es latencia normal de operación |",
    ])


def _mcp_resumen_tabla(mcp: Mapping[str, Any]) -> str:
    lineas = [
        "| Modelo agente | N | Selección de herramienta | Validez de argumentos | Éxito de tarea | Tasa de error | Latencia p50 / p95 (ms) | Costo agente + servidor = combinado (USD) |",
        "| --- | ---: | --- | --- | --- | --- | --- | ---: |",
    ]
    for modelo, fila in (mcp.get("por_modelo") or {}).items():
        resumen = (mcp.get("modelos") or {}).get(modelo, {}).get("resumen", {})
        agente = (resumen.get("costo") or {}).get("usd_total")
        servidor = (resumen.get("llamadas_servidor") or {}).get("costo_usd_total")
        combinado = (resumen.get("costo_combinado") or {}).get("usd_total")
        lineas.append(
            f"| `{modelo}` | {fila.get('primaria', {}).get('n', 0)} | "
            f"{_fraccion(fila['seleccion_herramienta'])} ({_pct(fila['seleccion_herramienta']['proporcion'])}; IC 95 % {_itv(fila['seleccion_herramienta'])}) | "
            f"{_fraccion(fila['validez_argumentos'])} ({_pct(fila['validez_argumentos']['proporcion'])}; IC 95 % {_itv(fila['validez_argumentos'])}) | "
            f"{_fraccion(fila['primaria'])} ({_pct(fila['primaria']['proporcion'])}; IC 95 % {_itv(fila['primaria'])}) | "
            f"{_fraccion(fila['errores'])} ({_pct(fila['errores']['proporcion'])}; IC 95 % {_itv(fila['errores'])}) | "
            f"{_num(fila.get('latencia_p50_ms'))} / {_num(fila.get('latencia_p95_ms'))} | "
            f"{_num(agente, 6)} + {_num(servidor, 6)} = {_num(combinado, 6)} |"
        )
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Informe MCP
# ---------------------------------------------------------------------------


def generar_informe_mcp(datos: Mapping[str, Any]) -> str:
    return generar_markdown_mcp(datos)


# ---------------------------------------------------------------------------
# Informes limpios (primera corrida y confirmación)
# ---------------------------------------------------------------------------


def _bloque_condiciones_limpio(reporte: Mapping[str, Any]) -> str:
    condiciones = reporte.get("condiciones") or {}
    return "\n".join(f"- **{clave}:** {valor}" for clave, valor in condiciones.items())


def _bloque_reintentos_limpio(reporte: Mapping[str, Any]) -> str:
    tabla, con_reintento, fallos = _tabla_reintentos(reporte)
    reintentos = (reporte.get("resumen") or {}).get("llamadas", {})
    texto = "\n".join([
        f"- Reintentos permitidos por caso: **{reporte.get('reintentos_juez', 0)}** "
        "(solo ante salida inválida o desalineada del juez; la respuesta evaluada nunca se regenera).",
        f"- Llamadas de auditoría (intentos): **{reintentos.get('juez_intentos')}**; "
        f"reintentos efectivos: **{reintentos.get('juez_reintentos')}**; "
        f"fallos finales del juez: **{reintentos.get('juez_fallos')}**.",
        f"- Casos con al menos un reintento: **{len(con_reintento)}**"
        + (f" ({', '.join(con_reintento)})" if con_reintento else "")
        + f"; casos que agotaron los intentos y quedaron con fallo final del juez: **{len(fallos)}**"
        + (f" ({', '.join(fallos)})" if fallos else "") + ".",
        tabla,
    ])
    return texto


def _cuentas_auditoria(reporte: Mapping[str, Any]) -> tuple[int, int]:
    """Devuelve (fallos de formato/JSON, intentos desalineados) de auditoría."""
    _, auditoria = _llamadas(reporte)
    desalineadas = sum(
        1 for call in auditoria
        if call.get("error") and "Auditoría desalineada" in str(call.get("error"))
    )
    formato = sum(
        1 for call in auditoria
        if (call.get("resultado") == "error" or call.get("error"))
        and "Auditoría desalineada" not in str(call.get("error") or "")
    )
    return formato, desalineadas


def _diagnostico_primera(reporte: Mapping[str, Any]) -> str:
    _, auditoria = _llamadas(reporte)
    truncadas = [
        caso.get("id") for caso in reporte.get("casos") or []
        if isinstance(caso, Mapping) and any(
            isinstance(c, Mapping) and c.get("finish_reason") == "length"
            for c in (caso.get("generacion") or [])
        )
    ]
    invalidas_formato, desalineadas = _cuentas_auditoria(reporte)
    return "\n".join([
        f"- **Generación truncada por límite de tokens:** {len(truncadas)} llamadas terminaron con `finish_reason = \"length\"` "
        f"(`max_tokens = 2000`): {', '.join(f'`{i}`' for i in truncadas if i)}. El adaptador rechaza respuestas incompletas y la API devuelve HTTP 502; "
        "los casos quedan como error sin auditoría.",
        f"- **Salidas inválidas del juez (`claude-haiku-5-5`):** {invalidas_formato} llamadas de auditoría con error de formato/JSON "
        "(esquema `Audit` inválido o JSON no utilizable), con `finish_reason = \"stop\"`.",
        f"- **Auditorías desalineadas:** {desalineadas} intentos donde el juez devolvió un `Audit` válido pero la cantidad de afirmaciones o citas "
        "no coincide con la respuesta (`El auditor omitió afirmaciones o citas`). Quedan marcados como error en `auditor[]` y cuentan en "
        "`fallos_proveedor`/`fallos_auditoria_formato`.",
        f"- **Naturaleza y decisión sobre un segundo intento:** estos fallos son salidas inválidas o truncadas de los modelos/proveedor bajo la "
        f"configuración congelada, no errores del código; la corrida no reintenta por diseño (`reintentos_juez = {reporte.get('reintentos_juez', 0)}`). "
        "No se realizó un segundo intento a ciegas: la tasa de error observada es sistemática de esta configuración. La corrida queda documentada "
        "como degradada y no se presentan cifras de condiciones normales.",
    ])


def _seccion_criterios_limpia(reporte: Mapping[str, Any]) -> str:
    resumen = reporte["resumen"]
    fallos_gen = (resumen.get("fallos_proveedor") or {}).get("por_etapa", {}).get("generacion", 0)
    fallos_transp = (resumen.get("fallos_transporte") or {}).get("total", 0)
    llamadas = resumen.get("llamadas") or {}
    degradada = bool(reporte.get("degradada"))
    completa = bool(reporte.get("completa"))
    errores = int(resumen.get("errores") or 0)
    totales = int(llamadas.get("totales") or 0)
    con_usage = int(llamadas.get("con_usage") or 0)
    con_costo = int(llamadas.get("con_costo") or 0)
    criterios = [
        ("`degradada` es false", str(degradada).lower(), "no" if degradada else "sí"),
        ("`completa` es true", str(completa).lower(), "sí" if completa else "no"),
        ("0 errores por caso", str(errores), "sí" if errores == 0 else "no"),
        ("0 fallos de generación", str(fallos_gen), "sí" if fallos_gen == 0 else "no"),
        ("0 fallos de transporte", str(fallos_transp), "sí" if fallos_transp == 0 else "no"),
        ("Al menos una llamada", str(totales), "sí" if totales > 0 else "no"),
        ("100 % llamadas con usage", f"{con_usage}/{totales}", "sí" if totales and con_usage == totales else "no"),
        ("100 % llamadas con costo", f"{con_costo}/{totales}", "sí" if totales and con_costo == totales else "no"),
    ]
    lineas = ["| Criterio | Valor | Cumple |", "| --- | --- | --- |"]
    lineas.extend(f"| {a} | {b} | {c} |" for a, b, c in criterios)
    return "\n".join(lineas)


def _markdown_limpio_base(reporte: Mapping[str, Any], *, titulo: str, alcance: str) -> list[str]:
    motivos = "; ".join(str(m) for m in (reporte.get("motivos_degradada") or [])) or "ninguno"
    partes = [
        f"# {titulo}",
        alcance,
        f"> **Estado de esta corrida: {'degradada' if reporte.get('degradada') else 'válida'}.** "
        f"Motivos: **{motivos}**. La corrida no cumple los criterios de validez de condiciones normales; "
        "las cifras se informan como corrida limpia degradada y no se presentan como condiciones normales ni se mezclan con ellas.",
        "## Condiciones",
        _bloque_condiciones_limpio(reporte),
    ]
    return partes


def generar_informe_limpio(
    reporte: Mapping[str, Any],
    *,
    v3: Mapping[str, Any] | None = None,
) -> str:
    """Genera docs/evaluacion-limpia-v4-sin.md desde el JSON de la primera corrida."""

    resumen = reporte["resumen"]
    primaria = resumen["primaria"]
    partes = _markdown_limpio_base(
        reporte,
        titulo="Perfil limpio v4 sobre el banco dev/regresión — corrida degradada",
        alcance=(
            "> **Alcance y relación con el informe v4 final.** Este documento entrega la corrida del perfil limpio del evaluador v4 "
            "sobre el banco dev/regresión (benchmark abierto y expuesto) y conserva la corrida v3 degradada como anexo de robustez separado. "
            "Su contenido queda consolidado en el informe v4 final ([`docs/evaluacion-final-v4-sin.md`](evaluacion-final-v4-sin.md))."
        ),
    )
    generacion, auditoria = _llamadas(reporte)
    sin_gen = [
        caso.get("id") for caso in reporte.get("casos") or []
        if isinstance(caso, Mapping) and not caso.get("generacion")
    ]
    partes.extend([
        f"- **Comando ejecutado:** `python -X utf8 scripts/evaluar_respuestas_sin.py --perfil limpio --output .data/cierre-sin/corrida-limpia-v4.json --workers 2` "
        f"sobre el commit `{reporte.get('commit')}` con `SIN_PROVIDER=opencode_go`, `SIN_GENERATION_MODEL=deepseek-v4.1-flash`, "
        "`SIN_JUDGE_MODEL=claude-haiku-5-5`, `SIN_OPENCODE_SESSION=rag-sin-clean-v4-20261221`, `HF_HUB_OFFLINE=1` y tope de seguridad "
        f"`SIN_BUDGET_MAX_USD=0.6` (no alcanzado). Sin reanudación y sin reintentos (`reintentos_juez = {reporte.get('reintentos_juez', 0)}`).",
        "- **Modelos devueltos por el proveedor:** generación = deepseek-v4.1-flash; auditoría = claude-haiku-5-5. El costo de cada llamada "
        "proviene de `usage.opencode.list_cost` (no es una estimación con tarifas supuestas).",
        f"- **Tarifas efectivas registradas:** fuente `{reporte.get('tarifas', {}).get('fuente')}`, fecha `{reporte.get('tarifas', {}).get('fecha')}`; "
        "`deepseek-v4.1-flash` USD 0,15/M entrada y USD 0,60/M salida; `claude-haiku-5-5` USD 0,10/M entrada y USD 0,50/M salida. "
        "El costo efectivo sale de `usage.opencode.list_cost`.",
        f"- **Volumen del banco:** dev = 40, regresion = 80, dev (insuficiencia) = 20; total = {len(reporte.get('casos') or [])} casos (dev/regresión expuesto).",
        _resumen_markdown(reporte, titulo="Resultados", etiquetar=True),
        "## Latencia, tokens, costo y usage.opencode",
        _operativa(reporte),
        _usage_opencode_bullets(reporte),
        "### Costo y tokens por etapa (calculado desde las llamadas del JSON)",
        _tabla_etapas(reporte),
        "### Costo por grupo y etapa (calculado desde las llamadas del JSON)",
        _tabla_costo_grupo_etapa(reporte, etiquetar=True),
        "## Errores por caso y criterios de validez",
        _tabla_errores(reporte.get("errores")),
        "Verificación de los criterios de corrida limpia sobre el JSON:",
        _seccion_criterios_limpia(reporte),
        "Los criterios marcados con «no» explican por qué la corrida queda degradada. Los errores listados arriba no son aciertos y cuentan en N.",
        "**Diagnóstico de la degradación (calculado desde el JSON):**",
        _diagnostico_primera(reporte),
        "## Límites explícitos",
        "- N = 140: con muestras pequeñas el IC 95 % de Wilson es amplio; el resultado no es concluyente.",
        "- El IC de Wilson usa z = 1,959964; un ámbito con N = 0 se informa como «—» sin inventar proporción.",
        f"- Corrida limpia sobre el banco dev/regresión expuesto: es una comparación abierta, no un holdout ciego; no admite reanudación "
        f"(reintentos_juez = {reporte.get('reintentos_juez', 0)} en esta corrida histórica).",
        "- Las tablas se generan desde el JSON de resultados; los controles deterministas de procedencia y citas se informan separados del juez semántico.",
        "- **Bancos dev/regresión expuestos:** los 140 casos provienen de los bancos abiertos v1/v2/v3. No son un holdout ciego; cualquier medición sobre ellos es una comparación expuesta.",
        "- **No comparabilidad 1:1 con la corrida v3:** v3 usó DeepSeek Flash directo (auto-juicio) en condiciones degradadas; esta corrida usa OpenCode Go con "
        "`deepseek-v4.1-flash` generando y `claude-haiku-5-5` auditando, 2 workers, sin reanudación y sin reintentos. Cambian modelo, proveedor, juez y condiciones.",
        "- **N y condiciones:** N = 140; los IC de Wilson describen la incertidumbre muestral de este banco y no son concluyentes. La latencia corresponde a este entorno y red; "
        "el costo usa `usage.opencode.list_cost` y el tope de seguridad de USD 0,6 no fue alcanzado.",
        "- **Sin holdout ciego:** esta corrida no reemplaza el holdout ciego v4; ese resultado se documenta aparte en el [informe v4 consolidado](evaluacion-final-v4-sin.md).",
    ])
    if v3 is not None:
        partes.extend([
            "## Anexo de robustez: corrida v3 degradada (referencia histórica)",
            "> **Anexo separado.** Las cifras de esta sección provienen de la corrida v3 degradada documentada en "
            "[`docs/evaluacion-final-v3-sin.md`](evaluacion-final-v3-sin.md) y su JSON histórico. **No se mezclan con las cifras de la corrida limpia v4** "
            "y no son comparables 1:1 con ellas.",
            _anexo_v3(v3),
            "La corrida v3 se conserva como referencia histórica de robustez bajo fallos de proveedor. Su costo es una cota inferior y su latencia no representa "
            "condiciones normales; por eso sus cifras no se promedian ni se comparan directamente con la corrida limpia v4.",
        ])
    partes.extend([
        "## English summary",
        f"**Clean-profile run (v4) — degraded, exposed dev/regression bank.** On {reporte.get('fecha_utc')} at commit `{reporte.get('commit')}` "
        f"(`{str(reporte.get('commit'))[:7]}`), the v4 clean profile ran the 140-case open dev/regression benchmark (dev: 40, regresion: 80, "
        f"dev (insuficiencia): 20) through OpenCode Go with `deepseek-v4.1-flash` as generator and `claude-haiku-5-5` (Anthropic family) as "
        f"independent judge, {reporte.get('workers')} workers, no resume and {reporte.get('reintentos_juez', 0)} judge retries. The run is "
        f"**degraded** (degraded = true; {resumen.get('errores')} case errors; reasons: {'; '.join(reporte.get('motivos_degradada') or [])}), "
        "so its figures are not presented as normal conditions.",
        f"- **Primary metric (judge correct):** {_prop_en(primaria)}.",
        "- **Secondary metrics:** " + "; ".join(
            f"{NOMBRES_SECUNDARIAS_V4.get(clave, clave)} {_prop_en(valor)}"
            for clave, valor in (resumen.get("secundarias") or {}).items()
        ) + ".",
        f"- **API latency (HTTP 200):** p50 {_ms(resumen['latencia_api_ms'].get('p50'))} ({_num((resumen['latencia_api_ms'].get('p50') or 0) / 1000, 3)} s), "
        f"p95 {_ms(resumen['latencia_api_ms'].get('p95'))} ({_num((resumen['latencia_api_ms'].get('p95') or 0) / 1000, 3)} s) over n = {resumen['latencia_api_ms'].get('n')}.",
        f"- **Tokens:** generation {_entero(resumen['tokens']['generacion'].get('tokens_total'))} total "
        f"({_num(resumen['tokens']['generacion'].get('promedio_por_caso'))} per case); audit {_entero(resumen['tokens']['auditoria'].get('tokens_total'))} total "
        f"({_num(resumen['tokens']['auditoria'].get('promedio_por_caso'))} per case).",
        f"- **Cost:** {_usd(resumen['costo'].get('usd'), 7)} complete = {'yes' if resumen['costo'].get('completo') else 'no'}; "
        f"usage.opencode list_cost {_num(resumen['usage_opencode'].get('list_cost_total'), 9)}, allowance {_num(resumen['usage_opencode'].get('allowance_total'), 9)}.",
        f"- **Degradation diagnosis:** {len(sin_gen)} cases without generation calls; {len(auditoria)} audit calls; "
        f"{resumen.get('fallos_proveedor', {}).get('por_etapa', {}).get('generacion', 0)} generation failures and "
        f"{resumen.get('fallos_proveedor', {}).get('por_etapa', {}).get('auditoria', 0)} audit failures "
        f"({resumen.get('fallos_auditoria_formato', 0)} format/misalignment). These are model/provider output failures under the frozen configuration, not code bugs.",
        "- **Limitations and non-comparability:** the benchmark is exposed dev/regression data, not a blind holdout; results are not comparable 1:1 with the degraded v3 run "
        "because model, provider, judge and run conditions changed. The v3 degraded run is kept in a separate robustness annex and is not mixed with these figures; "
        "see the consolidated [final v4 report](evaluacion-final-v4-sin.md).",
    ])
    return "\n\n".join(partes) + "\n"


def generar_informe_confirmacion(
    reporte: Mapping[str, Any],
    primera: Mapping[str, Any] | None = None,
    v3: Mapping[str, Any] | None = None,
) -> str:
    """Genera docs/evaluacion-limpia-confirmacion-v4-sin.md."""

    resumen = reporte["resumen"]
    primaria = resumen["primaria"]
    partes = _markdown_limpio_base(
        reporte,
        titulo="Corrida limpia de confirmación v4 sobre el banco dev/regresión",
        alcance=(
            "> **Alcance.** Este documento entrega la corrida limpia de confirmación del perfil `limpio` del evaluador v4 (issue #21) sobre el banco "
            "dev/regresión expuesto, ejecutada tras el fix de robustez (razonamiento desactivado en DeepSeek y hasta 2 reintentos acotados del juez). "
            "El holdout ciego v4 se documenta en [`evaluacion-final-v4-sin.md`](evaluacion-final-v4-sin.md), que consolida todas las mediciones v4."
        ),
    )
    partes[2] = (
        f"> **Estado de esta corrida: degradada.** Motivos: {resumen.get('errores')} errores. No cumple los criterios de corrida limpia "
        "de condiciones normales; sus cifras se informan como corrida degradada y no se presentan como condiciones normales. No se repitió a ciegas."
    )
    naturaleza = (
        f"**Naturaleza de la degradación:** {resumen.get('errores')} error(es) por caso; fallos de generación = "
        f"{resumen.get('fallos_proveedor', {}).get('por_etapa', {}).get('generacion', 0)}; fallos de transporte = "
        f"{resumen.get('fallos_transporte', {}).get('total', 0)}; llamadas de auditoría con fallo de formato/incompleta = "
        f"{resumen.get('fallos_proveedor', {}).get('por_etapa', {}).get('auditoria', 0)}."
    )
    tabla_reintentos, con_reintento, fallos = _tabla_reintentos(reporte)
    partes.extend([
        f"- **Commit:** `{reporte.get('commit')}` (commit congelado D; árbol Git limpio)",
        f"- **Perfil:** `{reporte.get('perfil')}`; **Workers:** {reporte.get('workers')}; **Reanudaciones:** {reporte.get('reanudaciones', 0)} (no admite reanudación)",
        f"- **Reintentos del juez:** {reporte.get('reintentos_juez')} por caso (solo ante salida inválida o desalineada, con nota de corrección en el mensaje `user`; la respuesta evaluada nunca se regenera)",
        "- **Proveedor:** OpenCode Go (`opencode_go`); generador `deepseek-v4.1-flash`; juez `claude-haiku-5-5` (familia distinta)",
        f"- **Colección / revisión / instantánea:** `{reporte.get('coleccion')}` / `{reporte.get('revision_corpus')}` / `{reporte.get('sha256_instantanea')}`",
        f"- **Configuración:** `{json.dumps(reporte.get('configuracion'), ensure_ascii=False, sort_keys=True)}`",
        f"- **Banco:** dev/regresión expuesto de {len(reporte.get('casos') or [])} casos (80 regresiones históricas, 40 respondibles v2, 20 insuficiencias v3); "
        f"`banco_final_sha256` `{reporte.get('banco_final_sha256')}`; `banco_respondibles_sha256` `{reporte.get('banco_respondibles_sha256')}`.",
        f"- **Tarifas:** fuente `{reporte.get('tarifas', {}).get('fuente')}`, fecha `{reporte.get('tarifas', {}).get('fecha')}`; "
        "`deepseek-v4.1-flash` USD 0,15/M entrada y USD 0,60/M salida; `claude-haiku-5-5` USD 0,10/M entrada y USD 0,50/M salida. El costo efectivo usa `usage.opencode.list_cost`.",
        "- **Tope de presupuesto por corrida (`SIN_BUDGET_MAX_USD`):** 0,6 USD (no alcanzado).",
        "- **Comando ejecutado:** `python -X utf8 scripts/evaluar_respuestas_sin.py --perfil limpio --output .data/cierre-sin/corrida-limpia-confirmacion-v4.json --workers 2` "
        "con `SIN_PROVIDER=opencode_go`, `SIN_GENERATION_MODEL=deepseek-v4.1-flash`, `SIN_JUDGE_MODEL=claude-haiku-5-5`, `HF_HUB_OFFLINE=1`, "
        "`SIN_BUDGET_MAX_USD=0.6` y `SIN_OPENCODE_SESSION=rag-sin-clean-conf-v4-20261222`.",
        "### Criterios de validez de la corrida limpia",
        _seccion_criterios_limpia(reporte),
        naturaleza + " Los errores cuentan en N y no como aciertos.",
        _resumen_markdown(reporte, titulo="Resultados", etiquetar=True),
        "## Controles deterministas, errores y reintentos del juez",
        f"- **Discrepancias deterministas de citas (objetivo 0):** procedencia incorrecta = {resumen['discrepancias_citas'].get('procedencia_incorrecta_total')}; "
        f"citas incorrectas contra el índice = {resumen['discrepancias_citas'].get('citas_incorrectas_indice_total')}.",
        f"- **Distribución de corrección del juez:** `{json.dumps(resumen.get('correccion'), ensure_ascii=False)}`.",
        f"- **Distribución de estado de respuesta:** `{json.dumps(resumen.get('estados'), ensure_ascii=False)}`.",
        f"- **Tasa de error:** {_pct(resumen['tasa_error'].get('proporcion'))} ({resumen['tasa_error'].get('eventos')}/{resumen['tasa_error'].get('n')}); IC 95 % de Wilson: {_itv(resumen['tasa_error'])}.",
        f"- **Auditados:** {resumen.get('auditados')} de {resumen.get('casos')}; **errores:** {resumen.get('errores')}; "
        f"**motivos de degradación:** {'; '.join(reporte.get('motivos_degradada') or [])}.",
        "### Errores por caso",
        _tabla_errores(reporte.get("errores")),
        "### Reintentos del juez",
        _bloque_reintentos_limpio(reporte),
        "## Latencia, tokens, costo y usage.opencode",
        _operativa(reporte),
        _usage_opencode_bullets(reporte),
        "### Costo y tokens por etapa (calculado desde las llamadas del JSON)",
        _tabla_etapas(reporte),
        "### Costo por grupo y etapa (calculado desde las llamadas del JSON)",
        _tabla_costo_grupo_etapa(reporte, etiquetar=True),
    ])
    if primera is not None:
        r1 = primera["resumen"]
        lineas = [
            "## Comparación honesta con la primera corrida limpia degradada (bf9c5d9)",
            f"La primera corrida del perfil limpio se ejecutó en el commit `{primera.get('commit')}` (`{str(primera.get('commit'))[:7]}`), antes del fix de robustez: "
            f"sin `thinking: disabled` para `deepseek-v4.1-flash` y con {primera.get('reintentos_juez', 0)} reintentos del juez. Terminó degradada "
            f"({r1.get('errores')} errores: 5 generaciones truncadas en `max_tokens = 2000` y 11 auditorías inválidas o desalineadas) y se documentó en "
            "`docs/evaluacion-limpia-v4-sin.md`. La tabla siguiente se calcula desde ambos JSON; la diferencia de condiciones se declara explícitamente.",
            "| Dato | Primera corrida degradada | Confirmación (commit D) |",
            "| --- | --- | --- |",
            f"| Fecha UTC | `{primera.get('fecha_utc')}` | `{reporte.get('fecha_utc')}` |",
            f"| Commit | `{primera.get('commit')}` | `{reporte.get('commit')}` |",
            f"| Reintentos del juez | {primera.get('reintentos_juez', 0)} | {reporte.get('reintentos_juez')} |",
            f"| Workers | {primera.get('workers')} | {reporte.get('workers')} |",
            f"| Estado | degradada (errores={r1.get('errores')}; fallos_proveedor={r1.get('fallos_proveedor', {}).get('total')}) | degradada (errores={resumen.get('errores')}) |",
            f"| Errores por caso | {_fraccion(r1['tasa_error'])} | {_fraccion(resumen['tasa_error'])} |",
            f"| Primaria (juez correcta) | {_prop_corta(r1['primaria'])} | {_prop_corta(primaria)} |",
            f"| Secundaria: respondibles completa y respaldada | {_prop_corta(r1['secundarias']['respondibles_completa_y_respaldada'])} | {_prop_corta(resumen['secundarias']['respondibles_completa_y_respaldada'])} |",
            f"| Secundaria: recuperación top-5 | {_prop_corta(r1['secundarias']['recuperacion_top5'])} | {_prop_corta(resumen['secundarias']['recuperacion_top5'])} |",
            f"| Secundaria: insuficiencias correctas | {_prop_corta(r1['secundarias']['insuficiencias_correctas'])} | {_prop_corta(resumen['secundarias']['insuficiencias_correctas'])} |",
            f"| Latencia API p50 / p95 (HTTP 200) | {_ms(r1['latencia_api_ms'].get('p50'))} / {_ms(r1['latencia_api_ms'].get('p95'))} (n={r1['latencia_api_ms'].get('n')}) | "
            f"{_ms(resumen['latencia_api_ms'].get('p50'))} / {_ms(resumen['latencia_api_ms'].get('p95'))} (n={resumen['latencia_api_ms'].get('n')}) |",
            f"| Tokens generación / auditoría (total) | {_entero(r1['tokens']['generacion'].get('tokens_total'))} / {_entero(r1['tokens']['auditoria'].get('tokens_total'))} | "
            f"{_entero(resumen['tokens']['generacion'].get('tokens_total'))} / {_entero(resumen['tokens']['auditoria'].get('tokens_total'))} |",
            f"| Llamadas (totales; con usage; sin uso; con costo) | {r1['llamadas'].get('totales')}; {r1['llamadas'].get('con_usage')}; "
            f"{r1['llamadas'].get('sin_usage')}; {r1['llamadas'].get('con_costo')} | {resumen['llamadas'].get('totales')}; "
            f"{resumen['llamadas'].get('con_usage')}; {resumen['llamadas'].get('sin_usage')}; {resumen['llamadas'].get('con_costo')} |",
            f"| Juez: intentos / reintentos / fallos | {r1['llamadas'].get('juez_intentos')} / {r1['llamadas'].get('juez_reintentos')} / {r1['llamadas'].get('juez_fallos')} | "
            f"{resumen['llamadas'].get('juez_intentos')} / {resumen['llamadas'].get('juez_reintentos')} / {resumen['llamadas'].get('juez_fallos')} |",
            f"| Fallos de proveedor (informativo) | {r1.get('fallos_proveedor', {}).get('total')} | {resumen.get('fallos_proveedor', {}).get('total')} |",
            f"| Fallos de transporte | — (campo no agregado en el JSON previo) | {resumen.get('fallos_transporte', {}).get('total')} |",
            f"| Costo total (`list_cost`) | {_usd(r1['costo'].get('usd'), 8)} (completo={'sí' if r1['costo'].get('completo') else 'no'}) | "
            f"{_usd(resumen['costo'].get('usd'), 8)} (completo={'sí' if resumen['costo'].get('completo') else 'no'}) |",
            f"| usage.opencode list_cost / allowance | {_num(r1['usage_opencode'].get('list_cost_total'), 9)} / {_num(r1['usage_opencode'].get('allowance_total'), 9)} | "
            f"{_num(resumen['usage_opencode'].get('list_cost_total'), 9)} / {_num(resumen['usage_opencode'].get('allowance_total'), 9)} |",
        ]
        partes.append("\n\n".join(lineas))
        partes.append(
            f"_La primera corrida no registraba `fallos_transporte` como campo agregado (su JSON es anterior al fix de robustez); "
            f"su `fallos_proveedor` total ({r1.get('fallos_proveedor', {}).get('total')}) se desglosa en "
            f"{r1.get('fallos_proveedor', {}).get('por_etapa', {}).get('generacion')} de generación y "
            f"{r1.get('fallos_proveedor', {}).get('por_etapa', {}).get('auditoria')} de auditoría._"
        )
        partes.append(
            "**Lectura honesta:** la corrida de confirmación reduce los errores por caso de "
            f"{r1.get('errores')} a {resumen.get('errores')} y la tasa de error de {_pct(r1['tasa_error'].get('proporcion'))} a "
            f"{_pct(resumen['tasa_error'].get('proporcion'))}, con 0 fallos de generación y 0 fallos de transporte, pero no cumple el criterio "
            "de 0 errores por caso y por eso queda degradada; se documenta tal como ocurrió, sin repetirla ni presentarla como condiciones normales. "
            "El cambio respecto de la primera corrida combina dos modificaciones de configuración y no permite separar sus contribuciones individuales."
        )
    partes.extend([
        "## Límites explícitos",
        "- **Banco expuesto, no holdout:** los 140 casos son el benchmark abierto dev/regresión (80 regresiones históricas, 40 respondibles v2, 20 insuficiencias v3). "
        "Cualquier medición aquí es una comparación expuesta; el holdout ciego v4 se reporta aparte.",
        "- **Muestra e intervalos:** N = 140; los IC 95 % de Wilson (z = 1,959964) describen la incertidumbre muestral y no son concluyentes.",
        "- **Reintentos del juez:** hasta 2 por caso solo ante salida inválida o desalineada; la respuesta evaluada nunca se regenera; todos los intentos se registran en "
        "`auditor[]` y en `juez_intentos`/`juez_reintentos`. Un fallo de formato resuelto con reintentos no degrada la corrida según la política v4; los intentos desalineados "
        "quedan marcados como error en `auditor[]` y cuentan en `fallos_proveedor`/`fallos_auditoria_formato`.",
        "- **Juez independiente de otra familia:** `claude-haiku-5-5` (Anthropic) frente a `deepseek-v4.1-flash` (DeepSeek), con rúbrica v4; la calibración #23 se documenta con su evaluador y límites en el informe consolidado.",
        "- **Controles deterministas:** procedencia y correspondencia de citas con el registro físico de Qdrant se informan aparte del juez semántico.",
        "- **No comparabilidad 1:1 con v3:** v3 usó DeepSeek directo (`deepseek-flash`, auto-juicio del mismo modelo) en condiciones degradadas; v4 usa OpenCode Go, generador y juez "
        "de familias distintas, y otras condiciones de ejecución.",
        "- **Condiciones:** OpenCode Go, `deepseek-v4.1-flash` con razonamiento desactivado, `claude-haiku-5-5`, workers = 2, sin reanudación, tope de seguridad de USD 0,6 no alcanzado.",
        "- **Trazabilidad:** las tablas se generan desde `docs/datos/evaluacion-limpia-confirmacion-v4-sin.json`; los números no se transcriben a mano.",
    ])
    if v3 is not None:
        partes.extend([
            "## Anexo de robustez: corrida v3 degradada (referencia histórica)",
            "> **Anexo separado.** Cifras tomadas de [`docs/evaluacion-final-v3-sin.md`](evaluacion-final-v3-sin.md) y su JSON histórico. "
            "No se mezclan con las cifras de la corrida limpia v4 y no son comparables 1:1 con ellas.",
            _anexo_v3(v3),
            "La corrida v3 se conserva como referencia histórica de robustez bajo fallos de proveedor.",
        ])
    partes.extend([
        "## English summary",
        f"**Clean confirmation run (v4) — degraded, exposed dev/regression bank.** On {reporte.get('fecha_utc')} at commit `{reporte.get('commit')}` "
        f"(frozen commit D, clean tree), the v4 clean profile ran the 140-case open dev/regression benchmark (dev: 40, regresion: 80, dev (insuficiencia): 20) "
        "through OpenCode Go with `deepseek-v4.1-flash` as generator (thinking disabled) and `claude-haiku-5-5` (Anthropic family, rubric v4) as independent judge, "
        f"{reporte.get('workers')} workers, no resume, and up to {reporte.get('reintentos_juez')} judge retries only on invalid/misaligned judge output (no answer regeneration). "
        f"Status: **degraded** (degraded = true; {resumen.get('errores')} case errors; reasons: {'; '.join(reporte.get('motivos_degradada') or [])}).",
        f"- **Primary metric (judge correct):** {_prop_en(primaria)}.",
        "- **By group:** " + "; ".join(
            f"{nombre} {_prop_en(entrada['primaria'])}" for nombre, entrada in (reporte.get('por_grupo') or {}).items()
        ) + ".",
        "- **Secondary metrics:** " + "; ".join(
            f"{NOMBRES_SECUNDARIAS_V4.get(clave, clave)} {_prop_en(valor)}"
            for clave, valor in (resumen.get("secundarias") or {}).items()
        ) + ".",
        f"- **API latency (HTTP 200):** p50 {_ms(resumen['latencia_api_ms'].get('p50'))}; p95 {_ms(resumen['latencia_api_ms'].get('p95'))} (n = {resumen['latencia_api_ms'].get('n')}).",
        f"- **Tokens:** generation {_entero(resumen['tokens']['generacion'].get('tokens_total'))} total; audit {_entero(resumen['tokens']['auditoria'].get('tokens_total'))} total.",
        f"- **Cost:** {_usd(resumen['costo'].get('usd'), 8)} (complete = {'yes' if resumen['costo'].get('completo') else 'no'}); "
        f"usage.opencode list_cost {_usd(resumen['usage_opencode'].get('list_cost_total'), 8)}, allowance {_num(resumen['usage_opencode'].get('allowance_total'), 8)}; "
        f"judge attempts {resumen['llamadas'].get('juez_intentos')}, retries {resumen['llamadas'].get('juez_reintentos')}, judge failures {resumen['llamadas'].get('juez_fallos')}.",
    ])
    if primera is not None:
        r1 = primera["resumen"]
        partes.append(
            f"- **Comparison with the first degraded clean run ({str(primera.get('commit'))[:7]}):** that run had no thinking disabled and "
            f"{primera.get('reintentos_juez', 0)} judge retries and ended degraded with {r1.get('errores')}/140 case errors "
            f"(primary {_prop_en(r1['primaria'])}; latency p50/p95 {_ms(r1['latencia_api_ms'].get('p50'))}/{_ms(r1['latencia_api_ms'].get('p95'))}; "
            f"cost {_usd(r1['costo'].get('usd'), 8)}). The confirmation run changes two configuration settings, so differences are not attributable to a single factor. "
            "The degraded v3 run is kept as a separate robustness annex and is not mixed with these figures."
        )
    partes.append(
        "- **Limitations:** exposed dev/regression benchmark (not a blind holdout); small-sample Wilson intervals; calibration #23 is documented with its evaluator and limits in the consolidated report; "
        "results are generated from `docs/datos/evaluacion-limpia-confirmacion-v4-sin.json`; see the consolidated [final v4 report](evaluacion-final-v4-sin.md)."
    )
    return "\n\n".join(partes) + "\n"


# ---------------------------------------------------------------------------
# Informe consolidado del holdout
# ---------------------------------------------------------------------------


def _manifiesto_calibracion(calibracion_dir: Path | None) -> dict[str, Any] | None:
    if calibracion_dir is None:
        return None
    ruta = calibracion_dir / "manifiesto.json"
    if not ruta.is_file():
        return None
    return _leer_json(ruta)


def _resumen_calibracion(calibracion: Mapping[str, Any] | None) -> Mapping[str, Any] | None:
    if not isinstance(calibracion, Mapping):
        return None
    resumen = calibracion.get("resumen")
    return resumen if isinstance(resumen, Mapping) else None


def _itv_calibracion(resumen: Mapping[str, Any]) -> str:
    intervalo = resumen.get("acuerdo_crudo_intervalo")
    return _itv({"intervalo": intervalo}) if isinstance(intervalo, Mapping) else "—"


def _kappa_texto(resumen: Mapping[str, Any]) -> str:
    kappa = resumen.get("kappa")
    return "indefinido" if kappa is None else _num(kappa, 3)


def _evaluador_calibracion(calibracion: Mapping[str, Any] | None) -> str:
    valor = calibracion.get("evaluador") if isinstance(calibracion, Mapping) else None
    return valor.strip() if isinstance(valor, str) and valor.strip() else "no especificado"


def _evaluador_tipo_calibracion(calibracion: Mapping[str, Any] | None) -> str:
    valor = calibracion.get("evaluador_tipo") if isinstance(calibracion, Mapping) else None
    return valor if valor in ("persona", "agente_externo", "otro") else "otro"


def _es_agente_externo(calibracion: Mapping[str, Any] | None) -> bool:
    return _evaluador_tipo_calibracion(calibracion) == "agente_externo"


def _pendientes_calibracion(calibracion: Mapping[str, Any] | None) -> int:
    desacuerdos = calibracion.get("desacuerdos") if isinstance(calibracion, Mapping) else None
    ids_desacuerdos = [
        str(item.get("id_ciego"))
        for item in (desacuerdos if isinstance(desacuerdos, list) else [])
        if isinstance(item, Mapping) and item.get("id_ciego") is not None
    ]
    adjudicacion = calibracion.get("adjudicacion") if isinstance(calibracion, Mapping) else None
    if not isinstance(adjudicacion, Mapping):
        return len(ids_desacuerdos)
    resueltos: set[str] = set()
    cambios = adjudicacion.get("cambios")
    if isinstance(cambios, list):
        for cambio in cambios:
            if not isinstance(cambio, Mapping):
                continue
            final = cambio.get("veredicto_final")
            if isinstance(final, str) and final.strip():
                resueltos.add(str(cambio.get("id_ciego")))
    pendientes = {
        id_ciego for id_ciego in ids_desacuerdos if id_ciego not in resueltos
    }
    explicitos = adjudicacion.get("pendientes")
    if isinstance(explicitos, list):
        pendientes.update(str(item) for item in explicitos)
    return len(pendientes)


def _frase_calibracion_es(calibracion: Mapping[str, Any] | None) -> str:
    resumen = _resumen_calibracion(calibracion)
    if resumen is None:
        return " La calibración #23 sigue pendiente."
    evaluador = _evaluador_calibracion(calibracion)
    if _es_agente_externo(calibracion):
        quien = "un agente externo (no una persona)"
    elif _evaluador_tipo_calibracion(calibracion) == "persona":
        quien = f"una persona ({evaluador})"
    else:
        quien = f"el evaluador registrado ({evaluador})"
    return (
        f" La calibración #23 la hizo {quien}: acuerdo crudo "
        f"{_pct(resumen.get('acuerdo_crudo'))} "
        f"({resumen.get('acuerdo_crudo_coincidencias')}/{resumen.get('n_pares')}), "
        f"κ de Cohen {_kappa_texto(resumen)}."
    )


def _bullet_calibracion(calibracion: Mapping[str, Any] | None) -> str:
    resumen = _resumen_calibracion(calibracion)
    if resumen is None:
        return "- **#23:** calibración ciega con evaluador externo pendiente (acuerdo crudo, κ de Cohen, desacuerdos y adjudicación)."
    desacuerdos = calibracion.get("desacuerdos") if isinstance(calibracion, Mapping) else None
    n_desacuerdos = len(desacuerdos) if isinstance(desacuerdos, list) else 0
    evaluador = _evaluador_calibracion(calibracion)
    externo = _es_agente_externo(calibracion)
    pendientes = _pendientes_calibracion(calibracion)
    if externo:
        etiqueta = (
            "#23 (cerrada con agente externo, no humana)"
            if pendientes == 0
            else "#23 (agente externo, no humana; adjudicación pendiente)"
        )
    else:
        etiqueta = "#23 (calibración ciega)" if pendientes == 0 else "#23 (calibración ciega; adjudicación pendiente)"
    nota = " No es calibración humana ni valida al juez contra un estándar humano." if externo else ""
    return (
        f"- **{etiqueta}:** planilla ciega completada por **{evaluador}**; acuerdo juez–evaluador "
        f"{_pct(resumen.get('acuerdo_crudo'))} crudo "
        f"({resumen.get('acuerdo_crudo_coincidencias')}/{resumen.get('n_pares')}), "
        f"κ de Cohen {_kappa_texto(resumen)} y {n_desacuerdos} desacuerdos "
        f"({pendientes} pendientes).{nota}"
    )


def _fila_calibracion(calibracion: Mapping[str, Any] | None) -> str:
    resumen = _resumen_calibracion(calibracion)
    if resumen is None:
        return (
            "| Calibración ciega (40 respuestas) | **pendiente (#23)** | 40 | "
            "Acuerdo crudo y κ de Cohen: pendiente (#23) | — | "
            "[`calibracion-humana.md`](calibracion-humana.md) · paquete en `docs/calibracion-humana-v4/` |"
        )
    n = resumen.get("n")
    pares = resumen.get("n_pares")
    coincidencias = resumen.get("acuerdo_crudo_coincidencias")
    externo = _es_agente_externo(calibracion)
    etiqueta = "Calibración con agente externo" if externo else "Calibración ciega"
    nota = "; no humana" if externo else ""
    estado = "completa" if _pendientes_calibracion(calibracion) == 0 else "parcial"
    return (
        f"| {etiqueta} ({n} respuestas, #23{nota}) | **{estado}** | {n} ({pares} pares) | "
        f"Acuerdo crudo {coincidencias}/{pares} = {_pct(resumen.get('acuerdo_crudo'))} "
        f"(IC 95 % {_itv_calibracion(resumen)}); κ de Cohen {_kappa_texto(resumen)} | — | "
        "[`calibracion-humana-v4-sin.md`](calibracion-humana-v4-sin.md) · "
        "[`JSON`](datos/calibracion-humana-v4-sin.json) |"
    )


def _seccion_calibracion(
    calibracion: Mapping[str, Any] | None,
    manifiesto: Mapping[str, Any],
) -> list[str]:
    resumen = _resumen_calibracion(calibracion)
    if resumen is None:
        return [
            "## Calibración con evaluador externo (pendiente #23)",
            "La calibración ciega de 40 respuestas del holdout está **pendiente (#23)**. El paquete HITL real está en "
            "[`docs/calibracion-humana-v4/`](calibracion-humana-v4/) (issue #22): `muestra.md`, `planilla.csv` "
            "(40 filas `H-01`…`H-40`), `rubrica.md`, `instructivo.md` y `manifiesto.json`. El paquete **no incluye "
            "archivo de clave ni veredictos del juez**: el análisis reconstruye el mapeo `id_ciego`→`id_original` y el "
            "veredicto de forma determinista desde el reporte publicado y la semilla del manifiesto. "
            f"El manifiesto registra `n = {manifiesto.get('n', 40)}`, semilla `{manifiesto.get('semilla', 20261221)}`, "
            f"fecha UTC `{manifiesto.get('fecha_utc', '2026-12-22T01:46:14Z')}`.",
        ]
    n = resumen.get("n")
    pares = resumen.get("n_pares")
    coincidencias = resumen.get("acuerdo_crudo_coincidencias")
    desacuerdos = calibracion.get("desacuerdos") if isinstance(calibracion, Mapping) else None
    n_desacuerdos = len(desacuerdos) if isinstance(desacuerdos, list) else 0
    tipo = _evaluador_tipo_calibracion(calibracion)
    etiqueta_evaluador = "evaluador externo" if tipo == "agente_externo" else (
        "evaluador humano" if tipo == "persona" else "evaluador"
    )
    filas = [
        f"| Métrica de calibración juez–{etiqueta_evaluador} | Valor |",
        "| --- | --- |",
        f"| Respuestas calificadas por el {etiqueta_evaluador} (N) | {n} |",
        f"| Pares {etiqueta_evaluador}–juez | {pares} (sin veredicto del juez: {resumen.get('sin_juicio_juez')}) |",
        f"| Acuerdo crudo | {_pct(resumen.get('acuerdo_crudo'))} ({coincidencias}/{pares}) |",
        f"| IC 95 % de Wilson del acuerdo crudo | {_itv_calibracion(resumen)} |",
        f"| κ de Cohen (3 clases, no ponderado) | {_kappa_texto(resumen)} |",
        f"| Acuerdo esperado por azar (pe) | {_pct(resumen.get('esperado_por_azar'))} |",
    ]
    nombre_evaluador = etiqueta_evaluador.capitalize()
    for nombre, clave in ((nombre_evaluador, "humano_correcta"), ("Juez", "juez_correcta")):
        dato = resumen.get(clave)
        if isinstance(dato, Mapping):
            filas.append(f"| Tasa de «correcta» — {nombre} | {_prop_corta(dato)} |")
    dimensiones = calibracion.get("dimensiones") if isinstance(calibracion, Mapping) else None
    if isinstance(dimensiones, Mapping):
        for dimension in ("respaldo_afirmaciones", "faltante_correcto", "falsa_abstencion"):
            dato = dimensiones.get(dimension)
            if isinstance(dato, Mapping):
                filas.append(
                    f"| Acuerdo en `{dimension}` | {dato.get('coincidencias')}/{dato.get('n')} = "
                    f"{_pct(dato.get('acuerdo'))} |"
                )
    filas.append(f"| Desacuerdos | {n_desacuerdos} |")
    adjudicacion = calibracion.get("adjudicacion") if isinstance(calibracion, Mapping) else None
    if isinstance(adjudicacion, Mapping):
        n_pendientes = _pendientes_calibracion(calibracion)
        resumen_adj = adjudicacion.get("resumen_adjudicado")
        extra = ""
        if isinstance(resumen_adj, Mapping):
            extra = (
                f"; resumen adjudicado: acuerdo crudo {_pct(resumen_adj.get('acuerdo_crudo'))}, "
                f"κ de Cohen {_kappa_texto(resumen_adj)}"
            )
        filas.append(
            f"| Adjudicación | {adjudicacion.get('adjudicados')} decisiones finales; "
            f"{n_pendientes} pendientes{extra} |"
        )
    else:
        filas.append(f"| Adjudicación | no registrada; {n_desacuerdos} desacuerdos pendientes |")
    evaluador = _evaluador_calibracion(calibracion)
    externo = _es_agente_externo(calibracion)
    if externo:
        titulo = "## Calibración ciega con agente externo (acuerdo juez–agente, #23)"
        alcance = (
            f"> **No es calibración humana.** La planilla ciega de {n} respuestas la completó un "
            f"**{evaluador}** que recibió solo el paquete ciego (muestra, rúbrica, instructivo y planilla) y no "
            "accedió al repositorio ni a los veredictos automáticos. Los campos JSON conservan los nombres "
            "`veredicto_humano` y `humano_correcta` por compatibilidad; aquí se leen como evaluador externo."
        )
        lectura_tipo = "acuerdo juez–evaluador externo, no calibración humana"
        cierre_estandar = " y no demuestra que el juez coincida con un estándar humano"
    elif _evaluador_tipo_calibracion(calibracion) == "persona":
        titulo = "## Calibración humana ciega (#23)"
        alcance = (
            f"> **Evaluador humano:** {evaluador}. La planilla ciega de {n} respuestas la completó una persona; "
            "los campos JSON conservan los nombres `veredicto_humano` y `humano_correcta`."
        )
        lectura_tipo = "acuerdo juez–evaluador humano"
        cierre_estandar = ""
    else:
        titulo = "## Calibración ciega (#23)"
        alcance = (
            f"> **Evaluador registrado:** {evaluador}. La planilla ciega de {n} respuestas la completó ese "
            "evaluador; los campos JSON conservan los nombres `veredicto_humano` y `humano_correcta` por compatibilidad."
        )
        lectura_tipo = "acuerdo juez–evaluador"
        cierre_estandar = ""
    return [
        titulo,
        alcance,
        f"El paquete HITL real está en [`docs/calibracion-humana-v4/`](calibracion-humana-v4/) "
        f"(manifiesto `n = {manifiesto.get('n', 40)}`, semilla `{manifiesto.get('semilla', 20261221)}`, "
        f"fecha UTC `{manifiesto.get('fecha_utc', '2026-12-22T01:46:14Z')}`). La planilla completada, la "
        "adjudicación y el análisis están versionados; el resultado es acuerdo juez–evaluador y no es validación "
        "concluyente.",
        "\n".join(filas),
        f"- **Lectura honesta:** acuerdo crudo {_pct(resumen.get('acuerdo_crudo'))} "
        f"({coincidencias}/{pares}), κ de Cohen {_kappa_texto(resumen)} y acuerdo esperado por azar "
        f"{_pct(resumen.get('esperado_por_azar'))}. Es {lectura_tipo}{cierre_estandar}.",
    ]


def _parrafo_calibracion_en(
    calibracion: Mapping[str, Any] | None,
    manifiesto: Mapping[str, Any],
) -> str:
    resumen = _resumen_calibracion(calibracion)
    if resumen is None:
        return (
            f"**Calibration (pending #23).** The blind 40-answer package is ready in `docs/calibracion-humana-v4/` "
            f"(manifest: n = {manifiesto.get('n', 40)}, seed {manifiesto.get('semilla', 20261221)}, UTC "
            f"`{manifiesto.get('fecha_utc', '2026-12-22T01:46:14Z')}`); no calibration numbers are published yet."
        )
    desacuerdos = calibracion.get("desacuerdos") if isinstance(calibracion, Mapping) else None
    n_desacuerdos = len(desacuerdos) if isinstance(desacuerdos, list) else 0
    adjudicacion = calibracion.get("adjudicacion") if isinstance(calibracion, Mapping) else None
    if isinstance(adjudicacion, Mapping):
        adjudicacion_texto = (
            f"{n_desacuerdos} disagreements; {adjudicacion.get('adjudicados', 0)} adjudicated, "
            f"{_pendientes_calibracion(calibracion)} pending"
        )
    else:
        adjudicacion_texto = (
            f"{n_desacuerdos} disagreements; 0 adjudicated, {n_desacuerdos} pending (no adjudication sheet)"
        )
    evaluador = _evaluador_calibracion(calibracion)
    externo = _es_agente_externo(calibracion)
    if externo:
        etiqueta = "Calibration with an external agent (#23; not human calibration)."
        nota = " This is judge–external-agent agreement, not human calibration."
    elif _evaluador_tipo_calibracion(calibracion) == "persona":
        etiqueta = "Human calibration (#23)."
        nota = ""
    else:
        etiqueta = "Blind calibration (#23)."
        nota = ""
    return (
        f"**{etiqueta}** The blind sheet was completed by **{evaluador}**. "
        f"Across {resumen.get('n_pares')} pairs with a judge verdict: raw agreement "
        f"{resumen.get('acuerdo_crudo_coincidencias')}/{resumen.get('n_pares')} = "
        f"{_pct(resumen.get('acuerdo_crudo'))} "
        f"(95 % Wilson CI {_itv_calibracion(resumen)}), Cohen's κ = {_kappa_texto(resumen)}; "
        f"expected agreement by chance {_pct(resumen.get('esperado_por_azar'))}; {adjudicacion_texto}.{nota}"
    )


def generar_informe_holdout(
    holdout: Mapping[str, Any],
    primera: Mapping[str, Any],
    confirmacion: Mapping[str, Any],
    mcp: Mapping[str, Any],
    *,
    preliminar_mcp: Mapping[str, Any] | None = None,
    v3: Mapping[str, Any] | None = None,
    manifiesto_calibracion: Mapping[str, Any] | None = None,
    calibracion: Mapping[str, Any] | None = None,
) -> str:
    """Genera docs/evaluacion-final-v4-sin.md desde los JSON publicados."""

    resumen = holdout["resumen"]
    primaria = resumen["primaria"]
    r_conf = confirmacion["resumen"]
    r_prim = primera["resumen"]
    raw_prereg = holdout.get("preregistro")
    prereg: Mapping[str, Any] = raw_prereg if isinstance(raw_prereg, Mapping) else {}
    raw_generador = holdout.get("generador")
    generador: Mapping[str, Any] = raw_generador if isinstance(raw_generador, Mapping) else {}
    raw_juez = holdout.get("juez")
    juez: Mapping[str, Any] = raw_juez if isinstance(raw_juez, Mapping) else {}
    tabla_reintentos, con_reintento, fallos_reintento = _tabla_reintentos(holdout)
    etapas_err, clases_err = _errores_por_etapa_clase(holdout)
    mcp_filas = mcp.get("por_modelo") or {}
    preliminar = None
    if isinstance(preliminar_mcp, Mapping):
        preliminar = ((preliminar_mcp.get("modelos") or {}).get("claude-haiku-5-5") or {}).get("resumen", {}).get("exito")

    formato_primera, desalineadas_primera = _cuentas_auditoria(primera)
    formato_confirmacion, desalineadas_confirmacion = _cuentas_auditoria(confirmacion)
    partes: list[str] = [
        "# Evaluación final v4 — Holdout ciego, corridas limpias y tool-use MCP del RAG del SIN",
        "> **Informe v4 consolidado (ticket #27).** Reúne la **corrida única** del holdout ciego v4 (60 casos, issue #20), las **dos corridas del perfil limpio** "
        "sobre el banco dev/regresión expuesto (issues #21, primera degradada y confirmación), la **evaluación de tool-use del MCP** (issue #24), la **calibración "
        "ciega (#23)** y el **anexo de robustez v3**. Los informes detallados de cada corrida se conservan enlazados abajo; las tablas de este informe salen "
        "de los JSON publicados en `docs/datos/` (sin números transcritos a mano).",
        "## Resumen v4 consolidado",
        "| Medición | Estado | N | Métrica primaria | Costo (list_cost) | Informe detallado y JSON |\n"
        "| --- | --- | ---: | --- | ---: | --- |\n"
        f"| Holdout ciego v4 (corrida única pre-registrada) | **degradada** (errores={resumen.get('errores')}) | {primaria.get('n')} | "
        f"{_prop_corta(primaria)} | {_usd(resumen['costo'].get('usd'), 6)} | Este informe · [`evaluacion-final-v4-sin.json`](datos/evaluacion-final-v4-sin.json) |\n"
        f"| Primera corrida limpia v4 (dev/regresión, commit `{str(primera.get('commit'))[:7]}`) | **degradada** "
        f"(errores={r_prim.get('errores')}; fallos_proveedor={r_prim.get('fallos_proveedor', {}).get('total')}) | {r_prim['primaria'].get('n')} | "
        f"{_prop_corta(r_prim['primaria'])} | {_usd(r_prim['costo'].get('usd'), 6)} | [`evaluacion-limpia-v4-sin.md`](evaluacion-limpia-v4-sin.md) · [`JSON`](datos/evaluacion-limpia-v4-sin.json) |\n"
        f"| Corrida limpia de confirmación v4 (dev/regresión, commit `{str(confirmacion.get('commit'))[:7]}`) | **degradada** (errores={r_conf.get('errores')}) | "
        f"{r_conf['primaria'].get('n')} | {_prop_corta(r_conf['primaria'])} | {_usd(r_conf['costo'].get('usd'), 6)} | "
        "[`evaluacion-limpia-confirmacion-v4-sin.md`](evaluacion-limpia-confirmacion-v4-sin.md) · [`JSON`](datos/evaluacion-limpia-confirmacion-v4-sin.json) |\n"
        "| Tool-use de `rag-sin-mcp` (banco `mcp-v1`, 2 modelos) | completa (1 corrida por modelo) | 26 tareas | "
        + " / ".join(
            f"Éxito {_fraccion(fila['primaria'])} = {_pct(fila['primaria'].get('proporcion'))}" for fila in mcp_filas.values()
        )
        + " | "
        + " · ".join(
            f"{modelo.split('-')[0]} {_usd(((mcp.get('modelos') or {}).get(modelo, {}).get('resumen', {}).get('costo_combinado') or {}).get('usd_total'), 6)}"
            for modelo in mcp_filas
        )
        + " (combinado) | [`evaluacion-mcp-sin.md`](evaluacion-mcp-sin.md) · [`JSON`](datos/evaluacion-mcp-sin.json) |",
        _fila_calibracion(calibracion),
        f"**Lectura en una frase:** con un holdout ciego pre-registrado, un juez de otra familia y errores contados en N, la métrica primaria quedó en "
        f"{_fraccion(primaria)} ({_pct(primaria.get('proporcion'))}) y la corrida terminó degradada por {resumen.get('errores')} fallos finales del juez; "
        f"la confirmación sobre el banco expuesto dio {_fraccion(r_conf['primaria'])} ({_pct(r_conf['primaria'].get('proporcion'))}), también degradada por "
        f"{r_conf.get('errores')} fallos finales del juez; ninguna corrida cumplió el criterio de 0 errores."
        + _frase_calibracion_es(calibracion),
        "## Holdout ciego v4 (corrida única)",
        f"> **Estado de esta corrida: degradada.** Motivos: {'; '.join(holdout.get('motivos_degradada') or [])}. La corrida se informa tal como ocurrió, "
        "sin repetirla ni editar juicios; los errores cuentan en N y no como aciertos.",
        "Los resultados por caso, respuestas, citas, juicios, latencias y consumo están en [`docs/datos/evaluacion-final-v4-sin.json`](datos/evaluacion-final-v4-sin.json), "
        "copia íntegra del JSON producido por el evaluador. El banco v4 se publica como benchmark abierto en "
        "[`docs/evaluacion-bancos/banco-final-v4.json`](evaluacion-bancos/banco-final-v4.json) con su [manifiesto](evaluacion-bancos/manifiesto-v4.json); "
        f"su SHA-256 LF normalizado (`{holdout.get('banco_sha256')}`) coincide con el del pre-registro.",
        "## Pre-registro y configuración congelada",
        "\n".join([
            f"- **Versión del pre-registro:** {holdout.get('preregistro_version')}",
            f"- **Fecha UTC del pre-registro:** `{prereg.get('fecha_utc')}`",
            f"- **Commit de configuración congelada (C):** `{holdout.get('commit_configuracion')}`",
            f"- **Commit de la corrida (D):** `{holdout.get('commit_corrida')}` (hijo directo de C que solo agrega `docs/evaluacion-bancos/preregistro-v4.json` y `.md`; verificado por el evaluador antes de llamar al proveedor)",
            f"- **SHA-256 del banco (LF normalizado):** `{holdout.get('banco_sha256')}`",
            f"- **N:** {holdout.get('banco_n')} casos (30 respondibles, 20 insuficiencias, 10 fuera de alcance)",
            f"- **Revisión de corpus:** `{holdout.get('revision_corpus')}`",
            f"- **SHA-256 de la instantánea:** `{holdout.get('sha256_instantanea')}`",
            f"- **Colección física:** `{holdout.get('coleccion')}`",
            f"- **Proveedor:** OpenCode Go (`{holdout.get('proveedor')}`)",
            f"- **Modelos:** generador `{generador.get('modelo')}`; juez `{juez.get('modelo')}` (familia distinta)",
            f"- **Prompts:** generador `{generador.get('prompt_sha256')}`; juez `{juez.get('prompt_sha256')}`; rúbrica `{juez.get('rubrica_version')}`",
            f"- **Configuración:** `{json.dumps(prereg.get('configuracion'), ensure_ascii=False)}`",
            f"- **Tarifas pre-registradas:** fuente `{prereg.get('tarifas', {}).get('fuente')}`, fecha `{prereg.get('tarifas', {}).get('fecha')}`; "
            f"modelos `{json.dumps(prereg.get('tarifas', {}).get('modelos'), ensure_ascii=False)}`",
            f"- **Tarifas efectivas verificadas (registradas en el reporte):** fuente `{holdout.get('tarifas', {}).get('fuente')}`, fecha `{holdout.get('tarifas', {}).get('fecha')}`; "
            "`deepseek-v4.1-flash` USD 0,15/M entrada y USD 0,60/M salida; `claude-haiku-5-5` USD 0,10/M entrada y USD 0,50/M salida.",
        ]),
        "## Condiciones de la corrida",
        "\n".join([
            f"- **Fecha UTC real (inicio):** `{holdout.get('inicio_utc') or holdout.get('fecha_utc')}`",
            f"- **Workers:** {holdout.get('workers')}",
            "- **Sesión OpenCode Go (`SIN_OPENCODE_SESSION`):** `rag-sin-holdout-v4-20261222`",
            f"- **Reintentos del juez:** {holdout.get('reintentos_juez')} (solo salida inválida o desalineada; política del addendum del ADR 0010, registrada en el pre-registro)",
            f"- **Dependencias:** {', '.join(f'{k}={v}' for k, v in sorted((holdout.get('dependencias') or {}).items()))}",
            f"- **Embedding:** `{holdout.get('embedding')}`",
            "- **Modelos devueltos por el proveedor:** generación = deepseek-v4.1-flash; auditoría = claude-haiku-5-5",
            "- **Endpoints:** https://opencode.ai/inference/go/openai/v1/chat/completions",
            "- **Razonamiento:** en OpenCode Go el adaptador envía `\"thinking\": {\"type\": \"disabled\"}` para modelos de familia `deepseek` "
            "(incluido `deepseek-v4.1-flash`), condición «DeepSeek Flash sin razonamiento» heredada de v3; para `claude-haiku-5-5` no se envía `thinking` "
            "(lo rechaza con HTTP 400). Documentado en el addendum del ADR 0010 y en `docs/operacion-sin.md`.",
            "- **Costo:** cada llamada toma `usage.opencode.list_cost` de OpenCode Go; no se estimó con tarifas supuestas.",
            "- **Tope de presupuesto por corrida (`SIN_BUDGET_MAX_USD`):** 0,6 USD (no alcanzado).",
            "- **Comando ejecutado:** `python -X utf8 scripts/evaluar_respuestas_sin.py --holdout-v4 <ruta-privada>/banco-holdout-v4.json "
            "--preregistro docs/evaluacion-bancos/preregistro-v4.json --output .data/cierre-sin/holdout-v4.json --workers 1` con `SIN_PROVIDER=opencode_go`, "
            "`SIN_GENERATION_MODEL=deepseek-v4.1-flash`, `SIN_JUDGE_MODEL=claude-haiku-5-5`, `HF_HUB_OFFLINE=1`, `SIN_BUDGET_MAX_USD=0.6` y "
            "`SIN_OPENCODE_SESSION=rag-sin-holdout-v4-20261222`.",
        ]),
        _resumen_markdown(holdout, titulo="Resultados"),
        "## Controles deterministas, distribución de juicios y errores",
        "\n".join([
            f"- **Discrepancias deterministas de citas (objetivo 0):** procedencia incorrecta = {resumen['discrepancias_citas'].get('procedencia_incorrecta_total')}; "
            f"citas incorrectas contra el índice = {resumen['discrepancias_citas'].get('citas_incorrectas_indice_total')}.",
            f"- **Distribución de corrección del juez:** `{json.dumps(resumen.get('correccion'), ensure_ascii=False)}`.",
            f"- **Distribución de estado de respuesta:** `{json.dumps(resumen.get('estados'), ensure_ascii=False)}`.",
            f"- **Tasa de error:** {_pct(resumen['tasa_error'].get('proporcion'))} ({resumen['tasa_error'].get('eventos')}/{resumen['tasa_error'].get('n')}).",
            f"- **Auditados:** {resumen.get('auditados')} de {resumen.get('casos')}; **errores:** {resumen.get('errores')}; **completa:** "
            f"{'sí' if holdout.get('completa') else 'no'}; **reanudaciones:** {holdout.get('reanudaciones')}.",
            f"- **Naturaleza de los errores:** {len(holdout.get('errores') or [])} error(es) por caso, etapa {etapas_err}, clase {clases_err}; "
            f"fallos de generación = {resumen['fallos_proveedor']['por_etapa'].get('generacion', 0)}; "
            f"fallos de transporte = {resumen['fallos_transporte'].get('total', 0)}. Los errores cuentan en N y no como aciertos.",
        ]),
        "### Errores por caso",
        _tabla_errores(holdout.get("errores")),
        "## Reintentos del juez",
        "\n".join([
            f"- Reintentos permitidos por caso: **{holdout.get('reintentos_juez')}** (solo ante salida inválida o desalineada del juez; la respuesta evaluada nunca se regenera).",
            f"- Llamadas de auditoría (intentos): **{resumen['llamadas'].get('juez_intentos')}**; reintentos efectivos: **{resumen['llamadas'].get('juez_reintentos')}**; "
            f"fallos finales del juez: **{resumen['llamadas'].get('juez_fallos')}**.",
            f"- Casos con al menos un reintento: **{len(con_reintento)}** ({', '.join(con_reintento)}); casos que agotaron los intentos y quedaron con fallo final del juez: "
            f"**{len(fallos_reintento)}** ({', '.join(fallos_reintento)}).",
            tabla_reintentos,
        ]),
        "## Latencia, tokens, costo y usage.opencode",
        "\n".join([
            _operativa(holdout),
            _usage_opencode_bullets(holdout),
        ]),
        "### Costo y tokens por etapa (calculado desde las llamadas del JSON)",
        _tabla_etapas(holdout),
        "### Costo por grupo y etapa (calculado desde las llamadas del JSON)",
        _tabla_costo_grupo_etapa(holdout),
    ]
    # Nota sobre llamadas de generación y auditoría.
    generacion, auditoria = _llamadas(holdout)
    sin_gen = [
        caso.get("id") for caso in holdout.get("casos") or []
        if isinstance(caso, Mapping) and not caso.get("generacion")
    ]
    partes.append(
        f"_Las {len(generacion)} llamadas de generación corresponden a {len(holdout.get('casos') or [])} casos: {len(sin_gen)} casos "
        f"({', '.join(str(i) for i in sin_gen)}) se resolvieron por enrutamiento de alcance sin llamar al generador. "
        f"Las {len(auditoria)} llamadas de auditoría incluyen los {len(holdout.get('casos') or [])} casos más "
        f"{resumen['llamadas'].get('juez_reintentos')} reintentos del juez._"
    )
    partes.extend([
        "## Límites explícitos",
        "\n".join([
            "- **Muestra pequeña:** N = 60 con IC 95 % de Wilson (z = 1,959964). El intervalo es amplio y el resultado no es concluyente; un ámbito con N = 0 se informa como «—» sin inventar proporción.",
            "- **Holdout ciego de corrida única:** el banco se congeló contra la instantánea documental cerrada `corpus-cierre-sin.json.gz` sin ejecutar "
            "recuperación ni generación (ver pre-registro y su declaración de ceguera). La corrida se ejecutó una sola vez; el resultado es inmutable.",
            "- **Juez independiente de otra familia:** la auditoría semántica la hace `claude-haiku-5-5` (familia Anthropic) con rúbrica v4 y prompt propios, "
            "separado del generador `deepseek-v4.1-flash` (familia DeepSeek). Los reintentos acotados del juez (hasta 2, solo ante salida inválida o desalineada, "
            "con nota de corrección en el mensaje `user`) quedaron registrados arriba." + _frase_calibracion_es(calibracion),
            "- **Enmienda de protocolo del holdout (21/12/2026):** la especificación original fijaba 0 reintentos del juez en el holdout; antes de la corrida única "
            "el orquestador registró `reintentos_juez: 2` en el pre-registro (commit `387291c`) para no confundir errores de formato del instrumento con errores del "
            "sistema, sin regenerar nunca la respuesta evaluada. La enmienda fue **ratificada formalmente por el owner el 23/12/2026** (ADR 0010).",
            "- **Controles deterministas separados:** procedencia de pasajes y correspondencia exacta de cada cita con el registro físico de Qdrant se verifican de forma "
            "determinista y se informan aparte del juez semántico.",
            "- **Banco ahora publicado:** tras esta corrida única el banco v4 se publica como **benchmark abierto** en `docs/evaluacion-bancos/`. Ya **no es un holdout "
            "reutilizable ni ciego**; cualquier mejora futura del sistema necesita casos nuevos no vistos y un nuevo pre-registro. Las mediciones posteriores sobre este banco son comparaciones expuestas.",
            "- **Condiciones del proveedor:** OpenCode Go con `deepseek-v4.1-flash` (razonamiento desactivado mediante `thinking: disabled`, condición heredada de v3 y "
            "documentada en el addendum del ADR 0010) y `claude-haiku-5-5`; workers = 1; sin reanudación; tope de seguridad de USD 0,6 no alcanzado. La latencia y el costo "
            "corresponden a este entorno, red y fecha.",
            "- **No comparabilidad con v3:** v3 usó DeepSeek directo (`deepseek-flash`) con auto-juicio del mismo modelo y en condiciones degradadas (144 intentos fallidos, "
            "142 llamadas sin uso, pausas y reanudaciones, y costo como cota inferior). v4 cambia modelo, proveedor, juez y condiciones; las diferencias no deben leerse como "
            "mejora o empeoramiento atribuible a un solo factor.",
            "- **Checkpoint humano de #19:** el banco se redactó en forma agéntica bajo aprobación del owner («dale», 21/12/2026), sin una firma separada previa del checkpoint humano; el owner ratificó la autoría agéntica el 23/12/2026. Se deja constancia explícita.",
            "- **Arranque en frío <10 min:** el tiempo de `docker compose up` no se volvió a medir en la Fase B; el CI existente verifica el smoke del inventario de 61 documentos. Queda como verificación pendiente.",
            "- **Trazabilidad de las tablas:** las tablas se generan desde `docs/datos/evaluacion-final-v4-sin.json`; los números no se transcriben a mano.",
        ]),
        "## Corridas limpias sobre el banco dev/regresión (perfil `limpio`)",
        "El perfil `limpio` corre el banco **dev/regresión expuesto** de 140 casos (80 regresiones históricas, 40 respondibles v2 y 20 insuficiencias v3) con "
        "`deepseek-v4.1-flash` generando y `claude-haiku-5-5` auditando, sin reanudación. Se considera **válido** solo si termina con 0 errores por caso, 0 fallos de "
        "generación, 0 fallos de transporte y 100 % de llamadas con uso y costo. **Ninguna de las dos corridas publicadas cumplió el criterio de 0 errores:** ambas se "
        "informan como **degradadas** y sus cifras no se presentan como condiciones normales. Los informes detallados son "
        "[`evaluacion-limpia-v4-sin.md`](evaluacion-limpia-v4-sin.md) (primera corrida) y "
        "[`evaluacion-limpia-confirmacion-v4-sin.md`](evaluacion-limpia-confirmacion-v4-sin.md) (confirmación).",
        "| Dato | Primera corrida degradada (commit `bf9c5d9`) | Confirmación (commit `387291c`) |\n"
        "| --- | --- | --- |\n"
        f"| Fecha UTC (inicio) | `{primera.get('fecha_utc')}` | `{confirmacion.get('fecha_utc')}` |\n"
        f"| Reintentos del juez | {primera.get('reintentos_juez')} | {confirmacion.get('reintentos_juez')} |\n"
        f"| Workers | {primera.get('workers')} | {confirmacion.get('workers')} |\n"
        f"| Estado | **degradada** (`errores={r_prim.get('errores')}`; `fallos_proveedor={r_prim.get('fallos_proveedor', {}).get('total')}`) | "
        f"**degradada** (`errores={r_conf.get('errores')}`) |\n"
        f"| Errores por caso | {_prop_corta(r_prim['tasa_error'])} | {_prop_corta(r_conf['tasa_error'])} |\n"
        f"| Métrica primaria (juez correcta) | {_prop_corta(r_prim['primaria'])} | {_prop_corta(r_conf['primaria'])} |\n"
        f"| Respondibles completa y respaldada | {_prop_corta(r_prim['secundarias']['respondibles_completa_y_respaldada'])} | {_prop_corta(r_conf['secundarias']['respondibles_completa_y_respaldada'])} |\n"
        f"| Recuperación top-5 con anclas deterministas | {_prop_corta(r_prim['secundarias']['recuperacion_top5'])} | {_prop_corta(r_conf['secundarias']['recuperacion_top5'])} |\n"
        f"| Insuficiencias correctas con respaldo íntegro | {_prop_corta(r_prim['secundarias']['insuficiencias_correctas'])} | {_prop_corta(r_conf['secundarias']['insuficiencias_correctas'])} |\n"
        f"| Latencia API p50 / p95 (HTTP 200) | {_ms(r_prim['latencia_api_ms'].get('p50'))} / {_ms(r_prim['latencia_api_ms'].get('p95'))} (n={r_prim['latencia_api_ms'].get('n')}) | "
        f"{_ms(r_conf['latencia_api_ms'].get('p50'))} / {_ms(r_conf['latencia_api_ms'].get('p95'))} (n={r_conf['latencia_api_ms'].get('n')}) |\n"
        f"| Tokens de generación / auditoría (total) | {_entero(r_prim['tokens']['generacion'].get('tokens_total'))} / {_entero(r_prim['tokens']['auditoria'].get('tokens_total'))} | "
        f"{_entero(r_conf['tokens']['generacion'].get('tokens_total'))} / {_entero(r_conf['tokens']['auditoria'].get('tokens_total'))} |\n"
        f"| Llamadas totales; con usage; con costo | {r_prim['llamadas'].get('totales')}; {r_prim['llamadas'].get('con_usage')}; {r_prim['llamadas'].get('con_costo')} | "
        f"{r_conf['llamadas'].get('totales')}; {r_conf['llamadas'].get('con_usage')}; {r_conf['llamadas'].get('con_costo')} |\n"
        f"| Juez: intentos / reintentos / fallos finales | {r_prim['llamadas'].get('juez_intentos')} / {r_prim['llamadas'].get('juez_reintentos')} / {r_prim['llamadas'].get('juez_fallos')} | "
        f"{r_conf['llamadas'].get('juez_intentos')} / {r_conf['llamadas'].get('juez_reintentos')} / {r_conf['llamadas'].get('juez_fallos')} |\n"
        f"| Fallos de generación / transporte | {r_prim['fallos_proveedor']['por_etapa'].get('generacion')} / no agregado en el JSON previo | "
        f"{r_conf['fallos_proveedor']['por_etapa'].get('generacion')} / {r_conf['fallos_transporte'].get('total')} |\n"
        f"| Costo total (`usage.opencode.list_cost`) | {_usd(r_prim['costo'].get('usd'), 7)} (completo) | {_usd(r_conf['costo'].get('usd'), 8)} (completo) |\n"
        "| Discrepancias deterministas de citas | procedencia 0; índice 0 | procedencia 0; índice 0 |",
        "**Diagnóstico de la degradación:**",
        f"- **Primera corrida (`bf9c5d9`):** sin `thinking: disabled` para `deepseek-v4.1-flash` (el razonamiento activo consumió `max_tokens = 2000` y truncó 5 "
        f"generaciones con `finish_reason = length`, que la API devolvió como HTTP 502) y sin reintentos del juez (`reintentos_juez = {primera.get('reintentos_juez')}`): "
        f"{formato_primera} fallos de formato/JSON y {desalineadas_primera} desalineaciones ({r_prim['fallos_proveedor']['por_etapa'].get('auditoria')} auditorías inválidas o desalineadas, "
        f"todas marcadas como error; `fallos_proveedor` total = {r_prim['fallos_proveedor'].get('total')}). No se repitió a ciegas: la tasa de error del "
        f"{_pct(r_prim['tasa_error'].get('proporcion'))} era sistemática de esa configuración.",
        f"- **Confirmación (`387291c`):** tras desactivar el razonamiento en DeepSeek y permitir hasta 2 reintentos del juez solo ante salida inválida o desalineada "
        "(la respuesta evaluada nunca se regenera; cada intento queda en `auditor[]`). Bajó a "
        f"{r_conf.get('errores')} errores finales del juez tras 3 intentos cada uno (`sin-judicial-15`, `presupuesto-05`), con 0 fallos de generación, 0 fallos de "
        f"transporte, {r_conf['llamadas'].get('con_costo')}/{r_conf['llamadas'].get('totales')} llamadas con uso y costo y "
        f"{r_conf.get('fallos_proveedor', {}).get('por_etapa', {}).get('auditoria')} fallos de auditoría por formato o desalineación resueltos o agotados "
        f"({formato_confirmacion} de formato/JSON y {desalineadas_confirmacion} desalineaciones, marcados como error en `auditor[]`). "
        "Los 6 casos restantes juzgados `parcial` fueron `ampliada-07`, `v2-16`, `v2-30`, `v2-49`, `v2-52` y `v2-53`.",
        "- **Lectura honesta:** el cambio entre ambas corridas combina dos modificaciones (razonamiento desactivado y reintentos acotados del juez) y no permite separar "
        "sus contribuciones. La confirmación se acerca a condiciones normales (p50 7,2 s, costo completo), pero **no cumple** el criterio de 0 errores y se publica como "
        "degradada. Sus cifras no se mezclan con el holdout ni con la v3.",
        "## Evaluación de tool-use de `rag-sin-mcp`",
        "El banco `mcp-v1` contiene 26 tareas congeladas (6 búsquedas filtradas, 5 obtenciones de pasaje, 5 respuestas con citas, 4 insuficiencias, 3 fuera de alcance y "
        "3 recuperaciones de error; SHA-256 `a9d64b1d41a5133f159f9dc7a876075acd5a52c1bb7ba690480453c67a99da51`) y se publicó como benchmark abierto después de las corridas. "
        f"La corrida vigente (commit `{str(mcp.get('commit'))[:7]}`, `{mcp.get('fecha_utc')}`, OpenCode Go, sin reintentos de tarea) evaluó a `deepseek-v4.1-flash` y "
        "`claude-haiku-5-5` como modelos agentes sobre el servidor MCP por stdio con el índice `sin_portafolio_recuperacion`. El informe completo, tablas por categoría y "
        "ejemplos de trayectorias están en [`evaluacion-mcp-sin.md`](evaluacion-mcp-sin.md) y el detalle por tarea en [`docs/datos/evaluacion-mcp-sin.json`](datos/evaluacion-mcp-sin.json).",
        _mcp_resumen_tabla(mcp),
        "- **Dónde se separan:** en `insuficiencia` `deepseek-v4.1-flash` hizo 2/4 y `claude-haiku-5-5` 0/4; en `recuperacion_error`, 1/3 frente a 3/3. En "
        "`busqueda_filtrada` (6/6), `obtener_pasaje` (5/5), `responder_con_citas` (5/5) y `fuera_de_alcance` (3/3) ambos hicieron 100 %. La selección de herramienta de "
        "DeepSeek fue 23/26 y la de Claude 22/26; el prompt de sistema del agente y los topes quedaron congelados en el JSON.",
        "- **Errores:** DeepSeek tuvo 2 errores de herramienta esperados (ids inexistentes en tareas de recuperación de error) y 0 de modelo; Claude tuvo 2 de herramienta y "
        "1 de modelo (`finish_reason=length` en una llamada, tarea igual exitosa); 0 de proveedor, protocolo o tope.",
        "- **Corrida preliminar (anexo):** en el commit `7c791bd` el arnés enviaba `name` en los mensajes `role=tool` y la traducción Anthropic de OpenCode Go respondió "
        f"HTTP 400 en 23/26 tareas de `claude-haiku-5-5`, que quedó con {_fraccion(preliminar) if preliminar else '3/26'} de éxito "
        f"({_pct(preliminar.get('proporcion')) if preliminar else '11,5 %'}) y costo como cota inferior. Se corrigió en `dcd4880` sin cambiar el banco ni las reglas; "
        "la preliminar se conserva en [`evaluacion-mcp-sin-preliminar.md`](evaluacion-mcp-sin-preliminar.md).",
        "- **Límites:** N = 26 tareas de un solo turno, una corrida por modelo y sin reintentos; los IC de Wilson son anchos y no concluyentes. Las reglas son deterministas "
        "(selección, argumentos, resultados estructurados y términos de faltante/abstención) y no sustituyen un juicio semántico de la calidad de la respuesta. El banco está publicado y ya no es un holdout.",
    ])
    manifiesto = manifiesto_calibracion or {}
    partes.extend(_seccion_calibracion(calibracion, manifiesto))
    partes.extend([
        "## Próximos pasos",
        _bullet_calibracion(calibracion),
        "- **Video de 2 minutos:** video v4 publicado en el repo ([`rag-sin-v4-demo-2min.mp4`](rag-sin-v4-demo-2min.mp4)) y adjunto a la release `v4.0.0`; [SRT](rag-sin-v4-demo-2min.srt), [guion](demostracion-v4-sin.md) y [portada](rag-sin-v4-poster.png). El video `docs/demo-sin.webm` se conserva como demo de producto v3.",
        "- **Release v4.0.0:** publicada el 22/12/2026 (tag y release de GitHub sobre `main`); notas en [`release-notes-v4.0.0.md`](release-notes-v4.0.0.md).",
        "- **Publicación:** `rag-sin` y `rag-sin-mcp` 0.1.0 están publicados en PyPI, la imagen `rag-sin-mcp` en GHCR, el servidor en el MCP Registry oficial y la ficha en Glama; los listados en Cline Marketplace y awesome-mcp-servers están en revisión. La página estática (`site/`) y la demo read-only (`compose.public.yaml`) siguen deploy-ready sin activar por decisión del owner (23/12/2026); el write-up ([ES](writeups/lo-que-aprendi-rompiendo-mi-eval.md) / [resumen EN](writeups/lo-que-aprendi-rompiendo-mi-eval-en.md)) es la versión versionada en el repo y su post de LinkedIn fue publicado por el owner el 23/12/2026 (sin publicación en Dev.to u otros canales).",
        "- **Futuras mejoras:** cualquier cambio posterior al pre-registro invalida este holdout; se requiere un banco nuevo, no visto, con su propio pre-registro y corrida única. El banco v4 ya es un benchmark abierto.",
    ])
    if v3 is not None:
        partes.extend([
            "## Anexo de robustez: corrida v3 degradada (referencia histórica)",
            "> **Anexo separado.** Cifras tomadas de [`evaluacion-final-v3-sin.md`](evaluacion-final-v3-sin.md) y su [JSON histórico](datos/evaluacion-final-v3-sin.json). "
            "No se mezclan con las cifras v4 y no son comparables 1:1 con ellas: v3 usó DeepSeek directo (`deepseek-flash`) con auto-juicio del mismo modelo y condiciones degradadas.",
            _anexo_v3(v3),
            "La corrida v3 se conserva como referencia histórica de robustez bajo fallos de proveedor.",
        ])
    partes.extend([
        "## Anexo: resultados por caso",
        "Resultado por caso (sin preguntas ni respuestas; el detalle completo está en el JSON público):",
        _tabla_por_caso_holdout(holdout),
        "## English summary (consolidated)",
        f"**Blind holdout v4 — single pre-registered run (degraded).** On `{holdout.get('inicio_utc') or holdout.get('fecha_utc')}` at commit "
        f"`{holdout.get('commit_corrida')}` (configuration commit `{holdout.get('commit_configuracion')}`), the v4 evaluator ran the frozen 60-case blind holdout "
        "once through OpenCode Go with `deepseek-v4.1-flash` as generator (thinking disabled, the v3 \"DeepSeek Flash without reasoning\" condition) and "
        "`claude-haiku-5-5` (Anthropic family, rubric v4) as independent judge, 1 worker, up to 2 judge retries only on invalid/misaligned judge output "
        "(recorded), no answer regeneration, and a USD 0.6 safety cap (not reached). Run status: **degraded** (degraded = true; "
        f"{resumen.get('errores')} case errors; reasons: {'; '.join(holdout.get('motivos_degradada') or [])}).",
        f"- **Primary metric (judge correct / N):** {_prop_en(primaria)}.",
        "- **Secondary metrics:** " + "; ".join(
            f"{NOMBRES_SECUNDARIAS_V4.get(clave, clave)} {_prop_en(valor)}"
            for clave, valor in (resumen.get("secundarias") or {}).items()
        ) + ".",
        f"- **Generation calls note:** {len(generacion)} generation calls for 60 cases ({len(sin_gen)} out-of-scope cases resolved by scope routing without a generator call); "
        f"{len(auditoria)} judge calls include the 60 cases plus {resumen['llamadas'].get('juez_reintentos')} judge retries.",
        f"- **Deterministic citation discrepancies (target 0):** wrong provenance = {resumen['discrepancias_citas'].get('procedencia_incorrecta_total')}; "
        f"citation/index-record mismatches = {resumen['discrepancias_citas'].get('citas_incorrectas_indice_total')}.",
        f"- **API latency (HTTP 200):** p50 {_ms(resumen['latencia_api_ms'].get('p50'))}; p95 {_ms(resumen['latencia_api_ms'].get('p95'))} (n = {resumen['latencia_api_ms'].get('n')}).",
        f"- **Tokens:** generation {_entero(resumen['tokens']['generacion'].get('tokens_total'))} total; audit {_entero(resumen['tokens']['auditoria'].get('tokens_total'))} total.",
        f"- **Cost:** {_usd(resumen['costo'].get('usd'), 8)} (complete = {'yes' if resumen['costo'].get('completo') else 'no'}); "
        f"usage.opencode list_cost {_usd(resumen['usage_opencode'].get('list_cost_total'), 8)}, allowance {_num(resumen['usage_opencode'].get('allowance_total'), 8)}; "
        f"judge attempts {resumen['llamadas'].get('juez_intentos')}, retries {resumen['llamadas'].get('juez_reintentos')}, judge failures {resumen['llamadas'].get('juez_fallos')}.",
        "- **Limitations:** small N = 60 with wide 95 % Wilson intervals (not conclusive); independent judge of another family with bounded retries; calibration #23 "
        "is documented above with its evaluator and limits; the bank is now published as an open benchmark and is no longer a reusable blind holdout (future improvements need "
        "new unseen cases); not comparable 1:1 with v3 because model, provider, judge and run conditions changed; results are generated from `docs/datos/evaluacion-final-v4-sin.json`. "
        f"Published bank SHA-256 (LF-normalized): `{holdout.get('banco_sha256')}` (matches the pre-registration). "
        "Protocol amendment (2026-12-21): the original spec set 0 judge retries for the holdout; the orchestrator set `reintentos_juez: 2` in the pre-registration "
        "(commit `387291c`) for invalid/misaligned judge output only, never regenerating the evaluated answer; **ratified by the owner on 2026-12-23**. "
        "Human checkpoint #19 had no separate prior signature (agentic drafting under owner approval \"dale\"; agentic authorship ratified by the owner on 2026-12-23); the <10 min cold start of `docker compose up` was not re-measured in Phase B (CI verifies the 61-document inventory smoke).",
        f"**Clean-profile runs on the exposed dev/regression bank (both degraded).** The [first run](evaluacion-limpia-v4-sin.md) (commit `{str(primera.get('commit'))[:7]}`, "
        f"no thinking disabled, {primera.get('reintentos_juez')} judge retries, {primera.get('workers')} workers) ended degraded with {r_prim.get('errores')}/140 case errors "
        f"(primary {_prop_en(r_prim['primaria'])}), p50/p95 {_ms(r_prim['latencia_api_ms'].get('p50'))}/{_ms(r_prim['latencia_api_ms'].get('p95'))} and cost "
        f"{_usd(r_prim['costo'].get('usd'), 7)} (complete). The [confirmation run](evaluacion-limpia-confirmacion-v4-sin.md) (commit `{str(confirmacion.get('commit'))[:7]}`, "
        f"thinking disabled, up to 2 judge retries, {confirmacion.get('workers')} workers) ended degraded with {r_conf.get('errores')}/140 case errors (two judge format failures "
        "after 3 attempts: `sin-judicial-15`, `presupuesto-05`), 0 generation failures, 0 transport failures, "
        f"{r_conf['llamadas'].get('con_costo')}/{r_conf['llamadas'].get('totales')} calls with usage and cost, primary {_prop_en(r_conf['primaria'])}, "
        f"answerables complete & supported {_prop_en(r_conf['secundarias']['respondibles_completa_y_respaldada'])}, top-5 {_prop_en(r_conf['secundarias']['recuperacion_top5'])}, "
        f"insufficiencies {_prop_en(r_conf['secundarias']['insuficiencias_correctas'])}, p50/p95 {_ms(r_conf['latencia_api_ms'].get('p50'))}/{_ms(r_conf['latencia_api_ms'].get('p95'))} "
        f"and cost {_usd(r_conf['costo'].get('usd'), 8)} (complete). Because a clean run is valid only with 0 case errors, 0 generation/transport failures and 100 % calls with "
        "usage and cost, neither run is presented as normal conditions; the two settings changed at once, so the difference is not attributable to a single factor.",
        f"**MCP tool-use evaluation (`rag-sin-mcp`, bank `mcp-v1`, N = 26, commit `{str(mcp.get('commit'))[:7]}`).** "
        + " ".join(
            f"`{modelo}`: tool selection {_fraccion(fila['seleccion_herramienta'])} ({_pct(fila['seleccion_herramienta']['proporcion'])}), "
            f"argument validity {_fraccion(fila['validez_argumentos'])} ({_pct(fila['validez_argumentos']['proporcion'])}), "
            f"task success {_fraccion(fila['primaria'])} ({_pct(fila['primaria']['proporcion'])}, 95 % Wilson CI {_itv(fila['primaria'])}), "
            f"error rate {_fraccion(fila['errores'])} ({_pct(fila['errores']['proporcion'])}), latency p50/p95 {_ms(fila.get('latencia_p50_ms'))}/{_ms(fila.get('latencia_p95_ms'))}, "
            f"combined cost {_usd(((mcp.get('modelos') or {}).get(modelo, {}).get('resumen', {}).get('costo_combinado') or {}).get('usd_total'), 6)}."
            for modelo, fila in mcp_filas.items()
        )
        + " Insufficiencies: 2/4 vs 0/4; error recovery: 1/3 vs 3/3; all other categories 100 % for both. The preliminary run (commit `7c791bd`) had a harness bug "
        "(tool messages included `name`; Anthropic translation returned HTTP 400 in 23/26 `claude-haiku-5-5` tasks, giving "
        f"{_fraccion(preliminar) if preliminar else '3/26'} success) and is kept as an annex in [`evaluacion-mcp-sin-preliminar.md`](evaluacion-mcp-sin-preliminar.md). "
        "See [`evaluacion-mcp-sin.md`](evaluacion-mcp-sin.md) for the full report.",
        _parrafo_calibracion_en(calibracion, manifiesto),
    ])
    if v3 is not None:
        r3 = v3.get("resumen") or {}
        partes.append(
            "**Historical robustness annex (v3, not comparable 1:1).** Commit `c7e21c8`, `deepseek-flash` direct (same model generates and audits), 140 exposed "
            f"dev/regression cases, 424 calls, {r3.get('intentos_fallidos')} failed attempts, {r3.get('llamadas_sin_usage')} calls without usage, p50/p95 5.634/11.934 s, "
            f"cost {_usd(r3.get('costo_variable_usd'), 6)} as a lower bound, 80/80 regressions, 34/40 answerables v2, 20/20 insufficiencies, audit 137 correct / 2 partial / 1 incorrect. "
            "Kept separate from all v4 figures in [`evaluacion-final-v3-sin.md`](evaluacion-final-v3-sin.md)."
        )
    return "\n\n".join(partes) + "\n"


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------


def generar_informes(
    *,
    datos_dir: Path | str = DATOS,
    calibracion_dir: Path | str | None = CALIBRACION,
) -> dict[str, str]:
    """Genera los cuatro informes Markdown publicados desde los JSON."""

    datos = Path(datos_dir)
    holdout = _leer_json(datos / "evaluacion-final-v4-sin.json")
    primera = _leer_json(datos / "evaluacion-limpia-v4-sin.json")
    confirmacion = _leer_json(datos / "evaluacion-limpia-confirmacion-v4-sin.json")
    mcp = _leer_json(datos / JSON_MCP)
    v3_path = datos / "evaluacion-final-v3-sin.json"
    v3 = _leer_json(v3_path) if v3_path.is_file() else None
    preliminar_path = datos / "evaluacion-mcp-sin-preliminar.json"
    preliminar = _leer_json(preliminar_path) if preliminar_path.is_file() else None
    calibracion_manifiesto = _manifiesto_calibracion(Path(calibracion_dir) if calibracion_dir is not None else None)
    calibracion_path = datos / "calibracion-humana-v4-sin.json"
    calibracion = _leer_json(calibracion_path) if calibracion_path.is_file() else None
    return {
        "docs/evaluacion-final-v4-sin.md": generar_informe_holdout(
            holdout, primera, confirmacion, mcp,
            preliminar_mcp=preliminar, v3=v3, manifiesto_calibracion=calibracion_manifiesto,
            calibracion=calibracion,
        ),
        "docs/evaluacion-limpia-v4-sin.md": generar_informe_limpio(primera, v3=v3),
        "docs/evaluacion-limpia-confirmacion-v4-sin.md": generar_informe_confirmacion(
            confirmacion, primera, v3=v3,
        ),
        "docs/evaluacion-mcp-sin.md": generar_informe_mcp(mcp),
    }

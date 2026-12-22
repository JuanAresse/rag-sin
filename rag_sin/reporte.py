"""Generación de reportes Markdown desde JSON de resultados de evaluación.

Las funciones son puras: reciben un diccionario JSON (el formato del evaluador
o un formato normalizado simple con ``casos``) y calculan N, aciertos,
proporción e intervalo de confianza de Wilson por ámbito, sin transcribir
números. Los grupos históricos ``final``, ``regresion`` e ``insuficiencia`` se
presentan como ``dev``, ``regresion`` y ``dev (insuficiencia)`` para los
reportes nuevos, sin modificar el JSON de entrada ni sus claves de reanudación.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .estadistica import IntervaloConfianza, Proporcion, agregar_proporcion

GRUPOS_DEV_REGRESION: dict[str, str] = {
    "final": "dev",
    "regresion": "regresion",
    "insuficiencia": "dev (insuficiencia)",
}
ORDEN_GRUPOS = ("dev", "regresion", "dev (insuficiencia)")
ORDEN_CATEGORIAS_SIN = ("ley", "decreto", "resolución", "disposición", "dictamen")
ORDEN_RESULTADOS_ESPERADOS = ("respuesta_con_evidencia", "evidencia_insuficiente")

CAMPOS_CONDICIONES = (
    ("coleccion", "Colección"),
    ("alias", "Alias"),
    ("modelo", "Modelo"),
    ("auditor", "Auditor"),
    ("commit", "Commit"),
    ("inicio_utc", "Inicio UTC"),
    ("version_banco", "Versión de banco"),
    ("presupuesto_pasajes", "Presupuesto de pasajes"),
    ("banco_expuesto", "Banco expuesto"),
    ("respondibles_expuestos", "Respondibles expuestos"),
    ("solo_insuficiencias", "Solo insuficiencias"),
)

NOTA_REPORTE = (
    "_N incluye todos los casos del ámbito y Aciertos cuenta los juzgados «correcta». "
    "La proporción y su IC 95 % de Wilson usan z = 1,959964. Las tablas por categoría SIN "
    "y por habilidad solo incluyen casos con esos campos anotados; un caso puede contar en "
    "varias habilidades._"
)


@dataclass(frozen=True)
class CasoNormalizado:
    """Caso de evaluación reducido a los campos que consume el reporte."""

    id: str
    grupo: str
    categoria: str | None
    resultado_esperado: str
    habilidades: tuple[str, ...]
    correcta: bool
    error: str | None = None


def etiqueta_grupo(grupo: str) -> str:
    """Traduce grupos históricos a las etiquetas dev/regresión de reportes nuevos."""

    return GRUPOS_DEV_REGRESION.get(grupo, grupo)


def _texto_requerido(valor: Any, campo: str) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"El caso requiere '{campo}' como texto no vacío")
    return valor


def _normalizar_caso(fila: Any) -> CasoNormalizado:
    if not isinstance(fila, Mapping):
        raise ValueError("Cada caso debe ser un objeto JSON")
    caso_id = _texto_requerido(fila.get("id"), "id")
    grupo_original = fila["grupo"] if "grupo" in fila else fila.get("banco")
    if not isinstance(grupo_original, str) or not grupo_original.strip():
        raise ValueError(f"El caso {caso_id} requiere 'grupo' o 'banco'")
    grupo = etiqueta_grupo(grupo_original)

    categoria = fila.get("categoria")
    if categoria is not None:
        if not isinstance(categoria, str) or not categoria.strip():
            raise ValueError(f"El caso {caso_id} tiene una categoría inválida")

    resultado = fila.get("resultado_esperado")
    if resultado is not None:
        resultado = _texto_requerido(resultado, "resultado_esperado")
    else:
        resultado = "evidencia_insuficiente" if grupo == "dev (insuficiencia)" else "respuesta_con_evidencia"

    habilidades_raw = fila.get("habilidades")
    if habilidades_raw is None:
        habilidades_raw = []
    if not isinstance(habilidades_raw, (list, tuple)) or any(
        not isinstance(habilidad, str) or not habilidad.strip() for habilidad in habilidades_raw
    ):
        raise ValueError(f"El caso {caso_id} requiere 'habilidades' como lista de textos")
    habilidades = tuple(habilidades_raw)

    error = fila.get("error")
    if error is not None and not isinstance(error, str):
        error = str(error)

    if "correcta" in fila:
        correcta = fila["correcta"]
        if not isinstance(correcta, bool):
            raise ValueError(f"El caso {caso_id} requiere 'correcta' booleano")
    else:
        auditoria = fila.get("auditoria")
        if auditoria is not None and not isinstance(auditoria, Mapping):
            raise ValueError(f"El caso {caso_id} tiene una auditoría inválida")
        correccion = auditoria.get("correccion") if isinstance(auditoria, Mapping) else None
        if correccion is not None and not isinstance(correccion, str):
            raise ValueError(f"El caso {caso_id} tiene una corrección inválida")
        correcta = not error and correccion == "correcta"

    return CasoNormalizado(
        id=caso_id,
        grupo=grupo,
        categoria=categoria,
        resultado_esperado=resultado,
        habilidades=habilidades,
        correcta=correcta,
        error=error,
    )


def normalizar_casos(datos: Mapping[str, Any]) -> list[CasoNormalizado]:
    """Normaliza ``datos['casos']`` del JSON del evaluador o de un fixture simple."""

    if not isinstance(datos, Mapping):
        raise ValueError("Los resultados deben ser un objeto JSON")
    filas = datos.get("casos")
    if not isinstance(filas, list):
        raise ValueError("El JSON de resultados debe contener una lista 'casos'")
    return [_normalizar_caso(fila) for fila in filas]


def _agrupar(
    casos: Iterable[CasoNormalizado],
    claves: Callable[[CasoNormalizado], Iterable[str]],
) -> dict[str, Proporcion]:
    grupos: dict[str, list[bool]] = defaultdict(list)
    for caso in casos:
        for clave in claves(caso):
            grupos[clave].append(caso.correcta)
    return {clave: agregar_proporcion(valores) for clave, valores in grupos.items()}


def _ordenar(grupos: Mapping[str, Proporcion], orden: Sequence[str]) -> dict[str, Proporcion]:
    prioridad = {nombre: indice for indice, nombre in enumerate(orden)}
    return dict(sorted(grupos.items(), key=lambda item: (prioridad.get(item[0], len(prioridad)), item[0])))


def resumen_global(datos: Mapping[str, Any]) -> Proporcion:
    """Proporción global de casos juzgados «correcta» con IC 95 % de Wilson."""

    return agregar_proporcion(caso.correcta for caso in normalizar_casos(datos))


def resumen_por_grupo(datos: Mapping[str, Any]) -> dict[str, Proporcion]:
    """Agregado por grupo etiquetado como dev/regresión (o el grupo original)."""

    return _ordenar(_agrupar(normalizar_casos(datos), lambda caso: (caso.grupo,)), ORDEN_GRUPOS)


def resumen_por_categoria(datos: Mapping[str, Any]) -> dict[str, Proporcion]:
    """Agregado por categoría SIN de los casos que tienen categoría anotada."""

    grupos = _agrupar(
        normalizar_casos(datos),
        lambda caso: (caso.categoria,) if caso.categoria is not None else (),
    )
    return _ordenar(grupos, ORDEN_CATEGORIAS_SIN)


def resumen_por_resultado_esperado(datos: Mapping[str, Any]) -> dict[str, Proporcion]:
    """Agregado por resultado esperado (respondible o evidencia insuficiente)."""

    return _ordenar(
        _agrupar(normalizar_casos(datos), lambda caso: (caso.resultado_esperado,)),
        ORDEN_RESULTADOS_ESPERADOS,
    )


def resumen_por_habilidad(datos: Mapping[str, Any]) -> dict[str, Proporcion]:
    """Agregado por habilidad; un caso puede sumar en varias habilidades."""

    return _ordenar(_agrupar(normalizar_casos(datos), lambda caso: caso.habilidades), ())


def formatear_porcentaje(valor: float | None, decimales: int = 1) -> str:
    """Formatea una proporción [0, 1] como porcentaje español o «—» si falta."""

    if valor is None:
        return "—"
    return f"{valor * 100:.{decimales}f} %".replace(".", ",")


def formatear_intervalo(intervalo: IntervaloConfianza | None, decimales: int = 1) -> str:
    """Formatea un intervalo de confianza como «inferior–superior» o «—»."""

    if intervalo is None:
        return "—"
    return f"{formatear_porcentaje(intervalo.inferior, decimales)}–{formatear_porcentaje(intervalo.superior, decimales)}"


def _celda(texto: str) -> str:
    return " ".join(texto.split()).replace("|", "\\|")


def tabla_markdown(filas: Iterable[tuple[str, Proporcion]], columna: str = "Grupo") -> str:
    """Construye una tabla Markdown con columnas N, aciertos, proporción e IC 95 %."""

    lineas = [
        f"| {columna} | N | Aciertos | Proporción | IC 95 % (Wilson) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for nombre, resumen in filas:
        lineas.append(
            f"| {_celda(nombre)} | {resumen.n} | {resumen.aciertos} | "
            f"{formatear_porcentaje(resumen.proporcion)} | {formatear_intervalo(resumen.intervalo)} |"
        )
    return "\n".join(lineas)


def tabla_global(datos: Mapping[str, Any]) -> str:
    """Tabla Markdown del resumen global."""

    return tabla_markdown([("Global", resumen_global(datos))], columna="Ámbito")


def tabla_por_grupo(datos: Mapping[str, Any]) -> str:
    """Tabla Markdown por grupo etiquetado como dev/regresión."""

    return tabla_markdown(resumen_por_grupo(datos).items())


def tabla_por_categoria(datos: Mapping[str, Any]) -> str:
    """Tabla Markdown por categoría SIN."""

    return tabla_markdown(resumen_por_categoria(datos).items(), columna="Categoría SIN")


def tabla_por_resultado_esperado(datos: Mapping[str, Any]) -> str:
    """Tabla Markdown por resultado esperado."""

    return tabla_markdown(resumen_por_resultado_esperado(datos).items(), columna="Resultado esperado")


def tabla_por_habilidad(datos: Mapping[str, Any]) -> str:
    """Tabla Markdown por habilidad."""

    return tabla_markdown(resumen_por_habilidad(datos).items(), columna="Habilidad")


def _texto_valor(valor: Any) -> str:
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if valor is None:
        return "—"
    return str(valor)


def condiciones_markdown(datos: Mapping[str, Any]) -> str:
    """Lista las condiciones del JSON: metadatos del evaluador o ``condiciones``."""

    explicitas = datos.get("condiciones")
    if isinstance(explicitas, Mapping):
        return "\n".join(
            f"- **{_celda(str(clave))}:** {_celda(_texto_valor(valor))}"
            for clave, valor in sorted(explicitas.items(), key=lambda item: str(item[0]))
        )
    lineas = [
        f"- **{etiqueta}:** {_celda(_texto_valor(datos[clave]))}"
        for clave, etiqueta in CAMPOS_CONDICIONES
        if datos.get(clave) is not None
    ]
    configuracion = datos.get("configuracion")
    if isinstance(configuracion, Mapping) and configuracion:
        items = ", ".join(
            f"{clave}={_texto_valor(valor)}"
            for clave, valor in sorted(configuracion.items(), key=lambda item: str(item[0]))
        )
        lineas.append(f"- **Configuración:** {items}")
    return "\n".join(lineas)


def generar_reporte_markdown(datos: Mapping[str, Any], titulo: str = "Evaluación RAG del SIN") -> str:
    """Genera el reporte Markdown completo con condiciones y todas las tablas."""

    secciones = [f"# {titulo}"]
    condiciones = condiciones_markdown(datos)
    if condiciones:
        secciones.extend(["## Condiciones", condiciones])
    secciones.extend(
        [
            "## Resumen global",
            tabla_global(datos),
            "## Por grupo (dev/regresión)",
            tabla_por_grupo(datos),
            "## Por categoría SIN",
            tabla_por_categoria(datos),
            "## Por resultado esperado",
            tabla_por_resultado_esperado(datos),
            "## Por habilidad",
            tabla_por_habilidad(datos),
            NOTA_REPORTE,
        ]
    )
    return "\n\n".join(secciones) + "\n"


NOMBRES_SECUNDARIAS_V4: dict[str, str] = {
    "respondibles_completa_y_respaldada": "Respondibles completa y respaldada",
    "recuperacion_top5": "Recuperación top-5 con anclas deterministas",
    "insuficiencias_correctas": "Insuficiencias correctas con respaldo íntegro",
    "fuera_de_alcance_sin_inventar": "Fuera de alcance sin inventar",
}


def _proporcion_desde_json(datos: Any) -> Proporcion:
    if not isinstance(datos, Mapping):
        raise ValueError("La proporción del reporte v4 debe ser un objeto JSON")
    n = datos.get("n")
    aciertos = datos.get("aciertos")
    if isinstance(n, bool) or not isinstance(n, int) or isinstance(aciertos, bool) or not isinstance(aciertos, int):
        raise ValueError("La proporción del reporte v4 requiere n y aciertos enteros")
    proporcion = datos.get("proporcion")
    if proporcion is not None and not isinstance(proporcion, (int, float)):
        raise ValueError("La proporción del reporte v4 es inválida")
    intervalo_datos = datos.get("intervalo")
    intervalo = None
    if intervalo_datos is not None:
        if not isinstance(intervalo_datos, Mapping):
            raise ValueError("El intervalo del reporte v4 es inválido")
        inferior = intervalo_datos.get("inferior")
        superior = intervalo_datos.get("superior")
        if not isinstance(inferior, (int, float)) or not isinstance(superior, (int, float)):
            raise ValueError("El intervalo del reporte v4 es inválido")
        intervalo = IntervaloConfianza(float(inferior), float(superior))
    return Proporcion(
        n=n,
        aciertos=aciertos,
        proporcion=None if proporcion is None else float(proporcion),
        intervalo=intervalo,
    )


def _tabla_resumen_v4(grupos: Any, columna: str) -> str:
    if not isinstance(grupos, Mapping):
        grupos = {}
    filas = [
        (str(nombre), _proporcion_desde_json(resumen.get("primaria") if isinstance(resumen, Mapping) else None))
        for nombre, resumen in grupos.items()
    ]
    return tabla_markdown(filas, columna=columna)


def _numero_texto(valor: Any) -> str:
    if valor is None:
        return "—"
    if isinstance(valor, bool):
        return "sí" if valor else "no"
    if isinstance(valor, (int, float)):
        return str(valor).replace(".", ",")
    return str(valor)


def _ms_texto(valor: Any) -> str:
    if not isinstance(valor, (int, float)) or isinstance(valor, bool):
        return "—"
    return f"{_numero_texto(valor)} ms"


def _tabla_errores_v4(errores: Any) -> str:
    if not isinstance(errores, list) or not errores:
        return "Sin errores por caso."
    lineas = [
        "| ID | Etapa | Clase | Mensaje |",
        "| --- | --- | --- | --- |",
    ]
    for error in errores:
        if not isinstance(error, Mapping):
            continue
        lineas.append(
            "| "
            + " | ".join(_celda(str(error.get(campo) if error.get(campo) is not None else "—"))
                         for campo in ("id", "etapa", "clase", "mensaje"))
            + " |"
        )
    return "\n".join(lineas)


def _condiciones_v4_markdown(reporte: Mapping[str, Any]) -> str:
    condiciones = condiciones_markdown(reporte)
    return condiciones if condiciones else "- Sin condiciones registradas."


def _mapa(valor: Any) -> Mapping[str, Any]:
    return valor if isinstance(valor, Mapping) else {}


def _seccion_operativa_v4(resumen: Mapping[str, Any]) -> str:
    latencia = _mapa(resumen.get("latencia_api_ms"))
    tokens = _mapa(resumen.get("tokens"))
    gen = _mapa(tokens.get("generacion"))
    aud = _mapa(tokens.get("auditoria"))
    costo = _mapa(resumen.get("costo"))
    usage = _mapa(resumen.get("usage_opencode"))
    fallos = _mapa(resumen.get("fallos_proveedor"))
    por_etapa = _mapa(fallos.get("por_etapa"))
    transporte = _mapa(resumen.get("fallos_transporte"))
    transporte_etapa = _mapa(transporte.get("por_etapa"))
    llamadas = _mapa(resumen.get("llamadas"))
    tasa = _mapa(resumen.get("tasa_error"))
    discrepancias = _mapa(resumen.get("discrepancias_citas"))
    if costo.get("completo") is True:
        costo_texto = f"USD {_numero_texto(costo.get('usd'))} (completo)"
    else:
        costo_texto = (
            f"USD {_numero_texto(costo.get('usd'))} como cota inferior; "
            f"faltan costos en {_numero_texto(costo.get('llamadas_sin_costo'))} llamada(s)"
        )
    allowance_texto = ""
    if isinstance(usage.get("allowance_valores"), list) and usage["allowance_valores"]:
        allowance_texto = "; valores de allowance = " + ", ".join(str(v) for v in usage["allowance_valores"])
    lineas = [
        f"- **Latencia API (HTTP 200):** p50 = {_ms_texto(latencia.get('p50'))}; "
        f"p95 = {_ms_texto(latencia.get('p95'))}; n = {_numero_texto(latencia.get('n'))}.",
        f"- **Tokens de generación:** total = {_numero_texto(gen.get('tokens_total'))} "
        f"(entrada = {_numero_texto(gen.get('tokens_entrada'))}, salida = {_numero_texto(gen.get('tokens_salida'))}); "
        f"promedio por caso = {_numero_texto(gen.get('promedio_por_caso'))}; llamadas = {_numero_texto(gen.get('llamadas'))}.",
        f"- **Tokens de auditoría:** total = {_numero_texto(aud.get('tokens_total'))} "
        f"(entrada = {_numero_texto(aud.get('tokens_entrada'))}, salida = {_numero_texto(aud.get('tokens_salida'))}); "
        f"promedio por caso = {_numero_texto(aud.get('promedio_por_caso'))}; llamadas = {_numero_texto(aud.get('llamadas'))}.",
        f"- **Costo:** {costo_texto}.",
        f"- **usage.opencode agregado:** list_cost = {_numero_texto(usage.get('list_cost_total'))}; "
        f"allowance = {_numero_texto(usage.get('allowance_total'))}; "
        f"tokens entrada = {_numero_texto(usage.get('tokens_entrada'))}; "
        f"tokens salida = {_numero_texto(usage.get('tokens_salida'))}; "
        f"llamadas con usage.opencode = {_numero_texto(usage.get('llamadas_con_usage_opencode'))}"
        f"{allowance_texto}.",
        f"- **Fallos de proveedor (informativo):** {_numero_texto(fallos.get('total'))} "
        f"(generación {_numero_texto(por_etapa.get('generacion'))}, "
        f"auditoría {_numero_texto(por_etapa.get('auditoria'))}).",
        f"- **Fallos de transporte:** {_numero_texto(transporte.get('total'))} "
        f"(generación {_numero_texto(transporte_etapa.get('generacion'))}, "
        f"auditoría {_numero_texto(transporte_etapa.get('auditoria'))}).",
        f"- **Fallos de formato de auditoría (no transporte):** "
        f"{_numero_texto(resumen.get('fallos_auditoria_formato'))}.",
        f"- **Llamadas:** totales = {_numero_texto(llamadas.get('totales'))}; "
        f"con usage = {_numero_texto(llamadas.get('con_usage'))}; "
        f"sin usage = {_numero_texto(llamadas.get('sin_usage'))}; "
        f"con costo = {_numero_texto(llamadas.get('con_costo'))}; "
        f"sin costo = {_numero_texto(llamadas.get('sin_costo'))}.",
        f"- **Juez:** intentos = {_numero_texto(llamadas.get('juez_intentos'))}; "
        f"reintentos = {_numero_texto(llamadas.get('juez_reintentos'))}; "
        f"fallos = {_numero_texto(llamadas.get('juez_fallos'))}.",
        f"- **Tasa de error:** {formatear_porcentaje(tasa.get('proporcion') if isinstance(tasa.get('proporcion'), (int, float)) else None)} "
        f"({_numero_texto(tasa.get('eventos'))}/{_numero_texto(tasa.get('n'))}).",
        f"- **Discrepancias deterministas de citas (objetivo 0):** "
        f"procedencia incorrecta = {_numero_texto(discrepancias.get('procedencia_incorrecta_total'))}; "
        f"citas incorrectas contra el índice = {_numero_texto(discrepancias.get('citas_incorrectas_indice_total'))}.",
    ]
    return "\n".join(lineas)


def _limites_v4(reporte: Mapping[str, Any]) -> str:
    resumen = _mapa(reporte.get("resumen"))
    llamadas = _mapa(resumen.get("llamadas"))
    costo = _mapa(resumen.get("costo"))
    perfil = reporte.get("perfil")
    lineas = [
        f"- N = {_numero_texto(resumen.get('casos'))}: con muestras pequeñas el IC 95 % de Wilson es amplio; "
        "el resultado no es concluyente.",
        "- El IC de Wilson usa z = 1,959964; un ámbito con N = 0 se informa como «—» sin inventar proporción.",
    ]
    if perfil == "limpio":
        lineas.append(
            "- Corrida limpia sobre el banco dev/regresión expuesto: es una comparación abierta, "
            "no un holdout ciego; no admite reanudación; el juez puede reintentarse hasta 2 veces "
            "solo ante salida inválida o desalineada, sin regenerar la respuesta evaluada."
        )
    else:
        lineas.append(
            "- Holdout ciego de corrida única pre-registrada: no admite sobrescritura silenciosa; "
            "el juez puede reintentarse hasta 2 veces solo ante salida inválida o desalineada, "
            "sin regenerar la respuesta evaluada; los errores cuentan en N y no como aciertos."
        )
    if reporte.get("proveedor") == "fake":
        lineas.append(
            "- Corrida con proveedor falso determinista (sin red ni claves): no mide el rendimiento real de modelos."
        )
    if costo.get("completo") is not True:
        lineas.append("- Costo incompleto: se informa como cota inferior porque hay llamadas sin costo.")
    if isinstance(llamadas.get("sin_usage"), int) and llamadas["sin_usage"] > 0:
        lineas.append("- Hay llamadas sin usage: los tokens y costos informados son parciales.")
    lineas.append(
        "- Las tablas se generan desde el JSON de resultados; los controles deterministas de procedencia y citas "
        "se informan separados del juez semántico."
    )
    return "\n".join(lineas)


def generar_markdown_v4(reporte: Mapping[str, Any]) -> str:
    """Genera el reporte Markdown v4 desde el JSON del evaluador v4."""

    if not isinstance(reporte, Mapping):
        raise ValueError("Los resultados v4 deben ser un objeto JSON")
    resumen = reporte.get("resumen")
    if not isinstance(resumen, Mapping):
        raise ValueError("El JSON v4 debe contener un objeto 'resumen'")
    perfil = reporte.get("perfil") or "holdout_v4"
    titulo = reporte.get("titulo") or (
        "Corrida limpia dev/regresión" if perfil == "limpio" else "Holdout ciego v4"
    )
    primaria = _proporcion_desde_json(resumen.get("primaria"))
    secundarias = _mapa(resumen.get("secundarias"))
    orden = list(NOMBRES_SECUNDARIAS_V4) + sorted(set(secundarias) - set(NOMBRES_SECUNDARIAS_V4))
    filas_secundarias = [
        (NOMBRES_SECUNDARIAS_V4.get(clave, clave), _proporcion_desde_json(secundarias[clave]))
        for clave in orden if clave in secundarias
    ]
    secciones = [
        f"# Evaluación RAG del SIN — {titulo}",
        "## Condiciones",
        _condiciones_v4_markdown(reporte),
        "## Resumen global (métrica primaria)",
        tabla_markdown([("Global", primaria)], columna="Ámbito"),
        "## Métricas secundarias",
        tabla_markdown(filas_secundarias, columna="Métrica secundaria"),
        "## Por grupo",
        _tabla_resumen_v4(reporte.get("por_grupo"), "Grupo"),
        "## Por categoría SIN",
        _tabla_resumen_v4(reporte.get("por_categoria"), "Categoría SIN"),
        "## Por resultado esperado",
        _tabla_resumen_v4(reporte.get("por_resultado_esperado"), "Resultado esperado"),
        "## Por habilidad",
        _tabla_resumen_v4(reporte.get("por_habilidad"), "Habilidad"),
        NOTA_REPORTE,
        "## Errores por caso",
        _tabla_errores_v4(reporte.get("errores")),
        "## Latencia, tokens y costo",
        _seccion_operativa_v4(resumen),
        "## Límites",
        _limites_v4(reporte),
    ]
    return "\n\n".join(secciones) + "\n"

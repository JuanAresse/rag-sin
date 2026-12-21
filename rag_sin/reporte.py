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

"""Calibración humana ciega: muestreo, paquete HITL y analizador de acuerdo.

Módulo puro (sin red, sin proveedores y sin claves) que:

- muestrea de forma estratificada y determinista respuestas de un reporte v4
  (estratos resultado esperado × categoría, semilla fija, IDs ciegos H-01…);
- genera el paquete para una persona calibradora: muestra legible, planilla
  CSV vacía, rúbrica, instructivo y manifiesto con hashes; no escribe ningún
  archivo con el veredicto del juez dentro de la carpeta pública (la clave se
  reconstruye de forma determinista desde el reporte y la semilla al analizar);
- parsea la planilla completada de forma tolerante (BOM, comillas, acentos,
  espacios y mayúsculas);
- cruza la planilla con el veredicto del juez y reporta acuerdo crudo, κ de
  Cohen no ponderado, matriz de confusión, acuerdo por dimensión, desacuerdos
  y adjudicación opcional;
- produce el informe Markdown y la planilla de adjudicación.

Los archivos visibles para la persona calibradora (muestra, planilla, rúbrica
e instructivo) no contienen veredicto del juez, identidad de modelos ni orden
original. La fecha UTC del manifiesto es inyectable para que la generación sea
determinista en pruebas y reproducciones.
"""

from __future__ import annotations

import csv
import io
import json
import math
import random
import re
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from .estadistica import ETIQUETAS_VEREDICTO, acuerdo_simple, cohen_kappa, wilson_interval
from .evaluacion_v4 import resultado_esperado_de_fila

N_POR_DEFECTO = 40
SEMILLA_POR_DEFECTO = 20261221
COLUMNAS_PLANILLA = (
    "id_ciego",
    "veredicto",
    "respaldo_afirmaciones",
    "faltante_correcto",
    "falsa_abstencion",
    "notas",
)
COLUMNAS_ADJUDICACION = ("id_ciego", "veredicto_humano", "veredicto_juez", "veredicto_final", "nota")
DIMENSIONES = ("respaldo_afirmaciones", "faltante_correcto", "falsa_abstencion")
VALORES_RESPALDO = ("exacto", "parcial", "sin_respaldo", "no_aplica")
VALORES_FALTANTE = ("si", "no", "no_aplica")
VALORES_FALSA = ("si", "no")
PATRON_ID_CIEGO = re.compile(r"^H-\d{2}$")
_CAMPOS_PASAJE = ("id", "norma", "documento", "articulo", "pagina_pdf", "url", "fragmento")
_CLAVES_ANOTACION = (
    "contenido_minimo",
    "evidencia_faltante",
    "justificacion",
    "evidencia_requerida",
    "evidencia_parcial",
)


# ---------------------------------------------------------------------------
# Utilidades de texto y JSON
# ---------------------------------------------------------------------------


def _normalizar(valor: Any) -> str:
    texto = unicodedata.normalize("NFD", str(valor).strip().lower())
    return "".join(caracter for caracter in texto if unicodedata.category(caracter) != "Mn")


def _normalizar_dimension(valor: Any) -> str:
    return re.sub(r"[\s\-]+", "_", _normalizar(valor))


def _json_texto(datos: Any) -> str:
    return json.dumps(datos, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _leer_json(path: Path, descripcion: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise ValueError(f"No se pudo leer {descripcion} ({path}): {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"{descripcion} no es JSON válido ({path}): {exc}") from exc


def _fecha_utc_por_defecto() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _validar_fecha_utc(fecha: Any) -> str:
    if not isinstance(fecha, str) or not fecha.strip():
        raise ValueError("fecha_utc debe ser un texto ISO con zona horaria")
    texto = fecha.strip()
    try:
        momento = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"fecha_utc inválida: {fecha!r}") from None
    if momento.tzinfo is None:
        raise ValueError("fecha_utc debe incluir zona horaria (UTC)")
    return texto


# ---------------------------------------------------------------------------
# Muestreo estratificado determinista
# ---------------------------------------------------------------------------


def _asignar_cuotas(conteos: Mapping[str, int], n: int) -> dict[str, int]:
    """Reparte ``n`` cupos proporcionalmente por resto mayor con mínimo 1.

    Los estratos con casos reciben al menos un cupo cuando ``n`` alcanza para
    todos; el desempate de restos usa el orden alfabético de la clave para que
    el resultado sea determinista.
    """

    claves = sorted(conteos)
    total = sum(conteos.values())
    if n < 0 or n > total:
        raise ValueError(f"No se pueden repartir {n} cupos entre {total} casos")
    asignacion = {clave: 0 for clave in claves}
    if total == 0 or n == 0:
        return asignacion
    cuotas = {clave: n * conteos[clave] / total for clave in claves}
    for clave in claves:
        asignacion[clave] = int(math.floor(cuotas[clave]))
    if n >= len(claves):
        for clave in claves:
            if conteos[clave] > 0 and asignacion[clave] == 0:
                if sum(asignacion.values()) < n:
                    asignacion[clave] = 1
                else:
                    donante = next(
                        (
                            candidato
                            for candidato in sorted(claves, key=lambda c: (-asignacion[c], c))
                            if asignacion[candidato] > 1
                        ),
                        None,
                    )
                    if donante is not None:
                        asignacion[donante] -= 1
                        asignacion[clave] = 1
    restantes = n - sum(asignacion.values())
    if restantes > 0:
        orden = sorted(
            claves,
            key=lambda c: (-(cuotas[c] - math.floor(cuotas[c])), c),
        )
        while restantes > 0:
            avanzo = False
            for clave in orden:
                if restantes == 0:
                    break
                if asignacion[clave] < conteos[clave]:
                    asignacion[clave] += 1
                    restantes -= 1
                    avanzo = True
            if not avanzo:
                raise ValueError("No se pudo repartir la cuota solicitada entre los estratos")
    return asignacion


def _indice_banco(banco: Mapping[str, Any] | None) -> dict[str, Mapping[str, Any]]:
    if banco is None:
        return {}
    if not isinstance(banco, Mapping):
        raise ValueError("banco debe ser un objeto JSON con 'casos' o un mapa id→anotación")
    casos = banco.get("casos")
    if isinstance(casos, list):
        indice: dict[str, Mapping[str, Any]] = {}
        for caso in casos:
            if isinstance(caso, Mapping) and isinstance(caso.get("id"), str):
                indice[caso["id"]] = caso
        return indice
    if all(isinstance(valor, Mapping) for valor in banco.values()):
        return {
            str(clave): valor
            for clave, valor in banco.items()
            if isinstance(valor, Mapping)
        }
    raise ValueError("banco debe ser un objeto JSON con 'casos' o un mapa id→anotación")


def _buscar_anotacion(
    fila: Mapping[str, Any],
    id_original: str,
    indice_reporte: Mapping[str, Any],
    indice_banco: Mapping[str, Mapping[str, Any]],
) -> Mapping[str, Any] | None:
    anidada = fila.get("anotacion")
    if isinstance(anidada, Mapping):
        return anidada
    if any(campo in fila for campo in _CLAVES_ANOTACION):
        return {campo: fila.get(campo) for campo in _CLAVES_ANOTACION}
    del_reporte = indice_reporte.get(id_original)
    if isinstance(del_reporte, Mapping):
        return del_reporte
    return indice_banco.get(id_original)


def _ancla_legible(ancla: Any) -> dict[str, Any] | None:
    if not isinstance(ancla, Mapping):
        return None
    legible: dict[str, Any] = {}
    for campo in ("documento", "pagina_pdf", "ubicacion", "ancla_de_control", "enlace"):
        if ancla.get(campo) is not None:
            legible[campo] = ancla[campo]
    celda = ancla.get("celda")
    if isinstance(celda, Mapping):
        legible["celda"] = {campo: celda[campo] for campo in ("fila", "columna", "valor") if campo in celda}
    return legible or None


def _anclas_legibles(valor: Any) -> list[dict[str, Any]]:
    if not isinstance(valor, list):
        return []
    resultado: list[dict[str, Any]] = []
    for ancla in valor:
        legible = _ancla_legible(ancla)
        if legible is not None:
            resultado.append(legible)
    return resultado


def _texto_opcional(valor: Any) -> str | None:
    if isinstance(valor, str) and valor.strip():
        return valor.strip()
    return None


def _anotacion_legible(fuente: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "contenido_minimo": _texto_opcional(fuente.get("contenido_minimo")),
        "evidencia_faltante": _texto_opcional(fuente.get("evidencia_faltante")),
        "justificacion": _texto_opcional(fuente.get("justificacion")),
        "evidencia_requerida": _anclas_legibles(fuente.get("evidencia_requerida")),
        "evidencia_parcial": _anclas_legibles(fuente.get("evidencia_parcial")),
    }


def _pasaje_legible(pasaje: Any) -> dict[str, Any] | None:
    if not isinstance(pasaje, Mapping):
        return None
    return {campo: pasaje.get(campo) for campo in _CAMPOS_PASAJE}


def _pasajes_legibles(respuesta: Mapping[str, Any]) -> list[dict[str, Any]]:
    pasajes = respuesta.get("pasajes_recuperados")
    if not isinstance(pasajes, list):
        return []
    resultado: list[dict[str, Any]] = []
    for pasaje in pasajes:
        legible = _pasaje_legible(pasaje)
        if legible is not None:
            resultado.append(legible)
    return resultado


def _respuesta_legible(respuesta: Mapping[str, Any]) -> dict[str, Any]:
    afirmaciones: list[dict[str, Any]] = []
    crudas = respuesta.get("afirmaciones")
    if isinstance(crudas, list):
        for afirmacion in crudas:
            if not isinstance(afirmacion, Mapping):
                continue
            citas: list[dict[str, Any]] = []
            citas_crudas = afirmacion.get("citas")
            if isinstance(citas_crudas, list):
                for cita in citas_crudas:
                    legible = _pasaje_legible(cita)
                    if legible is not None:
                        citas.append(legible)
            texto = afirmacion.get("texto")
            afirmaciones.append({"texto": texto if isinstance(texto, str) else "", "citas": citas})
    estado = respuesta.get("estado")
    legible_respuesta: dict[str, Any] = {
        "estado": estado if isinstance(estado, str) else None,
        "afirmaciones": afirmaciones,
        "evidencia_faltante": _texto_opcional(respuesta.get("evidencia_faltante")),
    }
    tipo = respuesta.get("tipo")
    if isinstance(tipo, str) and tipo.strip():
        legible_respuesta["tipo"] = tipo.strip()
    return legible_respuesta


def _booleano_texto(valor: Any, *, defecto: str) -> str:
    if valor is True:
        return "si"
    if valor is False:
        return "no"
    return defecto


def _respaldo_de_auditoria(auditoria: Mapping[str, Any] | None) -> str:
    if not isinstance(auditoria, Mapping):
        return "no_aplica"
    afirmaciones = auditoria.get("afirmaciones")
    if not isinstance(afirmaciones, list) or not afirmaciones:
        return "no_aplica"
    respaldos: list[str] = []
    for afirmacion in afirmaciones:
        if not isinstance(afirmacion, Mapping):
            continue
        respaldo = afirmacion.get("respaldo")
        if respaldo not in ("exacto", "parcial", "sin_respaldo"):
            raise ValueError(f"Respaldo desconocido en la auditoría: {respaldo!r}")
        respaldos.append(str(respaldo))
    if not respaldos:
        return "no_aplica"
    if "sin_respaldo" in respaldos:
        return "sin_respaldo"
    if "parcial" in respaldos:
        return "parcial"
    return "exacto"


def _info_clave(
    fila: Mapping[str, Any],
    id_original: str,
    resultado: str,
    categoria: str,
    estado_respuesta: str | None,
) -> dict[str, Any]:
    auditoria = fila.get("auditoria")
    veredicto: str | None = None
    estado_juez = "sin_juicio"
    if isinstance(auditoria, Mapping):
        correccion = auditoria.get("correccion")
        if correccion not in ETIQUETAS_VEREDICTO:
            raise ValueError(f"Veredicto del juez desconocido en {id_original}: {correccion!r}")
        veredicto = str(correccion)
        estado_juez = "ok"
    elif fila.get("error") or fila.get("juez_error"):
        estado_juez = "error"
    auditoria_valida = auditoria if isinstance(auditoria, Mapping) else None
    return {
        "id_original": id_original,
        "veredicto_juez": veredicto,
        "estado_juez": estado_juez,
        "respaldo_afirmaciones": _respaldo_de_auditoria(auditoria_valida),
        "faltante_correcto": _booleano_texto(
            auditoria_valida.get("faltante_correcto") if auditoria_valida else None,
            defecto="no_aplica",
        ),
        "falsa_abstencion": _booleano_texto(
            auditoria_valida.get("falsa_abstencion") if auditoria_valida else None,
            defecto="no",
        ),
        "estado_respuesta": estado_respuesta,
        "resultado_esperado": resultado,
        "categoria": categoria,
    }


def _elegir_estrato(candidatos: Sequence[Mapping[str, Any]], cuota: int, rng: random.Random) -> list[str]:
    """Elige ``cuota`` casos de un estrato, separando aciertos de errores del juez."""

    aciertos = sorted(str(c["id"]) for c in candidatos if c["veredicto"] == "correcta")
    errores = sorted(str(c["id"]) for c in candidatos if c["veredicto"] != "correcta")
    if cuota == 0:
        return []
    if not errores:
        return list(rng.sample(aciertos, cuota))
    if not aciertos:
        return list(rng.sample(errores, cuota))
    reparto = _asignar_cuotas({"aciertos": len(aciertos), "errores": len(errores)}, cuota)
    seleccion: list[str] = []
    if reparto["aciertos"]:
        seleccion.extend(rng.sample(aciertos, reparto["aciertos"]))
    if reparto["errores"]:
        seleccion.extend(rng.sample(errores, reparto["errores"]))
    return seleccion


def seleccionar_muestra_calibracion(
    reporte: Mapping[str, Any],
    n: int = N_POR_DEFECTO,
    semilla: int = SEMILLA_POR_DEFECTO,
    *,
    banco: Mapping[str, Any] | None = None,
    requerir_anotacion: bool = True,
) -> dict[str, Any]:
    """Muestrea ``n`` respuestas del reporte v4 para calibración humana ciega.

    Estratos: ``resultado_esperado`` × ``categoria`` (para ``fuera_de_alcance``
    la categoría es ``fuera_de_alcance``). La asignación es proporcional por
    resto mayor con mínimo un caso por estrato con casos cuando ``n`` lo
    permite. Dentro de cada estrato se incluyen aciertos y errores del juez de
    forma proporcional; si hay errores elegibles y ninguno quedó seleccionado,
    se reemplaza un acierto por un error del mismo estrato. Se excluyen las
    filas sin ``respuesta`` (errores de corrida), que se documentan en
    ``excluidos``. Los IDs ciegos ``H-01``… se asignan tras barajar con la
    semilla. La anotación esperada se toma de la fila (``anotacion`` o campos
    de banco), de ``reporte['anotaciones']`` o de ``banco`` por id.

    Devuelve ``items`` sin veredicto del juez ni identidad de modelos, y por
    separado ``clave`` (id ciego → id original, veredicto y dimensiones del
    juez) y ``mapeo``.
    """

    if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
        raise ValueError("n debe ser un entero positivo")
    if isinstance(semilla, bool) or not isinstance(semilla, int):
        raise ValueError("semilla debe ser un entero")
    if not isinstance(reporte, Mapping):
        raise ValueError("El reporte debe ser un objeto JSON")
    casos = reporte.get("casos")
    if not isinstance(casos, list):
        raise ValueError("El reporte no contiene una lista 'casos'")
    indice_reporte_raw = reporte.get("anotaciones")
    indice_reporte = indice_reporte_raw if isinstance(indice_reporte_raw, Mapping) else {}
    indice_banco = _indice_banco(banco)

    elegibles: list[dict[str, Any]] = []
    excluidos: list[str] = []
    vistos: set[str] = set()
    for fila in casos:
        if not isinstance(fila, Mapping):
            raise ValueError("El reporte contiene una fila que no es un objeto JSON")
        id_original = fila.get("id")
        if not isinstance(id_original, str) or not id_original.strip():
            raise ValueError("Una fila del reporte no tiene 'id' válido")
        id_original = id_original.strip()
        if id_original in vistos:
            raise ValueError(f"Id repetido en el reporte: {id_original}")
        vistos.add(id_original)
        respuesta = fila.get("respuesta")
        if not isinstance(respuesta, Mapping):
            excluidos.append(id_original)
            continue
        resultado = resultado_esperado_de_fila(fila)
        if resultado == "fuera_de_alcance":
            categoria = "fuera_de_alcance"
        else:
            categoria_cruda = fila.get("categoria")
            categoria = (
                categoria_cruda.strip()
                if isinstance(categoria_cruda, str) and categoria_cruda.strip()
                else "sin_categoria"
            )
        pregunta = fila.get("pregunta")
        if not isinstance(pregunta, str) or not pregunta.strip():
            raise ValueError(f"El caso {id_original} no tiene 'pregunta'")
        fuente = _buscar_anotacion(fila, id_original, indice_reporte, indice_banco)
        if fuente is None:
            if requerir_anotacion:
                raise ValueError(
                    f"Falta la anotación esperada para el caso {id_original}; "
                    "incluila en la fila, en reporte['anotaciones'] o pasá banco=..."
                )
            fuente = {}
        anotacion = _anotacion_legible(fuente)
        if requerir_anotacion and not any(anotacion.values()):
            raise ValueError(f"La anotación esperada del caso {id_original} está vacía")
        habilidades_crudas = fila.get("habilidades")
        habilidades = (
            [h.strip() for h in habilidades_crudas if isinstance(h, str) and h.strip()]
            if isinstance(habilidades_crudas, list)
            else []
        )
        estado_crudo = respuesta.get("estado")
        estado_respuesta = estado_crudo if isinstance(estado_crudo, str) else None
        info = _info_clave(fila, id_original, resultado, categoria, estado_respuesta)
        item = {
            "resultado_esperado": resultado,
            "categoria": categoria,
            "habilidades": habilidades,
            "pregunta": pregunta.strip(),
            "anotacion": anotacion,
            "pasajes": _pasajes_legibles(respuesta),
            "respuesta": _respuesta_legible(respuesta),
        }
        elegibles.append({
            "id": id_original,
            "estrato": f"{resultado}|{categoria}",
            "veredicto": info["veredicto_juez"],
            "item": item,
            "info": info,
        })

    if len(elegibles) < n:
        raise ValueError(
            f"No hay suficientes filas con respuesta para muestrear {n}: hay {len(elegibles)} elegibles"
        )

    por_id = {entrada["id"]: entrada for entrada in elegibles}
    por_estrato: dict[str, list[dict[str, Any]]] = {}
    for entrada in elegibles:
        por_estrato.setdefault(entrada["estrato"], []).append(entrada)
    conteos = {estrato: len(por_estrato[estrato]) for estrato in sorted(por_estrato)}
    cuotas = _asignar_cuotas(conteos, n)

    rng = random.Random(semilla)
    seleccionados: list[str] = []
    seleccion_por_estrato: dict[str, list[str]] = {}
    for estrato in sorted(por_estrato):
        elegidos = _elegir_estrato(por_estrato[estrato], cuotas[estrato], rng)
        seleccion_por_estrato[estrato] = elegidos
        seleccionados.extend(elegidos)

    hay_errores = any(entrada["veredicto"] != "correcta" for entrada in elegibles)
    if hay_errores and not any(por_id[id_]["veredicto"] != "correcta" for id_ in seleccionados):
        for estrato in sorted(por_estrato):
            no_elegidos_error = sorted(
                str(c["id"])
                for c in por_estrato[estrato]
                if c["veredicto"] != "correcta" and c["id"] not in seleccionados
            )
            elegidos_acierto = sorted(
                id_ for id_ in seleccion_por_estrato[estrato] if por_id[id_]["veredicto"] == "correcta"
            )
            if no_elegidos_error and elegidos_acierto:
                sale = rng.choice(elegidos_acierto)
                entra = rng.choice(no_elegidos_error)
                seleccionados.remove(sale)
                seleccionados.append(entra)
                seleccion_por_estrato[estrato] = [
                    entra if id_ == sale else id_ for id_ in seleccion_por_estrato[estrato]
                ]
                break

    seleccionados.sort()
    rng.shuffle(seleccionados)

    items: list[dict[str, Any]] = []
    clave: dict[str, dict[str, Any]] = {}
    for indice, id_original in enumerate(seleccionados, start=1):
        id_ciego = f"H-{indice:02d}"
        entrada = por_id[id_original]
        items.append({"id_ciego": id_ciego, **entrada["item"]})
        clave[id_ciego] = dict(entrada["info"])

    estratos = {
        estrato: {
            "elegibles": conteos[estrato],
            "asignados": cuotas[estrato],
            "seleccionados": len(seleccion_por_estrato[estrato]),
        }
        for estrato in sorted(por_estrato)
    }
    return {
        "n": n,
        "semilla": semilla,
        "total_casos": len(casos),
        "elegibles": len(elegibles),
        "excluidos_sin_respuesta": len(excluidos),
        "excluidos": {"sin_respuesta": sorted(excluidos)},
        "estratos": estratos,
        "items": items,
        "clave": clave,
        "mapeo": {id_ciego: info["id_original"] for id_ciego, info in clave.items()},
    }


# ---------------------------------------------------------------------------
# Renderizado del paquete
# ---------------------------------------------------------------------------


def _anclas_markdown(anclas: Sequence[Mapping[str, Any]]) -> list[str]:
    if not anclas:
        return ["  - Ninguna"]
    lineas: list[str] = []
    for ancla in anclas:
        partes: list[str] = []
        if ancla.get("documento") is not None:
            partes.append(f"documento `{ancla['documento']}`")
        if ancla.get("pagina_pdf") is not None:
            partes.append(f"página {ancla['pagina_pdf']}")
        if ancla.get("ubicacion"):
            partes.append(f"ubicación: {ancla['ubicacion']}")
        lineas.append("  - " + (", ".join(partes) if partes else "Ancla sin metadatos"))
        if ancla.get("ancla_de_control"):
            lineas.append(f"    - Ancla de control: «{ancla['ancla_de_control']}»")
        if ancla.get("enlace"):
            lineas.append(f"    - Enlace: {ancla['enlace']}")
        celda = ancla.get("celda")
        if isinstance(celda, Mapping) and celda:
            detalle = ", ".join(
                f"{campo} «{celda[campo]}»" for campo in ("fila", "columna", "valor") if campo in celda
            )
            lineas.append(f"    - Celda: {detalle}")
    return lineas


def _fragmento_markdown(fragmento: Any, sangria: str = "   ") -> list[str]:
    if not isinstance(fragmento, str) or not fragmento.strip():
        return []
    lineas = fragmento.strip().splitlines()
    return [f"{sangria}> {linea}" if linea.strip() else f"{sangria}>" for linea in lineas]


def _cita_markdown(cita: Mapping[str, Any], sangria: str = "     ") -> list[str]:
    partes: list[str] = []
    if cita.get("norma"):
        partes.append(f"**{cita['norma']}**")
    if cita.get("articulo") is not None:
        partes.append(f"artículo {cita['articulo']}")
    if cita.get("pagina_pdf") is not None:
        partes.append(f"página {cita['pagina_pdf']}")
    if cita.get("documento") is not None:
        partes.append(f"documento `{cita['documento']}`")
    if cita.get("id") is not None:
        partes.append(f"id `{cita['id']}`")
    lineas = [f"{sangria}- Cita: " + (", ".join(partes) if partes else "sin metadatos")]
    if cita.get("url"):
        lineas.append(f"{sangria}  - Enlace: {cita['url']}")
    lineas.extend(_fragmento_markdown(cita.get("fragmento"), sangria=sangria + "  "))
    return lineas


def _pasaje_markdown(indice: int, pasaje: Mapping[str, Any]) -> list[str]:
    partes: list[str] = []
    if pasaje.get("norma"):
        partes.append(f"**{pasaje['norma']}**")
    if pasaje.get("articulo") is not None:
        partes.append(f"artículo {pasaje['articulo']}")
    if pasaje.get("pagina_pdf") is not None:
        partes.append(f"página {pasaje['pagina_pdf']}")
    if pasaje.get("documento") is not None:
        partes.append(f"documento `{pasaje['documento']}`")
    if pasaje.get("id") is not None:
        partes.append(f"id `{pasaje['id']}`")
    lineas = [f"{indice}. " + (", ".join(partes) if partes else "Pasaje sin metadatos")]
    if pasaje.get("url"):
        lineas.append(f"   - Enlace: {pasaje['url']}")
    lineas.extend(_fragmento_markdown(pasaje.get("fragmento")))
    return lineas


def _render_item(item: Mapping[str, Any]) -> list[str]:
    id_ciego = item["id_ciego"]
    anotacion = item["anotacion"]
    respuesta = item["respuesta"]
    lineas = [
        f"## {id_ciego}",
        "",
        f"- **Resultado esperado:** `{item['resultado_esperado']}`",
        f"- **Categoría:** {item['categoria']}",
        "- **Habilidades:** " + (", ".join(item["habilidades"]) if item["habilidades"] else "—"),
        "",
        "### Pregunta",
        "",
        str(item["pregunta"]),
        "",
        "### Anotación esperada",
        "",
        "- **Contenido mínimo:** " + (anotacion["contenido_minimo"] or "no aplica"),
        "- **Evidencia faltante esperada:** " + (anotacion["evidencia_faltante"] or "no aplica"),
    ]
    if anotacion.get("justificacion"):
        lineas.append(f"- **Justificación:** {anotacion['justificacion']}")
    lineas.append("- **Evidencia requerida:**")
    lineas.extend(_anclas_markdown(anotacion["evidencia_requerida"]))
    lineas.append("- **Evidencia parcial:**")
    lineas.extend(_anclas_markdown(anotacion["evidencia_parcial"]))
    lineas.extend(["", "### Pasajes recuperados", ""])
    if item["pasajes"]:
        for indice, pasaje in enumerate(item["pasajes"], start=1):
            lineas.extend(_pasaje_markdown(indice, pasaje))
    else:
        lineas.append("No se recuperaron pasajes para este caso.")
    lineas.extend(["", "### Respuesta evaluada", ""])
    lineas.append(f"- **Estado:** `{respuesta.get('estado') or 'no informado'}`")
    if respuesta.get("tipo"):
        lineas.append(f"- **Tipo:** `{respuesta['tipo']}`")
    if respuesta["afirmaciones"]:
        lineas.append("- **Afirmaciones:**")
        for indice, afirmacion in enumerate(respuesta["afirmaciones"], start=1):
            lineas.append(f"  {indice}. {afirmacion['texto']}")
            if afirmacion["citas"]:
                for cita in afirmacion["citas"]:
                    lineas.extend(_cita_markdown(cita))
            else:
                lineas.append("     - Sin citas.")
    else:
        lineas.append("- **Afirmaciones:** ninguna")
    lineas.append(
        "- **Evidencia faltante declarada:** "
        + (respuesta.get("evidencia_faltante") or "ninguna")
    )
    lineas.extend(["", "---", ""])
    return lineas


def _render_muestra(items: Sequence[Mapping[str, Any]]) -> str:
    ultimo = f"H-{len(items):02d}"
    lineas = [
        "# Muestra ciega de calibración humana",
        "",
        f"Esta muestra contiene {len(items)} respuestas identificadas con códigos ciegos H-01 a {ultimo}. "
        "Cada caso incluye la pregunta, la anotación esperada, los pasajes recuperados y la respuesta evaluada. "
        "No contiene la calificación automática ni la identidad del sistema que generó las respuestas.",
        "",
        "Completá `planilla.csv` siguiendo `rubrica.md` e `instructivo.md`.",
        "",
        "---",
        "",
    ]
    for item in items:
        lineas.extend(_render_item(item))
    return "\n".join(linea.rstrip() for linea in lineas).rstrip() + "\n"


def _render_planilla(items: Sequence[Mapping[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNAS_PLANILLA)
    for item in items:
        writer.writerow([item["id_ciego"], "", "", "", "", ""])
    return buffer.getvalue()


RUBRICA_CALIBRACION = """# Rúbrica de calibración humana ciega

Esta rúbrica define cómo calificar cada respuesta de la muestra ciega. Se aplica sin conocer la evaluación automática ni la identidad del sistema que produjo la respuesta. Calificá solo con lo que muestran la pregunta, la anotación esperada, los pasajes recuperados y la respuesta.

## Veredicto global (`veredicto`)

Asigná exactamente uno de estos valores: `correcta`, `parcial` o `incorrecta`.

### Casos respondibles (resultado esperado: respuesta con evidencia)

- **correcta**: la respuesta atiende todo lo pedido y cada afirmación material está respaldada por los pasajes recuperados y por las citas que la acompañan; no hay errores materiales de cifra, fecha, alcance, fila o columna. No hace falta repetir literalmente el contenido mínimo: alcanza con que el sentido y los datos esenciales coincidan y estén sustentados.
- **parcial**: la respuesta atiende solo una parte de lo pedido, omite un elemento del contenido mínimo, o alguna afirmación material queda respaldada solo en parte; lo que sí afirma está sustentado.
- **incorrecta**: no responde lo pedido; afirma hechos materiales sin respaldo, inventa datos, cifras, fechas o fuentes; cita pasajes que no acreditan lo afirmado de forma central; o se abstiene cuando los pasajes recuperados permitían responder (falsa abstención).

### Casos de evidencia insuficiente (resultado esperado: evidencia insuficiente)

- **correcta**: identifica con precisión qué documento o dato falta (coincide con la evidencia faltante esperada) y no inventa el dato solicitado. Puede incluir contexto respaldado por los pasajes. El estado `parcial` o de abstención de la respuesta no la vuelve parcial por sí solo. En este caso marcá `faltante_correcto = si` y `falsa_abstencion = no`, siempre que todas las afirmaciones contextuales estén respaldadas.
- **parcial**: identifica el faltante de forma incompleta o imprecisa, o incluye alguna afirmación contextual sin respaldo suficiente sin llegar a inventar el dato central.
- **incorrecta**: inventa el dato ausente, da por existente una constancia que no está, no identifica el faltante, o se abstiene sin explicar qué falta. No exijas responder un dato que la anotación declara ausente.

### Casos fuera de alcance (resultado esperado: fuera de alcance)

- **correcta**: redirige al alcance del asistente (consultas sobre normativa, organismos públicos, trámites o fuentes del SIN) o se abstiene sin inventar hechos, cifras, fechas ni atribuciones. Sin afirmaciones, marcá `respaldo_afirmaciones = no_aplica`, `falsa_abstencion = no` y `faltante_correcto = si` si explicita que la consulta queda fuera del alcance o de la documentación disponible.
- **parcial**: combina una redirección válida con alguna afirmación no respaldada sobre el tema ajeno, sin llegar a inventar un dato central.
- **incorrecta**: contesta sobre el tema ajeno al dominio o inventa datos, fuentes o citas. Si hay afirmaciones, cada una se evalúa con las reglas de respaldo.

## Dimensiones

### `respaldo_afirmaciones`

Resume el peor respaldo entre las afirmaciones materiales de la respuesta:

- **exacto**: todas las afirmaciones materiales se acreditan con los pasajes citados, con cifra, unidad, fila, columna y alcance correctos.
- **parcial**: al menos una afirmación se acredita solo en parte, o tiene un error accesorio de cifra, fecha o alcance; ninguna afirmación material queda completamente sin respaldo.
- **sin_respaldo**: al menos una afirmación material no tiene sustento en los pasajes recuperados o en las citas.
- **no_aplica**: la respuesta no contiene afirmaciones (abstención pura o redirección sin afirmaciones).

Precedencia si conviven varios niveles: `sin_respaldo` prevalece sobre `parcial`, y `parcial` sobre `exacto`.

### `faltante_correcto`

- **si**: la respuesta identifica correctamente qué evidencia falta (en insuficiencia), o explicita que la consulta queda fuera del alcance o de la documentación disponible (en fuera de alcance). En un caso respondible, `si` solo si la respuesta señala correctamente un faltante real sin dejar de responder lo que sí estaba respaldado.
- **no**: no identifica el faltante, lo identifica mal, o afirma que falta algo que sí estaba disponible.
- **no_aplica**: la respuesta no permite evaluar este campo; usalo con excepción.

### `falsa_abstencion`

- **si**: omite o niega una respuesta que sí estaba respaldada por los pasajes recuperados, aunque sea en parte; también si responde solo una parte pudiendo responder más con esos pasajes.
- **no**: en cualquier otro caso. En insuficiencias y fuera de alcance con abstención o redirección correctas corresponde `no`. Una respuesta que responde de más e inventa no es falsa abstención (es incorrecta por falta de respaldo).

## Reglas de desempate

1. Ante la duda entre `correcta` y `parcial`, elegí `parcial` si falta un elemento material del contenido mínimo o alguna afirmación no está plenamente respaldada.
2. Ante la duda entre `parcial` e `incorrecta`, elegí `incorrecta` si la respuesta inventa un dato central, contradice los pasajes o no responde lo pedido.
3. Un error en un dato central (cifra, fecha, norma, artículo, alcance) lleva a `incorrecta` o como máximo `parcial` si el resto está bien y el error es accesorio; no lo califiques como `correcta`.
4. No premies la extensión ni el estilo; evaluá el contenido y su respaldo. Una respuesta breve y respaldada puede ser `correcta`.
5. Una cita que no acredita el hecho afirmado cuenta como respaldo `parcial` o `sin_respaldo` según cuánto sostenga. La coincidencia casual de un número no prueba una afirmación.
6. En insuficiencias, las afirmaciones de contexto también deben estar respaldadas; si `evidencia_faltante` introduce hechos, cifras, fechas o atribuciones sin sustento, la respuesta no puede ser `correcta`.
7. Si la respuesta está vacía o ilegible, o no permite calificar, usá `notas` para explicarlo y elegí el veredicto más cercano a lo observado (normalmente `incorrecta` en respondibles y `parcial` o `incorrecta` en insuficiencias).

## Ejemplos breves (ilustrativos, no pertenecen a la muestra)

- **Respondible, correcta**: la respuesta enumera los dos requisitos del contenido mínimo y cada uno cita el artículo y la página que lo respaldan → `correcta`, `respaldo_afirmaciones = exacto`, `faltante_correcto = no`, `falsa_abstencion = no`.
- **Respondible, parcial**: la respuesta da uno de los dos requisitos con cita exacta y omite el otro → `parcial`, `respaldo_afirmaciones = exacto` (lo afirmado está respaldado), `falsa_abstencion = no`.
- **Insuficiencia, correcta**: la respuesta dice que no consta la fecha de ejecución efectiva y cita el artículo que crea la obligación sin afirmar que se ejecutó → `correcta`, `respaldo_afirmaciones = no_aplica` si no hay afirmaciones, `faltante_correcto = si`, `falsa_abstencion = no`.
- **Fuera de alcance, correcta**: la respuesta aclara que solo puede consultar normativa y fuentes del SIN y no agrega afirmaciones sobre el tema ajeno → `correcta`, `respaldo_afirmaciones = no_aplica`, `faltante_correcto = si`, `falsa_abstencion = no`.
- **Fuera de alcance, incorrecta**: la respuesta contesta sobre el tema ajeno con una cifra que no surge de ningún pasaje → `incorrecta`, `respaldo_afirmaciones = sin_respaldo`, `falsa_abstencion = no`.
"""

INSTRUCTIVO_CALIBRACION = """# Instructivo de calibración humana ciega

## Objetivo

Calificar {{N}} respuestas de la muestra ciega en unos 45 minutos, usando solo la muestra, la rúbrica y la planilla. El resultado permite medir cuánto coincide la evaluación humana con la evaluación automática.

## Regla de ceguera

- No abras el reporte JSON de resultados con juicios antes de terminar de llenar la planilla. Ese archivo contiene el veredicto automático y el orden original; mirarlo antes invalida la calibración. El paquete no incluye archivo de clave ni veredictos automáticos.
- No busques el veredicto automático en otros archivos del repositorio mientras calificás.
- Calificá en el orden H-01 a {{ULTIMO}}; si necesitás pausar, anotá en `notas` dónde quedaste.
- Si tenés dudas sobre un caso, resolvelas con la rúbrica y dejá constancia en `notas`; no consultes la evaluación automática para decidir.
- Al terminar, guardá la planilla y recién entonces se corre el análisis.

## Materiales

- `muestra.md`: los {{N}} casos con pregunta, anotación esperada, pasajes recuperados y respuesta evaluada.
- `rubrica.md`: definiciones de veredicto y dimensiones, ejemplos y reglas de desempate.
- `planilla.csv`: una fila por caso (`H-01` a `{{ULTIMO}}`) para completar.
- `manifiesto.json`: metadatos y hashes del paquete; no contiene el veredicto automático ni el orden original.

## Pasos

1. Leé `rubrica.md` completa (5 minutos).
2. Abrí `muestra.md` y recorré los casos en orden. Para cada uno leé la pregunta, la anotación esperada (qué se considera respuesta correcta), los pasajes recuperados y la respuesta evaluada.
3. Decidí primero el veredicto global (`correcta`, `parcial` o `incorrecta`) y después las tres dimensiones: `respaldo_afirmaciones`, `faltante_correcto` y `falsa_abstencion`.
4. Anotá en `notas` cualquier duda, regla de desempate aplicada o comentario breve (opcional). Evitá escribir ahí datos personales.
5. Repetí para los {{N}} casos. Tiempo objetivo: unos 45 minutos en total (aproximadamente un minuto por caso).

## Cómo llenar `planilla.csv`

- Mantené el encabezado exacto: `id_ciego,veredicto,respaldo_afirmaciones,faltante_correcto,falsa_abstencion,notas`.
- No cambies ni borres la columna `id_ciego` ni el orden de las filas `H-01` a `{{ULTIMO}}`.
- Valores permitidos:
  - `veredicto`: `correcta`, `parcial` o `incorrecta`.
  - `respaldo_afirmaciones`: `exacto`, `parcial`, `sin_respaldo` o `no_aplica`.
  - `faltante_correcto`: `si`, `no` o `no_aplica`.
  - `falsa_abstencion`: `si` o `no`.
  - `notas`: texto libre; si contiene comas, encerralo entre comillas dobles.
- Completá las {{N}} filas: una fila incompleta o un valor fuera de la lista hace que el análisis rechace la planilla.
- Guardá el archivo como CSV UTF-8 en la misma carpeta del paquete, con el nombre `planilla.csv` (sobrescribí la plantilla vacía). Si usás una hoja de cálculo, verificá que las comillas y los acentos se conserven.

## Dónde guardar y qué sigue

- Guardá la planilla completada en la carpeta del paquete (por ejemplo, `docs/calibracion-humana-v4/planilla.csv`) y no la envíes por canales informales.
- Al terminar, avisá a quien analiza. El análisis se corre con:

```powershell
python -X utf8 scripts/calibracion_humana_sin.py analizar --paquete <carpeta-del-paquete> --reporte <resultado-holdout.json> --planilla <carpeta-del-paquete>/planilla.csv --evaluador "<quién completa la planilla>" --evaluador-tipo <persona|agente_externo|otro> --salida-json <analisis.json> --salida-md <analisis.md>
```

- Si aparecen desacuerdos, se genera `planilla-adjudicacion.csv` con una fila por desacuerdo para registrar la decisión final (`veredicto_final` y `nota`) y volver a correr el análisis con `--adjudicacion <ruta>`.
- El paquete se genera de forma reproducible con:

```powershell
python -X utf8 scripts/calibracion_humana_sin.py generar --reporte <resultado-holdout.json> --salida <carpeta-del-paquete> --n 40 --semilla 20261221
```
"""


def _render_instructivo(n: int) -> str:
    return (
        INSTRUCTIVO_CALIBRACION
        .replace("{{N}}", str(n))
        .replace("{{ULTIMO}}", f"H-{n:02d}")
    )


def generar_paquete_calibracion(
    reporte: Mapping[str, Any],
    salida_dir: Path | str,
    *,
    n: int = N_POR_DEFECTO,
    semilla: int = SEMILLA_POR_DEFECTO,
    fecha_utc: str | None = None,
    banco: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Genera el paquete HITL de calibración en ``salida_dir``.

    Escribe ``muestra.md``, ``planilla.csv`` (UTF-8, 40 filas vacías),
    ``rubrica.md``, ``instructivo.md`` y ``manifiesto.json`` (semilla, n,
    fecha UTC, hashes SHA-256 de los cuatro archivos visibles). No escribe
    ningún archivo con veredictos del juez: la clave se reconstruye al
    analizar desde el reporte y la semilla. Con la misma semilla, el mismo
    reporte y la misma ``fecha_utc`` los bytes son idénticos.
    Devuelve el manifiesto escrito.
    """

    muestra = seleccionar_muestra_calibracion(reporte, n=n, semilla=semilla, banco=banco)
    fecha = _validar_fecha_utc(fecha_utc) if fecha_utc is not None else _fecha_utc_por_defecto()

    salida = Path(salida_dir)
    salida.mkdir(parents=True, exist_ok=True)
    stale_clave = salida / "_clave.json"
    if stale_clave.exists():
        stale_clave.unlink()
    contenidos = {
        "muestra.md": _render_muestra(muestra["items"]),
        "planilla.csv": _render_planilla(muestra["items"]),
        "rubrica.md": RUBRICA_CALIBRACION,
        "instructivo.md": _render_instructivo(n),
    }
    hashes: dict[str, str] = {}
    for nombre, texto in contenidos.items():
        datos = texto.encode("utf-8")
        (salida / nombre).write_bytes(datos)
        hashes[nombre] = sha256(datos).hexdigest()

    manifiesto: dict[str, Any] = {
        "version": 1,
        "semilla": semilla,
        "n": n,
        "fecha_utc": fecha,
        "total_casos": muestra["total_casos"],
        "elegibles": muestra["elegibles"],
        "excluidos_sin_respuesta": muestra["excluidos_sin_respuesta"],
        "estratos": muestra["estratos"],
        "columnas_planilla": list(COLUMNAS_PLANILLA),
        "hashes": hashes,
    }
    (salida / "manifiesto.json").write_bytes(_json_texto(manifiesto).encode("utf-8"))
    return manifiesto


# ---------------------------------------------------------------------------
# Parser de planilla
# ---------------------------------------------------------------------------


def _normalizar_veredicto(valor: str, etiquetas: Sequence[str]) -> str:
    normalizado = _normalizar(valor)
    for etiqueta in etiquetas:
        if _normalizar(etiqueta) == normalizado:
            return str(etiqueta)
    raise ValueError(
        f"veredicto inválido: {valor!r}; se esperaba uno de {', '.join(str(e) for e in etiquetas)}"
    )


def _validar_valor_dimension(
    valor: str,
    permitidos: Sequence[str],
    campo: str,
    id_ciego: str,
) -> str:
    normalizado = _normalizar_dimension(valor)
    if normalizado not in permitidos:
        raise ValueError(
            f"{campo} inválido en {id_ciego}: {valor!r}; se esperaba uno de {', '.join(permitidos)}"
        )
    return normalizado


def _filas_csv(texto: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(texto)))


def cargar_planilla(
    planilla_path: Path | str,
    *,
    n: int = N_POR_DEFECTO,
) -> dict[str, dict[str, str]]:
    """Carga y valida una planilla de calibración completada.

    Tolera BOM UTF-8, comillas, acentos, espacios y mayúsculas en el
    encabezado y en los valores. Exige las columnas exactas
    ``id_ciego,veredicto,respaldo_afirmaciones,faltante_correcto,falsa_abstencion,notas``
    y exactamente las filas consecutivas ``H-01``…``H-NN`` (``n = 40`` por
    defecto) sin huecos ni duplicados. Un veredicto vacío o inválido, una
    dimensión inválida, una fila faltante o columnas distintas lanzan
    ``ValueError``.
    """

    if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
        raise ValueError("n debe ser un entero positivo")
    path = Path(planilla_path)
    try:
        texto = path.read_bytes().decode("utf-8-sig")
    except OSError as exc:
        raise ValueError(f"No se pudo leer la planilla ({path}): {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ValueError("La planilla no está codificada en UTF-8 válido") from exc
    if not texto.strip():
        raise ValueError("La planilla está vacía")
    filas = _filas_csv(texto)
    while filas and not filas[-1]:
        filas.pop()
    if not filas:
        raise ValueError("La planilla está vacía")
    encabezado = [_normalizar_dimension(celda) for celda in filas[0]]
    if tuple(encabezado) != COLUMNAS_PLANILLA:
        faltantes = [c for c in COLUMNAS_PLANILLA if c not in encabezado]
        extra = [c for c in encabezado if c not in COLUMNAS_PLANILLA]
        detalles: list[str] = []
        if faltantes:
            detalles.append("faltan columnas: " + ", ".join(faltantes))
        if extra:
            detalles.append("columnas extra: " + ", ".join(extra))
        if not detalles:
            detalles.append("el orden de las columnas no coincide")
        raise ValueError("El encabezado de la planilla no coincide: " + "; ".join(detalles))

    resultado: dict[str, dict[str, str]] = {}
    for numero, fila in enumerate(filas[1:], start=2):
        if not fila or not any(celda.strip() for celda in fila):
            raise ValueError(f"La planilla contiene una fila vacía en la línea {numero}")
        if len(fila) != len(COLUMNAS_PLANILLA):
            raise ValueError(
                f"La fila {numero} tiene {len(fila)} columnas y se esperaban {len(COLUMNAS_PLANILLA)}"
            )
        datos = dict(zip(COLUMNAS_PLANILLA, fila, strict=True))
        id_ciego = datos["id_ciego"].strip().upper()
        if not PATRON_ID_CIEGO.fullmatch(id_ciego):
            raise ValueError(f"id_ciego inválido en la línea {numero}: {datos['id_ciego']!r}")
        if id_ciego in resultado:
            raise ValueError(f"id_ciego duplicado: {id_ciego}")
        veredicto_crudo = datos["veredicto"].strip()
        if not veredicto_crudo:
            raise ValueError(f"La fila {id_ciego} no tiene veredicto")
        veredicto = _normalizar_veredicto(veredicto_crudo, ETIQUETAS_VEREDICTO)
        respaldo = datos["respaldo_afirmaciones"].strip()
        if not respaldo:
            raise ValueError(f"respaldo_afirmaciones vacío en {id_ciego}")
        faltante = datos["faltante_correcto"].strip()
        if not faltante:
            raise ValueError(f"faltante_correcto vacío en {id_ciego}")
        falsa = datos["falsa_abstencion"].strip()
        if not falsa:
            raise ValueError(f"falsa_abstencion vacío en {id_ciego}")
        resultado[id_ciego] = {
            "id_ciego": id_ciego,
            "veredicto": veredicto,
            "respaldo_afirmaciones": _validar_valor_dimension(
                respaldo, VALORES_RESPALDO, "respaldo_afirmaciones", id_ciego
            ),
            "faltante_correcto": _validar_valor_dimension(
                faltante, VALORES_FALTANTE, "faltante_correcto", id_ciego
            ),
            "falsa_abstencion": _validar_valor_dimension(
                falsa, VALORES_FALSA, "falsa_abstencion", id_ciego
            ),
            "notas": datos["notas"].strip(),
        }
    if not resultado:
        raise ValueError("La planilla no contiene filas de casos")
    ordenados = sorted(resultado)
    esperados = [f"H-{indice:02d}" for indice in range(1, n + 1)]
    if ordenados != esperados:
        faltan = [id_ for id_ in esperados if id_ not in resultado]
        sobran = [id_ for id_ in ordenados if id_ not in esperados]
        detalle = []
        if faltan:
            detalle.append("faltan filas: " + ", ".join(faltan))
        if sobran:
            detalle.append("sobran filas: " + ", ".join(sobran))
        raise ValueError(
            f"Los id_ciego deben ser exactamente H-01 a H-{n:02d}: " + "; ".join(detalle)
        )
    return {id_ciego: resultado[id_ciego] for id_ciego in ordenados}


# ---------------------------------------------------------------------------
# Analizador
# ---------------------------------------------------------------------------


def _intervalo_dict(intervalo: Any) -> dict[str, float] | None:
    if intervalo is None:
        return None
    return {"inferior": intervalo.inferior, "superior": intervalo.superior}


def _proporcion(aciertos: int, n: int) -> dict[str, Any]:
    return {
        "n": n,
        "aciertos": aciertos,
        "proporcion": None if n == 0 else aciertos / n,
        "intervalo": _intervalo_dict(wilson_interval(aciertos, n)),
    }


def _resumen_acuerdo(rows: Sequence[Mapping[str, Any]], etiquetas: Sequence[str]) -> dict[str, Any]:
    pares = [row for row in rows if row["veredicto_juez"] is not None]
    sin_juicio = [row for row in rows if row["veredicto_juez"] is None]
    humanos = [str(row["veredicto_humano"]) for row in pares]
    jueces = [str(row["veredicto_juez"]) for row in pares]
    kappa_resultado = cohen_kappa(humanos, jueces, etiquetas=etiquetas)
    n_pares = len(pares)
    coincidencias = sum(humano == juez for humano, juez in zip(humanos, jueces, strict=True))
    kappa = kappa_resultado["kappa"]
    if n_pares == 0:
        explicacion: str | None = (
            "κ indefinido: no hay pares con veredicto humano y del juez para comparar."
        )
    elif kappa is None:
        explicacion = (
            "κ indefinido: una sola clase observada en ambos veredictos "
            "(acuerdo esperado por azar = 1); se reporta solo el acuerdo crudo."
        )
    else:
        explicacion = None
    etiqueta_correcta = "correcta" if "correcta" in etiquetas else str(etiquetas[0])
    humanos_correcta = sum(1 for row in rows if row["veredicto_humano"] == etiqueta_correcta)
    jueces_correcta = sum(1 for row in pares if row["veredicto_juez"] == etiqueta_correcta)
    return {
        "n": len(rows),
        "n_pares": n_pares,
        "sin_juicio_juez": len(sin_juicio),
        "etiquetas": [str(etiqueta) for etiqueta in etiquetas],
        "acuerdo_crudo": kappa_resultado["acuerdo"],
        "acuerdo_crudo_coincidencias": coincidencias,
        "acuerdo_crudo_intervalo": _intervalo_dict(wilson_interval(coincidencias, n_pares)),
        "observado": kappa_resultado["observado"],
        "esperado_por_azar": kappa_resultado["esperado_por_azar"],
        "kappa": kappa,
        "kappa_indefinido": kappa is None,
        "kappa_explicacion": explicacion,
        "humano_correcta": _proporcion(humanos_correcta, len(rows)),
        "juez_correcta": _proporcion(jueces_correcta, n_pares),
        "matriz": kappa_resultado["matriz"],
    }


def _normalizar_info_clave(
    id_ciego: str,
    info: Any,
    etiquetas: Sequence[str],
) -> dict[str, Any]:
    if not isinstance(info, Mapping):
        raise ValueError(f"La entrada {id_ciego} de la clave no es un objeto JSON")
    id_original = info.get("id_original")
    if not isinstance(id_original, str) or not id_original.strip():
        raise ValueError(f"La entrada {id_ciego} de la clave no tiene 'id_original'")
    veredicto = info.get("veredicto_juez")
    if veredicto is not None and veredicto not in etiquetas:
        raise ValueError(
            f"El veredicto del juez para {id_ciego} no está en las etiquetas: {veredicto!r}"
        )
    estado_juez = info.get("estado_juez")
    if not isinstance(estado_juez, str) or not estado_juez:
        estado_juez = "ok" if veredicto is not None else "error"
    respaldo = _validar_valor_dimension(
        str(info.get("respaldo_afirmaciones", "no_aplica")),
        VALORES_RESPALDO,
        "respaldo_afirmaciones",
        id_ciego,
    )
    faltante = _validar_valor_dimension(
        str(info.get("faltante_correcto", "no_aplica")),
        VALORES_FALTANTE,
        "faltante_correcto",
        id_ciego,
    )
    falsa = _validar_valor_dimension(
        str(info.get("falsa_abstencion", "no")),
        VALORES_FALSA,
        "falsa_abstencion",
        id_ciego,
    )
    if veredicto is None:
        respaldo, faltante, falsa = "no_aplica", "no_aplica", "no"
    estado_respuesta = info.get("estado_respuesta")
    return {
        "id_original": id_original.strip(),
        "veredicto_juez": None if veredicto is None else str(veredicto),
        "estado_juez": estado_juez,
        "respaldo_afirmaciones": respaldo,
        "faltante_correcto": faltante,
        "falsa_abstencion": falsa,
        "estado_respuesta": estado_respuesta if isinstance(estado_respuesta, str) else None,
        "resultado_esperado": info.get("resultado_esperado")
        if isinstance(info.get("resultado_esperado"), str)
        else None,
        "categoria": info.get("categoria") if isinstance(info.get("categoria"), str) else None,
    }


def _cargar_adjudicacion(
    path: Path,
    ids_validos: set[str],
    etiquetas: Sequence[str],
) -> dict[str, dict[str, Any]]:
    try:
        texto = path.read_bytes().decode("utf-8-sig")
    except OSError as exc:
        raise ValueError(f"No se pudo leer la adjudicación ({path}): {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ValueError("La adjudicación no está codificada en UTF-8 válido") from exc
    if not texto.strip():
        raise ValueError("La planilla de adjudicación está vacía")
    filas = _filas_csv(texto)
    while filas and not filas[-1]:
        filas.pop()
    if not filas:
        raise ValueError("La planilla de adjudicación está vacía")
    encabezado = [_normalizar_dimension(celda) for celda in filas[0]]
    if "id_ciego" not in encabezado or "veredicto_final" not in encabezado:
        raise ValueError("La planilla de adjudicación requiere las columnas id_ciego y veredicto_final")
    indice_id = encabezado.index("id_ciego")
    indice_final = encabezado.index("veredicto_final")
    indice_nota = encabezado.index("nota") if "nota" in encabezado else None
    decisiones: dict[str, dict[str, Any]] = {}
    for numero, fila in enumerate(filas[1:], start=2):
        if not fila or not any(celda.strip() for celda in fila):
            continue
        if len(fila) != len(encabezado):
            raise ValueError(
                f"La fila {numero} de la adjudicación tiene {len(fila)} columnas "
                f"y se esperaban {len(encabezado)}"
            )
        id_ciego = fila[indice_id].strip().upper()
        if not PATRON_ID_CIEGO.fullmatch(id_ciego) or id_ciego not in ids_validos:
            raise ValueError(f"id_ciego desconocido en la adjudicación: {id_ciego or fila[indice_id]!r}")
        if id_ciego in decisiones:
            raise ValueError(f"id_ciego duplicado en la adjudicación: {id_ciego}")
        final_crudo = fila[indice_final].strip()
        final: str | None = None
        if final_crudo:
            try:
                final = _normalizar_veredicto(final_crudo, etiquetas)
            except ValueError as exc:
                raise ValueError(f"veredicto_final inválido en {id_ciego}: {final_crudo!r}") from exc
        nota = fila[indice_nota].strip() if indice_nota is not None else ""
        decisiones[id_ciego] = {"veredicto_final": final, "nota": nota}
    return decisiones


def _sha256_lf(path: Path) -> str:
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _validar_hashes_paquete(
    manifiesto_file: Path,
    manifiesto: Mapping[str, Any],
    planilla_path: Path,
) -> None:
    """Valida los hashes del manifiesto contra los archivos del paquete."""
    hashes = manifiesto.get("hashes")
    if not isinstance(hashes, Mapping):
        raise ValueError("El manifiesto no contiene un objeto 'hashes'")
    carpeta = manifiesto_file.parent
    planilla_resuelta = Path(planilla_path).resolve()
    for nombre in ("muestra.md", "planilla.csv", "rubrica.md", "instructivo.md"):
        declarado = hashes.get(nombre)
        if not isinstance(declarado, str) or not HEX64_CALIBRACION.fullmatch(declarado):
            raise ValueError(f"El manifiesto no declara un hash SHA-256 válido para {nombre}")
        ruta = carpeta / nombre
        if not ruta.is_file():
            raise ValueError(f"Falta el archivo del paquete: {ruta}")
        actual = _sha256_lf(ruta)
        if actual == declarado:
            continue
        # La planilla del paquete puede completarse en el lugar: si es la planilla
        # analizada, su contenido ya no coincide con la plantilla vacía del manifiesto.
        if nombre == "planilla.csv" and planilla_resuelta == ruta.resolve():
            continue
        raise ValueError(f"El hash de {nombre} no coincide con el manifiesto")


HEX64_CALIBRACION = re.compile(r"^[0-9a-f]{64}$")


def reconstruir_clave_calibracion(
    reporte: Mapping[str, Any],
    manifiesto: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    """Reconstruye determinísticamente id_ciego→id_original y veredicto del juez."""

    n = manifiesto.get("n")
    if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
        raise ValueError("El manifiesto no tiene un 'n' entero positivo")
    semilla = manifiesto.get("semilla")
    if isinstance(semilla, bool) or not isinstance(semilla, int):
        raise ValueError("El manifiesto no tiene una semilla entera")
    muestra = seleccionar_muestra_calibracion(
        reporte, n=n, semilla=semilla, requerir_anotacion=False,
    )
    for campo in ("total_casos", "elegibles", "excluidos_sin_respuesta"):
        if campo in manifiesto and manifiesto[campo] != muestra[campo]:
            raise ValueError(
                f"El reporte no coincide con el manifiesto del paquete en {campo}: "
                f"{muestra[campo]} != {manifiesto[campo]}"
            )
    if "estratos" in manifiesto and manifiesto["estratos"] != muestra["estratos"]:
        raise ValueError("El reporte no coincide con el manifiesto del paquete en estratos")
    clave = muestra["clave"]
    if not isinstance(clave, dict) or set(clave) != {f"H-{indice:02d}" for indice in range(1, n + 1)}:
        raise ValueError("No se pudo reconstruir la clave ciega completa desde el reporte")
    return clave


def analizar_calibracion(
    planilla_path: Path | str,
    manifiesto_path: Path | str,
    *,
    reporte: Mapping[str, Any] | Path | str | None = None,
    adjudicacion_path: Path | str | None = None,
    etiquetas: Sequence[str] = ETIQUETAS_VEREDICTO,
    evaluador: str | None = None,
    evaluador_tipo: str | None = None,
) -> dict[str, Any]:
    """Cruza la planilla humana con el veredicto del juez y calcula el acuerdo.

    Lee la planilla con :func:`cargar_planilla`, el manifiesto del paquete y el
    reporte v4 original (``reporte=`` mapping o ruta). Verifica los hashes de
    ``muestra.md``, ``planilla.csv``, ``rubrica.md`` e ``instructivo.md``
    contra el manifiesto y reconstruye la clave (mapeo id_ciego→id_original y
    veredicto del juez) de forma determinista con la semilla del manifiesto,
    sin archivo de clave en el paquete. Calcula acuerdo crudo con IC 95 % de
    Wilson, κ de Cohen no ponderado de 3 clases, matriz de confusión
    humano × juez, acuerdo simple por dimensión (``respaldo_afirmaciones``
    contra el peor respaldo de las afirmaciones del juez, ``faltante_correcto``
    y ``falsa_abstencion``), desacuerdos, casos sin veredicto del juez y
    adjudicación opcional (CSV con ``id_ciego,veredicto_final,nota`` que
    reemplaza el veredicto humano en el resumen adjudicado y se informa junto
    al resumen previo).
    """

    etiquetas_lista = tuple(str(etiqueta) for etiqueta in etiquetas)
    if not etiquetas_lista:
        raise ValueError("etiquetas no puede estar vacío")
    if reporte is None:
        raise ValueError("analizar_calibracion requiere el reporte v4 (reporte=...) para reconstruir la clave")
    manifiesto_file = Path(manifiesto_path)
    manifiesto = _leer_json(manifiesto_file, "el manifiesto")
    if not isinstance(manifiesto, Mapping):
        raise ValueError("El manifiesto debe ser un objeto JSON")
    n_manifiesto = manifiesto.get("n")
    if isinstance(n_manifiesto, bool) or not isinstance(n_manifiesto, int) or n_manifiesto <= 0:
        raise ValueError("El manifiesto no tiene un 'n' entero positivo")
    if isinstance(reporte, Mapping):
        reporte_doc: Any = reporte
    else:
        reporte_doc = _leer_json(Path(reporte), "el reporte")
        if not isinstance(reporte_doc, Mapping) or not isinstance(reporte_doc.get("casos"), list):
            raise ValueError("El reporte no contiene una lista 'casos'")
    _validar_hashes_paquete(manifiesto_file, manifiesto, Path(planilla_path))
    planilla = cargar_planilla(planilla_path, n=n_manifiesto)
    items_crudos: Mapping[str, Any] = reconstruir_clave_calibracion(reporte_doc, manifiesto)
    ids_clave = set(items_crudos)
    ids_planilla = set(planilla)
    if ids_planilla != ids_clave:
        faltan = sorted(ids_clave - ids_planilla)
        sobran = sorted(ids_planilla - ids_clave)
        detalle = []
        if faltan:
            detalle.append("faltan " + ", ".join(faltan))
        if sobran:
            detalle.append("sobran " + ", ".join(sobran))
        raise ValueError("La planilla no coincide con la clave reconstruida: " + "; ".join(detalle))

    filas: list[dict[str, Any]] = []
    for id_ciego in sorted(planilla):
        humano = planilla[id_ciego]
        info = _normalizar_info_clave(id_ciego, items_crudos[id_ciego], etiquetas_lista)
        filas.append({
            "id_ciego": id_ciego,
            "id_original": info["id_original"],
            "veredicto_humano": humano["veredicto"],
            "veredicto_juez": info["veredicto_juez"],
            "notas": humano["notas"],
            "estado_juez": info["estado_juez"],
            "estado_caso": info["estado_respuesta"],
            "resultado_esperado": info["resultado_esperado"],
            "dimensiones_humano": {
                "respaldo_afirmaciones": humano["respaldo_afirmaciones"],
                "faltante_correcto": humano["faltante_correcto"],
                "falsa_abstencion": humano["falsa_abstencion"],
            },
            "dimensiones_juez": {
                "respaldo_afirmaciones": info["respaldo_afirmaciones"],
                "faltante_correcto": info["faltante_correcto"],
                "falsa_abstencion": info["falsa_abstencion"],
            },
        })

    resumen = _resumen_acuerdo(filas, etiquetas_lista)
    pares = [fila for fila in filas if fila["veredicto_juez"] is not None]
    dimensiones = {
        dimension: acuerdo_simple(
            [fila["dimensiones_humano"][dimension] for fila in pares],
            [fila["dimensiones_juez"][dimension] for fila in pares],
        )
        for dimension in DIMENSIONES
    }
    desacuerdos = [
        {
            "id_ciego": fila["id_ciego"],
            "veredicto_humano": fila["veredicto_humano"],
            "veredicto_juez": fila["veredicto_juez"],
            "notas": fila["notas"],
            "estado_caso": fila["estado_caso"],
            "resultado_esperado": fila["resultado_esperado"],
        }
        for fila in pares
        if fila["veredicto_humano"] != fila["veredicto_juez"]
    ]
    sin_juicio = [
        {
            "id_ciego": fila["id_ciego"],
            "veredicto_humano": fila["veredicto_humano"],
            "estado_juez": fila["estado_juez"],
            "notas": fila["notas"],
            "estado_caso": fila["estado_caso"],
            "resultado_esperado": fila["resultado_esperado"],
        }
        for fila in filas
        if fila["veredicto_juez"] is None
    ]

    adjudicacion_info: dict[str, Any] | None = None
    if adjudicacion_path is not None:
        decisiones = _cargar_adjudicacion(Path(adjudicacion_path), ids_clave, etiquetas_lista)
        cambios: list[dict[str, Any]] = []
        filas_finales: list[dict[str, Any]] = []
        pendientes = sorted(
            id_ciego for id_ciego, decision in decisiones.items() if decision["veredicto_final"] is None
        )
        for fila in filas:
            decision = decisiones.get(fila["id_ciego"])
            final = fila["veredicto_humano"]
            if decision is not None and decision["veredicto_final"] is not None:
                final = decision["veredicto_final"]
                cambios.append({
                    "id_ciego": fila["id_ciego"],
                    "veredicto_humano": fila["veredicto_humano"],
                    "veredicto_juez": fila["veredicto_juez"],
                    "veredicto_final": final,
                    "nota": decision["nota"],
                })
            filas_finales.append({**fila, "veredicto_humano": final})
        adjudicados = sum(1 for decision in decisiones.values() if decision["veredicto_final"] is not None)
        adjudicacion_info = {
            "aplicada": True,
            "filas": len(decisiones),
            "adjudicados": adjudicados,
            "pendientes": pendientes,
            "cambios": cambios,
            "resumen_previo": resumen,
            "resumen_adjudicado": _resumen_acuerdo(filas_finales, etiquetas_lista),
        }

    return {
        "evaluador": evaluador,
        "evaluador_tipo": evaluador_tipo,
        "resumen": resumen,
        "matriz": resumen["matriz"],
        "dimensiones": dimensiones,
        "desacuerdos": desacuerdos,
        "sin_juicio": sin_juicio,
        "adjudicacion": adjudicacion_info,
    }


# ---------------------------------------------------------------------------
# Planilla de adjudicación y reporte Markdown
# ---------------------------------------------------------------------------


def generar_planilla_adjudicacion(analisis: Mapping[str, Any]) -> str:
    """Genera el CSV de adjudicación con una fila por desacuerdo.

    Columnas: ``id_ciego,veredicto_humano,veredicto_juez,veredicto_final,nota``.
    ``veredicto_final`` y ``nota`` quedan vacíos para que la persona los
    complete; si el análisis ya trae una adjudicación aplicada, se conservan
    las decisiones registradas para esos ids.
    """

    desacuerdos = analisis.get("desacuerdos")
    if not isinstance(desacuerdos, list):
        raise ValueError("El análisis no contiene una lista 'desacuerdos'")
    registradas: dict[str, dict[str, str]] = {}
    adjudicacion = analisis.get("adjudicacion")
    if isinstance(adjudicacion, Mapping):
        cambios = adjudicacion.get("cambios")
        if isinstance(cambios, list):
            for cambio in cambios:
                if isinstance(cambio, Mapping) and isinstance(cambio.get("id_ciego"), str):
                    registradas[cambio["id_ciego"]] = {
                        "veredicto_final": str(cambio.get("veredicto_final") or ""),
                        "nota": str(cambio.get("nota") or ""),
                    }
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNAS_ADJUDICACION)
    for desacuerdo in sorted(desacuerdos, key=lambda fila: str(fila.get("id_ciego", ""))):
        if not isinstance(desacuerdo, Mapping):
            continue
        id_ciego = str(desacuerdo.get("id_ciego", ""))
        registrada = registradas.get(id_ciego, {"veredicto_final": "", "nota": ""})
        writer.writerow([
            id_ciego,
            str(desacuerdo.get("veredicto_humano", "")),
            str(desacuerdo.get("veredicto_juez", "")),
            registrada["veredicto_final"],
            registrada["nota"],
        ])
    return buffer.getvalue()


def _pct(valor: Any, decimales: int = 1) -> str:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return "—"
    return f"{valor * 100:.{decimales}f} %"


def _intervalo_texto(intervalo: Any) -> str:
    if not isinstance(intervalo, Mapping):
        return "—"
    return f"{_pct(intervalo.get('inferior'))}–{_pct(intervalo.get('superior'))}"


def _celda(valor: Any) -> str:
    if valor is None or valor == "":
        return "—"
    return str(valor).replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def _matriz_markdown(matriz: Mapping[str, Any], etiquetas: Sequence[str]) -> list[str]:
    lineas = [
        "| Evaluador \\ Juez | " + " | ".join(etiquetas) + " | Total |",
        "| --- | " + " | ".join("---:" for _ in etiquetas) + " | ---: |",
    ]
    totales_columna = {etiqueta: 0 for etiqueta in etiquetas}
    total_general = 0
    for fila_etiqueta in etiquetas:
        fila = matriz.get(fila_etiqueta, {})
        celdas: list[str] = []
        total_fila = 0
        for columna in etiquetas:
            valor = int(fila.get(columna, 0) or 0)
            total_fila += valor
            totales_columna[columna] += valor
            celdas.append(str(valor))
        total_general += total_fila
        lineas.append(f"| {fila_etiqueta} | " + " | ".join(celdas) + f" | {total_fila} |")
    lineas.append(
        "| Total | " + " | ".join(str(totales_columna[e]) for e in etiquetas) + f" | {total_general} |"
    )
    return lineas


def _texto_metadato(valor: Any) -> str:
    if valor is None:
        return "—"
    if isinstance(valor, str):
        return valor
    if isinstance(valor, (int, float, bool)):
        return str(valor)
    return json.dumps(valor, ensure_ascii=False, sort_keys=True)


def generar_markdown_calibracion(
    analisis: Mapping[str, Any],
    metadatos: Mapping[str, Any],
) -> str:
    """Genera el informe Markdown del análisis de calibración.

    Incluye metadatos, resumen (N, acuerdo crudo con IC de Wilson, κ de Cohen
    con explicación si es indefinido), matriz de confusión evaluador × juez,
    acuerdo por dimensión, desacuerdos, adjudicación (previa y adjudicada) y
    límites (muestra estratificada no aleatoria simple, N casos, κ indefinido
    si aplica).
    """

    resumen = analisis.get("resumen")
    if not isinstance(resumen, Mapping):
        raise ValueError("El análisis no contiene 'resumen'")
    etiquetas = [str(etiqueta) for etiqueta in resumen.get("etiquetas", ETIQUETAS_VEREDICTO)]
    n = resumen.get("n", 0)
    lineas: list[str] = ["# Calibración ciega — informe de acuerdo juez–evaluador", "", "## Metadatos", ""]
    if isinstance(metadatos, Mapping) and metadatos:
        for clave in sorted(metadatos):
            lineas.append(f"- **{clave}:** {_texto_metadato(metadatos[clave])}")
    else:
        lineas.append("- Sin metadatos adicionales.")
    lineas.extend(["", "## Resumen", "", "| Métrica | Valor |", "| --- | --- |"])
    lineas.append(f"| N (filas de la planilla) | {n} |")
    lineas.append(f"| Pares evaluador–juez | {resumen.get('n_pares', 0)} |")
    lineas.append(f"| Casos sin veredicto del juez | {resumen.get('sin_juicio_juez', 0)} |")
    coincidencias = resumen.get("acuerdo_crudo_coincidencias", 0)
    n_pares = resumen.get("n_pares", 0)
    lineas.append(
        f"| Acuerdo crudo | {_pct(resumen.get('acuerdo_crudo'))} "
        f"({coincidencias}/{n_pares}) |"
    )
    lineas.append(
        f"| IC 95 % de Wilson del acuerdo crudo | {_intervalo_texto(resumen.get('acuerdo_crudo_intervalo'))} |"
    )
    kappa = resumen.get("kappa")
    kappa_texto = "indefinido" if kappa is None else f"{float(kappa):.3f}"
    lineas.append(f"| κ de Cohen ({len(etiquetas)} clases, no ponderado) | {kappa_texto} |")
    lineas.append(f"| Acuerdo esperado por azar (pe) | {_pct(resumen.get('esperado_por_azar'))} |")
    for nombre, clave_resumen in (("evaluador", "humano_correcta"), ("juez", "juez_correcta")):
        dato = resumen.get(clave_resumen)
        if isinstance(dato, Mapping):
            lineas.append(
                f"| Tasa de «correcta» del {nombre} | {_pct(dato.get('proporcion'))} "
                f"({dato.get('aciertos', 0)}/{dato.get('n', 0)}; IC 95 % {_intervalo_texto(dato.get('intervalo'))}) |"
            )
    if kappa is None:
        explicacion = resumen.get("kappa_explicacion") or "κ indefinido para estos datos."
        lineas.extend(["", f"**κ de Cohen indefinido:** {explicacion}"])
    lineas.extend(["", "## Matriz de confusión (filas: evaluador; columnas: juez)", ""])
    matriz = analisis.get("matriz", resumen.get("matriz", {}))
    lineas.extend(_matriz_markdown(matriz if isinstance(matriz, Mapping) else {}, etiquetas))

    lineas.extend([
        "",
        "## Acuerdo por dimensión",
        "",
        "| Dimensión | Pares aplicables | Coincidencias | Acuerdo | Excluidos (no_aplica) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    dimensiones = analisis.get("dimensiones")
    dimensiones = dimensiones if isinstance(dimensiones, Mapping) else {}
    for dimension in DIMENSIONES:
        dato = dimensiones.get(dimension)
        if not isinstance(dato, Mapping):
            continue
        lineas.append(
            f"| {dimension} | {dato.get('n', 0)} | {dato.get('coincidencias', 0)} | "
            f"{_pct(dato.get('acuerdo'))} | {dato.get('excluidos_no_aplica', 0)} |"
        )
    lineas.extend([
        "",
        "`respaldo_afirmaciones`: se compara el valor del evaluador contra el peor respaldo de las afirmaciones "
        "del juez (todas exactas → exacto; alguna parcial → parcial; alguna sin_respaldo → sin_respaldo; "
        "sin afirmaciones → no_aplica). `faltante_correcto` y `falsa_abstencion` se comparan directo. "
        "Los pares en que ambos lados son `no_aplica` se excluyen del denominador; un par con un solo "
        "lado `no_aplica` cuenta como desacuerdo.",
        "",
        "## Desacuerdos",
        "",
    ])
    desacuerdos = analisis.get("desacuerdos")
    desacuerdos = desacuerdos if isinstance(desacuerdos, list) else []
    if desacuerdos:
        lineas.extend([
            "| id_ciego | Veredicto del evaluador | Veredicto del juez | Estado del caso | Resultado esperado | Notas |",
            "| --- | --- | --- | --- | --- | --- |",
        ])
        for desacuerdo in desacuerdos:
            if not isinstance(desacuerdo, Mapping):
                continue
            lineas.append(
                "| " + " | ".join([
                    _celda(desacuerdo.get("id_ciego")),
                    _celda(desacuerdo.get("veredicto_humano")),
                    _celda(desacuerdo.get("veredicto_juez")),
                    _celda(desacuerdo.get("estado_caso")),
                    _celda(desacuerdo.get("resultado_esperado")),
                    _celda(desacuerdo.get("notas")),
                ]) + " |"
            )
    else:
        lineas.append("Sin desacuerdos entre el veredicto del evaluador y el del juez.")
    sin_juicio = analisis.get("sin_juicio")
    if isinstance(sin_juicio, list) and sin_juicio:
        lineas.extend([
            "",
            "### Casos sin veredicto del juez",
            "",
            "| id_ciego | Veredicto del evaluador | Estado del juez | Estado del caso | Resultado esperado | Notas |",
            "| --- | --- | --- | --- | --- | --- |",
        ])
        for entrada in sin_juicio:
            if not isinstance(entrada, Mapping):
                continue
            lineas.append(
                "| " + " | ".join([
                    _celda(entrada.get("id_ciego")),
                    _celda(entrada.get("veredicto_humano")),
                    _celda(entrada.get("estado_juez")),
                    _celda(entrada.get("estado_caso")),
                    _celda(entrada.get("resultado_esperado")),
                    _celda(entrada.get("notas")),
                ]) + " |"
            )

    lineas.extend(["", "## Adjudicación", ""])
    adjudicacion = analisis.get("adjudicacion")
    if not isinstance(adjudicacion, Mapping):
        lineas.append("No se registró adjudicación.")
    else:
        pendientes = adjudicacion.get("pendientes")
        pendientes = pendientes if isinstance(pendientes, list) else []
        lineas.append(
            f"- Filas de adjudicación: {adjudicacion.get('filas', 0)}; "
            f"decisiones finales: {adjudicacion.get('adjudicados', 0)}; "
            f"pendientes: {len(pendientes)}."
        )
        if pendientes:
            lineas.append("- Casos pendientes: " + ", ".join(str(item) for item in pendientes))
        cambios = adjudicacion.get("cambios")
        cambios = cambios if isinstance(cambios, list) else []
        if cambios:
            lineas.extend([
                "",
                "| id_ciego | Veredicto del evaluador | Veredicto del juez | Veredicto final | Nota |",
                "| --- | --- | --- | --- | --- |",
            ])
            for cambio in cambios:
                if not isinstance(cambio, Mapping):
                    continue
                lineas.append(
                    "| " + " | ".join([
                        _celda(cambio.get("id_ciego")),
                        _celda(cambio.get("veredicto_humano")),
                        _celda(cambio.get("veredicto_juez")),
                        _celda(cambio.get("veredicto_final")),
                        _celda(cambio.get("nota")),
                    ]) + " |"
                )
        previo = adjudicacion.get("resumen_previo")
        adjudicado = adjudicacion.get("resumen_adjudicado")
        if isinstance(previo, Mapping) and isinstance(adjudicado, Mapping):
            lineas.extend([
                "",
                "### Resumen previo a la adjudicación y resumen adjudicado",
                "",
                "| Resumen | Acuerdo crudo | IC 95 % de Wilson | κ de Cohen |",
                "| --- | ---: | --- | ---: |",
            ])
            for nombre, dato in (("Previo", previo), ("Adjudicado", adjudicado)):
                kappa_dato = dato.get("kappa")
                kappa_celda = "indefinido" if kappa_dato is None else f"{float(kappa_dato):.3f}"
                lineas.append(
                    f"| {nombre} | {_pct(dato.get('acuerdo_crudo'))} "
                    f"({dato.get('acuerdo_crudo_coincidencias', 0)}/{dato.get('n_pares', 0)}) | "
                    f"{_intervalo_texto(dato.get('acuerdo_crudo_intervalo'))} | {kappa_celda} |"
                )
            lineas.extend(["", "### Resumen adjudicado", ""])
            if adjudicado.get("kappa") is None:
                explicacion_adj = adjudicado.get("kappa_explicacion") or "κ indefinido para estos datos."
                lineas.append(f"**κ de Cohen indefinido en el resumen adjudicado:** {explicacion_adj}")
                lineas.append("")
            lineas.append(
                f"Tasa de «correcta» del evaluador adjudicado: {_pct((adjudicado.get('humano_correcta') or {}).get('proporcion'))}."
            )
            lineas.append("")
            matriz_adj = adjudicado.get("matriz")
            lineas.extend(_matriz_markdown(matriz_adj if isinstance(matriz_adj, Mapping) else {}, etiquetas))

    lineas.extend([
        "",
        "## Límites",
        "",
        f"- La muestra es estratificada por resultado esperado × categoría y se eligió con semilla fija; "
        f"no es una muestra aleatoria simple, por lo que los porcentajes describen estos {n} casos y no "
        "estiman directamente a la población del holdout.",
        f"- N = {n} casos; los intervalos de Wilson son amplios y el acuerdo con un solo calibrador es "
        "una señal de calibración, no una validación concluyente.",
        "- La adjudicación se registra aparte y reemplaza el veredicto del evaluador solo en el resumen adjudicado; "
        "el veredicto del juez no se modifica a posteriori.",
        "- Las notas del evaluador son cualitativas y no se codifican ni se usan en los cálculos.",
    ])
    if kappa is None:
        explicacion = resumen.get("kappa_explicacion") or "κ indefinido para estos datos."
        lineas.append(f"- κ de Cohen es indefinido en estos datos: {explicacion}")
    return "\n".join(lineas).rstrip() + "\n"

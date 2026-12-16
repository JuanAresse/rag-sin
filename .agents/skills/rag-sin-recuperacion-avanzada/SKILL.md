---
name: rag-sin-recuperacion-avanzada
description: Aplica los requisitos del RAG de Santa Fe al diseñar, ejecutar o evaluar la ingesta del SIN, la extracción de texto y tablas, la indexación, la búsqueda, las citas y la cobertura.
---

# Recuperación avanzada del SIN de Santa Fe

El portafolio debe demostrar un sistema RAG de punta a punta con un corpus acotado del Sistema de Información de Normativa (SIN) de Santa Fe. Priorizá documentos y adjuntos que sustenten casos de búsqueda, citas, relaciones normativas o abstención que el banco todavía deba demostrar. Consultá el [inventario](../../../docs/inventario-sin.md), el [censo](../../../docs/censo-sin.md) y el [glosario](../../../GLOSSARY.md) antes de diseñar o cambiar funciones del corpus.

Antes de extraer o indexar una tanda, aplicá el [contrato de ingesta y procedencia](../../../docs/diseno-rag-sin.md#ingesta-y-procedencia). Extraé con DeepSeek Flash desde la primera pasada, reservá Tesseract para el cotejo y validá las cifras contra el PDF original antes de indexarlas.

## Requisitos de diseño

- **Inventario reconciliado.** Uní las fichas por ID del SIN y conservá las rutas de descubrimiento. Tratá los conteos de filtros como resultados de consulta con solapamiento. Una ficha sin acceso al texto sigue siendo inventariable y consultable por sus metadatos.
- **Segmentación a varias escalas.** Usá límites semánticos o contextuales para recuperar evidencia en pasajes, artículos, anexos y grupos relacionados. Vinculá cada unidad con su original, artículo o página y revisión observable. Usá la estructura oficial como procedencia y como control de evaluación cuando sea la única señal de un segmentador.
- **Búsqueda profunda y ranking en varias etapas.** Combiná búsquedas léxica, densa y estructurada, con fusión, reranking y selección de evidencia complementaria. Para consultas complejas, descomponé la pregunta, recorré relaciones sustentadas y dirigí búsquedas adicionales al faltante. Controlá llamadas, tiempo y tokens, y conservá los filtros de cada rama durante la expansión.
- **Evidencia jurídica rastreable.** Separá fechas de sanción, publicación, entrada en vigor y observación del portal. Representá los vínculos entre normas con el acto que los respalda. Para consultas a una fecha, comprobá el respaldo de cada afirmación y citá norma y pasaje o artículo. Cuando la evidencia no permita confirmar el alcance, una modificación o la vigencia, identificá el faltante en la abstención o respuesta parcial.
- **Operación verificable.** Reanudá el procesamiento con puntos de control, publicá las revisiones del índice de forma verificable e instrumentá cada etapa para localizar fallos y medir rendimiento.

## Cómo evaluar y elegir métodos

Compará el flujo avanzado con controles simples sobre el mismo inventario, consultas anotadas y presupuesto de evidencia. Medí por separado cuánto aportan la descomposición, el reranking, la expansión y el recorrido de relaciones. Incluí búsquedas por número y organismo, paráfrasis, referencias entre normas, cambios de un artículo a través del tiempo y fichas con evidencia incompleta.

Reportá cobertura de fichas y adjuntos por separado, respaldo de afirmaciones y citas, errores temporales, latencia p95 y costo. Reservá casos para la evaluación final y conservá evidencia reproducible de reanudación, reconciliación e indexación.

# Generación de respuestas con DeepSeek Flash

La aplicación usa DeepSeek Flash sin modo razonamiento para extraer texto y tablas de los PDF y para redactar respuestas a partir de los pasajes recuperados. La extracción exige salida JSON con transcripción y tablas HTML; la generación exige un objeto con estado, afirmaciones y evidencia faltante. El servidor valida que cada identificador citado pertenezca a los pasajes enviados y reemplaza la cita con el registro físico del índice antes de responder. Si el formato es inválido o aparece una referencia desconocida, devuelve una abstención.

El modelo se define en un único lugar (`rag_sin/providers.py`). Las consignas versionadas viven en `rag_sin/prompts/`; modificar el prompt de extracción cambia la huella de caché e invalida reutilizaciones anteriores.

## Alternativa considerada

La primera propuesta usaba la Responses API de OpenAI para generación. Se abandonó porque el flujo ya usaba DeepSeek Flash para extracción y tablas, y unificar el proveedor simplifica credenciales, costos y evaluación. El proyecto no requiere un segundo proveedor para demostrar el comportamiento.

## Consecuencias

- Generar respuestas requiere `DEEPSEEK_API_KEY` en el servidor; el inventario y las consultas fuera de alcance no llaman al modelo.
- La clave se inyecta por variable de entorno, nunca se versiona y conviene limitarla con saldo bajo y alertas de consumo.
- Las métricas de evaluación registran latencia, tokens, costo y errores del proveedor. El juez de la evaluación también es DeepSeek Flash; los controles deterministas de citas y procedencia se informan por separado.
- Un cambio de extractor requiere una nueva versión de caché y una decisión explícita, según el contrato de ingesta.

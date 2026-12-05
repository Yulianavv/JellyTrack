# Análisis de observabilidad de JellyTrack

Este documento resume las evidencias reales obtenidas del stack local (Docker Compose + SigNoz v0.153.0) y explica qué demuestra cada captura. Todas las capturas están en [docs/screenshots/](screenshots/) en formato PNG de 1920 × 1080.

## Cómo se obtuvieron las evidencias

- **Tráfico**: se ejecutó `scripts/generate_traffic.py` (varias rondas de los 4 escenarios) justo antes de cada sesión de capturas. Última tanda: todas las solicitudes devolvieron el código esperado (`200`, `409`, `500`, `200` con ≥ 3 s).
- **SigNoz**: la sesión autenticada se hizo manualmente en un perfil de Chrome guardado **fuera del repositorio**. No se guardan credenciales, cookies ni tokens en el código ni en `docs/`.
- **Capturas web (01–09, 12, 13)**: Playwright con Chrome, ventana 1920 × 1080, intervalo de SigNoz "Last 30 minutes", datos reales.
- **Capturas de terminal (10, 11)**: se ejecutaron los comandos reales y su salida de texto se renderizó en una página HTML oscura para fotografiarla. Son salida real, pero no una captura de la ventana de PowerShell ni de Docker Desktop.
- **Verificación cruzada**: los `trace_id` de las capturas 06 y 07 se consultaron directamente en ClickHouse. Ambos contienen 17 spans de `order-service` e `inventory-service`.

## Evidencias

| # | Archivo | Qué muestra |
|---|---------|-------------|
| 01 | [01-services.png](screenshots/01-services.png) | `order-service` e `inventory-service` registrados, con P99, tasa de error y operaciones por segundo. |
| 02 | [02-logs-info.png](screenshots/02-logs-info.png) | Logs `INFO` de operaciones exitosas ("Order confirmed successfully.", "Inventory availability confirmed…"). |
| 03 | [03-logs-warning.png](screenshots/03-logs-warning.png) | Logs `WARN`: "Insufficient stock detected…", "Order rejected due to insufficient inventory stock." y "Applying artificial latency…". |
| 04 | [04-logs-error.png](screenshots/04-logs-error.png) | Logs `ERROR`: "Simulated internal error triggered…" y "Order failed due to simulated internal error…". |
| 05 | [05-structured-logs.png](screenshots/05-structured-logs.png) | Detalle de un log con `operation`, `order_id`, `product_id`, `quantity`, `status`, `duration_ms`, `trace_id` y `span_id`. |
| 06 | [06-distributed-traces.png](screenshots/06-distributed-traces.png) | Traza `POST /orders` de 124 ms con 17 spans que cruza ambos servicios. |
| 07 | [07-latency.png](screenshots/07-latency.png) | Traza con `inventory.check_availability` de 3.00 s y total de 3.06 s. |
| 08 | [08-metrics.png](screenshots/08-metrics.png) | Metrics Explorer filtrado por `jellytrack`: solicitudes, errores y latencia. |
| 08b | [08b-service-metrics-order.png](screenshots/08b-service-metrics-order.png) | Panel de `order-service`: latencia p50/p90/p99, tasa de operaciones, Apdex y operaciones clave. |
| 09 | [09-swagger.png](screenshots/09-swagger.png) | Swagger UI ejecutando `POST /orders` con respuesta real `HTTP 200`, `order_id`, estado `CONFIRMED` y `total_amount: 11.98`. |
| 10 | [10-docker.png](screenshots/10-docker.png) | Salida de `docker compose ps -a` con el stack en ejecución. |
| 11 | [11-tests.png](screenshots/11-tests.png) | Salida de Pytest: 7 pruebas aprobadas en 4.12 s. |
| 12 | [12-service-map.png](screenshots/12-service-map.png) | Mapa de servicios con ambos nodos conectados. |
| 13 | [13-exceptions.png](screenshots/13-exceptions.png) | Excepciones agregadas por tipo, mensaje, conteo y servicio. |

## Análisis por captura

### 01 y 12 — Servicios y mapa de servicios
SigNoz descubre ambos microservicios sin configuración manual, solo por el atributo `service.name` de los recursos OpenTelemetry. En la tabla, ambos aparecen con P99 cercano a 3 s, que corresponde al escenario de latencia artificial. El mapa de servicios dibuja una arista entre `order-service` e `inventory-service`. Es la prueba visual de la comunicación HTTP entre ambos mediante HTTPX con propagación de contexto.

### 02, 03 y 04 — Logs por severidad
Cada captura filtra por `severity_text` (`INFO`, `WARN`, `ERROR`). Los textos coinciden con los escenarios:

- `INFO` → pedido exitoso (`200`).
- `WARN` → inventario insuficiente (`409`) y latencia artificial.
- `ERROR` → excepción simulada (`500`).

Las capturas muestran ambos servicios a la vez, porque no se aplicó un filtro adicional por `service.name`. Esa distinción puede verse en la captura 05. Los logs llegan a SigNoz por OTLP, no solo a la consola.

### 05 — Logs estructurados
El detalle de un log confirma los atributos contextuales (`operation: order.create`, `order_id`, `product_id`, `quantity`, `status: CONFIRMED`, `duration_ms`). También muestra los campos `trace_id` y `span_id` para correlacionarlo con la traza. El log elegido pertenece a un pedido del escenario de latencia (`duration_ms` ≈ 3052).

### 06 — Traza distribuida
La traza contiene 17 spans: el span servidor `POST /orders`, el span manual `order.create`, los spans cliente HTTPX `POST` y los spans de `inventory-service` (`POST /products/availability`, `inventory.check_availability`, `inventory.reserve_stock`). El waterfall trunca la columna de servicio de los spans hijos, pero la consulta a ClickHouse confirma que el mismo `trace_id` incluye ambos servicios. Demuestra la propagación del contexto W3C `traceparent`.

### 07 — Latencia artificial
En el diagrama de llama, `order.create`, el `POST` de HTTPX y `inventory.check_availability` ocupan casi todo el tiempo total (3.06 s). El retraso queda localizado en `inventory-service`, que es donde se aplica `asyncio.sleep(3)`. La traza permite ubicar el cuello de botella sin leer el código.

### 08 y 08b — Métricas
- `jellytrack_requests_total`, `jellytrack_errors_total` y `jellytrack_request_duration_ms` (`.bucket`, `.count`, `.sum`, `.min`, `.max`) están registradas con tipo y unidad correctos.
- `jellytrack_errors_total` tiene pocas series, lo que respalda que las etiquetas se mantienen en baja cardinalidad (`operation`, `error_type`, `http.status_code`).
- 08b muestra picos de latencia de 3 s (p99) y su efecto en el Apdex. La tabla de operaciones clave muestra tasas de error altas porque el tráfico de prueba incluye errores a propósito.

### 09 — Swagger
Muestra la ejecución real de `POST /orders` (`http://127.0.0.1:8000/orders`) con el comando `curl`, el código de respuesta `200` y el cuerpo JSON devuelto (`order_id: ORD-5366426f-6838-4d5d-a9f8-cd79241b771f`, `status: CONFIRMED`, producto `SHG-001` de SHEGLAM, `total_amount: 11.98`). Confirma el contrato OpenAPI y la validación Pydantic extremo a extremo.

### 10 y 11 — Docker y pruebas
- 10: servicios de JellyTrack y SigNoz en `Up (healthy)`; los dos contenedores de inicialización (`user-scripts` y `migrator`) terminaron con `Exited (0)`, como corresponde.
- 11: las 7 pruebas Pytest pasan, incluida la validación de los cuatro escenarios y el error `422` de Pydantic.

### 13 — Excepciones
Las excepciones se registran en los spans (`span.record_exception`) y SigNoz las agrupa por tipo: `SimulatedInventoryError`, `HTTPException` (`409` y `500`), `InsufficientStockError` y `SimulatedInventoryServiceError`. Se ven en ambos servicios.

## Relación con los requisitos académicos

| Requisito | Evidencia |
|-----------|-----------|
| Dos microservicios independientes que se comunican por HTTP | 01, 12, 06 |
| Escenarios controlados (`200`, `409`, `500`, latencia de 3 s) | 02, 03, 04, 07, 11 |
| Logs estructurados en JSON con niveles `INFO`, `WARNING` y `ERROR` | 02, 03, 04, 05 |
| Correlación de logs con trazas (`trace_id`, `span_id`) | 05 |
| Trazas distribuidas con propagación de contexto | 06, 07 |
| Métricas de solicitudes, errores y latencia sin alta cardinalidad | 08, 08b |
| Registro de excepciones en spans | 13 |
| Exportación OTLP hacia SigNoz autogestionado | 01, 02, 08 |
| Contenerización con healthchecks | 10 |
| Pruebas automatizadas | 11 |
| Documentación Swagger | 09 |

## Limitaciones conocidas

- Las capturas 10 y 11 son salida real renderizada, no capturas de ventana de PowerShell o Docker Desktop. Si el curso exige la ventana original, ejecuta `docker compose ps -a` y `python -m pytest -v tests` en tu terminal y toma la captura manualmente.
- Los datos de SigNoz usan la ventana "Last 30 minutes"; los timestamps pueden variar si repites el proceso.

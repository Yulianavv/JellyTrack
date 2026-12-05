# JellyTrack — Sistema Distribuido de Pedidos e Inventario con Observabilidad

Sistema académico distribuido para la gestión de pedidos e inventario de cosméticos, construido con **Python 3.12**, **FastAPI**, **Pydantic**, **HTTPX**, **OpenTelemetry**, **Docker Compose** y **SigNoz** autogestionado.

---

## Datos académicos

| Campo | Detalle |
|---|---|
| **Institución** | Universidad de las Fuerzas Armadas ESPE |
| **Carrera** | Ingeniería de Software |
| **Asignatura** | Aplicaciones Distribuidas |
| **NRC** | 36880 |
| **Estudiante** | Yuliana Valencia |
| **Docente** | Ing. Jordy Corrales |

---

## Descripción y objetivos

**JellyTrack** simula un flujo real de comercio electrónico de cosméticos (catálogo inicial con productos de **SHEGLAM**, **Huda Beauty** y **Rare Beauty**) desacoplado en dos microservicios independientes:

- **`order-service` (puerto `8000`)**: recibe solicitudes de compra, consulta disponibilidad en `inventory-service` vía **HTTPX**, reserva stock con rollback compensatorio ante fallos, asigna identificadores únicos (`ORD-<uuid4>`) y permite listar o cancelar pedidos.
- **`inventory-service` (puerto `8001`)**: administra el catálogo de productos, verifica disponibilidad por SKU, gestiona reservas/liberaciones de stock y ejecuta escenarios controlados de error y latencia.

### Objetivos

1. Implementar comunicación síncrona entre microservicios mediante HTTP/REST con validación estricta de contratos en Pydantic.
2. Instrumentar ambos servicios con **OpenTelemetry** para emitir los tres pilares de la observabilidad: **logs estructurados (JSON + OTLP)**, **trazas distribuidas con propagación de contexto W3C (`traceparent`)** y **métricas de baja cardinalidad**.
3. Contenerizar la solución completa con **Docker** y **Docker Compose**, integrando **SigNoz autogestionado** con versiones compatibles fijadas y comunicación interna por DNS de Docker.
4. Validar mediante pruebas automatizadas (`pytest`) y generación de tráfico reproducible los cuatro escenarios controlados (`HTTP 200`, `HTTP 409`, `HTTP 500` y latencia artificial de 3 segundos).

---

## Tecnologías utilizadas

| Categoría | Tecnología / Versión | Propósito |
|---|---|---|
| Lenguaje | Python `3.12.10` | Runtime de ambos microservicios |
| Framework API | FastAPI (`>=0.115,<1.0`), Uvicorn (`>=0.32,<1.0`) | APIs REST asíncronas y documentación OpenAPI/Swagger |
| Validación | Pydantic (`>=2.9,<3.0`) | Validación de esquemas de negocio y parámetros de simulación |
| Cliente HTTP | HTTPX (`>=0.27,<1.0`) | Comunicación asíncrona `order-service` → `inventory-service` |
| Observabilidad | OpenTelemetry API/SDK `1.45.3`, OTLP/HTTP `1.45.3`, FastAPI & HTTPX Instrumentors `0.66b3` | Trazas distribuidas, métricas y logs vía OTLP/HTTP |
| Plataforma APM | SigNoz `v0.153.0`, SigNoz OTel Collector `v0.166.0` | Ingesta OTLP, correlación, mapa de servicios y visualización |
| Almacenamiento | ClickHouse Server & Keeper `25.12.5`, PostgreSQL `16.8-alpine` | Almacén de telemetría y metadatos de SigNoz |
| Contenerización | Docker, Docker Compose | Orquestación reproducible, redes aisladas y healthchecks |
| Pruebas | Pytest (`>=8.3,<10.0`) | Pruebas automatizadas de integración y validación |

---

## Arquitectura del sistema

```mermaid
flowchart LR
    Client["Cliente / Swagger / Pytest / Traffic Script"]

    subgraph JT["Red jellytrack-network"]
        Order["order-service\n(FastAPI :8000)"]
        Inventory["inventory-service\n(FastAPI :8001)"]
    end

    subgraph SN["Red signoz-network"]
        Collector["signoz-ingester\n(OTel Collector :4317 / :4318)"]
        CH["ClickHouse Server\n(:9000 / :8123)"]
        Keeper["ClickHouse Keeper\n(:9181)"]
        PG["PostgreSQL 16.8\n(:5432)"]
        SigNoz["SigNoz Server & UI\n(:8080)"]
    end

    Client -->|"HTTP POST /orders"| Order
    Order -->|"HTTPX + W3C traceparent\nhttp://inventory-service:8001"| Inventory
    Order -->|"OTLP/HTTP\nhttp://signoz-ingester:4318"| Collector
    Inventory -->|"OTLP/HTTP\nhttp://signoz-ingester:4318"| Collector
    Collector -->|"Traces, Metrics, Logs"| CH
    CH --- Keeper
    SigNoz --> CH
    SigNoz --> PG
    Client -->|"UI http://localhost:8080"| SigNoz
```

Toda la comunicación interna entre contenedores utiliza nombres DNS de Docker (`inventory-service`, `signoz-ingester`, `signoz-telemetrystore-clickhouse-0-0`, `signoz-metastore-postgres-0`), nunca `localhost`.

---

## Estructura del proyecto

```text
JellyTrack/
├── .env.example
├── .gitignore
├── docker-compose.yml
├── README.md
├── requirements.txt
├── requirements-dev.txt
├── deploy/
│   └── signoz/
│       ├── ingester/
│       │   ├── ingester.yaml
│       │   └── opamp.yaml
│       ├── telemetrykeeper/clickhousekeeper/
│       │   └── keeper-0.yaml
│       └── telemetrystore/clickhouse/
│           ├── config-0-0.yaml
│           └── functions.yaml
├── docs/
│   ├── observability-analysis.md
│   ├── screenshots-verification.md
│   └── screenshots/
├── inventory-service/
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── requirements.txt
│   └── app/
│       ├── main.py
│       ├── config.py
│       ├── observability.py
│       ├── data/catalog.py
│       ├── schemas/product.py
│       ├── repositories/product_repository.py
│       ├── services/inventory_service.py
│       └── routers/products.py
├── order-service/
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── requirements.txt
│   └── app/
│       ├── main.py
│       ├── config.py
│       ├── observability.py
│       ├── schemas/order.py
│       ├── clients/inventory_client.py
│       ├── repositories/order_repository.py
│       ├── services/order_service.py
│       └── routers/orders.py
├── scripts/
│   └── generate_traffic.py
└── tests/
    └── test_jellytrack_scenarios.py
```

---

## Instalación y ejecución con Docker Compose

### Requisitos previos

- **Docker Desktop** (Windows, macOS o Linux) con Docker Compose v2.
- **Memoria RAM asignada a Docker**: mínimo **4 GB** (recomendado **8 GB+**) para ClickHouse y SigNoz.
- **Python 3.12** (solo necesario en el host si se desea ejecutar `pytest` y `scripts/generate_traffic.py` localmente).

### Pasos desde una instalación limpia

1. Clonar el repositorio y ubicarse en la raíz del proyecto:
   ```powershell
   git clone <URL-del-repositorio>
   cd JellyTrack
   ```

2. (Opcional) Crear `.env` a partir de [.env.example](.env.example) si se desea ajustar puertos o parámetros:
   ```powershell
   Copy-Item .env.example .env
   ```

3. Validar el archivo de composición, construir las imágenes y levantar el stack completo:
   ```powershell
   docker compose config --quiet
   docker compose up -d --build
   ```

4. Comprobar el estado de los contenedores:
   ```powershell
   docker compose ps -a
   ```
   Salida esperada con el stack operativo:
   ```text
   NAME                                            STATUS
   jellytrack-inventory-service                    Up (healthy)
   jellytrack-order-service                        Up (healthy)
   signoz-ingester                                 Up
   signoz-metastore-postgres-0                     Up (healthy)
   signoz-signoz-0                                 Up (healthy)
   signoz-telemetrykeeper-clickhousekeeper-0       Up (healthy)
   signoz-telemetrystore-clickhouse-0-0            Up (healthy)
   signoz-telemetrystore-clickhouse-user-scripts   Exited (0)
   signoz-telemetrystore-migrator                  Exited (0)
   ```

5. Accesos disponibles:
   - **SigNoz UI**: `http://localhost:8080` (en el primer acceso se crea la cuenta administradora local).
   - **Order Service Swagger**: `http://localhost:8000/docs` (`GET /health`).
   - **Inventory Service Swagger**: `http://localhost:8001/docs` (`GET /health`).
   - **Receptor OTLP**: `localhost:4317` (gRPC) y `localhost:4318` (HTTP).

6. Para detener el entorno (conservando volúmenes de telemetría):
   ```powershell
   docker compose down
   ```

---

## Documentación de endpoints

### `order-service` (`http://localhost:8000`)

| Método | Ruta | Descripción | Códigos HTTP |
|---|---|---|---|
| `GET` | `/health` | Estado de salud del servicio | `200` |
| `POST` | `/orders` | Valida disponibilidad en inventario, reserva stock y confirma pedido | `200`, `404`, `409`, `422`, `500`, `502`, `503` |
| `GET` | `/orders` | Lista los pedidos registrados | `200` |
| `GET` | `/orders/{order_id}` | Obtiene el detalle de un pedido por identificador único | `200`, `404` |
| `POST` | `/orders/{order_id}/cancel` | Cancela un pedido y libera stock en `inventory-service` | `200`, `404`, `409`, `503` |

### `inventory-service` (`http://localhost:8001`)

| Método | Ruta | Descripción | Códigos HTTP |
|---|---|---|---|
| `GET` | `/health` | Estado de salud del servicio | `200` |
| `GET` | `/products` | Lista el catálogo (filtro opcional `?brand=`) | `200` |
| `GET` | `/products/{sku}` | Consulta un producto por SKU | `200`, `404` |
| `POST` | `/products/availability` | Verifica stock agregado y aplica simulación controlada | `200`, `404`, `422`, `500` |
| `POST` | `/products/{sku}/reserve` | Descuenta unidades del stock disponible | `200`, `404`, `409` |
| `POST` | `/products/{sku}/release` | Restaura unidades al stock disponible | `200`, `404` |

### Catálogo inicial (`inventory-service/app/data/catalog.py`)

| SKU | Marca | Producto | Tono | Precio (USD) | Stock inicial |
|---|---|---|---|---:|---:|
| `SHG-001` | SHEGLAM | Color Bloom Liquid Blush | Love Cake | 5.99 | 25 |
| `SHG-002` | SHEGLAM | Sun Sculpt Liquid Contour | Soft Tan | 5.49 | 18 |
| `HDB-001` | Huda Beauty | Easy Bake Loose Baking & Setting Powder | Pound Cake | 38.00 | 12 |
| `HDB-002` | Huda Beauty | FauxFiller Extra Shine Lip Gloss | Bombshell | 19.00 | 20 |
| `RBT-001` | Rare Beauty | Soft Pinch Liquid Blush | Joy | 25.00 | 15 |
| `RBT-002` | Rare Beauty | Positive Light Liquid Luminizer | Mesmerize | 27.00 | 10 |

---

## Pruebas de los cuatro escenarios

Con el stack en ejecución, preparar el entorno virtual local y ejecutar la suite de pruebas y el generador de tráfico:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -v tests
.\.venv\Scripts\python scripts/generate_traffic.py --rounds 3
```

### Escenarios validados (`POST /orders`)

1. **Pedido exitoso (`HTTP 200`)**: solicita SKUs con stock suficiente; confirma el pedido con ID `ORD-<uuid4>` y descuenta inventario.
2. **Inventario insuficiente (`HTTP 409`)**: solicita `quantity: 999` de `RBT-002`; rechaza antes de reservar sin alterar el stock.
3. **Excepción interna simulada (`HTTP 500`)**: envía `"simulation": {"simulate_error": true}`; `inventory-service` lanza `SimulatedInventoryError`, registra la excepción en el span y `order-service` propaga `500`.
4. **Latencia artificial de 3 segundos (`HTTP 200`)**: envía `"simulation": {"simulate_latency": true}`; `inventory-service` aplica `asyncio.sleep(3.0)` antes de confirmar la compra.

### Resultados reales de ejecución

- **Pytest (`tests/test_jellytrack_scenarios.py`)**: `7 passed in 4.12s` (salud, catálogo de marcas, los 4 escenarios controlados y validación Pydantic `422`).
- **Generador de tráfico (`scripts/generate_traffic.py --rounds 3`)**: `total=12, passed=12, failed=0` (latencias medidas de ~108–143 ms en pedido exitoso, ~32–36 ms en `409`, ~81–87 ms en `500` y ~3065–3102 ms en el escenario de latencia artificial).

---

## Integración de SigNoz y OpenTelemetry

Cada microservicio configura su módulo [observability.py](order-service/app/observability.py) (equivalente en [inventory-service/app/observability.py](inventory-service/app/observability.py)) con:

- **Exportación OTLP/HTTP** hacia `http://signoz-ingester:4318`:
  - Trazas: `/v1/traces` (`BatchSpanProcessor` + `OTLPSpanExporter`).
  - Métricas: `/v1/metrics` (`PeriodicExportingMetricReader` cada 5 s + `OTLPMetricExporter`).
  - Logs: `/v1/logs` (`BatchLogRecordProcessor` + `OTLPLogExporter` + `LoggingHandler`).
- **Instrumentación automática**: `FastAPIInstrumentor` en ambos servicios y `HTTPXClientInstrumentor` en `order-service` para propagación automática del encabezado W3C `traceparent`.
- **Logs estructurados en JSON**: emitidos simultáneamente a consola (`stdout`) y por OTLP con `timestamp`, `level` (`INFO`, `WARNING`, `ERROR`), `service.name`, `operation`, `order_id`, `product_id`, `quantity`, `status`, `trace_id`, `span_id` y `duration_ms`.
- **Métricas de baja cardinalidad**: `jellytrack_requests_total`, `jellytrack_errors_total` y `jellytrack_request_duration_ms`, etiquetadas únicamente con `operation`, `status`, `error_type` y `http.status_code` (sin `order_id` ni `trace_id`).
- **Registro de excepciones en spans**: `span.record_exception(exc)` y `StatusCode.ERROR` en fallos controlados y no controlados.

---

## Evidencias reales verificadas

Todas las capturas presentadas a continuación fueron obtenidas directamente de las interfaces locales en ejecución (`1920 × 1080`) y auditadas contra ClickHouse de SigNoz en [docs/screenshots-verification.md](docs/screenshots-verification.md). El análisis ampliado se encuentra en [docs/observability-analysis.md](docs/observability-analysis.md).

### Servicios registrados y mapa de dependencias

![Servicios registrados en SigNoz](docs/screenshots/01-services.png)

*Ambos microservicios (`order-service` e `inventory-service`) aparecen registrados automáticamente mediante `service.name`, reflejando latencia P99 cercana a 3 s por el escenario de retraso artificial.*

![Mapa de servicios en SigNoz](docs/screenshots/12-service-map.png)

*El mapa de servicios evidencia la comunicación directa `order-service` → `inventory-service` reconstruida a partir de las trazas distribuidas HTTPX.*

### Logs estructurados por nivel y correlación con trazas

![Logs INFO](docs/screenshots/02-logs-info.png)

*Registros `INFO` correspondientes a verificaciones de disponibilidad y confirmaciones exitosas de pedidos (`HTTP 200`).*

![Logs WARN](docs/screenshots/03-logs-warning.png)

*Registros `WARN` generados por inventario insuficiente (`HTTP 409`) y por la aplicación controlada de latencia artificial.*

![Logs ERROR](docs/screenshots/04-logs-error.png)

*Registros `ERROR` producidos ante la excepción interna simulada (`HTTP 500`) en ambos microservicios.*

![Detalle de log estructurado](docs/screenshots/05-structured-logs.png)

*Detalle de un log real (`order_id: ORD-43cfc541-69a5-4d23-854b-4f7e454de788`, `product_id: RBT-001`, `operation: order.create`, `status: CONFIRMED`, `duration_ms: 3052.41`) correlacionado con `trace_id: 04d53d7759bb419f2b5f5b970f487f12` y `span_id: c6d7a43b33d99e5a`.*

### Trazas distribuidas y análisis de latencia

![Traza distribuida exitosa](docs/screenshots/06-distributed-traces.png)

*Traza `f1a3916d0b3e2f81d431bba6f0c98d6d` (`124 ms`, `17` spans, `0` errores) que recorre `POST /orders` → `order.create` → cliente HTTPX → `POST /products/availability` (`inventory.check_availability`) y `POST /products/{sku}/reserve` (`inventory.reserve_stock`).*

![Traza con latencia artificial de 3 segundos](docs/screenshots/07-latency.png)

*Traza `521cf44f1486fdb14d5f9aa9fbf53413` (`3.06 s`, `17` spans): el diagrama de llama localiza exactamente `3.00 s` en el span `inventory.check_availability` dentro de `inventory-service`.*

### Métricas, excepciones y documentación Swagger

![Métricas personalizadas en SigNoz](docs/screenshots/08-metrics.png)

*Métricas `jellytrack_requests_total`, `jellytrack_errors_total` y `jellytrack_request_duration_ms.*` ingeridas en SigNoz con baja cardinalidad de series.*

![Panel de rendimiento de order-service](docs/screenshots/08b-service-metrics-order.png)

*Panel de métricas de `order-service` mostrando picos de latencia p99 de ~3 s, tasa de operaciones por segundo, impacto en Apdex y desglose por operación.*

![Excepciones registradas en SigNoz](docs/screenshots/13-exceptions.png)

*Agregación automática de excepciones registradas en los spans: `SimulatedInventoryError`, `InsufficientStockError`, `SimulatedInventoryServiceError` y `HTTPException`.*

![Ejecución exitosa en Swagger UI](docs/screenshots/09-swagger.png)

*Prueba directa de `POST /orders` en Swagger UI devolviendo `HTTP 200` con `order_id: ORD-5366426f-6838-4d5d-a9f8-cd79241b771f`, estado `CONFIRMED` y `total_amount: 11.98` (correlacionado en SigNoz con `trace_id: 7eed70387d80e23ad14660bf17289b9c`).*

---

## Análisis de logs, métricas, trazas y latencia

- **Logs**: la exportación OTLP permite centralizar los eventos `INFO`, `WARN` y `ERROR` de ambos contenedores sin depender de la lectura manual de `docker logs`. La inclusión de `trace_id` y `span_id` permite saltar de un registro de negocio (`order_id`) a su traza exacta.
- **Trazas distribuidas**: la propagación automática del contexto W3C por HTTPX une los 17 spans de una compra en una sola línea de tiempo entre `order-service` e `inventory-service`.
- **Latencia**: en condiciones normales una compra completa tarda ~100–145 ms; en el escenario con retraso artificial el tiempo sube a ~3.06 s y el diagrama de llama aísla la causa raíz en `inventory.check_availability` (`3.00 s`), descartando cuello de botella en `order-service`.
- **Métricas y cardinalidad**: las series `jellytrack_*` permanecen acotadas al evitar identificadores únicos como etiquetas, preservando el rendimiento de ClickHouse y las consultas de p50/p90/p99 y tasa de error.

---

## Tabla de cumplimiento de la actividad

| Requisito | Estado | Evidencia / Archivo |
|---|---|---|
| Dos microservicios independientes en Python 3.12 + FastAPI + Pydantic | Cumplido | [order-service/app/main.py](order-service/app/main.py), [inventory-service/app/main.py](inventory-service/app/main.py) |
| Catálogo de cosméticos (SHEGLAM, Huda Beauty, Rare Beauty) | Cumplido | [inventory-service/app/data/catalog.py](inventory-service/app/data/catalog.py) |
| Comunicación HTTPX con verificación previa de inventario y rollback | Cumplido | [order-service/app/clients/inventory_client.py](order-service/app/clients/inventory_client.py), [order-service/app/services/order_service.py](order-service/app/services/order_service.py) |
| Escenarios controlados (`200`, `409`, `500`, latencia de 3 s) validados con Pydantic | Cumplido | [02-logs-info.png](docs/screenshots/02-logs-info.png), [03-logs-warning.png](docs/screenshots/03-logs-warning.png), [04-logs-error.png](docs/screenshots/04-logs-error.png), [07-latency.png](docs/screenshots/07-latency.png) |
| Logs JSON en consola + exportación real por OTLP con `trace_id`/`span_id` | Cumplido | [05-structured-logs.png](docs/screenshots/05-structured-logs.png) |
| Trazas distribuidas, propagación de contexto y excepciones en spans | Cumplido | [06-distributed-traces.png](docs/screenshots/06-distributed-traces.png), [12-service-map.png](docs/screenshots/12-service-map.png), [13-exceptions.png](docs/screenshots/13-exceptions.png) |
| Métricas de solicitudes, errores y latencia sin alta cardinalidad | Cumplido | [08-metrics.png](docs/screenshots/08-metrics.png), [08b-service-metrics-order.png](docs/screenshots/08b-service-metrics-order.png) |
| Contenerización con Docker, Docker Compose, DNS interno y SigNoz autogestionado | Cumplido | [docker-compose.yml](docker-compose.yml), [.env.example](.env.example), [01-services.png](docs/screenshots/01-services.png) |
| Pruebas automatizadas con Pytest y generador de tráfico reproducible | Cumplido | [tests/test_jellytrack_scenarios.py](tests/test_jellytrack_scenarios.py), [scripts/generate_traffic.py](scripts/generate_traffic.py) |
| Documentación Swagger, análisis de observabilidad y auditoría de evidencias | Cumplido | [09-swagger.png](docs/screenshots/09-swagger.png), [docs/observability-analysis.md](docs/observability-analysis.md), [docs/screenshots-verification.md](docs/screenshots-verification.md) |

---

## Conclusiones

1. La separación entre `order-service` e `inventory-service` con comunicación asíncrona HTTPX y acciones compensatorias permite mantener consistencia del inventario incluso ante errores parciales o falta de stock.
2. Instrumentar la aplicación con el estándar abierto **OpenTelemetry** desacopla el código del backend de observabilidad: ambos servicios exportan trazas, métricas y logs mediante OTLP/HTTP sin dependencias propietarias de SigNoz.
3. La correlación entre logs estructurados, trazas distribuidas y métricas de baja cardinalidad reduce el tiempo de diagnóstico al permitir identificar con precisión en qué microservicio y en qué operación ocurre una falla (`HTTP 500`) o un pico de latencia (`3.00 s`).
4. El uso de versiones fijadas, redes separadas, healthchecks y nombres DNS internos en Docker Compose garantiza un despliegue reproducible en Windows con Docker Desktop.

---

## Referencias oficiales

- FastAPI Documentation: https://fastapi.tiangolo.com/
- Pydantic Documentation: https://docs.pydantic.dev/
- HTTPX Documentation: https://www.python-httpx.org/
- OpenTelemetry Python Documentation: https://opentelemetry.io/docs/languages/python/
- OpenTelemetry OTLP Specification: https://opentelemetry.io/docs/specs/otlp/
- SigNoz Official Documentation: https://signoz.io/docs/
- Docker Compose Documentation: https://docs.docker.com/compose/
- Pytest Documentation: https://docs.pytest.org/

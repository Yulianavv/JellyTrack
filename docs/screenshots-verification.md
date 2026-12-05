# Auditoría y verificación de capturas (`docs/screenshots/`)

Fecha de auditoría: `2026-12-04` (UTC-5).  
Objetivo: comprobar la autenticidad de las 14 imágenes PNG (`1920 × 1080`) en [docs/screenshots/](screenshots/), descartar imágenes generadas con IA, interfaces ficticias o recursos de Internet, y contrastar su contenido contra la telemetría real almacenada en SigNoz (ClickHouse).

## Resumen ejecutivo

- **12 capturas verificadas como originales de la interfaz real en ejecución (`PASS`)**: `01-services.png`, `02-logs-info.png`, `03-logs-warning.png`, `04-logs-error.png`, `05-structured-logs.png`, `06-distributed-traces.png`, `07-latency.png`, `08-metrics.png`, `08b-service-metrics-order.png`, `09-swagger.png`, `12-service-map.png` y `13-exceptions.png`.
- **2 capturas marcadas con observación (`WARN — HTML renderizado con salida CLI real`)**: `10-docker.png` y `11-tests.png`. No fueron generadas por IA ni contienen datos ficticios, pero su imagen fue renderizada con Playwright `page.set_content(...)` a partir del `stdout` real de `docker compose ps -a` y `pytest -v tests` (ver sección de observaciones al final).
- **0 imágenes generadas por IA, manipuladas o tomadas de Internet**.

## Matriz de verificación por imagen

| Archivo | Fecha y hora (UTC-5) | SHA-256 (12) | Herramienta y script/comando | URL real de origen | Correspondencia con SigNoz / pruebas | Estado |
|---|---|---|---|---|---|---|
| [01-services.png](screenshots/01-services.png) | `2026-12-04 19:43:18` | `162671bff48a` | Playwright (Chrome) — `capture_signoz.py services` | `http://localhost:8080/services?relativeTime=30m` | Muestra `order-service` e `inventory-service` (P99 ~3101 ms / ~3003 ms), coherente con los spans en `signoz_traces`. | **VERIFICADA** |
| [02-logs-info.png](screenshots/02-logs-info.png) | `2026-12-04 19:43:45` | `e78d931088ea` | Playwright (Chrome) — `capture_signoz.py logs` | `http://localhost:8080/logs/logs-explorer?relativeTime=30m` | Filtro `severity_text = 'INFO' AND body CONTAINS 'confirmed'`; ClickHouse registra `182` logs `INFO` en `inventory-service` y `86` en `order-service`. | **VERIFICADA** |
| [03-logs-warning.png](screenshots/03-logs-warning.png) | `2026-12-04 19:43:57` | `b3ecd6cba2e8` | Playwright (Chrome) — `capture_signoz.py logs` | `http://localhost:8080/logs/logs-explorer?relativeTime=30m` | Filtro `severity_text = 'WARN'`; ClickHouse registra `42` logs `WARN` en `inventory-service` y `21` en `order-service`. | **VERIFICADA** |
| [04-logs-error.png](screenshots/04-logs-error.png) | `2026-12-04 19:44:08` | `27f7e87ba1d1` | Playwright (Chrome) — `capture_signoz.py logs` | `http://localhost:8080/logs/logs-explorer?relativeTime=30m` | Filtro `severity_text = 'ERROR'`; ClickHouse registra `21` logs `ERROR` en `inventory-service` y `21` en `order-service`. | **VERIFICADA** |
| [05-structured-logs.png](screenshots/05-structured-logs.png) | `2026-12-04 19:47:04` | `24a6f8e2d4e6` | Playwright (Chrome) — `capture_signoz.py structured` | `http://localhost:8080/logs/logs-explorer?relativeTime=30m` | Log exacto verificado en ClickHouse: `order_id=ORD-43cfc541-69a5-4d23-854b-4f7e454de788`, `product_id=RBT-001`, `trace_id=04d53d7759bb419f2b5f5b970f487f12`, `span_id=c6d7a43b33d99e5a`. | **VERIFICADA** |
| [06-distributed-traces.png](screenshots/06-distributed-traces.png) | `2026-12-04 19:51:24` | `028c0273c4dc` | Playwright (Chrome) — `capture_signoz.py traces2` | `http://localhost:8080/trace/f1a3916d0b3e2f81d431bba6f0c98d6d?relativeTime=30m` | Verificada en `signoz_traces`: `traceID=f1a3916d0b3e2f81d431bba6f0c98d6d`, servicios `['order-service','inventory-service']`, `17` spans, `124.00 ms`. | **VERIFICADA** |
| [07-latency.png](screenshots/07-latency.png) | `2026-12-04 19:51:54` | `0c94c1431332` | Playwright (Chrome) — `capture_signoz.py traces2` | `http://localhost:8080/trace/521cf44f1486fdb14d5f9aa9fbf53413?relativeTime=30m` | Verificada en `signoz_traces`: `traceID=521cf44f1486fdb14d5f9aa9fbf53413`, servicios `['order-service','inventory-service']`, `17` spans, `3062.17 ms`. | **VERIFICADA** |
| [08-metrics.png](screenshots/08-metrics.png) | `2026-12-04 19:52:07` | `beb6163153b7` | Playwright (Chrome) — `capture_signoz.py metrics2` | `http://localhost:8080/metrics-explorer/summary?relativeTime=30m` | Métricas `jellytrack_requests_total`, `jellytrack_errors_total` y `jellytrack_request_duration_ms.*` presentes en `signoz_metrics.distributed_time_series_v4`. | **VERIFICADA** |
| [08b-service-metrics-order.png](screenshots/08b-service-metrics-order.png) | `2026-12-04 19:52:16` | `c0e62fed09c1` | Playwright (Chrome) — `capture_signoz.py svcdetail` | `http://localhost:8080/services/order-service?relativeTime=30m` | Panel de `order-service` mostrando picos de ~3 s en p99, tasa de operaciones, Apdex y operaciones clave reales. | **VERIFICADA** |
| [09-swagger.png](screenshots/09-swagger.png) | `2026-12-04 19:54:58` | `873f4e152f8b` | Playwright (Chrome) — `fix_swagger.py` | `http://127.0.0.1:8000/docs` | `order_id=ORD-5366426f-6838-4d5d-a9f8-cd79241b771f` (`SHG-001`, HTTP `200`, `total_amount=11.98`) verificado en `signoz_logs` con `trace_id=7eed70387d80e23ad14660bf17289b9c` y `span_id=98fed6d4a56862ca`. | **VERIFICADA** |
| [10-docker.png](screenshots/10-docker.png) | `2026-12-04 19:52:18` | `637d6c8613e8` | `docker compose ps -a` → `render_terminal.py` (HTML local) | N/A (salida CLI renderizada en HTML) | La salida textual corresponde al estado real del stack (`9` contenedores), pero la imagen es HTML renderizado y no captura directa de PowerShell/Docker Desktop. | **OBSERVACIÓN (HTML)** |
| [11-tests.png](screenshots/11-tests.png) | `2026-12-04 19:52:18` | `c3098199b1ee` | `pytest -v tests` → `render_terminal.py` (HTML local) | N/A (salida CLI renderizada en HTML) | La salida textual corresponde a la ejecución real (`7 passed in 4.12s`), pero la imagen es HTML renderizado y no captura directa de PowerShell. | **OBSERVACIÓN (HTML)** |
| [12-service-map.png](screenshots/12-service-map.png) | `2026-12-04 19:43:26` | `4578826216de` | Playwright (Chrome) — `capture_signoz.py map` | `http://localhost:8080/service-map?relativeTime=30m` | Muestra la arista real `order-service` → `inventory-service` generada por las trazas distribuidas HTTPX. | **VERIFICADA** |
| [13-exceptions.png](screenshots/13-exceptions.png) | `2026-12-04 19:43:33` | `73c26c103985` | Playwright (Chrome) — `capture_signoz.py exceptions` | `http://localhost:8080/exceptions?relativeTime=30m` | Tipos de excepción coinciden exactamente con `signoz_traces.distributed_signoz_error_index_v2` (`SimulatedInventoryError`, `InsufficientStockError`, `SimulatedInventoryServiceError`, `HTTPException`). | **VERIFICADA** |

## Contraste directo con ClickHouse de SigNoz

Consultas ejecutadas sobre `signoz-telemetrystore-clickhouse-0-0` durante la auditoría:

- **Trazas verificadas por `traceID`**:
  - `04d53d7759bb419f2b5f5b970f487f12` (captura 05): `['order-service','inventory-service']`, `17` spans, `3054.07 ms`.
  - `f1a3916d0b3e2f81d431bba6f0c98d6d` (captura 06): `['order-service','inventory-service']`, `17` spans, `124.00 ms`.
  - `521cf44f1486fdb14d5f9aa9fbf53413` (captura 07): `['order-service','inventory-service']`, `17` spans, `3062.17 ms`.
- **Pedidos verificados por `order_id` en `signoz_logs`**:
  - `ORD-43cfc541-69a5-4d23-854b-4f7e454de788` (captura 05) → `RBT-001`, `trace_id=04d53d7759bb419f2b5f5b970f487f12`, `span_id=c6d7a43b33d99e5a`.
  - `ORD-5366426f-6838-4d5d-a9f8-cd79241b771f` (captura 09) → `SHG-001`, `trace_id=7eed70387d80e23ad14660bf17289b9c`, `span_id=98fed6d4a56862ca`.
- **Conteos de logs acumulados**:
  - `inventory-service`: `INFO=182`, `WARN=42`, `ERROR=21`.
  - `order-service`: `INFO=86`, `WARN=21`, `ERROR=21`.
- **Métricas en `signoz_metrics`**: `jellytrack_requests_total`, `jellytrack_errors_total` y `jellytrack_request_duration_ms.{bucket,count,max,min,sum}`.
- **Excepciones en `signoz_traces.distributed_signoz_error_index_v2`**: `SimulatedInventoryError` (`63`), `InsufficientStockError` (`21`), `SimulatedInventoryServiceError` (`21`), `HTTPException` (`42`).

## Observación sobre `10-docker.png` y `11-tests.png`

Durante la auditoría se detectó que `10-docker.png` y `11-tests.png` **no provienen de una captura nativa de ventana**, sino de un documento HTML local (`page.set_content`) que renderizó el `stdout` real de `docker compose ps -a` y `pytest -v tests`.

**Motivo técnico**: las herramientas del agente ejecutan comandos en una sesión aislada sin acceso al escritorio interactivo de Windows, por lo que Playwright no puede fotografiar Docker Desktop ni una ventana nativa de PowerShell (al no tener URL web).

**Acción manual recomendada** si se requiere captura nativa de escritorio sin HTML renderizado:
1. Para `docs/screenshots/10-docker.png`: abre **Docker Desktop** (pestaña *Containers* → `jellytrack`) o ejecuta `docker compose ps -a` en PowerShell y captura la ventana con `Win + Shift + S`.
2. Para `docs/screenshots/11-tests.png`: ejecuta `.\.venv\Scripts\python.exe -m pytest -v tests` en PowerShell y captura la ventana con `Win + Shift + S`.

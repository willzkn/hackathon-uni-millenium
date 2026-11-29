# Millennium Tracker – Integrations API v1 (endpoint `code`)

- **Permiso API Key:** `code`
- **Formato:** json
- **Base URL:** `https://millenniumtracker.com/api/integrations/v1`
- **Endpoint:** `GET /api/integrations/v1/code/{code}`
- **Autenticación:** header `X-API-Key` o parámetro `api_key` (el prefijo `mtk_` es opcional)

Ejemplo:

```bash
curl -sS -H "X-API-Key: mtk_TU_TOKEN" \
  "https://millenniumtracker.com/api/integrations/v1/code/AAAAAA0000?from=2026-11-27T00:00:00-05:00&to=2026-11-28T00:00:00-05:00"
```

## 1. Parámetros

| Parámetro | Ubicación | Tipo | Obligatorio | Descripción |
|---|---|---|---|---|
| `code` | path | string | Sí | Código de 6 letras y 4 números. Ej: `AAAAAA0000` |
| `from` | query | string | Sí | ISO-8601. Sin zona se lee como America/Lima. Ej: `2026-11-27T00:00:00-05:00` |
| `to` | query | string | Sí | ISO-8601. Sin zona se lee como America/Lima. Ej: `2026-11-28T00:00:00-05:00` |
| `limit` | query | integer | No | Solo eventos. Máximo 2000, default 500 |
| `page` | query | integer | No | Solo eventos. Default 1 |
| `offset` | query | integer | No | Solo eventos |
| `type` | query | string | No | Solo eventos. Filtro por tipo |
| `dato` | query | string | No | Se ignora. La respuesta siempre incluye historial y eventos |
| `api_key` | query | string | No | Solo si no envías `X-API-Key`. La key necesita el permiso `code`. Ej: `mtk_TU_TOKEN` |

## 2. Respuestas

| Code | Content-Type | Descripción |
|---|---|---|
| 200 | application/json | Historial con sensores y eventos. Solo `code` como identificador |
| 401 | application/json | `missing_api_key` o `invalid_api_key` |
| 403 | application/json | `forbidden`. La key no tiene el permiso `code` |
| 404 | application/json | `code_not_found` |
| 409 | application/json | `code_not_unique` |
| 422 | application/json | `invalid_code`, `date_filter_required`, `invalid_date_filter`, `invalid_range` o `range_too_large` |
| 429 | application/json | `too_many_requests`. Límite: 240 solicitudes por 60 s por key, método y ruta (ver `Retry-After`) |
| 500 | application/json | `route_history_failed` |
| 503 | application/json | `no_user_context` |

## 3. Definiciones del historial

La hora `t` del punto sale en la zona del usuario que arma el historial (en esta plataforma, America/Lima). `desde` y `hasta` van en UTC. La velocidad `s` es solo el número, en km/h.

| Campo | Definición |
|---|---|
| `ok` | `true` si la consulta se armó |
| `code` | Código de la unidad. Es el único identificador. No se devuelve nombre, placa, IMEI, VIN, modelo, SIM, propietario, grupo ni usuario |
| `desde` | Inicio del rango consultado, en UTC |
| `hasta` | Fin del rango consultado, en UTC. Si pediste una hora futura, se recorta a ahora |
| `historial.stats` | Totales del rango: distancia, duración en movimiento, duración detenido, velocidad máxima, combustible y horas de motor, cuando el tramo los tiene |
| `historial.items` | Tramos. `status` puede ser `drive` (en movimiento), `stop` (detenido) o `event` (un evento marcado sobre la ruta) |
| `items[].title` | Nombre del tramo. Por ejemplo Conducir o Detenerse |
| `items[].start` | Inicio del tramo: hora y coordenadas |
| `items[].end` | Fin del tramo. En un evento de ruta puede venir vacío |
| `items[].stats` | Tramo en movimiento: velocidad máxima, distancia y duración. Tramo detenido: velocidad, altitud y duración |
| `positions[].id` | Identificador del punto GPS |
| `positions[].t` | Hora del punto en America/Lima |
| `positions[].s` | Velocidad en km/h, solo el número. `22` es 22 km/h |
| `positions[].c` | Color del tramo en el mapa |
| `positions[].lat` | Latitud |
| `positions[].lng` | Longitud |
| `positions[].sensores` | Sensores con valor en ese punto. Si un sensor no tiene dato, no aparece |

## 4. Sensores

| Sensor | Definición |
|---|---|
| Encendido | ON o OFF. Motor o ignición según el equipo |
| Movimiento | ON si el equipo detecta movimiento, OFF si no |
| Satelites | Cantidad de satélites GPS usados en el punto |
| Batería Ext | Voltaje de la batería del vehículo, en voltios |
| Batería Int | Voltaje de la batería interna del equipo, en voltios |
| Potencia Señal | Nivel de señal celular, en porcentaje |
| Operador | Operador de la línea que reporta el equipo |
| Horas de motor | Horas de motor acumuladas que reporta el equipo |
| Odómetro Total | Odómetro acumulado que reporta el equipo |
| GPS / CPU | Estado del módulo GPS del equipo. Activo cuando está en funcionamiento |
| GNSS / GPS | Si el punto tiene ubicación válida |
| Bloqueo | Estado de la salida de bloqueo. OFF es sin bloqueo |
| Aceleracion Brusca | El punto marcó aceleración brusca en el sensor |
| Frenado brusco | El punto marcó frenado brusco en el sensor |
| Giro brusco | El punto marcó giro brusco en el sensor |

## 5. Eventos (paginación y campos)

| Campo | Definición |
|---|---|
| `eventos.page` | Página pedida. Empieza en 1 |
| `eventos.offset` | Cuántos eventos se saltan antes de la página |
| `eventos.limit` | Cuántos eventos como máximo trae esta respuesta |
| `eventos.hasMore` | `true` si quedaron eventos fuera de esta página |
| `eventos.count` | Cuántos eventos trae esta página |
| `items[].id` | Identificador del evento |
| `items[].type` | Código del tipo. Es el campo estable para clasificar |
| `items[].type_title` | Nombre legible del tipo |
| `items[].message` | Texto del evento. En los personalizados aquí está la variante |
| `items[].time` | Hora UTC del evento |
| `items[].alert_id` | Alerta que generó el evento |
| `items[].latitude` | Latitud del evento |
| `items[].longitude` | Longitud del evento |
| `items[].speed` | Velocidad en el momento del evento |
| `items[].address` | Dirección, si el sistema la tenía |
| `items[].duration_seconds` | Duración del evento en segundos |
| `items[].additional` | Datos extra del tipo. La tabla de tipos dice qué clave usar |

## 6. Tipos de evento

| type | Título | Definición | additional |
|---|---|---|---|
| `zone_in` | Entrar a zona | La unidad entra a una geocerca | `geofence` |
| `zone_out` | Salir de zona | La unidad sale de una geocerca | `geofence` |
| `overspeed` | Exceso de velocidad | Supera el límite configurado | `overspeed_speed` |
| `stop_duration` | Duración de estacionado | Sigue detenida más del tiempo configurado | `stop_duration` (minutos), `moved_at` |
| `offline_duration` | Duración fuera de línea | Deja de reportar más del tiempo configurado | `offline_duration` |
| `move_duration` | Duración en movimiento | Lleva en movimiento el tiempo configurado | `move_duration` |
| `idle_duration` | Duración de inactividad | Sigue en ralentí o inactiva el tiempo configurado | `idle_duration` |
| `ignition_duration` | Duración de encendido | El encendido permanece el tiempo configurado | `ignition_duration` |
| `ignition_on` | Encendido | El encendido pasa a ON | — |
| `ignition_off` | Apagado | El encendido pasa a OFF. El código fiable es `ignition_off` | — |
| `move_start` | Inicio del movimiento | Empieza a moverse | — |
| `move_start_filtered` | Inicio del movimiento filtrado | Inicio de movimiento que pasó el filtro de ruido | — |
| `time_duration` | Duración de tiempo | Cumple una duración configurada en la alerta | `time_duration` |
| `night_driving` | Conducción nocturna | Circula dentro de la ventana nocturna configurada | `night_ignition_minutes`, `threshold_minutes` |
| `fuel_fill` | Relleno de combustible | Sube el combustible | `difference`, `sensor_id` |
| `fuel_theft` | Robo de combustible | Baja el combustible | `difference`, `sensor_id` |
| `distance` | Distancia | Alcanza un recorrido configurado | `distance`, `limit` |
| `poi_stop_duration` | Parada en un punto | Detenida junto a un punto de interés | `poi`, `distance` |
| `poi_idle_duration` | Inactividad en un punto | Inactiva junto a un punto de interés | `poi`, `distance` |
| `sos` | SOS | Botón de emergencia | — |
| `unplugged` | Desconectado | El equipo se desconecta | — |
| `plugged_in` | Conectado | El equipo vuelve a conectarse | — |
| `gps_spike` | Salto GPS anómalo | Tramo de posición imposible | `segment_km`, `implied_kmh` |
| `driver` | Conductor | Cambio de conductor | `driver_name` |
| `driver_unauthorized` | Conductor no autorizado | Conductor que no está permitido | `driver_name` |
| `driver_authorized` | Conductor autorizado | Conductor permitido | `driver_name` |
| `task_new` | Tarea nueva | Se crea una tarea | `task` |
| `task_in_progress` | Tarea en progreso | La tarea queda en curso | `task` |
| `task_complete` | Tarea completada | La tarea se cierra | `task` |
| `task_failed` | Tarea fallida | La tarea falla | `task` |
| `custom` | Evento personalizado | La variante está en `message`, no en `type` | Datos del sensor que disparó la alerta, por ejemplo `event` o `io253` |

## 7. Mensajes de eventos personalizados (`type = custom`)

Giro, frenado, aceleración y corte de energía no tienen un `type` propio. Llegan con `type` igual a `custom` y el nombre en `message`.

| message | Definición |
|---|---|
| `Aceleracion brusca` | Aceleración brusca |
| `Frenado brusco` | Frenado brusco |
| `Giro brusco` | Giro brusco |
| `Eco/Green Driving Type - Aceleracion Brusca` | La misma aceleración, con el texto antiguo |
| `Eco/Green Driving Type - Frenado Brusco` | El mismo frenado, con el texto antiguo |
| `Eco/Green Driving Type - Giro Brusco` | El mismo giro, con el texto antiguo |
| `Eco/Green Driving Value` | Valor de conducción ecológica |
| `Eco/Green Driving Duration` | Duración de ese evento de conducción |
| `Crash Detection` | Detección de choque |
| `Crash Trace Data` | Traza del choque |
| `Crash Event Counter` | Contador de choques |
| `Posible Manipulacion` | Posible manipulación del equipo |
| `Posible Manipulacion Towing` | Posible remolque |
| `Energía Externa Desconectada` | Corte de energía externa |
| `Bateria Baja` | Batería baja |
| `Desconexion` | Desconexión configurada en alertas |
| `Bateria Externa` | Alerta de batería externa |
| `Bateria GPS` | Alerta de batería del equipo |
| `Error de Satelite` | Error de cobertura o de satélites |
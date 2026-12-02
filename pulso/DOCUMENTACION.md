# PULSO: documentación del sistema

Alerta temprana de cobranza basada en el uso del vehículo.
HACK[CIS] UNI 2026, Track IA & Fintech, reto Millennium «Del volante a la cuota».

Este documento explica qué hace PULSO, cómo está construido, cómo se ejecuta y qué decisiones de
diseño hay detrás. La propuesta de negocio completa está en [`../PULSO.md`](../PULSO.md); el contrato
del API de GPS, en [`../Api_Parametros.md`](../Api_Parametros.md).

## Índice

1. [Qué hace](#1-qué-hace)
2. [Arquitectura](#2-arquitectura)
3. [Tecnologías](#3-tecnologías)
4. [Estructura del repositorio](#4-estructura-del-repositorio)
5. [Instalación y ejecución](#5-instalación-y-ejecución)
6. [Configuración](#6-configuración)
7. [Datos de entrada](#7-datos-de-entrada)
8. [Descarga del GPS (Millennium Tracker)](#8-descarga-del-gps-millennium-tracker)
9. [Pipeline: de los datos a la cola](#9-pipeline-de-los-datos-a-la-cola)
10. [Modelo y validación](#10-modelo-y-validación)
11. [Motor de políticas y agente](#11-motor-de-políticas-y-agente)
12. [API (FastAPI)](#12-api-fastapi)
13. [Interfaz web (Next.js)](#13-interfaz-web-nextjs)
14. [Experimentos: ¿el GPS anticipa el atraso?](#14-experimentos-el-gps-anticipa-el-atraso)
15. [Pruebas](#15-pruebas)
16. [Confidencialidad y reglas que el sistema respeta](#16-confidencialidad-y-reglas-que-el-sistema-respeta)
17. [Estado actual y pendientes](#17-estado-actual-y-pendientes)
18. [Solución de problemas](#18-solución-de-problemas)

---

## 1. Qué hace

Cada lunes, PULSO responde tres preguntas para el equipo de cobranzas:

1. **¿Qué contratos van a llegar a 7 o más días de atraso en las próximas dos semanas?**
   Un modelo estima esa probabilidad para cada contrato con datos hasta la fecha de corte
   (domingo 1 de noviembre de 2026).
2. **¿Por qué?** Un agente revisa el historial de pagos y el uso del vehículo (GPS) y clasifica cada
   contrato en un caso: *Auto quieto*, *GPS en silencio*, *Rueda pero no paga*, *Deriva de pago* o *Sano*.
3. **¿Qué hacer?** Propone una gestión (llamada, WhatsApp, revisión técnica) con el mensaje ya
   redactado. **Una persona la aprueba, la edita o la descarta**; nada se ejecuta solo.

La hipótesis del reto es que el uso del vehículo cambia antes de que el conductor deje de pagar. PULSO
está construido para **comprobarla o refutarla** con datos reales, no para darla por cierta
(ver [sección 14](#14-experimentos-el-gps-anticipa-el-atraso)).

## 2. Arquitectura

```
 Excel de cuotas y pagos ──┐
 (498 contratos)           │
                           ▼
 API Millennium Tracker ─► [1] Descarga y limpieza ──► SQLite (GPS diario, sin coordenadas)
 (GPS por unidad)              pipeline/tracker.py          pipeline/almacen.py
                               pipeline/sincronizar.py
                           │
                           ▼
                       [2] Variables con corte temporal estricto     pipeline/variables.py
                           pagos (estado_al_corte) + uso del vehículo
                           │
                           ▼
                       [3] Modelos: base (solo pagos) y PULSO         pipeline/modelo.py
                           │
                           ▼
                       [4] Motor de políticas (politica.yaml)        pipeline/reglas.py
                           │
                           ▼
                       [5] Agente de cobranzas (una ficha por contrato) pipeline/agente.py
                           │
                           ▼
                       [6] Cola + CSV + registro de decisiones        pipeline/correr.py
                           │
                           ▼
                       API FastAPI  ◄──────►  Web Next.js (cola, ficha, política, GPS)
                       app/main.py            frontend/
```

Principios de diseño:

- **La página nunca espera a Millennium.** Las descargas corren en segundo plano; la web solo lee el
  estado local (SQLite) y muestra el avance.
- **Corte temporal estricto.** Toda variable se calcula con lo que se sabía en la fecha de corte. Hay
  pruebas automáticas que fallan si se cuela un dato posterior.
- **Sin señal no es 0 km.** Un día sin reportes del GPS se trata como dato faltante, nunca como un día
  sin uso.
- **La política es un archivo**, no código: umbrales, casos, plantillas y acciones prohibidas viven en
  `politica.yaml` y se pueden cambiar en vivo.

## 3. Tecnologías

| Capa | Tecnología |
|---|---|
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, Recharts |
| API | FastAPI, Uvicorn, Pydantic |
| Datos | pandas, openpyxl, pyarrow, httpx |
| Modelo | scikit-learn (regresión logística); LightGBM en los experimentos |
| Reglas | `politica.yaml` con PyYAML |
| Agente | Herramientas y plantillas en Python (un LLM es opcional y no está activado) |
| Base de datos | SQLite (modo WAL) |
| Configuración y pruebas | python-dotenv, pytest, psutil |

Probado con Python 3.15 y Node.js 24 en Windows 10.

## 4. Estructura del repositorio

```
hackathon-uni-millenium/
├─ PULSO.md                    propuesta de negocio y guion de la demo
├─ Api_Parametros.md           contrato del API de Millennium Tracker
├─ predicciones/               ENTREGABLES (sí van a git): predicciones_contrato.csv (E1, 492 contratos)
│                              y predicciones_cuota.csv (E2, 702 cuotas). Solo predicciones.
├─ .env                        en .gitignore: MTK_TOKEN (ver pulso/backend/.env.example)
├─ data/                       en .gitignore: Excel original, plantillas oficiales vacías y una
│                              respuesta cruda del API que usan las pruebas
└─ pulso/
   ├─ README.md                inicio rápido
   ├─ DOCUMENTACION.md         este documento
   ├─ backend/
   │  ├─ app/main.py           API
   │  ├─ pipeline/
   │  │  ├─ config.py          rutas y fechas (corte, ventana del GPS)
   │  │  ├─ datos.py           lectura del Excel, estado al corte, etiquetas
   │  │  ├─ tracker.py         cliente del API de Millennium Tracker y resumen diario
   │  │  ├─ sincronizar.py     descarga en segundo plano (orden, candado, progreso)
   │  │  ├─ descarga.py        descarga desde la terminal
   │  │  ├─ almacen.py         GPS diario en SQLite
   │  │  ├─ variables.py       variables de pagos y de GPS con corte temporal
   │  │  ├─ modelo.py          modelos base y PULSO, validación temporal
   │  │  ├─ reglas.py          motor de políticas (casos)
   │  │  ├─ agente.py          herramientas, ficha, verificación de números
   │  │  └─ correr.py          ejecuta todo el flujo y guarda la cola
   │  ├─ tests/                pruebas de corte temporal y del cliente del API
   │  ├─ politica.yaml         reglas de negocio editables
   │  ├─ requirements.txt      dependencias de la API (lo que se despliega)
   │  ├─ requirements-dev.txt  + pruebas, experimentos y recarga local
   │  ├─ .env.example          variables de entorno (copiar a .env)
   │  └─ data/                 en .gitignore: SQLite y caché GPS
   ├─ frontend/
   │  ├─ app/                  page.tsx (pantalla principal), layout.tsx
   │  ├─ assets/
   │  │  ├─ css/globals.css    paleta y estilos globales (Tailwind)
   │  │  └─ img/               logo y favicon (se importan desde el código)
   │  ├─ components/           Dashboard, Cola, Ficha, GraficaUso, Politica, SincroGps
   │  └─ lib/                  api.ts (cliente tipado de la API), casos.ts (nombres y colores)
   └─ experimentos/
      ├─ construir_dataset.py  congela el dataset de comparación
      └─ evaluar.py            evaluación común para los tres enfoques
```

## 5. Instalación y ejecución

### Requisitos

- Python 3.11 o superior y Node.js 20 o superior.
- El Excel `millennium-cuotas-y-pagos-1nov.xlsx` en `pulso/backend/data/` o en `data/` de la raíz.
- Un token del API de Millennium Tracker con permiso `code`.

### Backend

```bash
cd pulso/backend
python -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt  # Windows (en Linux/macOS: .venv/bin/pip)
cp .env.example .env                               # y poner el token real en MTK_TOKEN

.venv/Scripts/python -m pytest -q                  # pruebas
.venv/Scripts/python -m pipeline.correr            # calcula la cola y el CSV
.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

El token también se lee de un `.env` en la raíz del repositorio.

> La API corre **sin** `--reload` a propósito: recargar el proceso cortaba las descargas del GPS en
> curso. Tras cambiar código del backend, hay que reiniciarla a mano.

### Frontend

```bash
cd pulso/frontend
npm install
npm run dev            # http://localhost:3000
```

La web llama a `/api/...` en su mismo dominio. En desarrollo, `next.config.ts` reenvía esas llamadas a
la API en `http://127.0.0.1:8000` (se cambia con `PULSO_API_LOCAL`). En Vercel, `vercel.json` envía
`/api/*` al servicio `backend`.

### Login

Toda la API (salvo `/api/auth/login` y `/api/auth/logout`) exige sesión; sin ella la web lleva a
`/login`. Los usuarios y el secreto de sesión van en variables de entorno (ver la tabla de abajo).
Para crear un usuario o cambiar su contraseña:

```bash
cd pulso/backend
.venv/Scripts/python -m app.auth ana        # pide la contraseña e imprime  ana:pbkdf2_sha256$...
```

Agrega esa línea a `PULSO_USUARIOS` (varios usuarios separados por `;`, todo entre comillas simples) y
reinicia la API. Quitar a un usuario de la lista le corta el acceso aunque tenga una sesión abierta.

### Descargar el GPS

Desde la web: **Traer GPS de 10 / 25 / 50 más** en la cabecera, o **Traer recorrido** en la ficha de
un contrato. Desde la terminal:

```bash
.venv/Scripts/python -m pipeline.descarga                  # todas las unidades que faltan
.venv/Scripts/python -m pipeline.descarga --limite 25      # 25 unidades nuevas
.venv/Scripts/python -m pipeline.descarga --codigo AAAAAA0000
.venv/Scripts/python -m pipeline.descarga --hebras 8 --sin-recalcular --informe data/informe.json
```

Solo puede haber una descarga a la vez (web o terminal). Al terminar, la cola se recalcula.

### Comandos útiles

| Comando | Qué hace |
|---|---|
| `python -m pipeline.correr` | Recalcula modelos, casos, fichas, cola y CSV (~10 s) |
| `python -m pipeline.descarga` | Descarga el GPS faltante y recalcula |
| `python -m pytest -q` | Pruebas de corte temporal y del cliente del API |
| `npm run lint` / `npm run build` | Lint y build del frontend |
| `python ../experimentos/construir_dataset.py` | Congela el dataset de experimentos |

## 6. Configuración

### Variables de entorno (`pulso/backend/.env`)

| Variable | Por defecto | Qué controla |
|---|---|---|
| `MTK_TOKEN` | (obligatoria) | Token del API de Millennium Tracker. Nunca se imprime ni se sube a git |
| `MTK_RPM` | 180 | Peticiones por minuto como máximo. Tope 220 (el API corta en 240 por key) |
| `MTK_HEBRAS` | 4 | Peticiones en vuelo a la vez. 8 es el punto óptimo medido |
| `MTK_DIAS_TRAMO` | 1 | Días por petición |
| `PULSO_SECRETO` | (obligatoria) | Clave para firmar las sesiones (32+ caracteres aleatorios). Cambiarla cierra todas las sesiones |
| `PULSO_USUARIOS` | (obligatoria) | `usuario:hash;otro:hash`, generados con `python -m app.auth <usuario>`. Sin usuarios nadie puede entrar |
| `PULSO_API_LOCAL` | `http://127.0.0.1:8000` | (frontend, solo desarrollo) API a la que `npm run dev` reenvía `/api` |
| `NEXT_PUBLIC_API_URL` | vacía (mismo dominio) | (frontend) URL de una API en otro dominio, si no se usa el proxy ni Vercel |

### `politica.yaml`

| Sección | Qué define |
|---|---|
| `alerta` | Días de atraso a predecir (7), ventana (14 días), % de contratos en la cola (20), nivel de la etiqueta |
| `modelo` | Cobertura mínima de GPS para que el uso entre al modelo (50 %) |
| `uso` | Km de un día trabajado, caída frente al umbral personal, horas de silencio para "GPS en silencio" |
| `pagos` | Umbrales de deriva de pago y pagos parciales |
| `casos` | Nombre, acción, canal y plantilla de cada caso, en orden de evaluación |
| `prohibido` | Acciones que PULSO nunca propone (bloqueo remoto, sanciones) |

Editarla desde la web (**Editar política**) valida el YAML, recalcula todo y reordena la cola; cada
contrato muestra cuántos puestos subió o bajó.

## 7. Datos de entrada

### Excel «Cuotas y pagos al 1 de noviembre»

498 contratos, cuotas semanales con vencimiento del 31 ago al 15 nov de 2026. Columnas usadas:
contrato, código de unidad, número de cuota, fecha esperada, número de pagos, fecha del primer pago,
fecha en que se completó y comentario.

- **Historia:** cuotas que vencen hasta el 1 nov. **A predecir:** las que vencen del 2 al 15 nov.
- «Refinanciada» cuenta como pagada solo si la cuota siguiente ya estaba pagada en la fecha de corte.
- El Excel aporta la relación contrato-unidad, los vencimientos, la etiqueta y las variables de pagos.
  **Las variables de uso salen solo del API.**

### API de Millennium Tracker

`GET /api/integrations/v1/code/{code}?from=…&to=…` con el header `X-API-Key`. Devuelve todos los
puntos GPS del rango (con sensores) y los eventos. Detalles en [`Api_Parametros.md`](../Api_Parametros.md).

Hallazgos medidos sobre el API real:

- **Solo sirve del 1 sep al 31 oct (hora de Lima).** Fuera de esa ventana responde
  `422 invalid_range` con `earliest_allowed_from`. PULSO no pide ni usa el 31 ago ni el 1 nov.
- La hora epoch de los tramos viene desplazada; se usa el campo `formatted` (hora local correcta).
- La hora de los eventos (`time`) viene en UTC y se convierte a Lima (UTC−5).
- El evento «Posible Manipulación» se dispara unas 50 veces al día en equipos que trabajan normal,
  así que no se usa como señal de alerta por sí solo.

## 8. Descarga del GPS (Millennium Tracker)

Código: `pipeline/tracker.py` (cliente y resumen), `pipeline/sincronizar.py` (orquestación),
`pipeline/almacen.py` (SQLite).

### Qué se guarda

De cada respuesta solo se guardan **agregados diarios por unidad**. Coordenadas, rutas y direcciones
se descartan al recibirlas:

| Campo | Significado |
|---|---|
| `km` | Km recorridos (suma de los tramos en movimiento) |
| `horas_mov` | Horas en movimiento |
| `km_noche` | Km en tramos que empiezan entre 22:00 y 06:00 |
| `reportes` | Puntos GPS recibidos |
| `horas_silencio` | Horas sin reportes (huecos de 1 h o más; el equipo reporta cada minuto) |
| `ev_desconexion` | Eventos de desconexión, batería o falta de satélites |
| `ev_manipulacion` | Alertas de «Posible manipulación» |
| `ev_bruscos` | Frenadas, aceleraciones y giros bruscos |
| `ev_exceso` | Eventos de exceso de velocidad (`overspeed`) |
| `min_exceso` | Minutos a 100 km/h o más |
| `vel_max` | Velocidad máxima del día |
| `eventos_truncados` | 1 si el API dejó eventos fuera de la página (`hasMore`) |

Un día sin puntos se guarda con 24 h de silencio y 0 reportes. Las variables lo tratan como "sin
señal", no como "0 km".

### Cómo se descarga

- **Orden:** todas las unidades del Excel, barajadas con semilla 42, para tener una muestra sin sesgo
  de riesgo. `--limite N` quita primero las que ya están descargadas y después recorta.
- **Tramos de 1 día en paralelo:** el servidor tarda ~9 s por día activo en armar la respuesta (~5 MB,
  ~13 000 puntos). Pedir los días de una unidad en paralelo baja el tiempo por unidad de ~8 min a ~1,6 min.
- **Del más reciente al más antiguo:** los días recientes, que definen la ficha, llegan primero.
- **Un solo limitador** para todas las hebras: `MTK_RPM` por minuto como máximo.
- **Ante un 429:** todas las hebras se pausan lo que diga `Retry-After`, el ritmo baja 25 % y se
  reintenta la misma petición (la unidad no se pierde).
- **Ante `422 range_too_large`:** el tramo se parte en dos.
- **Reanudable por día:** cada tramo que llega se guarda en `data/gps/parcial/<codigo>.json` y en
  SQLite. Si la descarga se corta, se retoma sin volver a pedir lo guardado. Al completar, la unidad
  pasa a `data/gps/<codigo>.json`.
- **Un solo proceso a la vez:** candado de archivo a nivel de sistema operativo (`data/gps.lock`), que
  el sistema libera si el proceso muere.

### Rendimiento medido (29 nov 2026)

| Configuración | Tiempo por unidad | Segundos por petición |
|---|---|---|
| Tramos de 7 días en serie (versión inicial) | ~8 min | ~50 |
| Tramos de 1 día, 4 en vuelo | 3,7 min | 13,8 |
| Tramos de 1 día, 8 en vuelo | 1,6 min | 11,1 |
| Tramos de 1 día, 16 en vuelo | 1,6 min | 21,2 |

El servidor de Millennium se satura en unas 8 peticiones simultáneas. El total de la flota lo limita
el servidor: unos 40 días-unidad por minuto, es decir, **unas 12–13 horas** para las 498 unidades.
Memoria: ~250–350 MB.

## 9. Pipeline: de los datos a la cola

`python -m pipeline.correr` ejecuta, en orden:

1. **Datos** (`datos.py`): lee el Excel y el GPS diario de SQLite.
2. **Estado al corte** (`estado_al_corte`): borra pagos y completados posteriores a la fecha de corte,
   y decide qué se sabía de cada cuota ese día.
3. **Variables** (`variables.py`):
   - *Pagos:* atraso promedio y reciente, tendencia, % de cuotas con 7+ días, cuotas pendientes,
     atraso abierto, pagos parciales, días hasta el primer pago y su deriva, fraccionamientos,
     antigüedad, días hasta el vencimiento y pago adelantado.
   - *Uso:* km, horas y días trabajados de los últimos 7 días; comparación con los días previos
     (hasta 21); umbral personal (mediana de km/día en las semanas en que pagó puntual); % nocturno;
     horas sin señal; desconexiones; conducción brusca; exceso de velocidad. Todas las tasas se
     dividen por **días con señal**.
4. **Modelos** (`modelo.py`): base (solo pagos) y PULSO (pagos + uso).
5. **Casos y fichas** (`reglas.py`, `agente.py`): una ficha por contrato.
6. **Salida** (`correr.py`):
   - `data/predicciones.csv`: una fila por cuota a predecir con contrato, unidad, cuota, vencimiento,
     probabilidad PULSO, probabilidad base y si está en alerta.
   - SQLite: tabla `corrida` (métricas y política usada), `cola` (rango y ficha de cada contrato) y
     `decisiones` (lo que aprobó, editó o descartó la analista).
   - `data/metricas.json`.

## 10. Modelo y validación

- **Algoritmo:** regresión logística (scikit-learn) con imputación por mediana y estandarización.
  Sin reponderar clases, para que las probabilidades estén calibradas.
- **Entrenamiento:** cortes semanales desde el 6 sep. Cada fila es una cuota que vence en los 14 días
  posteriores a un corte; la etiqueta es 1 si llegó a 7+ días de atraso.
- **Validación respetando el tiempo:** se valida en el último corte cuyas etiquetas ya se conocían
  (11 oct) y se entrena solo con etiquetas que se conocían en esa fecha.
- **Métrica:** % de los atrasos reales que quedan dentro del 20 % de mayor riesgo, comparado con el
  modelo de solo pagos.
- **Protección contra sesgo de selección:** el uso del vehículo entra al modelo solo cuando hay GPS
  para al menos el 50 % del entrenamiento (`modelo.cobertura_gps_minima`). Con menos cobertura, el
  modelo aprendería "tener GPS descargado = atrasarse". Por la misma razón, `gps_disponible` y los
  indicadores de dato faltante del GPS no entran al modelo. El GPS sí se usa desde la primera unidad
  para decidir el caso y el motivo de la ficha.

Resultado actual (sin GPS suficiente): el 20 % de mayor riesgo captura **el 68 %** de los atrasos de
7+ días en la validación del 11 oct, solo con pagos.

## 11. Motor de políticas y agente

### Casos

Se evalúan en el orden de `politica.yaml`; el primero que se cumple gana:

| Caso | Condición | Acción sugerida |
|---|---|---|
| GPS en silencio | 48+ horas sin reportes en los últimos 7 días | Revisión técnica del rastreador. **No es cobranza** |
| Auto quieto | Uso de la última semana bajo el 65 % de su umbral personal | Llamada preventiva y ofrecer fraccionar |
| Rueda pero no paga | Uso normal (o 30+ km/día si no tiene umbral) y cuotas pendientes o atraso creciente | Recordatorio firme y prioridad |
| Deriva de pago | Pagos cada vez más tarde, parciales recientes o atraso sin datos de GPS | Seguimiento y revisión del plan de pagos |
| Sano | Ninguna de las anteriores | Ninguna |

### Agente

Una ejecución por contrato (`agente.investigar`). Usa cinco herramientas deterministas, en orden:

1. `historial_pagos`: atrasos, pendientes, parciales, deriva.
2. `silencios_gps`: días con datos, horas sin señal, desconexiones.
3. `uso_vs_umbral`: km por día frente al umbral personal.
4. `politica_vigente`: umbrales actuales y acciones prohibidas.
5. `redactar_gestion`: motivo de una línea y mensaje según la plantilla del caso.

La salida es un JSON validado con Pydantic (`Ficha`). **Un chequeo determinista verifica que cada
número del motivo salga de lo que devolvieron las herramientas**; si alguno no coincide, se reemplaza
por un motivo sin números. Los mensajes se redactan con plantillas; un LLM podría reemplazar
`redactar_gestion` si Millennium lo autoriza, recibiendo solo variables agregadas y el ID seudónimo.

## 12. API (FastAPI)

Base: `http://127.0.0.1:8000`. Documentación interactiva en `/docs`.

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/api/resumen` | Última corrida: fecha de corte, métricas, decisiones tomadas |
| GET | `/api/cola?pagina=1&tamano=25&caso=…&pendientes_solo=…` | Cola paginada (10, 25 o 50), filtro por caso, conteo por caso y total |
| GET | `/api/contratos/{contrato}` | Ficha completa: pasos del agente, serie semanal de uso y atraso, decisión |
| POST | `/api/contratos/{contrato}/decision` | Registra `aprobada`, `editada` o `descartada` con el mensaje final |
| POST | `/api/contratos/{contrato}/gps` | Descarga el GPS de esa unidad en segundo plano |
| GET | `/api/politica` | Texto actual de `politica.yaml` |
| PUT | `/api/politica` | Valida, recalcula y guarda una política nueva |
| GET | `/api/gps/estado` | Avance de la descarga: unidades, ritmo real, 429, MB, memoria, tiempo restante, "GPS disponible X de N" |
| POST | `/api/gps/sincronizar` | Descarga `limite` unidades nuevas en segundo plano |
| POST | `/api/gps/detener` | Detiene la descarga (lo bajado queda guardado) |
| POST | `/api/correr` | Recalcula todo el pipeline |
| GET | `/api/predicciones.csv` | Descarga el CSV de predicciones |
| GET | `/api/plantillas` | Plantillas vigentes (oficial o subida), filas y fecha en que se llenaron |
| POST | `/api/plantillas` | Sube una plantilla (`{nombre, contenido}` con el texto del CSV): detecta si es por contrato o por cuota, valida que cada fila se pueda predecir, la deja vigente y recalcula para llenarla. Si el recálculo falla, restaura la anterior |
| DELETE | `/api/plantillas/{contrato\|cuota}` | Descarta la plantilla subida y vuelve a llenar la oficial de `data/` |
| GET | `/api/predicciones_contrato.csv` · `/api/predicciones_cuota.csv` | Descarga el entregable vigente (`predicciones/predicciones_contrato.csv` · `predicciones/predicciones_cuota.csv`) |

Ningún endpoint espera a Millennium: las descargas siempre corren en segundo plano.

## 13. Interfaz web (Next.js)

Una sola pantalla (`app/page.tsx`):

- **Cabecera:** logo, métrica del modelo frente al de solo pagos, "GPS disponible X de N", botones
  **Traer GPS de 10 / 25 / 50 más** con progreso (ritmo real, avisos de límite, MB, tiempo restante),
  **Descargar CSV** y **Editar política**.
- **Cola** (`components/Cola.tsx`): contratos ordenados por riesgo, con filtro por caso, paginación
  (10, 25 o 50 por página), puesto, probabilidad, vencimiento y cuántos puestos se movió tras un
  cambio de política.
- **Ficha** (`components/Ficha.tsx`): probabilidad, motivo en una línea, gráfico semanal de km por día
  frente al atraso de cada cuota (`GraficaUso.tsx`), los pasos del agente y la gestión con
  **Aprobar**, **Editar** y **Descartar**.
- **Política** (`components/Politica.tsx`): editor de `politica.yaml` en un panel lateral.

Diseño: paleta de Millennium (#233D62 marino, #FFC400 ámbar, #8ECDF0 cielo, #FFFFFF), tipografía
Archivo con su eje de ancho, cada caso con una forma propia (no solo un color), foco visible y
movimiento reducido respetado.

## 14. Experimentos: ¿el GPS anticipa el atraso?

Carpeta `pulso/experimentos/`. Compara tres enfoques con las mismas filas, cortes y semilla:

| Enfoque | Variables |
|---|---|
| `solo_pagos` | Variables de pagos |
| `solo_gps` | Variables de GPS y días hasta el vencimiento (nada de pagos ni umbrales basados en semanas puntuales) |
| `gps_pagos` | La unión de ambas |

- **Dataset** (`construir_dataset.py`): una fila por contrato y corte, solo contratos con GPS. La
  etiqueta es 1 si alguna cuota que vence en los 14 días siguientes llega a 7+ días de atraso. Se
  guardan las etiquetas tal como se conocían en cada fecha (`y_al_AAAA-MM-DD`), un manifiesto con la
  cobertura y un hash del dataset.
- **Evaluación** (`evaluar.py`): para cada corte de validación se entrena solo con cortes cuyas
  etiquetas ya se conocían. Configuraciones: regresión logística C = 0,1, 0,5 y 1; LightGBM con
  profundidad 2 y 3. La configuración se elige con validación cruzada interna por contrato, sin mirar
  la validación, y se reportan todas.
- **Métricas:** % de atrasos **nuevos** (contratos sin atraso abierto de 7+ días al corte) capturados
  en el 20 % de mayor riesgo, además de captura total, precisión, número de positivos, intervalo de
  confianza bootstrap por contrato y la referencia del azar (20 %).

## 15. Pruebas

`python -m pytest -q` en `pulso/backend` (25 pruebas):

- **Corte temporal** (`tests/test_corte.py`): las variables de pagos, de uso y por contrato no cambian
  si se alteran o borran los datos posteriores al corte; las etiquetas usan solo lo conocido en su
  fecha; "Refinanciada" no cuenta como impaga; sin señal no es 0 km; el umbral personal usa la misma
  normalización que el uso reciente. Incluye una prueba con el Excel real.
- **Cliente del API** (`tests/test_tracker.py`): nunca pide fuera de la ventana que sirve el API; parte
  el rango ante `range_too_large`; ante un 429 pausa, baja el ritmo y reintenta la misma petición;
  respeta el tope de 220/min; los tramos de una unidad van en paralelo; reanuda sin volver a pedir
  días guardados; un solo proceso descarga a la vez; el orden aleatorio es reproducible; el resumen
  diario cuadra con el total de km del Tracker y no guarda coordenadas.

## 16. Confidencialidad y reglas que el sistema respeta

- Datos tratados según la Ley N.° 29733. No se guardan coordenadas, rutas ni direcciones; solo
  agregados diarios por unidad.
- `.env` (token) y las carpetas `data/` están en `.gitignore`. El token viaja en un header y no se
  imprime en logs ni mensajes de error.
- Ningún dato se envía a servicios externos aparte del propio API de Millennium.
- Ningún dato posterior a la fecha de corte entra a las variables, y ninguna etiqueta se usa para
  entrenar antes de la fecha en que se podía conocer.
- No se ajustan pesos a mano ni se inventan resultados.
- **Toda acción requiere aprobación humana.** PULSO nunca propone bloquear el vehículo ni sanciones.

## 17. Estado actual y pendientes

Al 29 nov 2026:

- Funciona de punta a punta con los 498 contratos reales: cola, fichas, aprobación, cambio de
  política en vivo y CSV.
- **GPS descargado: 11 de 498 unidades.** La descarga completa toma unas 12–13 horas con 8
  peticiones en vuelo. Mientras tanto, la probabilidad sale del modelo de solo pagos y la mayoría de
  los contratos aparece como "Deriva de pago".

Pendientes:

1. Completar la descarga del GPS de todas las unidades.
2. Congelar el dataset y correr los tres enfoques (`solo_pagos`, `solo_gps`, `gps_pagos`).
3. Revisión independiente de fugas de información y comparación con veredicto: la hipótesis se
   sostiene, se refuta o faltan datos (con menos de 20 atrasos nuevos en un corte, faltan datos).
4. Integrar el enfoque elegido: modelo guardado (un lote nuevo de GPS solo calcula riesgo; reentrenar
   es un paso aparte), caso `sin_gps` en lugar de clasificar como "Deriva de pago" por falta de GPS,
   riesgo de los tres enfoques en la ficha, y CSV de entrega `id_contrato, fecha_corte, probabilidad`
   para todos los contratos, con la fuente registrada en otro archivo.

## 18. Solución de problemas

| Síntoma | Causa y solución |
|---|---|
| La web dice "La API no responde" | Inicia el backend: `uvicorn app.main:app --port 8000` en `pulso/backend` |
| La web dice que la cola viene "en un formato antiguo" | La API sigue con código viejo (corre sin recarga). Reiníciala |
| `HTTP 401 missing_api_key` | Falta `MTK_TOKEN` en `pulso/backend/.env` o en el `.env` de la raíz |
| `HTTP 422 invalid_range` | Se pidió una fecha fuera del 1 sep - 31 oct. PULSO ya recorta la ventana |
| "Ya hay otra descarga en curso" | Otra descarga (web o terminal) tiene el candado. Espera o detenla |
| La descarga parece lenta | Es el servidor de Millennium (~9 s por día de datos). Sube `MTK_HEBRAS` hasta 8; más no acelera |
| `FileNotFoundError` del Excel | Copia `millennium-cuotas-y-pagos-1nov.xlsx` en `pulso/backend/data/` o en `data/` |

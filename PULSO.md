# PULSO
### Alerta temprana de cobranza basada en el uso del vehículo
**HACK[CIS] UNI 2026 · Track IA & Fintech · Reto Millennium «Del volante a la cuota» · Equipo CHOWNOVA**

---

## En resumen

**PULSO avisa a cobranzas, antes de que el conductor deje de pagar, qué contratos se van a atrasar, por qué y qué hacer con cada uno.**

1. **Detecta la señal temprana.** Si un taxi deja de rodar, el conductor no genera la plata de la cuota. PULSO compara los kilómetros, horas y días trabajados de cada vehículo **contra sus propias semanas en que pagó puntual**. Si cae por debajo de ese nivel, enciende la alerta.
2. **Predice el riesgo.** Un modelo combina ese uso con el historial de pagos para calcular la probabilidad de que cada contrato llegue a 7 o más días de atraso en las próximas dos semanas.
3. **Explica y recomienda.** Para cada contrato en alerta, un agente de IA revisa los datos, identifica la causa y propone una acción. Por ejemplo:
   - "El auto está quieto": llamar y ofrecer fraccionar.
   - "El GPS está apagado": revisar el rastreador, no cobrar.
   - "Rueda pero no paga": enviar un recordatorio firme.
4. **Una persona decide.** La analista ve una cola ordenada por riesgo y aprueba, edita o descarta cada acción. Nada se ejecuta solo.

> En una frase: convierte el GPS del vehículo en una alerta de cobranza con dos semanas de ventaja, que una persona puede usar sin ayuda.

---

## Contexto del reto

- **Pregunta de Millennium:** ¿cómo usar la telemetría GPS para anticipar qué contratos pasarán a tener 7 o más días de atraso en las próximas dos semanas, y qué debería hacer cobranzas con cada caso?
- **Hipótesis a comprobar o refutar:** la forma de usar el vehículo cambia antes de que se deje de pagar.
- **Datos disponibles:**
  - Excel «Cuotas y pagos al 1 de noviembre»: 498 contratos anonimizados, cuotas semanales.
    - Historia: cuotas con vencimiento del 31 de agosto al 1 de noviembre de 2026.
    - A predecir: cuotas con vencimiento del 2 al 15 de noviembre de 2026.
  - API de Millennium Tracker: recorrido GPS por unidad, del 31 de agosto al 1 de noviembre de 2026. Tiene un límite de 240 peticiones por minuto compartido entre todos los equipos.
- **Cómo se mide:**
  - Del 20 % marcado como de mayor riesgo, qué parte de los atrasos nuevos reales quedó dentro.
  - Mejora frente a un modelo que usa solo el historial de pagos.
  - Utilidad para cobranzas: cada alerta, motivo y acción se entiende sin ayuda.
- **Entregables:**
  - **Obligatorio:** CSV de predicciones.
  - **Recomendado:** motivo y acción por contrato en alerta, y explicación de las señales en lenguaje de negocio.
  - **Bonus:** un hallazgo que cambie cómo se opera el leasing.

---

## I. Diagnóstico del dolor

### 1. Qué pasa hoy
- El conductor paga una cuota **semanal** con lo que gana manejando taxi por aplicativo. Si el auto no rueda, no hay plata para la cuota.
- Cobranzas se entera **cuando la cuota ya venció**. El atraso se mide una vez por semana, así que el primer aviso real llega con días de retraso.
- Para el día 7 de atraso el problema ya escaló:
  - más llamadas;
  - acuerdos de fraccionamiento;
  - refinanciamientos;
  - en el peor caso, recuperar el vehículo, que queda parado sin generar ingresos.
- Cobranzas reparte su tiempo **por igual** entre contratos sanos y contratos que se van a caer.
- **Para cuantificar con los datos (no inventar):** qué porcentaje de cuotas llegó a 7 o más días de atraso entre septiembre y octubre, y cuántas terminaron fraccionadas o refinanciadas. Ese número abre el pitch.

### 2. Qué necesita cada uno
- **Analista de cobranzas:** "Saber el lunes a quién contactar esta semana, qué decirle y por qué, *antes* de que deba."
- **Conductor:** "Conservar mi herramienta de trabajo cuando tengo una mala semana."
- **Lo que hoy lo impide:** la señal que anticipa el impago, que el auto dejó de rodar, existe en el GPS. Pero ese GPS se usa para seguridad y recuperación, no para cobranzas.

### 3. Por qué no funciona lo que hay hoy
- La morosidad es un indicador **que llega tarde**. Un modelo que solo mira pagos detecta al que *ya* paga mal, no al buen pagador que va a fallar por primera vez.
- Un tablero de GPS muestra kilómetros, pero cobranzas no sabe interpretarlos: no sabe si 80 km es poco o mucho para *ese* vehículo.
- **El problema de fondo:** nadie traduce el uso del vehículo a capacidad de pago, ni la capacidad de pago a una acción concreta.

---

## II. La tesis

### 1. Propuesta de valor
> **PULSO:** cada lunes le dice a cobranzas qué 20 % de los contratos va a caer en 7 o más días de atraso en las próximas dos semanas, por qué y qué gestión hacer, antes de que exista la deuda.

### 2. La idea central: el "umbral personal de pago"
En vez de comparar a todos contra un promedio, PULSO compara **cada vehículo contra sí mismo en las semanas en que pagó a tiempo**:

- Aprende cuántos km por día, horas activas y días trabajados necesita *ese* vehículo para cubrir su cuota.
- Cuando su uso cae por debajo de ese umbral, la alerta se dispara **antes** del vencimiento.
- **Clasifica la causa**, porque cada causa pide una acción distinta:

| Caso | Señal | Acción sugerida |
|---|---|---|
| 🔴 **Auto quieto** | GPS activo, pero los km cayeron bajo el umbral personal | Llamada preventiva y ofrecer fraccionar antes del vencimiento |
| 🟠 **GPS en silencio** | Sin reportes por varios días (no son 0 km, es falta de señal) | Verificación técnica del rastreador. **No es una gestión de cobranza** |
| 🟡 **Rueda pero no paga** | Uso normal o alto, pero los pagos llegan cada vez más tarde o son parciales | Recordatorio firme y prioridad en la cola |
| 🔵 **Deriva de pago** | Días hasta el primer pago en aumento y pagos fraccionados recientes | Seguimiento y revisión del plan de pagos |
| 🟢 **Sano** | Uso sobre el umbral e historial limpio | Ninguna; no se gasta tiempo aquí |

Esto cumple dos reglas del reto:
- "Sin señal no es inactividad": por eso el silencio del GPS es un caso aparte.
- "El perfil es del vehículo y su contrato, no de la persona."

### 3. Flujo de uso
1. El lunes a las 7:00, PULSO procesa automáticamente los pagos y el GPS hasta la fecha de corte.
2. La analista abre la **cola priorizada**: el 20 % con más riesgo, ordenado por probabilidad.
3. Cada contrato trae una **ficha de una línea**. Por ejemplo: *"Bajó 45 % sus km frente a sus semanas de pago puntual. Cuota vence el jueves. Sugerido: llamada preventiva y ofrecer fraccionar."*
4. La analista toca **Aprobar**, **Editar** o **Descartar**. Si aprueba, el mensaje queda listo para WhatsApp o para el guion de llamada.
5. Su decisión queda registrada, para medir qué acciones funcionaron.

---

## III. Arquitectura técnica

### 1. Flujo de datos
```
Excel de cuotas y pagos ─┐
API Millennium Tracker ──┼─► [1] Limpieza: deduplicar reportes, marcar silencios del GPS,
  (GPS por unidad)       │       pasar io16 de metros a km, ignorar ignition y totaldistance,
                         │       tratar «Refinanciada» como pagada
                         ▼
                [2] Variables con corte temporal estricto (solo datos anteriores al corte)
                    • Pagos: atraso promedio y tendencia, pagos parciales, días hasta el
                      primer pago, fraccionamientos, pago adelantado de la cuota a predecir
                    • Uso: km por día, horas en movimiento y días trabajados de las últimas
                      1-2 semanas vs. el umbral personal; horas sin señal; % nocturno
                         ▼
                [3] Dos modelos (ej. LightGBM o regresión logística)
                    • Base: solo pagos
                    • PULSO: pagos + uso del vehículo
                    → Se reporta el % de atrasos que captura el 20 % de mayor riesgo,
                      y la mejora del segundo frente al primero
                         ▼
                [4] Motor de políticas (politica.yaml): umbral de días, ventana,
                    reglas de cada caso
                         ▼
                [5] Agente de cobranzas (una ejecución por contrato en alerta)
                         ▼
                [6] Cola con aprobación humana + CSV de predicciones + registro de decisiones
```

### 2. El agente
**Herramientas:**
- `historial_pagos(contrato)`
- `uso_vs_umbral(unidad, ventana)`
- `silencios_gps(unidad)`
- `politica_vigente()`
- `redactar_gestion(caso, canal)`

**Cómo trabaja:**
- **Investiga** cada alerta: consulta las herramientas, contrasta las señales y decide cuál de los cinco casos aplica.
- **Justifica** con números que salen de las herramientas, no del modelo de lenguaje.
- **Respeta la política** vigente, que es un archivo, no algo escrito dentro del prompt.

**Por qué el reto necesita un agente:** un modelo da una probabilidad; cobranzas necesita **motivo y acción**. Pasar de 0.83 a "llama hoy y ofrece fraccionar" es lo que el agente automatiza.

**Papel de cada tecnología:**
- **Millennium Tracker API:** la fuente de la señal adelantada; sin ella no hay propuesta.
- **Excel de pagos:** la verdad de la variable objetivo.
- **Modelo de lenguaje** (Claude u otro): solo hace la investigación y la redacción del agente.

### 3. Casos límite y confianza
- **Información del futuro:**
  - Cada variable se calcula con una ventana que termina en la fecha de corte.
  - Un test automático falla si se cuela un dato posterior. Esta regla anula la solución si se rompe, así que va testeada.
  - Las cuotas que vencen después del 25 de octubre y siguen impagas al corte todavía no tienen etiqueta conocida: se excluyen o se tratan aparte al entrenar.
- **Alucinaciones:**
  - La salida del agente es un JSON validado contra un esquema.
  - Un chequeo determinista verifica que cada número del motivo coincida con lo que devolvieron las herramientas.
  - Si no coincide, la ficha se descarta y se usa una plantilla.
- **Confidencialidad (Ley 29733):**
  - El modelo de lenguaje recibe solo **variables agregadas y un ID seudónimo**. Nunca recibe coordenadas, zonas crudas ni rutas.
  - Datos y token viven en `data/` y `.env`, ambos en `.gitignore`.
  - Confirmar con Millennium, por la Consulta privada, si se permite usar un LLM externo con variables agregadas.
  - Al cierre del evento se eliminan todas las copias.
- **Siempre una persona en el circuito:**
  - Ninguna acción se ejecuta sin aprobación humana.
  - PULSO **nunca** propone bloquear el vehículo a distancia ni sanciones.
- **Cambio de regla anunciado durante el evento:** se edita `politica.yaml`, se vuelve a correr y la cola se reordena.

---

## IV. Impacto y retorno para Millennium

### 1. Tres indicadores
1. **% de atrasos de 7 días anticipados** dentro del 20 % de mayor riesgo, comparado con el modelo de solo pagos. Es la métrica oficial del reto.
2. **Productividad de cobranzas:** el mismo equipo atiende el 20 % de contratos que concentra la mayor parte del riesgo, en lugar de llamar a todos.
3. **Contratos salvados antes del día 7:** atrasos evitados con gestión preventiva, lo que significa menos refinanciamientos y menos vehículos recuperados y parados. Se mide en un piloto; en la demo se presenta la fórmula con datos reales del Excel.

### 2. Adopción
- No cambia ningún sistema existente: usa el Excel de pagos que Millennium ya exporta y la API de GPS que ya tiene.
- Es un proceso semanal más una pantalla web. Se puede pilotear con un solo analista.
- Es open source con licencia MIT: Millennium puede pilotearlo sin comprarlo, como indican las bases.

---

## V. Ejecución en la hackathon

### 1. Plan (cierre: miércoles 2 de diciembre, 4:00 p. m.)

| Bloque | Entregable |
|---|---|
| Sáb–Dom | Script de descarga del GPS (respetando el límite de peticiones y guardando en local), limpieza, construcción de la variable objetivo y **modelo base de solo pagos** |
| Lun | Variables de uso y umbral personal, modelo PULSO, validación respetando el tiempo, **CSV de predicciones** |
| Mar | Agente con herramientas y validación, cola web con aprobación, `politica.yaml` |
| Mié mañana | Aplicar el cambio de regla, video de 1 minuto, 7 láminas en PDF, README |

**Lo mínimo que tiene que funcionar:** un contrato real (anonimizado) pasa por todo el flujo: GPS → variables → probabilidad → caso → ficha → aprobación.

**Stack sugerido:** Python (pandas, LightGBM, FastAPI) + interfaz en Streamlit (rápido) o Next.js (más pulido).

### 2. Datos de la demo
- Los datos reales de Millennium, sin simulación: los 498 contratos.
- Para el pitch, elegir **2 o 3 contratos ejemplo** donde el uso cayó y semanas después hubo atraso. Esa es la evidencia de la hipótesis.
- Si los datos **refutan** la hipótesis, decirlo y mostrar qué señal sí funcionó. El reto premia comprobar *o* refutar.

### 3. Pendientes por confirmar con Millennium (Consulta privada)
- Formato exacto del CSV: ¿una fila por cuota a predecir o una por contrato y fecha de corte?
- ¿Se permite usar un LLM externo con variables agregadas y seudonimizadas?

---

## VI. Guion de la demo (2 minutos)

**0:00–0:25 · El golpe de realidad**
> *"Este vehículo pagó puntual 6 semanas. En la séptima, sus kilómetros cayeron a la mitad. Nadie lo vio. Diez días después estaba en atraso de 7 días."*

En pantalla: la curva de km del contrato ejemplo y la línea roja del atraso que llegó después.

**0:25–1:30 · El momento clave, en vivo**
1. Es lunes y abren PULSO: la cola priorizada, con la métrica *"capturamos X % de los atrasos vs. Y % del modelo de solo pagos"*.
2. Clic en el primer contrato: el agente muestra su investigación paso a paso, llega al caso "Auto quieto", da el motivo con números verificados y propone la gestión. **Aprobar** → mensaje listo.
3. Clic en otro contrato, del caso "GPS en silencio": *"No llamen a cobrar, revisen el rastreador."* Muestra criterio, no solo una probabilidad.
4. **Golpe final:** *"Millennium cambió una regla durante el evento."* Se edita `politica.yaml`, se vuelve a correr y la cola se reordena en segundos.

**1:30–2:00 · El cierre de negocio**
> *"PULSO no reemplaza a cobranzas: le da dos semanas de ventaja. Usa datos que Millennium ya tiene, corre cada lunes sin tocar sus sistemas y ninguna acción sale sin aprobación humana. Para el conductor significa conservar su herramienta de trabajo; para Millennium, menos vehículos recuperados y parados."*

### Adaptación a los formatos oficiales
- **Video de entrega (máximo 1 minuto):** golpe de realidad, la cola con la ficha del agente y el cambio de regla.
- **Pitch de la Gran Final (4 minutos + 2 de preguntas):** agrega la evidencia que comprueba o refuta la hipótesis y el hallazgo bonus. Por ejemplo, si un producto (A, B o C) o un modelo de rastreador concentra el riesgo. Ese bloque pesa en el 50 % de impacto en el negocio.

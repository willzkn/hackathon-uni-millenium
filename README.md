# PULSO · alerta temprana de cobranza basada en el uso del vehículo

**HACK[CIS] UNI 2026 · Track IA & Fintech · Reto Millennium «Del volante a la cuota» · Equipo CHOWNOVA**

> Si el taxi deja de rodar, el conductor no genera la plata de la cuota. PULSO lee esa señal en el
> GPS y avisa a cobranzas **qué contratos se van a atrasar, por qué y qué hacer**, antes de que venza
> la cuota.

---

## Entregables

Están en la carpeta [`predicciones/`](predicciones/), con el formato de las plantillas oficiales
(UTF-8 sin BOM, saltos de línea LF).

| Archivo | Entregable | Filas | Columnas |
|---|---|---:|---|
| [`predicciones_contrato.csv`](predicciones/predicciones_contrato.csv) | 1 · por contrato | 492 | `codigo_cliente, fecha_corte, probabilidad` |
| [`predicciones_cuota.csv`](predicciones/predicciones_cuota.csv) | 2 · por cuota | 702 | `codigo_cliente, n_cuota, fecha_esperada, probabilidad` |

- **Entregable 1:** probabilidad de que el contrato llegue a 7 o más días de atraso en alguna cuota
  que vence del 2 al 15 de noviembre. Usa solo datos hasta el **1 de noviembre de 2026**.
- **Entregable 2:** probabilidad por cuota para los 351 contratos sin mora al corte. Suma la semana
  de GPS del 1 al 8 de noviembre.

## Resultados en validación

Se entrena con lo anterior al 11 de octubre y se evalúa en las cuotas que vienen después. La métrica
es la del reto: de los atrasos reales, qué parte cae dentro del 20 % marcado como de mayor riesgo.

| | Solo historial de pagos | PULSO (pagos + GPS) |
|---|---:|---:|
| Entregable 1 · contrato | 67,7 % | **69,8 %** |
| Entregable 2 · cuota | 72,7 % | **74,5 %** |

## Cómo funciona

1. **Umbral personal de pago.** Cada vehículo se compara contra **sus propias semanas en que pagó
   puntual**: kilómetros, horas y días trabajados. Caer por debajo de ese nivel es la señal temprana.
2. **Modelo de riesgo.** Combina ese uso con el historial de pagos y calcula la probabilidad de
   atraso de cada cuota.
3. **Motivo y acción.** Un agente clasifica cada contrato en alerta y propone qué hacer:

   | Caso | Qué significa | Acción sugerida |
   |---|---|---|
   | Auto quieto | El vehículo dejó de trabajar | Llamada preventiva y ofrecer fraccionar |
   | GPS en silencio | El rastreador dejó de reportar | Verificación técnica del rastreador |
   | Rueda pero no paga | Trabaja normal y aun así debe | Recordatorio firme y prioridad en la cola |
   | Deriva de pago | Paga cada vez más tarde o tiene cuotas pendientes | Seguimiento y revisión del plan de pagos |

4. **Una persona decide.** La analista ve la cola ordenada por riesgo y aprueba, edita o descarta
   cada acción. Nada se ejecuta solo.

## La aplicación

Next.js (interfaz) + FastAPI (API y pipeline) + SQLite.

- **Dashboard:** cartera activa, riesgo y casos de la semana.
- **Cobranza:** cola priorizada, ficha de cada contrato con su gráfica de uso, decisiones de la
  analista, exportación a CSV y subida de plantillas de predicciones.
- **Política:** reglas editables (porcentaje de la cola, umbrales) sin tocar código.
- **Acceso con usuario y contraseña.**

Para instalar y ejecutar, ver [pulso/README.md](pulso/README.md).

## Documentación

| Documento | Contenido |
|---|---|
| [PULSO.md](PULSO.md) | Propuesta: el problema, la tesis, el impacto y el guion de la demo |
| [pulso/DOCUMENTACION.md](pulso/DOCUMENTACION.md) | Documentación técnica: arquitectura, datos, modelo, agente, API e interfaz |
| [pulso/README.md](pulso/README.md) | Inicio rápido: instalar y ejecutar |
| [Api_Parametros.md](Api_Parametros.md) | Contrato del API de Millennium Tracker |

## Estructura

```
predicciones/        Entregables 1 y 2 (lo único de datos que se sube)
pulso/backend/       FastAPI, pipeline (datos → variables → modelo → reglas → agente) y pruebas
pulso/frontend/      Interfaz en Next.js
pulso/experimentos/  Scripts de evaluación
```

## Datos y credenciales

Por indicación de Millennium, **no se suben al repositorio** los datos del reto (Excel de cuotas,
GPS descargado), la base local, el token del API ni las contraseñas. Para correr el proyecto, el
Excel va en `data/` y las credenciales en `pulso/backend/.env` (ver
[`.env.example`](pulso/backend/.env.example)).

# PULSO

Alerta temprana de cobranza basada en el uso del vehículo. Cada lunes ordena los contratos por
probabilidad de llegar a 7+ días de atraso en las próximas dos semanas, explica por qué y propone
una gestión que una persona aprueba, edita o descarta.

**Documentación completa: [DOCUMENTACION.md](DOCUMENTACION.md)** (arquitectura, datos, descarga del
GPS, modelo, agente, API, interfaz, experimentos, pruebas y estado actual).

## Inicio rápido

```bash
# Backend
cd pulso/backend
python -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt # Windows (Linux/macOS: .venv/bin/pip)
cp .env.example .env                              # poner el token real en MTK_TOKEN
.venv/Scripts/python -m pytest -q                 # pruebas
.venv/Scripts/python -m pipeline.correr           # cola + predicciones/*.csv (entregables)
.venv/Scripts/python -m uvicorn app.main:app --port 8000

# Frontend (otra terminal)
cd pulso/frontend
npm install
npm run dev                                       # http://localhost:3000
```

El Excel `millennium-cuotas-y-pagos-1nov.xlsx` va en `pulso/backend/data/` o en `data/` de la raíz.

## Descargar el GPS

```bash
.venv/Scripts/python -m pipeline.descarga --limite 25    # 25 unidades nuevas (orden aleatorio, semilla 42)
.venv/Scripts/python -m pipeline.descarga                # todas las que faltan (~12-13 h, reanudable)
```

O desde la web: **Traer GPS de 10 / 25 / 50 más**. Ritmo y paralelismo en `.env` (`MTK_RPM`,
`MTK_HEBRAS`; 8 en vuelo es el punto óptimo medido).

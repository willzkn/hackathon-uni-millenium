"""Ejecuta todo el flujo: datos → variables → modelos → reglas → agente → cola.

  python -m pipeline.correr
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import datetime

import pandas as pd

from .agente import investigar
from .config import CORTE_FINAL, DATA, DB
from .datos import cargar_cuotas, cargar_gps_diario
from .modelo import entrenar_y_predecir
from .reglas import cargar_politica

ESQUEMA = """
CREATE TABLE IF NOT EXISTS corrida (id INTEGER PRIMARY KEY, fecha TEXT, corte TEXT, metricas TEXT, politica TEXT);
CREATE TABLE IF NOT EXISTS cola (corrida_id INTEGER, rango INTEGER, contrato TEXT, en_cola INTEGER,
                                 probabilidad REAL, caso TEXT, ficha TEXT);
CREATE TABLE IF NOT EXISTS decisiones (id INTEGER PRIMARY KEY, corrida_id INTEGER, contrato TEXT, caso TEXT,
                                       decision TEXT, mensaje TEXT, nota TEXT, fecha TEXT);
"""


def conectar() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript(ESQUEMA)
    return con


_LOCK = threading.Lock()


def correr(texto_politica: str | None = None) -> dict:
    """Una sola corrida a la vez (la web puede pedir una mientras termina la sincronización del GPS)."""
    with _LOCK:
        return _correr(texto_politica)


def _correr(texto_politica: str | None = None) -> dict:
    t0 = time.perf_counter()
    politica = cargar_politica(texto_politica)
    cuotas = cargar_cuotas()
    gps = cargar_gps_diario()
    r = entrenar_y_predecir(cuotas, gps, CORTE_FINAL, politica)
    pred: pd.DataFrame = r["predicciones"]

    # CSV obligatorio: una fila por cuota a predecir.
    DATA.mkdir(parents=True, exist_ok=True)
    pct = politica["alerta"]["porcentaje_cola"]
    corte_prob = pred["prob_pulso"].quantile(1 - pct / 100)
    pred["alerta"] = (pred["prob_pulso"] >= corte_prob).astype(int)
    pred[["contrato", "codigo", "n_cuota", "vence", "prob_pulso", "prob_base", "alerta"]] \
        .assign(vence=pred["vence"].dt.date) \
        .rename(columns={"prob_pulso": "probabilidad"}) \
        .to_csv(DATA / "predicciones.csv", index=False)

    # Cola por contrato: la cuota más riesgosa de la ventana.
    por_contrato = pred.sort_values("prob_pulso", ascending=False).drop_duplicates("contrato")
    n_cola = max(1, round(len(por_contrato) * pct / 100))
    fichas = []
    for i, fila in enumerate(por_contrato.to_dict("records")):
        ficha = investigar(fila, politica)
        fichas.append((i + 1, fila["contrato"], int(i < n_cola), ficha.probabilidad, ficha.caso,
                       ficha.model_dump_json()))

    metricas = r["metricas"] | {
        "contratos": int(len(por_contrato)), "en_cola": n_cola,
        "casos_cola": pd.Series([f[4] for f in fichas[:n_cola]]).value_counts().to_dict(),
        "segundos": round(time.perf_counter() - t0, 2),
        "unidades_con_gps": int(gps["codigo"].nunique()) if len(gps) else 0,
    }
    con = conectar()
    with con:
        cur = con.execute("INSERT INTO corrida (fecha, corte, metricas, politica) VALUES (?,?,?,?)",
                          (datetime.now().isoformat(timespec="seconds"), CORTE_FINAL.isoformat(),
                           json.dumps(metricas), texto_politica or ""))
        cid = cur.lastrowid
        con.executemany("INSERT INTO cola VALUES (?,?,?,?,?,?,?)", [(cid, *f) for f in fichas])
    con.close()  # la API usa su propia conexión
    (DATA / "metricas.json").write_text(json.dumps(metricas, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"corrida_id": cid, **metricas}


if __name__ == "__main__":
    print(json.dumps(correr(), indent=2, ensure_ascii=False, default=str))

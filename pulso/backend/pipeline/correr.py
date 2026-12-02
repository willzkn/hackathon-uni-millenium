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
from .config import (CORTE_FINAL, DATA, DB, FIN_GPS, PLANTILLA_CONTRATO, PLANTILLA_CUOTA, SALIDA_CONTRATO, SALIDA_CUOTA,
                     ruta_plantilla)
from .datos import cargar_cuotas, cargar_gps_diario
from .modelo import entrenar_y_predecir, entrenar_y_predecir_cuota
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

# UTF-8 sin BOM y saltos LF: lo lee bien cualquier script del jurado (pandas, csv.DictReader, R…).
# Con BOM, un lector estricto vería la primera columna como "﻿codigo_cliente".
FORMATO_ENTREGA = {"index": False, "encoding": "utf-8", "lineterminator": "\n"}


def _prob(p: pd.Series) -> pd.Series:
    """6 decimales sin llegar a 0 ni 1 exactos (una probabilidad 0 rompe métricas como log-loss)."""
    return p.clip(1e-6, 1 - 1e-6).round(6)


def correr(texto_politica: str | None = None) -> dict:
    """Una sola corrida a la vez (la web puede pedir una mientras termina la sincronización del GPS)."""
    with _LOCK:
        return _correr(texto_politica)


def _correr(texto_politica: str | None = None) -> dict:
    t0 = time.perf_counter()
    politica = cargar_politica(texto_politica)
    # --- Entregable 1 (estrictamente <= 1 nov 2026) ---
    cuotas = cargar_cuotas()
    gps_e1 = cargar_gps_diario(hasta=CORTE_FINAL)
    r = entrenar_y_predecir(cuotas, gps_e1, CORTE_FINAL, politica)
    pred: pd.DataFrame = r["predicciones"]

    # CSV interno / UI: una fila por cuota a predecir (con corte 1 nov).
    DATA.mkdir(parents=True, exist_ok=True)
    SALIDA_CONTRATO.parent.mkdir(parents=True, exist_ok=True)
    pct = politica["alerta"]["porcentaje_cola"]
    corte_prob = pred["prob_pulso"].quantile(1 - pct / 100)
    pred["alerta"] = (pred["prob_pulso"] >= corte_prob).astype(int)
    pred[["contrato", "codigo", "n_cuota", "vence", "prob_pulso", "prob_base", "alerta"]] \
        .assign(vence=pred["vence"].dt.date) \
        .rename(columns={"prob_pulso": "probabilidad"}) \
        .to_csv(DATA / "predicciones.csv", index=False)

    # Entregable 1 oficial: plantilla_predicciones.csv llena (492 clientes, formato exacto de plantilla)
    prob_por_contrato = pred.groupby("contrato")["prob_pulso"].max()
    p_cont = ruta_plantilla(PLANTILLA_CONTRATO)
    if p_cont is not None:
        df_e1 = pd.read_csv(p_cont, encoding="utf-8-sig", dtype={"codigo_cliente": str})
        df_e1["probabilidad"] = _prob(df_e1["codigo_cliente"].map(prob_por_contrato))
        df_e1.to_csv(SALIDA_CONTRATO, **FORMATO_ENTREGA)
    else:
        pd.DataFrame({
            "codigo_cliente": prob_por_contrato.index,
            "fecha_corte": CORTE_FINAL.isoformat(),
            "probabilidad": _prob(prob_por_contrato).values,
        }).to_csv(SALIDA_CONTRATO, **FORMATO_ENTREGA)

    # --- Entregable 2 (predicción por cuota, sin mora previa, GPS hasta 8 nov) ---
    gps_e2 = cargar_gps_diario(hasta=FIN_GPS)
    r2 = entrenar_y_predecir_cuota(cuotas, gps_e2, CORTE_FINAL, politica, dias_extra_gps=7)
    pred_e2: pd.DataFrame = r2["predicciones"]
    prob_por_cuota = dict(zip(zip(pred_e2["contrato"], pred_e2["n_cuota"]), pred_e2["prob_e2"]))
    # Respaldo para cuotas que el modelo E2 no cubre (contratos en mora al corte, que una plantilla
    # subida sí puede pedir): la probabilidad por cuota del modelo E1.
    prob_cuota_e1 = dict(zip(zip(pred["contrato"], pred["n_cuota"]), pred["prob_pulso"]))
    p_cuota = ruta_plantilla(PLANTILLA_CUOTA)
    if p_cuota is not None:
        df_e2 = pd.read_csv(p_cuota, encoding="utf-8-sig", dtype={"codigo_cliente": str})
        df_e2["probabilidad"] = [
            float(prob_por_cuota.get((c, int(n)), prob_cuota_e1.get((c, int(n)), float("nan"))))
            for c, n in zip(df_e2["codigo_cliente"], df_e2["n_cuota"])
        ]
        df_e2["probabilidad"] = _prob(df_e2["probabilidad"])
        df_e2.to_csv(SALIDA_CUOTA, **FORMATO_ENTREGA)
    else:
        pred_e2[["contrato", "n_cuota", "vence", "prob_e2"]] \
            .assign(vence=pred_e2["vence"].dt.date, prob_e2=_prob(pred_e2["prob_e2"])) \
            .rename(columns={"contrato": "codigo_cliente", "vence": "fecha_esperada", "prob_e2": "probabilidad"}) \
            .to_csv(SALIDA_CUOTA, **FORMATO_ENTREGA)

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
        "unidades_con_gps": int(gps_e1["codigo"].nunique()) if len(gps_e1) else 0,
        "unidades_con_gps_semana_nueva": int(gps_e2[gps_e2["dia"] > pd.Timestamp(CORTE_FINAL)]["codigo"].nunique()) if len(gps_e2) else 0,
        "entregable_2": r2["metricas"],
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

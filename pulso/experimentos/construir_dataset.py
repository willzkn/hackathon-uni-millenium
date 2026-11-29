"""Congela el dataset de comparación: una fila por contrato y corte, solo contratos con GPS.

  cd pulso/backend && .venv/Scripts/python ../experimentos/construir_dataset.py

Escribe en experimentos/:
  dataset.parquet   variables de pagos (VARS_PAGO), de GPS (VARS_GPS) y etiquetas
  cortes.json       cortes de entrenamiento y validación, y la regla de etiquetas conocidas
  manifiesto.json   unidades usadas, cobertura de GPS, hash del dataset, si es preliminar

Etiquetas (columna y_al_AAAA-MM-DD): lo que se sabía en esa fecha. y_final = lo que se sabe al
1 nov. Para entrenar en un corte de validación V solo se usan cortes C con C + 14 + 7 <= V y la
columna y_al_V. Nada de lo que hay aquí mira datos posteriores al corte de cada fila.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "backend"))

import pandas as pd  # noqa: E402

from pipeline import almacen  # noqa: E402
from pipeline.config import CORTE_FINAL  # noqa: E402
from pipeline.datos import cargar_cuotas, cargar_gps_diario  # noqa: E402
from pipeline.reglas import cargar_politica  # noqa: E402
from pipeline.variables import VARS_GPS, VARS_PAGO, construir_contratos, etiqueta_contratos  # noqa: E402

PRIMER_CORTE = date(2026, 9, 6)


def cortes(politica) -> dict:
    a = politica["alerta"]
    espera = a["ventana_dias"] + a["dias_atraso"]           # días hasta que la etiqueta se conoce
    todos, d = [], PRIMER_CORTE
    while d + timedelta(days=espera) <= CORTE_FINAL:         # etiqueta final conocida al 1 nov
        todos.append(d)
        d += timedelta(days=7)
    # Un corte de validación V necesita al menos un corte de entrenamiento con etiqueta conocida en V.
    validacion = [v for v in todos if any(c + timedelta(days=espera) <= v for c in todos)]
    return {"todos": [c.isoformat() for c in todos], "validacion": [v.isoformat() for v in validacion],
            "espera_etiqueta_dias": espera, "ventana_dias": a["ventana_dias"], "dias_atraso": a["dias_atraso"],
            "regla": "entrenar en V con cortes C tales que C + espera <= V, usando la columna y_al_V"}


def main():
    politica = cargar_politica()
    cuotas = cargar_cuotas()
    gps = cargar_gps_diario()
    c = cortes(politica)
    fechas_etiqueta = sorted(set(c["todos"]) | {CORTE_FINAL.isoformat()})

    partes = []
    for corte in map(date.fromisoformat, c["todos"]):
        t = construir_contratos(cuotas, gps, corte, politica)
        t = t[t["tiene_gps"]].copy()
        for f in fechas_etiqueta:
            if date.fromisoformat(f) >= corte:  # antes del corte no tiene sentido
                t[f"y_al_{f}"] = t["contrato"].map(etiqueta_contratos(cuotas, corte, date.fromisoformat(f), politica))
        t["y_final"] = t[f"y_al_{CORTE_FINAL.isoformat()}"]
        partes.append(t)
    ds = pd.concat(partes, ignore_index=True)
    ds["corte"] = pd.to_datetime(ds["corte"]).dt.date.astype(str)
    ds = ds.sort_values(["corte", "contrato"]).reset_index(drop=True)

    ds.to_parquet(AQUI / "dataset.parquet", index=False)
    (AQUI / "cortes.json").write_text(json.dumps(c, indent=2), encoding="utf-8")

    unidades_excel = set(cuotas["codigo"].dropna().unique())
    con_gps = sorted(almacen.unidades_cargadas() & unidades_excel)
    h = hashlib.sha256(pd.util.hash_pandas_object(ds, index=False).values.tobytes()).hexdigest()
    manifiesto = {
        "unidades_con_gps": len(con_gps), "unidades_total": len(unidades_excel),
        "cobertura": round(len(con_gps) / len(unidades_excel), 3),
        "preliminar": len(con_gps) < len(unidades_excel),
        "filas": len(ds), "contratos": int(ds["contrato"].nunique()),
        "positivos_final": int(ds["y_final"].sum()),
        "positivos_nuevos_final": int(ds.loc[ds["nuevo"], "y_final"].sum()),
        "vars_pago": VARS_PAGO, "vars_gps": VARS_GPS,
        "sha256_dataset": h, "unidades": con_gps,
    }
    (AQUI / "manifiesto.json").write_text(json.dumps(manifiesto, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in manifiesto.items() if k not in ("unidades", "vars_pago", "vars_gps")},
                     indent=2))


if __name__ == "__main__":
    main()

"""[3] Dos modelos: base (solo pagos) y PULSO (pagos + uso del vehículo).

Validación respetando el tiempo: se entrena con cortes cuyas etiquetas ya se conocían
en la fecha de validación, y se mide en un corte posterior.
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .datos import etiqueta
from .variables import VARS_PAGO, VARS_USO, construir, cortes_entrenamiento

PRIMER_CORTE = date(2026, 9, 6)


# `gps_disponible` no entra al modelo: solo dice qué unidades se descargaron, y como se descargan
# primero las más riesgosas, el modelo aprendería "tener GPS = atrasarse" (sesgo de selección).
VARS_USO_MODELO = [v for v in VARS_USO if v != "gps_disponible"]


def _modelo(vars_uso: list[str]):
    # Pagos: imputación con indicador de faltante (un faltante de pagos sí es información).
    # Uso: imputación sin indicador, por el mismo sesgo de selección.
    pasos = [("pagos", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True), VARS_PAGO)]
    if vars_uso:
        pasos.append(("uso", SimpleImputer(strategy="median", keep_empty_features=True), vars_uso))
    return make_pipeline(ColumnTransformer(pasos), StandardScaler(),
                         LogisticRegression(max_iter=2000, C=0.5))  # sin reponderar: probabilidades calibradas


def captura_top(y: np.ndarray, p: np.ndarray, pct: float) -> float:
    """Qué parte de los atrasos reales quedó dentro del `pct` % de mayor riesgo."""
    if y.sum() == 0:
        return float("nan")
    k = max(1, int(round(len(p) * pct / 100)))
    top = np.argsort(-p, kind="stable")[:k]
    return float(y[top].sum() / y.sum())


def _dataset(cuotas, gps, cortes, politica, corte_etiquetas):
    from .datos import estado_al_corte
    # Las etiquetas se calculan con lo que se sabía en `corte_etiquetas`, no con el archivo completo.
    vista = estado_al_corte(cuotas, corte_etiquetas)
    y = etiqueta(vista, politica["alerta"]["dias_atraso"], corte_etiquetas)
    mapa = dict(zip(zip(cuotas["contrato"], cuotas["n_cuota"]), y))
    partes = []
    for c in cortes:
        t = construir(cuotas, gps, c, politica)
        t["y"] = [mapa.get(k, np.nan) for k in zip(t["contrato"], t["n_cuota"])]
        partes.append(t)
    d = pd.concat(partes, ignore_index=True)
    return d[d["y"].notna()]


def ultimo_corte_con_etiquetas(hasta: date, politica: dict) -> date:
    """Último domingo cuyo objetivo completo ya tiene etiqueta conocida en `hasta`."""
    a = politica["alerta"]
    limite = hasta - timedelta(days=a["ventana_dias"] + a["dias_atraso"])
    return limite - timedelta(days=(limite.weekday() + 1) % 7)


def entrenar_y_predecir(cuotas, gps, corte_final: date, politica: dict) -> dict:
    pct = politica["alerta"]["porcentaje_cola"]
    corte_val = ultimo_corte_con_etiquetas(corte_final, politica)
    fin_train = ultimo_corte_con_etiquetas(corte_val, politica)
    train = _dataset(cuotas, gps, cortes_entrenamiento(PRIMER_CORTE, fin_train), politica, corte_val)
    val = _dataset(cuotas, gps, [corte_val], politica, corte_final)
    todo = _dataset(cuotas, gps, cortes_entrenamiento(PRIMER_CORTE, corte_val), politica, corte_final)
    pred = construir(cuotas, gps, corte_final, politica)

    # El uso entra al modelo solo si hay GPS para una parte suficiente del entrenamiento.
    minima = (politica.get("modelo") or {}).get("cobertura_gps_minima", 0.5)
    cobertura = float(todo["gps_disponible"].mean()) if len(todo) else 0.0
    con_gps = cobertura >= minima
    modelos = {"base": [], "pulso": VARS_USO_MODELO if con_gps else []}

    metricas = {"corte_validacion": corte_val.isoformat(), "filas_train": len(train), "filas_val": len(val),
                "positivos_val": int(val["y"].sum()), "porcentaje_cola": pct,
                "cobertura_gps_entrenamiento": cobertura, "cobertura_gps_minima": minima, "gps_en_modelo": con_gps,
                "cobertura_gps_val": float(val["gps_disponible"].mean()) if len(val) else 0.0}

    # --- Validación temporal ---
    for nombre, uso in modelos.items():
        if train["y"].nunique() < 2 or val.empty:
            metricas[f"captura_{nombre}"] = None
            continue
        m = _modelo(uso).fit(train[VARS_PAGO + uso], train["y"])
        metricas[f"captura_{nombre}"] = captura_top(val["y"].to_numpy(),
                                                    m.predict_proba(val[VARS_PAGO + uso])[:, 1], pct)

    # --- Modelo final con todas las etiquetas conocidas al corte ---
    for nombre, uso in modelos.items():
        m = _modelo(uso).fit(todo[VARS_PAGO + uso], todo["y"])
        pred[f"prob_{nombre}"] = m.predict_proba(pred[VARS_PAGO + uso])[:, 1]
        if nombre == "pulso":
            nombres = m[0].get_feature_names_out()
            metricas["pesos"] = {str(n).split("__")[-1]: round(float(w), 3) for n, w in zip(nombres, m[-1].coef_[0])}
    metricas["filas_entrenamiento_final"] = len(todo)
    metricas["tasa_atraso_historica"] = float(todo["y"].mean())
    return {"predicciones": pred, "metricas": metricas}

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

from .datos import contratos_en_mora_al_corte, etiqueta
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


def _dataset(cuotas, gps, cortes, politica, corte_etiquetas, excluir_mora: bool = False,
             dias_extra_gps: int = 0):
    from .datos import estado_al_corte
    # Las etiquetas se calculan con lo que se sabía en `corte_etiquetas`, no con el archivo completo.
    vista = estado_al_corte(cuotas, corte_etiquetas)
    dias_atraso = politica["alerta"]["dias_atraso"]
    y = etiqueta(vista, dias_atraso, corte_etiquetas)
    mapa = dict(zip(zip(cuotas["contrato"], cuotas["n_cuota"]), y))
    partes = []
    for c in cortes:
        c_gps = c + timedelta(days=dias_extra_gps) if dias_extra_gps else c
        t = construir(cuotas, gps, c, politica, corte_gps=c_gps)
        if excluir_mora:
            en_mora = contratos_en_mora_al_corte(cuotas, c, dias=dias_atraso)
            t = t[~t["contrato"].isin(en_mora)]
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


def _candidatos_e2(vars_uso: list[str]) -> list[tuple[str, object]]:
    """Modelos candidatos para Entregable 2 (cuotas de contratos sin mora previa)."""
    cands: list[tuple[str, object]] = []
    for c_val in (0.1, 0.5, 1.0):
        pasos = [("pagos", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True), VARS_PAGO)]
        if vars_uso:
            pasos.append(("uso", SimpleImputer(strategy="median", keep_empty_features=True), vars_uso))
        cands.append((f"logreg_C{c_val}", make_pipeline(
            ColumnTransformer(pasos), StandardScaler(), LogisticRegression(max_iter=2000, C=c_val)
        )))
    try:
        from lightgbm import LGBMClassifier
        for depth in (2, 3):
            pasos = [("pagos", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True), VARS_PAGO)]
            if vars_uso:
                pasos.append(("uso", SimpleImputer(strategy="median", keep_empty_features=True), vars_uso))
            cands.append((f"lgbm_d{depth}", make_pipeline(
                ColumnTransformer(pasos),
                LGBMClassifier(max_depth=depth, num_leaves=2**depth, n_estimators=80, learning_rate=0.05,
                               min_child_samples=25, subsample=0.8, colsample_bytree=0.8,
                               random_state=42, verbose=-1)
            )))
    except ImportError:
        pass
    return cands


def entrenar_y_predecir_cuota(cuotas, gps_ext, corte_final: date, politica: dict,
                              dias_extra_gps: int = 7) -> dict:
    """Entregable 2: predicción a nivel cuota (2–15 nov) excluyendo contratos en mora al corte.

    - Aplica la regla exacta de Millennium (`contratos_en_mora_al_corte`) en entrenamiento,
      validación y predicción para alinear distribución y optimizar Recall@20% en nuevos atrasos.
    - Incorpora la semana adicional de GPS (`corte_gps = corte + dias_extra_gps`) de forma simétrica
      entre cortes históricos y el corte final (1 nov → GPS hasta 8 nov).
    """
    pct = politica["alerta"]["porcentaje_cola"]
    dias_atraso = politica["alerta"]["dias_atraso"]
    corte_val = ultimo_corte_con_etiquetas(corte_final, politica)
    fin_train = ultimo_corte_con_etiquetas(corte_val, politica)

    train = _dataset(cuotas, gps_ext, cortes_entrenamiento(PRIMER_CORTE, fin_train), politica, corte_val,
                     excluir_mora=True, dias_extra_gps=dias_extra_gps)
    val = _dataset(cuotas, gps_ext, [corte_val], politica, corte_final,
                   excluir_mora=True, dias_extra_gps=dias_extra_gps)
    todo = _dataset(cuotas, gps_ext, cortes_entrenamiento(PRIMER_CORTE, corte_val), politica, corte_final,
                    excluir_mora=True, dias_extra_gps=dias_extra_gps)

    en_mora_final = contratos_en_mora_al_corte(cuotas, corte_final, dias=dias_atraso)
    pred = construir(cuotas, gps_ext, corte_final, politica,
                     corte_gps=corte_final + timedelta(days=dias_extra_gps))
    pred = pred[~pred["contrato"].isin(en_mora_final)].reset_index(drop=True)

    minima = (politica.get("modelo") or {}).get("cobertura_gps_minima", 0.5)
    cobertura = float(todo["gps_disponible"].mean()) if len(todo) else 0.0
    con_gps = cobertura >= minima
    uso_activo = VARS_USO_MODELO if con_gps else []

    resultados_val: dict[str, float | None] = {}
    mejor_nombre, mejor_score = "logreg_C0.5", -1.0
    for nombre, mod in _candidatos_e2(uso_activo):
        if train["y"].nunique() < 2 or val.empty:
            resultados_val[nombre] = None
            continue
        mod.fit(train[VARS_PAGO + uso_activo], train["y"])
        sc = captura_top(val["y"].to_numpy(), mod.predict_proba(val[VARS_PAGO + uso_activo])[:, 1], pct)
        resultados_val[nombre] = round(float(sc), 4) if not np.isnan(sc) else None
        if not np.isnan(sc) and sc > mejor_score:
            mejor_score, mejor_nombre = sc, nombre

    # Referencia base (solo pagos con LogReg C=0.5) para comparar frente al ganador
    captura_base_e2 = None
    if train["y"].nunique() >= 2 and not val.empty:
        m_base = _modelo([]).fit(train[VARS_PAGO], train["y"])
        captura_base_e2 = captura_top(val["y"].to_numpy(), m_base.predict_proba(val[VARS_PAGO])[:, 1], pct)

    # Entrenamiento final del modelo ganador con todos los cortes elegibles
    ganador = dict(_candidatos_e2(uso_activo))[mejor_nombre]
    ganador.fit(todo[VARS_PAGO + uso_activo], todo["y"])
    pred["prob_e2"] = ganador.predict_proba(pred[VARS_PAGO + uso_activo])[:, 1]

    metricas = {
        "corte_validacion": corte_val.isoformat(),
        "filas_train_e2": len(train),
        "filas_val_e2": len(val),
        "positivos_val_e2": int(val["y"].sum()),
        "filas_pred_e2": len(pred),
        "contratos_pred_e2": int(pred["contrato"].nunique()),
        "cobertura_gps_entrenamiento_e2": cobertura,
        "cobertura_gps_pred_e2": float(pred["gps_disponible"].mean()) if len(pred) else 0.0,
        "gps_en_modelo_e2": con_gps,
        "modelo_elegido_e2": mejor_nombre,
        "captura_base_e2": round(float(captura_base_e2), 4) if captura_base_e2 is not None else None,
        "captura_elegido_e2": round(float(mejor_score), 4) if mejor_score >= 0 else None,
        "candidatos_val_e2": resultados_val,
    }
    return {"predicciones": pred, "metricas": metricas}

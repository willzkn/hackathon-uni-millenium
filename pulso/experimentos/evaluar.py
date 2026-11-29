"""Evaluación común para los tres enfoques. NO modificar desde los enfoques.

Uso desde experimentos/<enfoque>/correr.py:

    from evaluar import evaluar
    evaluar("solo_pagos", VARIABLES, Path(__file__).parent)

Reglas (iguales para todos):
- Mismas filas: dataset.parquet (solo contratos con GPS), mismos cortes (cortes.json), semilla 42.
- Para cada corte de validación V se entrena con los cortes C tales que C + espera <= V y con la
  etiqueta tal como se conocía en V (columna y_al_V). Se valida con y_final de las filas de V.
- Configuraciones: regresión logística C = 0.1, 0.5, 1 y LightGBM profundidad 2 y 3.
- La configuración se elige SIN mirar la validación: validación cruzada interna de 5 grupos por
  contrato, solo sobre las filas de entrenamiento de ese V. Se reportan todas las configuraciones.
- Métrica principal: % de atrasos NUEVOS (contratos sin atraso abierto de 7+ días al corte)
  capturados en el 20 % de mayor riesgo. Además: captura total, precisión, positivos, IC 95 %
  bootstrap por contrato (1000 remuestreos) y azar (= 20 %).
"""
from __future__ import annotations

import json
import warnings
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
SEMILLA = 42
PCT = 20
N_BOOT = 1000
CONFIGS = {
    "lr_C0.1": ("lr", {"C": 0.1}),
    "lr_C0.5": ("lr", {"C": 0.5}),
    "lr_C1": ("lr", {"C": 1.0}),
    "lgbm_d2": ("lgbm", {"max_depth": 2}),
    "lgbm_d3": ("lgbm", {"max_depth": 3}),
}


def cargar():
    ds = pd.read_parquet(AQUI / "dataset.parquet")
    cortes = json.loads((AQUI / "cortes.json").read_text(encoding="utf-8"))
    manifiesto = json.loads((AQUI / "manifiesto.json").read_text(encoding="utf-8"))
    return ds, cortes, manifiesto


def modelo(tipo: str, params: dict):
    if tipo == "lr":
        from sklearn.impute import SimpleImputer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        return make_pipeline(SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
                             StandardScaler(), LogisticRegression(max_iter=5000, random_state=SEMILLA, **params))
    import lightgbm as lgb
    d = params["max_depth"]
    return lgb.LGBMClassifier(max_depth=d, num_leaves=2 ** d, n_estimators=200, learning_rate=0.05,
                              min_child_samples=20, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                              random_state=SEMILLA, n_jobs=1, verbose=-1)


def _ajustar_predecir(tipo, params, Xtr, ytr, Xte) -> np.ndarray:
    if len(np.unique(ytr)) < 2:
        return np.full(len(Xte), float(np.mean(ytr)) if len(ytr) else 0.0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        m = modelo(tipo, params).fit(Xtr, ytr)
        return m.predict_proba(Xte)[:, 1]


# ---------------- Métricas ----------------

def top_k(n: int, pct: float = PCT) -> int:
    return max(1, int(round(n * pct / 100)))


def metricas(y: np.ndarray, p: np.ndarray, nuevo: np.ndarray, pct: float = PCT) -> dict:
    """Captura de atrasos nuevos (principal), captura total, precisión y conteos."""
    y, p, nuevo = np.asarray(y, float), np.asarray(p, float), np.asarray(nuevo, bool)
    k = top_k(len(y), pct)
    orden = np.argsort(-p, kind="stable")
    arriba = np.zeros(len(y), bool)
    arriba[orden[:k]] = True
    pos, pos_n = y == 1, (y == 1) & nuevo
    return {
        "filas": int(len(y)), "en_top": int(k),
        "positivos": int(pos.sum()), "positivos_nuevos": int(pos_n.sum()),
        "captura_nuevos": float((pos_n & arriba).sum() / pos_n.sum()) if pos_n.sum() else None,
        "captura_total": float((pos & arriba).sum() / pos.sum()) if pos.sum() else None,
        "precision_top": float((pos & arriba).sum() / k),
        "azar": pct / 100,
    }


def bootstrap(df: pd.DataFrame, pct: float = PCT, n: int = N_BOOT, semilla: int = SEMILLA) -> dict:
    """IC 95 % por contrato: se remuestrean contratos (con todas sus filas) con reemplazo.

    `df` tiene columnas contrato, corte, y, p, nuevo. El top 20 % se calcula dentro de cada corte.
    """
    rng = np.random.default_rng(semilla)
    contratos = df["contrato"].unique()
    grupos = {c: g for c, g in df.groupby("contrato")}
    vals_n, vals_t = [], []
    for _ in range(n):
        m = pd.concat([grupos[c] for c in rng.choice(contratos, len(contratos), replace=True)], ignore_index=True)
        r = metricas_por_corte(m, pct)
        if r["captura_nuevos"] is not None:
            vals_n.append(r["captura_nuevos"])
        if r["captura_total"] is not None:
            vals_t.append(r["captura_total"])
    ic = lambda v: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] if v else None  # noqa: E731
    return {"ic95_captura_nuevos": ic(vals_n), "ic95_captura_total": ic(vals_t), "remuestreos": n}


def metricas_por_corte(df: pd.DataFrame, pct: float = PCT) -> dict:
    """Agrega varios cortes: el top 20 % se elige DENTRO de cada corte y luego se suman capturas."""
    tot = {"filas": 0, "en_top": 0, "positivos": 0, "positivos_nuevos": 0, "cap_n": 0, "cap_t": 0}
    for _, g in df.groupby("corte"):
        y, p, nv = g["y"].to_numpy(float), g["p"].to_numpy(float), g["nuevo"].to_numpy(bool)
        k = top_k(len(y), pct)
        arriba = np.zeros(len(y), bool)
        arriba[np.argsort(-p, kind="stable")[:k]] = True
        tot["filas"] += len(y)
        tot["en_top"] += k
        tot["positivos"] += int((y == 1).sum())
        tot["positivos_nuevos"] += int(((y == 1) & nv).sum())
        tot["cap_n"] += int(((y == 1) & nv & arriba).sum())
        tot["cap_t"] += int(((y == 1) & arriba).sum())
    return {
        **{k: tot[k] for k in ("filas", "en_top", "positivos", "positivos_nuevos")},
        "captura_nuevos": tot["cap_n"] / tot["positivos_nuevos"] if tot["positivos_nuevos"] else None,
        "captura_total": tot["cap_t"] / tot["positivos"] if tot["positivos"] else None,
        "precision_top": tot["cap_t"] / tot["en_top"] if tot["en_top"] else None,
        "azar": pct / 100,
    }


# ---------------- Selección sin mirar la validación ----------------

def elegir_config(train: pd.DataFrame, variables: list[str], ycol: str) -> tuple[str, dict]:
    """CV interna de 5 grupos por contrato SOLO con filas de entrenamiento. Criterio: captura total top 20 %."""
    from sklearn.model_selection import GroupKFold
    contratos = train["contrato"].to_numpy()
    n_grupos = min(5, len(np.unique(contratos)))
    puntajes = {}
    for nombre, (tipo, params) in CONFIGS.items():
        if n_grupos < 2 or train[ycol].nunique() < 2:
            puntajes[nombre] = None
            continue
        partes = []
        for tr, te in GroupKFold(n_splits=n_grupos).split(train, groups=contratos):
            a, b = train.iloc[tr], train.iloc[te]
            p = _ajustar_predecir(tipo, params, a[variables], a[ycol].to_numpy(), b[variables])
            partes.append(pd.DataFrame({"contrato": b["contrato"], "corte": b["corte"], "y": b[ycol],
                                        "p": p, "nuevo": b["nuevo"]}))
        puntajes[nombre] = metricas_por_corte(pd.concat(partes), PCT)["captura_total"]
    validos = {k: v for k, v in puntajes.items() if v is not None}
    # Empate o sin datos: la configuración más simple (orden de CONFIGS).
    elegida = max(validos, key=lambda k: (validos[k], -list(CONFIGS).index(k))) if validos else "lr_C0.5"
    return elegida, puntajes


# ---------------- Ejecución ----------------

def evaluar(enfoque: str, variables: list[str], salida: Path) -> dict:
    ds, cortes, manifiesto = cargar()
    faltan = [v for v in variables if v not in ds.columns]
    if faltan:
        raise ValueError(f"Variables que no están en el dataset: {faltan}")
    espera = timedelta(days=cortes["espera_etiqueta_dias"])
    salida.mkdir(parents=True, exist_ok=True)

    por_corte, predicciones = [], []
    for v in cortes["validacion"]:
        V = date.fromisoformat(v)
        ycol = f"y_al_{v}"
        cortes_tr = [c for c in cortes["todos"] if date.fromisoformat(c) + espera <= V]
        train = ds[ds["corte"].isin(cortes_tr)]
        train = train[train[ycol].notna()]
        val = ds[(ds["corte"] == v) & ds["y_final"].notna()]
        elegida, puntajes_cv = elegir_config(train, variables, ycol)
        fila = {"corte": v, "cortes_entrenamiento": cortes_tr, "filas_entrenamiento": len(train),
                "positivos_entrenamiento": int(train[ycol].sum()), "config_elegida": elegida,
                "cv_interna": puntajes_cv, "configs": {}}
        for nombre, (tipo, params) in CONFIGS.items():
            p = _ajustar_predecir(tipo, params, train[variables], train[ycol].to_numpy(), val[variables])
            fila["configs"][nombre] = metricas(val["y_final"], p, val["nuevo"])
            predicciones.append(pd.DataFrame({"enfoque": enfoque, "config": nombre, "corte": v,
                                              "contrato": val["contrato"].to_numpy(), "y": val["y_final"].to_numpy(),
                                              "nuevo": val["nuevo"].to_numpy(), "p": p,
                                              "elegida": nombre == elegida}))
        fila["elegida"] = fila["configs"][elegida]
        por_corte.append(fila)

    preds = pd.concat(predicciones, ignore_index=True)
    preds.to_parquet(salida / "predicciones.parquet", index=False)
    elegidas = preds[preds["elegida"]]
    resumen = {"enfoque": enfoque, "variables": variables, "sha256_dataset": manifiesto["sha256_dataset"],
               "preliminar": manifiesto["preliminar"], "unidades_con_gps": manifiesto["unidades_con_gps"],
               "global_elegida": {**metricas_por_corte(elegidas), **bootstrap(elegidas)},
               "global_por_config": {c: metricas_por_corte(preds[preds["config"] == c]) for c in CONFIGS},
               "por_corte": por_corte}
    (salida / "resultados.json").write_text(json.dumps(resumen, indent=2, ensure_ascii=False), encoding="utf-8")
    return resumen

"""[2] Variables con corte temporal estricto.

Todo se calcula con `estado_al_corte` (pagos) y con días de GPS <= corte. Una fila por
cuota a predecir: las que vencen en (corte, corte + ventana].
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

from .datos import estado_al_corte

VARS_PAGO = [
    "atraso_prom", "atraso_ult2", "tendencia_atraso", "pct_atraso7", "pendientes",
    "atraso_abierto_max", "parciales_4", "dias_primer_pago_prom", "deriva_primer_pago",
    "fraccionadas", "n_cuotas_hist", "dias_hasta_venc", "pago_adelantado",
]
VARS_USO = [
    "gps_disponible", "km_dia7", "ratio_km7", "ratio_horas7", "dias_trab7",
    "horas_silencio7", "pct_noche7", "km_dia14", "ratio_km14",
    "ev_desconexion7", "ev_manipulacion7", "bruscos_100km7",
]

# Variables de GPS por contrato y corte (solo salen del API). No usan pagos ni semanas puntuales.
VARS_GPS = [
    "dias_senal7", "km_dia7", "horas_dia7", "dias_trab7",
    "km_dia_prev", "horas_dia_prev", "dias_senal_prev",
    "cambio_km", "cambio_horas", "cambio_dias_trab",
    "pct_noche7", "horas_silencio7", "ev_desconexion7", "bruscos_100km7",
    "ev_exceso7", "min_exceso_100km7", "vel_max7",
]
VENTANA_RECIENTE = 7   # días que terminan en el corte
VENTANA_PREVIA = 21    # días anteriores a la reciente (hasta 21)
MIN_SENAL_PREVIA = 7   # días-equivalentes con señal para que la comparación cuente


def _pagos(cuotas: pd.DataFrame, corte: date) -> tuple[pd.DataFrame, pd.DataFrame]:
    v = estado_al_corte(cuotas, corte)
    c = pd.Timestamp(corte)
    hist = v[v["vence"] <= c].copy()
    hist["atraso_conocido"] = hist["atraso"].fillna(hist["atraso_abierto"])

    def por_contrato(g: pd.DataFrame) -> pd.Series:
        a = g["atraso_conocido"]
        dp = g["dias_primer_pago"]
        ult2, prev4 = a.iloc[-2:], a.iloc[-6:-2]
        return pd.Series({
            "atraso_prom": a.mean(),
            "atraso_ult2": ult2.mean(),
            "tendencia_atraso": ult2.mean() - prev4.mean() if len(prev4) else 0.0,
            "pct_atraso7": (a >= 7).mean(),
            "pendientes": int((~g["pagada"]).sum()),
            "atraso_abierto_max": g["atraso_abierto"].max() if g["atraso_abierto"].notna().any() else 0.0,
            "parciales_4": int(g["parcial"].iloc[-4:].sum()),
            "dias_primer_pago_prom": dp.mean(),
            "deriva_primer_pago": (dp.iloc[-2:].mean() - dp.iloc[-6:-2].mean())
            if dp.iloc[-6:-2].notna().any() and dp.iloc[-2:].notna().any() else 0.0,
            "fraccionadas": int(g["fraccionada"].sum()),
            "n_cuotas_hist": len(g),
        })

    resumen = hist.groupby("contrato").apply(por_contrato, include_groups=False)
    return v, resumen


def _umbral_personal(gps_u: pd.DataFrame, hist_u: pd.DataFrame, corte: date, minimo: int) -> tuple[float, float]:
    """Mediana de km/día y horas/día en las semanas (lun-dom) cuya cuota se pagó puntual."""
    if gps_u.empty:
        return np.nan, np.nan
    puntuales = hist_u[(hist_u["atraso"] <= 0) & hist_u["pagada"]]["vence"]
    semanas = {(d - pd.Timedelta(days=d.weekday())).normalize() for d in puntuales}
    g = gps_u[gps_u["dia"] <= pd.Timestamp(corte)].copy()
    g["semana"] = g["dia"] - pd.to_timedelta(g["dia"].dt.day_of_week, unit="D")
    g = g[g["semana"].isin(semanas)]
    filas = []
    for _, w in g.groupby("semana"):
        senal = dias_con_senal(w)  # misma normalización que _uso: el silencio no cuenta como 0 km
        if senal >= MIN_DIAS_SENAL_SEMANA:
            filas.append((w["km"].sum() / senal, w["horas_mov"].sum() / senal))
    if len(filas) < minimo:
        return np.nan, np.nan
    km, horas = zip(*filas)
    return float(np.median(km)), float(np.median(horas))


MIN_DIAS_SENAL_SEMANA = 3.0
RATIO_MAX = 3.0  # usar el auto 3× más de lo habitual ya es "mucho"; más allá es ruido del umbral


def dias_con_senal(w: pd.DataFrame) -> float:
    """Días-equivalentes con señal: 24 h por día descargado menos las horas en silencio."""
    return max(len(w) * 24 - float(w["horas_silencio"].sum()), 0.0) / 24


def _uso(gps: pd.DataFrame, estado: pd.DataFrame, corte: date, politica: dict,
         corte_gps: date | None = None) -> pd.DataFrame:
    c_pagos = pd.Timestamp(corte)
    c_gps = pd.Timestamp(corte_gps or corte)
    pu = politica["uso"]
    filas = []
    gps = gps[gps["dia"] <= c_gps]
    por_codigo = dict(tuple(gps.groupby("codigo")))
    hist = estado[estado["vence"] <= c_pagos]
    for codigo, hist_u in hist.groupby("codigo"):
        g = por_codigo.get(codigo, gps.iloc[0:0])
        umbral_km, umbral_h = _umbral_personal(g, hist_u, corte, pu["semanas_minimas_puntuales"])
        # Un umbral por debajo de un día trabajado no es un "nivel habitual de trabajo": dividir por
        # ~0 km/día daba ratios de miles y hundía la probabilidad a 0. Sin umbral → se usa km/día.
        if not (umbral_km >= pu["dia_trabajado_km"]):
            umbral_km, umbral_h = np.nan, np.nan
        fila = {"codigo": codigo, "umbral_km_dia": umbral_km, "umbral_horas_dia": umbral_h}
        for n in (7, 14):
            w = g[g["dia"] > c_gps - pd.Timedelta(days=n)]
            dias = len(w)
            fila[f"dias_gps{n}"] = dias
            # Las horas en silencio no cuentan como días de uso: se normaliza por horas con señal.
            senal = dias_con_senal(w)
            km_dia = w["km"].sum() / senal if senal >= 1 else np.nan
            fila[f"km_dia{n}"] = km_dia
            fila[f"ratio_km{n}"] = min(km_dia / umbral_km, RATIO_MAX) if umbral_km > 0 else np.nan
            if n == 7:
                h_dia = w["horas_mov"].sum() / senal if senal >= 1 else np.nan
                fila["ratio_horas7"] = min(h_dia / umbral_h, RATIO_MAX) if umbral_h > 0 else np.nan
                fila["dias_trab7"] = int((w["km"] >= pu["dia_trabajado_km"]).sum()) if dias else np.nan
                fila["horas_silencio7"] = w["horas_silencio"].sum() if dias else np.nan
                fila["pct_noche7"] = w["km_noche"].sum() / w["km"].sum() if w["km"].sum() > 0 else np.nan
                fila["ev_desconexion7"] = float(w["ev_desconexion"].sum()) if dias else np.nan
                fila["ev_manipulacion7"] = float(w["ev_manipulacion"].sum()) if dias else np.nan
                fila["bruscos_100km7"] = (100 * w["ev_bruscos"].sum() / w["km"].sum()
                                          if w["km"].sum() >= 20 else np.nan)
        fila["gps_disponible"] = float(fila["dias_gps7"] > 0)
        filas.append(fila)
    return pd.DataFrame(filas)


def construir(cuotas: pd.DataFrame, gps: pd.DataFrame, corte: date, politica: dict,
              corte_gps: date | None = None) -> pd.DataFrame:
    """Tabla de variables para las cuotas que vencen en la ventana posterior al corte."""
    ventana = politica["alerta"]["ventana_dias"]
    c = pd.Timestamp(corte)
    estado, resumen = _pagos(cuotas, corte)
    objetivo = estado[(estado["vence"] > c) & (estado["vence"] <= c + pd.Timedelta(days=ventana))].copy()
    objetivo["dias_hasta_venc"] = (objetivo["vence"] - c).dt.days
    objetivo["pago_adelantado"] = objetivo["primer_pago"].notna().astype(float)
    tabla = objetivo[["contrato", "codigo", "n_cuota", "vence", "dias_hasta_venc", "pago_adelantado"]] \
        .merge(resumen, left_on="contrato", right_index=True, how="left") \
        .merge(_uso(gps, estado, corte, politica, corte_gps=corte_gps), on="codigo", how="left")
    tabla["gps_disponible"] = tabla["gps_disponible"].fillna(0.0)
    tabla["corte"] = c
    return tabla.reset_index(drop=True)


# ---------------- Nivel contrato × corte (experimentos y modelo final) ----------------

def _por_dia_senal(total: float, senal: float, minimo: float = 1.0) -> float:
    return total / senal if senal >= minimo else np.nan


def variables_gps(gps: pd.DataFrame, corte: date, politica: dict) -> pd.DataFrame:
    """Una fila por unidad con GPS descargado. Solo días <= corte.

    Reciente: los 7 días que terminan en el corte. Previa: hasta 21 días antes de esos, y
    solo cuenta si suma al menos 7 días-equivalentes con señal. Las tasas se dividen por días
    con señal (sin señal no es 0 km). Campos sin dato en la caché (p. ej. exceso de velocidad en
    cachés antiguas) quedan NaN.
    """
    c = pd.Timestamp(corte)
    umbral_km = politica["uso"]["dia_trabajado_km"]
    ini_rec = c - pd.Timedelta(days=VENTANA_RECIENTE - 1)
    ini_prev = ini_rec - pd.Timedelta(days=VENTANA_PREVIA)
    g = gps[(gps["dia"] <= c) & (gps["dia"] >= ini_prev)]
    filas = []
    for codigo, u in g.groupby("codigo"):
        rec, prev = u[u["dia"] >= ini_rec], u[u["dia"] < ini_rec]
        s_rec, s_prev = dias_con_senal(rec), dias_con_senal(prev)
        km_rec, km_prev = rec["km"].sum(), prev["km"].sum()
        senal_dia_rec = rec["horas_silencio"] < 24  # día con algo de señal
        senal_dia_prev = prev["horas_silencio"] < 24
        trab_rec = _por_dia_senal(((rec["km"] >= umbral_km) & senal_dia_rec).sum(), senal_dia_rec.sum())
        trab_prev = _por_dia_senal(((prev["km"] >= umbral_km) & senal_dia_prev).sum(), senal_dia_prev.sum(),
                                   MIN_SENAL_PREVIA)
        f = {
            "codigo": codigo,
            "dias_senal7": s_rec,
            "km_dia7": _por_dia_senal(km_rec, s_rec),
            "horas_dia7": _por_dia_senal(rec["horas_mov"].sum(), s_rec),
            "dias_trab7": trab_rec * 7 if not np.isnan(trab_rec) else np.nan,
            "km_dia_prev": _por_dia_senal(km_prev, s_prev, MIN_SENAL_PREVIA),
            "horas_dia_prev": _por_dia_senal(prev["horas_mov"].sum(), s_prev, MIN_SENAL_PREVIA),
            "dias_senal_prev": s_prev,
            "pct_noche7": rec["km_noche"].sum() / km_rec if km_rec > 0 else np.nan,
            "horas_silencio7": float(rec["horas_silencio"].sum()) if len(rec) else np.nan,
            "ev_desconexion7": float(rec["ev_desconexion"].sum()) if len(rec) else np.nan,
            "bruscos_100km7": 100 * rec["ev_bruscos"].sum() / km_rec if km_rec >= 20 else np.nan,
            # min_count=1: si la caché no tiene el campo (NaN), la suma queda NaN y no 0.
            "ev_exceso7": rec["ev_exceso"].sum(min_count=1) if len(rec) else np.nan,
            "min_exceso_100km7": (100 * rec["min_exceso"].sum(min_count=1) / km_rec) if km_rec >= 20 else np.nan,
            "vel_max7": rec["vel_max"].max() if len(rec) and s_rec > 0 else np.nan,
        }
        # Cambio relativo frente a los días previos (log-ratio suavizado; 0 = igual que antes).
        f["cambio_km"] = np.log((f["km_dia7"] + 10) / (f["km_dia_prev"] + 10))
        f["cambio_horas"] = np.log((f["horas_dia7"] + 0.5) / (f["horas_dia_prev"] + 0.5))
        f["cambio_dias_trab"] = trab_rec - trab_prev if not np.isnan(trab_prev) else np.nan
        filas.append(f)
    return pd.DataFrame(filas, columns=["codigo", *VARS_GPS])


def etiqueta_contratos(cuotas: pd.DataFrame, corte: date, conocido_al: date, politica: dict) -> pd.Series:
    """Por contrato: 1 si alguna cuota que vence en (corte, corte+ventana] llega a `dias_atraso`+.

    Se calcula con lo que se sabía en `conocido_al`. 0 solo si todas las cuotas tienen etiqueta 0;
    NaN si ninguna es 1 y alguna aún no se puede saber.
    """
    from .datos import etiqueta
    a = politica["alerta"]
    c = pd.Timestamp(corte)
    v = estado_al_corte(cuotas, conocido_al)
    y = etiqueta(v, a["dias_atraso"], conocido_al)
    en_ventana = (v["vence"] > c) & (v["vence"] <= c + pd.Timedelta(days=a["ventana_dias"]))
    d = pd.DataFrame({"contrato": v["contrato"][en_ventana], "y": y[en_ventana]})

    def agregar(s: pd.Series) -> float:
        if (s == 1).any():
            return 1.0
        return np.nan if s.isna().any() else 0.0

    return d.groupby("contrato")["y"].agg(agregar)


def construir_contratos(cuotas: pd.DataFrame, gps: pd.DataFrame, corte: date, politica: dict) -> pd.DataFrame:
    """Una fila por contrato con al menos una cuota en la ventana. Variables de pagos y de GPS."""
    por_cuota = construir(cuotas, gps.iloc[0:0] if gps.empty else gps, corte, politica)
    por_cuota = por_cuota.sort_values(["contrato", "vence"])
    primera = por_cuota.drop_duplicates("contrato")  # la cuota que vence primero define días al vencimiento
    tabla = primera[["contrato", "codigo", "corte", *VARS_PAGO]].copy()
    tabla["cuotas_en_ventana"] = tabla["contrato"].map(por_cuota["contrato"].value_counts())
    tabla = tabla.merge(variables_gps(gps, corte, politica), on="codigo", how="left")
    tabla["tiene_gps"] = tabla["codigo"].isin(set(gps["codigo"]))
    # "Atraso nuevo": el contrato no tenía ya una cuota abierta con dias_atraso+ al corte.
    tabla["nuevo"] = tabla["atraso_abierto_max"].fillna(0) < politica["alerta"]["dias_atraso"]
    return tabla.reset_index(drop=True)


def cortes_entrenamiento(primero: date, ultimo: date) -> list[date]:
    out, d = [], primero
    while d <= ultimo:
        out.append(d)
        d += timedelta(days=7)
    return out

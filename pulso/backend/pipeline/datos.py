"""[1] Limpieza: Excel de cuotas y resumen diario del GPS."""
from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

import pandas as pd

from .config import CORTE_FINAL, GPS_DIR, ruta_excel

COLUMNAS = {
    "Código de cliente": "contrato",
    "Código de unidad (API)": "codigo",
    "N° de cuota": "n_cuota",
    "Fecha esperada de pago": "vence",
    "N° de pagos": "n_pagos",
    "Fecha del primer pago": "primer_pago",
    "Fecha en que se completó": "completada",
    "Comentario": "comentario",
}


def _fecha(serie: pd.Series) -> pd.Series:
    """Convierte fechas de Excel (número o texto) y deja NaT en «Sin pagos…»/«No completada…»."""
    if pd.api.types.is_datetime64_any_dtype(serie):
        return serie.dt.normalize()
    if serie.map(lambda x: isinstance(x, (pd.Timestamp, date))).any():
        return pd.to_datetime(serie.map(lambda x: x if isinstance(x, (pd.Timestamp, date)) else None),
                              errors="coerce").dt.normalize()
    num = pd.to_numeric(serie, errors="coerce")
    desde_num = pd.to_datetime(num, unit="D", origin="1899-12-30", errors="coerce")
    desde_txt = pd.to_datetime(serie.where(num.isna()), format="mixed", dayfirst=True, errors="coerce")
    return desde_num.fillna(desde_txt).dt.normalize()


@lru_cache(maxsize=1)
def cargar_cuotas() -> pd.DataFrame:
    df = pd.read_excel(ruta_excel(), sheet_name="Cuotas y pagos")
    df = df.rename(columns=COLUMNAS)[list(COLUMNAS.values())]
    for c in ("vence", "primer_pago", "completada"):
        df[c] = _fecha(df[c])
    df["n_pagos"] = pd.to_numeric(df["n_pagos"], errors="coerce").fillna(0).astype(int)
    df["comentario"] = df["comentario"].fillna("").astype(str)
    df["refinanciada"] = df["comentario"].str.startswith("Refinanciada")
    df["fraccionada"] = df["comentario"].str.startswith("Fraccionada")
    return df.sort_values(["contrato", "vence"]).reset_index(drop=True)


def estado_al_corte(cuotas: pd.DataFrame, corte: date) -> pd.DataFrame:
    """Vista de las cuotas tal como se veían el día `corte` (sin mirar el futuro).

    - Un pago o una fecha de completado posterior al corte se borra.
    - «Refinanciada» cuenta como pagada solo si la cuota siguiente ya se pagó al corte.
    - El comentario «Fraccionada» solo se conoce si hubo algún pago antes del corte.
    """
    c = pd.Timestamp(corte)
    v = cuotas.copy()
    v["primer_pago"] = v["primer_pago"].where(v["primer_pago"] <= c)
    v["completada"] = v["completada"].where(v["completada"] <= c)
    siguiente_pagada = (v.groupby("contrato")["primer_pago"].shift(-1).notna())
    v["refinanciada"] = v["refinanciada"] & siguiente_pagada
    v["fraccionada"] = v["fraccionada"] & v["primer_pago"].notna()
    v["pagada"] = v["completada"].notna() | v["refinanciada"]
    v["atraso"] = (v["completada"] - v["vence"]).dt.days
    v.loc[v["refinanciada"] & v["completada"].isna(), "atraso"] = 0
    v["dias_primer_pago"] = (v["primer_pago"] - v["vence"]).dt.days
    abierta = ~v["pagada"] & (v["vence"] <= c)
    v["atraso_abierto"] = ((c - v["vence"]).dt.days).where(abierta)
    v["parcial"] = (v["primer_pago"].notna() & v["completada"].isna() & ~v["refinanciada"])
    return v


def etiqueta(cuotas: pd.DataFrame, umbral_dias: int, corte_etiquetas: date = CORTE_FINAL) -> pd.Series:
    """1 si la cuota llegó a `umbral_dias` o más de atraso. NaN si aún no se puede saber."""
    c = pd.Timestamp(corte_etiquetas)
    atraso_final = (cuotas["completada"] - cuotas["vence"]).dt.days
    atraso_final = atraso_final.where(~cuotas["refinanciada"], 0)
    y = (atraso_final >= umbral_dias).astype(float)
    sin_completar = cuotas["completada"].isna() & ~cuotas["refinanciada"]
    dias_vencida = (c - cuotas["vence"]).dt.days
    y[sin_completar] = (dias_vencida[sin_completar] >= umbral_dias).astype(float)
    # Sin completar y con menos de `umbral_dias` desde el vencimiento: aún no se sabe.
    y[sin_completar & (dias_vencida < umbral_dias)] = float("nan")
    # Completada tarde después del corte de etiquetas: imposible, el archivo corta el 1 nov.
    return y


def contratos_en_mora_al_corte(cuotas: pd.DataFrame, corte: date, dias: int = 7) -> set[str]:
    """Regla exacta del Entregable 2: contratos que al `corte` tenían al menos una cuota
    con fecha esperada <= corte - dias sin completar, incluidas las marcadas como 'Refinanciada'.
    """
    c = pd.Timestamp(corte)
    limite = c - pd.Timedelta(days=dias)
    comp = cuotas["completada"].where(cuotas["completada"] <= c)
    en_mora = (cuotas["vence"] <= limite) & comp.isna()
    return set(cuotas.loc[en_mora, "contrato"].unique())


# ---------- GPS ----------

def cargar_gps_diario(hasta: date | None = None) -> pd.DataFrame:
    """Una fila por unidad y día descargado del API. Días no descargados no aparecen (≠ 0 km).

    Los campos que una caché antigua no tiene quedan como NaN (sin dato), nunca como 0.
    Por defecto `hasta` es CORTE_FINAL (1 nov); pasar FIN_GPS para incluir la semana nueva (Entregable 2).
    """
    from . import almacen

    almacen.importar_pendientes()
    return almacen.leer(hasta=hasta)


def dias_entre(a: date, b: date):
    d = a
    while d <= b:
        yield d
        d += timedelta(days=1)

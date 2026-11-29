"""La regla que anula la solución si se rompe: ninguna variable puede usar datos posteriores al corte."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from pipeline.datos import estado_al_corte, etiqueta
from pipeline.reglas import cargar_politica
from pipeline.variables import VARS_PAGO, VARS_USO, construir

CORTE = date(2026, 10, 4)
POL = cargar_politica()


def _cuotas() -> pd.DataFrame:
    filas = []
    rng = np.random.default_rng(0)
    for k in range(6):
        for i in range(11):
            vence = pd.Timestamp("2026-08-31") + pd.Timedelta(days=7 * i)
            atraso = int(rng.integers(-2, 12))
            pago = vence + pd.Timedelta(days=atraso)
            filas.append({"contrato": f"CLI{k}", "codigo": f"AAAAAA000{k}", "n_cuota": i + 1, "vence": vence,
                          "n_pagos": 1, "primer_pago": pago, "completada": pago, "comentario": ""})
    df = pd.DataFrame(filas)
    df["refinanciada"] = False
    df["fraccionada"] = False
    return df


def _gps(cuotas) -> pd.DataFrame:
    dias = pd.date_range("2026-08-31", "2026-11-01")
    rng = np.random.default_rng(1)
    return pd.DataFrame([{"codigo": c, "dia": d, "km": float(rng.integers(0, 250)), "horas_mov": 6.0,
                          "km_noche": 10.0, "reportes": 1400, "horas_silencio": 0.0,
                          "ev_desconexion": 0, "ev_manipulacion": 0, "ev_bruscos": int(rng.integers(0, 5)),
                          "ev_exceso": int(rng.integers(0, 3)), "min_exceso": float(rng.integers(0, 10)),
                          "vel_max": float(rng.integers(40, 120)), "eventos_truncados": 0}
                         for c in cuotas["codigo"].unique() for d in dias])


def _alterar_futuro(cuotas, gps):
    """Cambia todo lo posterior al corte: pagos, completados y GPS."""
    c = pd.Timestamp(CORTE)
    q = cuotas.copy()
    futuro = q["primer_pago"] > c
    q.loc[futuro, ["primer_pago", "completada"]] = pd.NaT
    q.loc[q["completada"] > c, "completada"] = q["completada"] + pd.Timedelta(days=30)
    q.loc[q["vence"] > c, "comentario"] = "Fraccionada (acuerdo de pago), completada"
    g = gps.copy()
    g.loc[g["dia"] > c, ["km", "horas_silencio", "ev_manipulacion", "ev_exceso", "min_exceso", "vel_max"]] = \
        [0.0, 24.0, 9, 50, 300.0, 200.0]
    return q, g


def test_variables_no_cambian_si_cambia_el_futuro():
    cuotas = _cuotas()
    gps = _gps(cuotas)
    a = construir(cuotas, gps, CORTE, POL)
    b = construir(*_alterar_futuro(cuotas, gps), CORTE, POL)
    cols = [c for c in VARS_PAGO + VARS_USO if c != "pago_adelantado"]
    pd.testing.assert_frame_equal(a[cols].reset_index(drop=True), b[cols].reset_index(drop=True))


def test_variables_gps_no_cambian_si_cambia_el_futuro():
    from pipeline.variables import VARS_GPS, variables_gps
    cuotas = _cuotas()
    gps = _gps(cuotas)
    a = variables_gps(gps, CORTE, POL)
    b = variables_gps(_alterar_futuro(cuotas, gps)[1], CORTE, POL)
    pd.testing.assert_frame_equal(a[VARS_GPS], b[VARS_GPS])
    # quitar del todo los días posteriores tampoco cambia nada
    c = variables_gps(gps[gps["dia"] <= pd.Timestamp(CORTE)], CORTE, POL)
    pd.testing.assert_frame_equal(a[VARS_GPS], c[VARS_GPS])


def test_variables_por_contrato_no_cambian_si_cambia_el_futuro():
    from pipeline.variables import VARS_GPS, construir_contratos
    cuotas = _cuotas()
    gps = _gps(cuotas)
    a = construir_contratos(cuotas, gps, CORTE, POL)
    b = construir_contratos(*_alterar_futuro(cuotas, gps), CORTE, POL)
    cols = [c for c in VARS_PAGO + VARS_GPS + ["nuevo"] if c != "pago_adelantado"]
    pd.testing.assert_frame_equal(a[cols], b[cols])


def test_sin_senal_no_es_cero_km():
    from pipeline.variables import variables_gps
    cuotas = _cuotas()
    gps = _gps(cuotas)
    c = pd.Timestamp(CORTE)
    sil = gps.copy()
    ult = (sil["dia"] > c - pd.Timedelta(days=7)) & (sil["dia"] <= c)
    sil.loc[ult, ["km", "horas_mov", "horas_silencio"]] = [0.0, 0.0, 24.0]  # semana sin reportes
    v = variables_gps(sil, CORTE, POL)
    assert v["km_dia7"].isna().all()       # no hay km/día: no se sabe
    assert (v["dias_senal7"] == 0).all()
    assert v["horas_silencio7"].eq(7 * 24).all()


def test_umbral_personal_usa_la_misma_normalizacion():
    """Una semana puntual con la mitad del tiempo en silencio no debe bajar el umbral."""
    from pipeline.variables import _umbral_personal
    dias = pd.date_range("2026-09-07", "2026-09-27")
    g = pd.DataFrame({"codigo": "X", "dia": dias, "km": 100.0, "horas_mov": 5.0, "horas_silencio": 0.0})
    # 2 de 3 semanas con 12 h diarias sin señal: con la normalización vieja la mediana bajaba a 50.
    g.loc[g["dia"] >= "2026-09-14", ["km", "horas_mov", "horas_silencio"]] = [50.0, 2.5, 12.0]
    hist = pd.DataFrame({"vence": pd.to_datetime(["2026-09-08", "2026-09-15", "2026-09-22"]),
                         "atraso": [0, 0, 0], "pagada": [True, True, True]})
    km, horas = _umbral_personal(g, hist, date(2026, 9, 27), 2)
    assert km == pytest.approx(100.0)
    assert horas == pytest.approx(5.0)


def test_etiqueta_por_contrato_solo_con_lo_conocido():
    from pipeline.variables import etiqueta_contratos
    q = _cuotas()
    corte = date(2026, 10, 4)
    y_temprano = etiqueta_contratos(q, corte, date(2026, 10, 10), POL)  # aún no pasan 7 días de todo
    y_final = etiqueta_contratos(q, corte, date(2026, 11, 1), POL)
    assert y_final.notna().all()
    # lo que ya era 1 antes sigue siendo 1; lo desconocido no se inventa
    assert ((y_temprano != 1) | (y_final == 1)).all()
    assert y_temprano.isna().any() or (y_temprano == y_final).all()


def test_pago_adelantado_solo_si_fue_antes_del_corte():
    cuotas = _cuotas()
    t = construir(cuotas, _gps(cuotas), CORTE, POL)
    c = pd.Timestamp(CORTE)
    mapa = dict(zip(zip(cuotas["contrato"], cuotas["n_cuota"]), cuotas["primer_pago"]))
    for _, f in t.iterrows():
        assert f["pago_adelantado"] == float(mapa[(f["contrato"], f["n_cuota"])] <= c)


def test_estado_al_corte_borra_pagos_futuros():
    v = estado_al_corte(_cuotas(), CORTE)
    c = pd.Timestamp(CORTE)
    assert (v["primer_pago"].dropna() <= c).all()
    assert (v["completada"].dropna() <= c).all()


def test_etiqueta_desconocida_si_aun_no_pasa_el_umbral():
    q = _cuotas()
    corte = pd.Timestamp("2026-10-20")
    v = estado_al_corte(q, corte.date())
    y = etiqueta(v, 7, corte.date())
    reciente = (v["vence"] > corte - pd.Timedelta(days=7)) & v["completada"].isna()
    assert y[reciente].isna().all()


def test_refinanciada_no_es_impaga():
    q = _cuotas()
    q.loc[2, ["primer_pago", "completada"]] = pd.NaT
    q.loc[2, "refinanciada"] = True
    y = etiqueta(estado_al_corte(q, date(2026, 11, 1)), 7, date(2026, 11, 1))
    assert y[2] == 0


@pytest.mark.parametrize("corte", [date(2026, 9, 20), date(2026, 10, 11)])
def test_datos_reales_sin_fuga(corte):
    from pipeline.datos import cargar_cuotas, cargar_gps_diario
    try:
        cuotas = cargar_cuotas()
    except FileNotFoundError:
        pytest.skip("Excel de Millennium no disponible")
    gps = cargar_gps_diario()
    a = construir(cuotas, gps, corte, POL)
    q = cuotas.copy()
    c = pd.Timestamp(corte)
    q.loc[q["primer_pago"] > c, ["primer_pago", "completada"]] = pd.NaT
    q.loc[q["completada"] > c, "completada"] = pd.NaT
    b = construir(q, gps[gps["dia"] <= c], corte, POL)
    cols = [x for x in VARS_PAGO + VARS_USO if x != "pago_adelantado"]
    pd.testing.assert_frame_equal(a[cols].reset_index(drop=True), b[cols].reset_index(drop=True))

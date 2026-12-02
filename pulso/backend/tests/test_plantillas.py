"""Plantillas subidas: se detecta el tipo y solo se aceptan filas que PULSO puede predecir."""
import pandas as pd
import pytest

from pipeline import plantillas
from pipeline.plantillas import PlantillaInvalida, validar

VENTANA = 14  # días después del corte (1 nov): cuotas del 2 al 15 nov


def _cuotas() -> pd.DataFrame:
    return pd.DataFrame({
        "contrato": ["CLI1", "CLI1", "CLI2", "CLI3"],
        "n_cuota": [10, 11, 5, 7],
        "vence": pd.to_datetime(["2026-11-04", "2026-11-11", "2026-11-06", "2026-10-20"]),
    })


def test_detecta_plantilla_por_contrato():
    tipo, df = validar("﻿codigo_cliente,fecha_corte,probabilidad\nCLI1,2026-11-01,\nCLI2,2026-11-01,\n",
                       _cuotas(), VENTANA)
    assert tipo == "contrato" and len(df) == 2


def test_detecta_plantilla_por_cuota():
    texto = "codigo_cliente,n_cuota,fecha_esperada,probabilidad\nCLI1,10,2026-11-04,\nCLI1,11,2026-11-11,\n"
    tipo, df = validar(texto, _cuotas(), VENTANA)
    assert tipo == "cuota" and list(df["n_cuota"]) == [10, 11]


def test_rechaza_columnas_desconocidas():
    with pytest.raises(PlantillaInvalida, match="Columnas no reconocidas"):
        validar("cliente,prob\nCLI1,\n", _cuotas(), VENTANA)


def test_rechaza_contrato_sin_cuotas_en_la_ventana():
    # CLI3 solo tiene una cuota anterior al corte: no hay nada que predecir.
    with pytest.raises(PlantillaInvalida, match="CLI3"):
        validar("codigo_cliente,fecha_corte,probabilidad\nCLI3,2026-11-01,\n", _cuotas(), VENTANA)


def test_rechaza_fecha_de_corte_distinta():
    with pytest.raises(PlantillaInvalida, match="fecha_corte"):
        validar("codigo_cliente,fecha_corte,probabilidad\nCLI1,2026-11-08,\n", _cuotas(), VENTANA)


def test_rechaza_cuota_con_fecha_que_no_cuadra_con_el_excel():
    texto = "codigo_cliente,n_cuota,fecha_esperada,probabilidad\nCLI1,10,2026-11-05,\n"
    with pytest.raises(PlantillaInvalida, match="no coincide"):
        validar(texto, _cuotas(), VENTANA)


def test_rechaza_duplicados_y_cuota_no_entera():
    texto = ("codigo_cliente,n_cuota,fecha_esperada,probabilidad\n"
             "CLI1,10,2026-11-04,\nCLI1,10,2026-11-04,\nCLI2,5.5,2026-11-06,\n")
    with pytest.raises(PlantillaInvalida) as e:
        validar(texto, _cuotas(), VENTANA)
    assert "repetida" in str(e.value) and "entero" in str(e.value)


def test_guardar_y_restaurar_no_deja_rastros(tmp_path, monkeypatch):
    monkeypatch.setattr(plantillas, "PLANTILLAS_SUBIDAS", tmp_path)
    plantillas.guardar("cuota", "codigo_cliente,n_cuota,fecha_esperada,probabilidad\n", "mia.csv")
    anterior = plantillas.respaldo("cuota")
    assert anterior is not None and anterior[1] == "mia.csv"
    assert (tmp_path / "plantilla_predicciones_cuota.csv").read_bytes().startswith(b"\xef\xbb\xbf")
    plantillas.restaurar("cuota", None)
    assert list(tmp_path.iterdir()) == []

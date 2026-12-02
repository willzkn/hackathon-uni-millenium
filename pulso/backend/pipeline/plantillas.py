"""Plantillas de predicciones subidas desde la web.

Una plantilla es un CSV vacío (sin probabilidades) en uno de los dos formatos oficiales:
  - contrato (Entregable 1): codigo_cliente, fecha_corte, probabilidad
  - cuota    (Entregable 2): codigo_cliente, n_cuota, fecha_esperada, probabilidad

La subida se guarda en backend/data/plantillas/ con el nombre oficial y tiene prioridad sobre la
plantilla original de data/ (ver `config.ruta_plantilla`). Al correr el pipeline se llena y queda
en predicciones/ (raíz del repo) como predicciones_contrato.csv o predicciones_cuota.csv.
"""
from __future__ import annotations

import io
from datetime import datetime

import pandas as pd

from .config import (CORTE_FINAL, DATA_RAIZ, PLANTILLA_CONTRATO, PLANTILLA_CUOTA, PLANTILLAS_SUBIDAS,
                     SALIDA_CONTRATO, SALIDA_CUOTA)

TIPOS = {
    "contrato": {"columnas": ["codigo_cliente", "fecha_corte", "probabilidad"], "nombre": PLANTILLA_CONTRATO,
                 "salida": SALIDA_CONTRATO, "titulo": "Por contrato (Entregable 1)"},
    "cuota": {"columnas": ["codigo_cliente", "n_cuota", "fecha_esperada", "probabilidad"], "nombre": PLANTILLA_CUOTA,
              "salida": SALIDA_CUOTA, "titulo": "Por cuota (Entregable 2)"},
}
MAX_BYTES = 2_000_000
MAX_ERRORES = 6


class PlantillaInvalida(ValueError):
    pass


def _leer(texto: str) -> pd.DataFrame:
    if len(texto.encode("utf-8")) > MAX_BYTES:
        raise PlantillaInvalida("El archivo pesa más de 2 MB.")
    try:
        df = pd.read_csv(io.StringIO(texto.lstrip("﻿")), dtype=str, keep_default_na=False)
    except Exception as e:  # noqa: BLE001 - cualquier error de parseo es un CSV inválido
        raise PlantillaInvalida(f"No se pudo leer el CSV: {e}") from e
    df.columns = [c.strip() for c in df.columns]
    return df.apply(lambda s: s.str.strip())


def detectar(df: pd.DataFrame) -> str:
    for tipo, t in TIPOS.items():
        if list(df.columns) == t["columnas"]:
            return tipo
    esperado = " | ".join(", ".join(t["columnas"]) for t in TIPOS.values())
    raise PlantillaInvalida(f"Columnas no reconocidas: {', '.join(df.columns)}. Se esperaba: {esperado}.")


def _resumen(errores: list[str], total: int) -> str:
    extra = f" (y {total - len(errores)} más)" if total > len(errores) else ""
    return "La plantilla tiene problemas: " + "; ".join(errores) + extra + "."


def validar(texto: str, cuotas: pd.DataFrame, ventana_dias: int) -> tuple[str, pd.DataFrame]:
    """Devuelve (tipo, df). Solo acepta filas que PULSO puede predecir: cuotas de la ventana al corte."""
    df = _leer(texto)
    tipo = detectar(df)
    if df.empty:
        raise PlantillaInvalida("La plantilla no tiene filas.")
    if (df["codigo_cliente"] == "").any():
        raise PlantillaInvalida("Hay filas sin codigo_cliente.")

    c = pd.Timestamp(CORTE_FINAL)
    ventana = cuotas[(cuotas["vence"] > c) & (cuotas["vence"] <= c + pd.Timedelta(days=ventana_dias))]
    errores: list[str] = []
    total = 0

    def falla(msg: str):
        nonlocal total
        total += 1
        if len(errores) < MAX_ERRORES:
            errores.append(msg)

    if tipo == "contrato":
        for cod in df.loc[df["codigo_cliente"].duplicated(), "codigo_cliente"].unique():
            falla(f"{cod} repetido")
        predecibles = set(ventana["contrato"])
        for cod in df.loc[~df["codigo_cliente"].isin(predecibles), "codigo_cliente"]:
            falla(f"{cod} no tiene cuotas por vencer después del {CORTE_FINAL:%d/%m}")
        malas = df.loc[df["fecha_corte"] != CORTE_FINAL.isoformat(), "fecha_corte"].unique()
        for f in malas:
            falla(f"fecha_corte «{f}» (el modelo corta al {CORTE_FINAL.isoformat()})")
    else:
        n = pd.to_numeric(df["n_cuota"], errors="coerce")
        for i in df.index[n.isna() | (n % 1 != 0)]:
            falla(f"n_cuota «{df.at[i, 'n_cuota']}» no es un número entero (fila {i + 2})")
        df = df[n.notna() & (n % 1 == 0)].assign(n_cuota=n.dropna().astype(int))
        for (cod, nc) in df.loc[df.duplicated(["codigo_cliente", "n_cuota"]), ["codigo_cliente", "n_cuota"]].values:
            falla(f"{cod} cuota {nc} repetida")
        vence = dict(zip(zip(ventana["contrato"], ventana["n_cuota"]), ventana["vence"].dt.date.astype(str)))
        for cod, nc, f in df[["codigo_cliente", "n_cuota", "fecha_esperada"]].itertuples(index=False):
            v = vence.get((cod, int(nc)))
            if v is None:
                falla(f"{cod} cuota {nc} no vence entre el {(c + pd.Timedelta(days=1)):%d/%m} y el "
                      f"{(c + pd.Timedelta(days=ventana_dias)):%d/%m}")
            elif pd.to_datetime(f, errors="coerce") != pd.Timestamp(v):
                falla(f"{cod} cuota {nc}: fecha_esperada «{f}» no coincide con el Excel ({v})")
    if errores:
        raise PlantillaInvalida(_resumen(errores, total))
    return tipo, df


def guardar(tipo: str, texto: str, nombre_original: str) -> None:
    PLANTILLAS_SUBIDAS.mkdir(parents=True, exist_ok=True)
    destino = PLANTILLAS_SUBIDAS / TIPOS[tipo]["nombre"]
    destino.write_text(texto.lstrip("﻿"), encoding="utf-8-sig", newline="")
    (PLANTILLAS_SUBIDAS / f"{tipo}.origen").write_text(nombre_original, encoding="utf-8")


def respaldo(tipo: str) -> tuple[bytes, str] | None:
    """Plantilla subida vigente (contenido y nombre original), para restaurarla si algo falla."""
    p = PLANTILLAS_SUBIDAS / TIPOS[tipo]["nombre"]
    o = PLANTILLAS_SUBIDAS / f"{tipo}.origen"
    if not p.exists():
        return None
    return p.read_bytes(), o.read_text(encoding="utf-8") if o.exists() else ""


def restaurar(tipo: str, anterior: tuple[bytes, str] | None) -> None:
    p = PLANTILLAS_SUBIDAS / TIPOS[tipo]["nombre"]
    o = PLANTILLAS_SUBIDAS / f"{tipo}.origen"
    if anterior is None:
        p.unlink(missing_ok=True)
        o.unlink(missing_ok=True)
    else:
        p.write_bytes(anterior[0])
        o.write_text(anterior[1], encoding="utf-8")


def eliminar(tipo: str) -> bool:
    p = PLANTILLAS_SUBIDAS / TIPOS[tipo]["nombre"]
    existia = p.exists()
    restaurar(tipo, None)
    return existia


def _filas(p) -> int | None:
    try:
        return int(len(pd.read_csv(p, encoding="utf-8-sig", usecols=[0])))
    except (OSError, ValueError):
        return None


def estado() -> list[dict]:
    out = []
    for tipo, t in TIPOS.items():
        subida = PLANTILLAS_SUBIDAS / t["nombre"]
        oficial = DATA_RAIZ / t["nombre"]
        fuente = subida if subida.exists() else oficial if oficial.exists() else None
        origen = PLANTILLAS_SUBIDAS / f"{tipo}.origen"
        out.append({
            "tipo": tipo,
            "titulo": t["titulo"],
            "nombre": t["nombre"],
            "columnas": t["columnas"],
            "origen": "subida" if subida.exists() else "oficial" if oficial.exists() else "ninguna",
            "archivo_subido": origen.read_text(encoding="utf-8") if subida.exists() and origen.exists() else None,
            "subida_el": (datetime.fromtimestamp(subida.stat().st_mtime).isoformat(timespec="minutes")
                          if subida.exists() else None),
            "filas_plantilla": _filas(fuente) if fuente else None,
            "filas_llenas": _filas(t["salida"]) if t["salida"].exists() else None,
            "llena_el": (datetime.fromtimestamp(t["salida"].stat().st_mtime).isoformat(timespec="minutes")
                         if t["salida"].exists() else None),
        })
    return out

"""GPS diario en SQLite.

Los JSON de data/gps/ son el registro de la descarga (atómico y reanudable). Esta tabla es
lo que se consulta: la ficha lee solo su unidad por índice, sin releer archivos.

- gps_diario(codigo, dia, ...)  PRIMARY KEY (codigo, dia)
- gps_unidad(codigo, version, dias, importado)  una fila por unidad ya cargada
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime

import pandas as pd

from .config import CORTE_FINAL, DB, FIN_GPS, GPS_DIR, INICIO_GPS
from .tracker import CAMPOS

ESQUEMA = f"""
CREATE TABLE IF NOT EXISTS gps_diario (
  codigo TEXT NOT NULL, dia TEXT NOT NULL,
  {", ".join(f"{c} REAL" for c in CAMPOS)},
  PRIMARY KEY (codigo, dia)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS gps_unidad (codigo TEXT PRIMARY KEY, version INTEGER, dias INTEGER, importado TEXT);
"""
_LOCK = threading.Lock()


def conectar() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")  # lectores (API) y escritor (descarga) a la vez
    con.executescript(ESQUEMA)
    return con


def _en_ventana(dia: str) -> bool:
    return INICIO_GPS.isoformat() <= dia <= FIN_GPS.isoformat()


def guardar_dias(con: sqlite3.Connection, codigo: str, dias: dict[str, dict]):
    """Avance parcial: inserta o reemplaza días sueltos. La unidad aún no cuenta como descargada."""
    filas = [(codigo, dia, *[v.get(c) for c in CAMPOS]) for dia, v in dias.items() if _en_ventana(dia)]
    with con:
        con.executemany(f"INSERT OR REPLACE INTO gps_diario VALUES ({', '.join('?' * (2 + len(CAMPOS)))})", filas)


def guardar_unidad(con: sqlite3.Connection, codigo: str, dias: dict[str, dict], version: int):
    filas = [(codigo, dia, *[v.get(c) for c in CAMPOS]) for dia, v in dias.items() if _en_ventana(dia)]
    with con:
        con.execute("DELETE FROM gps_diario WHERE codigo = ?", (codigo,))
        con.executemany(f"INSERT INTO gps_diario VALUES ({', '.join('?' * (2 + len(CAMPOS)))})", filas)
        con.execute("INSERT OR REPLACE INTO gps_unidad VALUES (?,?,?,?)",
                    (codigo, version, len(filas), datetime.now().isoformat(timespec="seconds")))


def importar_pendientes() -> int:
    """Carga en SQLite los JSON de caché que aún no están (descargas de la terminal o de la web)."""
    if not GPS_DIR.exists():
        return 0
    with _LOCK:
        con = conectar()
        ya = {c for (c,) in con.execute("SELECT codigo FROM gps_unidad")}
        n = 0
        for f in GPS_DIR.glob("*.json"):
            if f.stem in ya:
                continue
            crudo = json.loads(f.read_text(encoding="utf-8"))
            dias = crudo["dias"] if "version" in crudo else crudo  # v1: dict plano por día
            guardar_unidad(con, f.stem, dias, crudo.get("version", 1))
            n += 1
        con.close()
        return n


def unidades_cargadas() -> set[str]:
    con = conectar()
    try:
        return {c for (c,) in con.execute("SELECT codigo FROM gps_unidad")}
    finally:
        con.close()


def leer(codigo: str | None = None) -> pd.DataFrame:
    """GPS diario dentro de la ventana que sirve el API y nunca después del corte.

    Con `codigo`, solo esa unidad (consulta por índice). Días fuera de la ventana (p. ej. el 31 ago
    y el 1 nov de cachés antiguas, que el API recortaba en silencio) no se leen.
    """
    con = conectar()
    try:
        sql = f"SELECT codigo, dia, {', '.join(CAMPOS)} FROM gps_diario WHERE dia >= ? AND dia <= ?"
        args: list = [INICIO_GPS.isoformat(), min(FIN_GPS, CORTE_FINAL).isoformat()]
        if codigo:
            sql += " AND codigo = ?"
            args.append(codigo)
        df = pd.read_sql_query(sql + " ORDER BY codigo, dia", con, params=args)
    finally:
        con.close()
    df["dia"] = pd.to_datetime(df["dia"])
    return df

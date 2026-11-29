from datetime import date
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
DATA = BACKEND / "data"
GPS_DIR = DATA / "gps"
POLITICA = BACKEND / "politica.yaml"
DB = DATA / "pulso.sqlite"

NOMBRE_EXCEL = "millennium-cuotas-y-pagos-1nov.xlsx"

CORTE_FINAL = date(2026, 11, 1)  # domingo; solo hay pagos hasta esta fecha
# Ventana que el API realmente sirve (422 invalid_range fuera de ella: earliest_allowed_from
# 2026-09-01 00:00 Lima, to recortado a 2026-10-31 23:59:59 Lima). El 31 ago y el 1 nov NO se
# piden ni se usan: antes el API los recortaba en silencio y quedaban como "24 h sin señal" falsas.
INICIO_GPS = date(2026, 9, 1)
FIN_GPS = date(2026, 10, 31)


def ruta_excel() -> Path:
    """Busca el Excel en backend/data y, si no está, en data/ de la raíz del repo."""
    for carpeta in (DATA, BACKEND.parent.parent / "data"):
        if (carpeta / NOMBRE_EXCEL).exists():
            return carpeta / NOMBRE_EXCEL
    raise FileNotFoundError(f"Copia {NOMBRE_EXCEL} en {DATA}")
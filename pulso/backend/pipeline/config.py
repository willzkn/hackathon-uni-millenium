from datetime import date
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
DATA = BACKEND / "data"
GPS_DIR = DATA / "gps"
POLITICA = BACKEND / "politica.yaml"
DB = DATA / "pulso.sqlite"

NOMBRE_EXCEL = "millennium-cuotas-y-pagos-1nov.xlsx"

CORTE_FINAL = date(2026, 11, 1)  # domingo; corte del Entregable 1 (solo pagos hasta esta fecha)
# Ventana que el API sirve con el token actualizado (del 30 nov): 1 sep al 8 nov (hora Lima).
# Para Entregable 1 se recorta estrictamente a CORTE_FINAL (1 nov); para Entregable 2 se permite
# incorporar la semana adicional de GPS (1 al 8 nov).
INICIO_GPS = date(2026, 9, 1)
FIN_GPS = date(2026, 11, 8)
INICIO_SEMANA_NUEVA = date(2026, 11, 1)
FIN_SEMANA_NUEVA = date(2026, 11, 8)

PLANTILLA_CONTRATO = "plantilla_predicciones.csv"
PLANTILLA_CUOTA = "plantilla_predicciones_cuota.csv"


def ruta_excel() -> Path:
    """Busca el Excel en backend/data y, si no está, en data/ de la raíz del repo."""
    for carpeta in (DATA, BACKEND.parent.parent / "data"):
        if (carpeta / NOMBRE_EXCEL).exists():
            return carpeta / NOMBRE_EXCEL
    raise FileNotFoundError(f"Copia {NOMBRE_EXCEL} en {DATA}")


def ruta_plantilla(nombre: str) -> Path | None:
    """Busca una plantilla CSV en backend/data o en data/ de la raíz del repo."""
    for carpeta in (DATA, BACKEND.parent.parent / "data"):
        p = carpeta / nombre
        if p.exists():
            return p
    return None
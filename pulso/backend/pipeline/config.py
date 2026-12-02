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
DATA_RAIZ = BACKEND.parent.parent / "data"  # plantillas oficiales (vacías) entregadas por Millennium
PLANTILLAS_SUBIDAS = DATA / "plantillas"     # plantillas subidas desde la web (reemplazan a la oficial)

# Entregables (formato de entrega de Millennium): carpeta predicciones/ en la raíz del repo, que SÍ
# se sube a git. Solo contiene predicciones: nunca datos del reto, llaves ni tokens.
PREDICCIONES = BACKEND.parent.parent / "predicciones"
SALIDA_CONTRATO = PREDICCIONES / "predicciones_contrato.csv"  # Entregable 1: 492 contratos
SALIDA_CUOTA = PREDICCIONES / "predicciones_cuota.csv"        # Entregable 2: 702 cuotas


def ruta_excel() -> Path:
    """Busca el Excel en backend/data y, si no está, en data/ de la raíz del repo."""
    for carpeta in (DATA, BACKEND.parent.parent / "data"):
        if (carpeta / NOMBRE_EXCEL).exists():
            return carpeta / NOMBRE_EXCEL
    raise FileNotFoundError(f"Copia {NOMBRE_EXCEL} en {DATA}")


def ruta_plantilla(nombre: str) -> Path | None:
    """Plantilla vacía a llenar: la subida desde la web, si no la oficial de data/ (raíz), y por
    último backend/data.

    El orden importa: backend/data guarda los entregables llenos con el mismo nombre, y una
    plantilla (subida u oficial) debe tener prioridad sobre una salida anterior.
    """
    for carpeta in (PLANTILLAS_SUBIDAS, DATA_RAIZ, DATA):
        p = carpeta / nombre
        if p.exists():
            return p
    return None
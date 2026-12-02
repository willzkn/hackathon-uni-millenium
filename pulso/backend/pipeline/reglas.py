"""[4] Motor de políticas: lee politica.yaml y clasifica cada contrato en un caso."""
from __future__ import annotations

import math

import yaml

from .config import POLITICA


def cargar_politica(texto: str | None = None) -> dict:
    return yaml.safe_load(texto if texto is not None else POLITICA.read_text(encoding="utf-8"))


def _num(x) -> float | None:
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def clasificar(fila: dict, politica: dict) -> tuple[str, list[str]]:
    """Devuelve (caso, señales que lo justifican). El orden sigue `casos` en la política."""
    pu, pp = politica["uso"], politica["pagos"]
    gps = bool(fila.get("gps_disponible"))
    silencio = _num(fila.get("horas_silencio7"))
    ratio = _num(fila.get("ratio_km7"))
    km7 = _num(fila.get("km_dia7"))
    deriva = _num(fila.get("deriva_primer_pago")) or 0.0
    parciales = _num(fila.get("parciales_4")) or 0.0
    pendientes = _num(fila.get("pendientes")) or 0.0
    tendencia = _num(fila.get("tendencia_atraso")) or 0.0

    # "Posible manipulación" no dispara el caso: en datos reales hay equipos que lo marcan
    # ~50 veces al día trabajando normal. Queda solo como variable del modelo.
    condiciones = {
        "gps_silencio": gps and silencio is not None and silencio >= pu["silencio_horas_semana"],
        "auto_quieto": gps and ratio is not None and ratio < pu["caida_umbral"],
        # "Rueda" solo se afirma con GPS que muestra uso normal.
        # Sin umbral personal (nunca pagó puntual), "rueda" = km/día sobre el mínimo de un día trabajado.
        # Exige al menos una cuota pendiente: el mensaje le pide regularizar lo que debe.
        "rueda_no_paga": gps and pendientes >= 1 and (
            (ratio is not None and ratio >= pu["caida_umbral"])
            or (ratio is None and km7 is not None and km7 >= pu["dia_trabajado_km"])),
        # Todo atraso en curso o creciente que no explicó un caso anterior es deriva de pago
        # (con o sin GPS): un contrato que debe cuotas nunca puede terminar como "sano".
        "deriva_pago": deriva >= pp["deriva_dias_primer_pago"] or parciales >= pp["parciales_recientes"]
        or pendientes >= 1 or tendencia > 0,
        "sano": True,
    }
    for caso in politica["casos"]:
        if condiciones.get(caso):
            senales = [k for k, v in condiciones.items() if v and k != "sano"]
            return caso, senales
    return "sano", []

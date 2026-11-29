"""[5] Agente de cobranzas: una ejecución por contrato en alerta.

Investiga con herramientas deterministas, decide el caso con la política vigente y
redacta la gestión. Los números del motivo salen de las herramientas, nunca del texto
libre: un chequeo final verifica cada número y, si no cuadra, usa la plantilla.

Por defecto redacta con plantillas en Python. Un LLM (Claude u otro) puede reemplazar
`redactar_gestion` si Millennium lo autoriza; recibiría solo variables agregadas y el
ID seudónimo, nunca coordenadas.
"""
from __future__ import annotations

import math
import re
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from .reglas import clasificar

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _f(x, nd=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else round(x, nd)


def fecha_corta(ts) -> str:
    ts = pd.Timestamp(ts)
    return f"{DIAS[ts.weekday()]} {ts.day} {MESES[ts.month - 1]}"


class Paso(BaseModel):
    herramienta: str
    resultado: dict[str, Any]
    conclusion: str


class Ficha(BaseModel):
    contrato: str
    codigo: str
    probabilidad: float = Field(ge=0, le=1)
    prob_base: float = Field(ge=0, le=1)
    caso: str
    caso_nombre: str
    motivo: str
    accion: str
    canal: str
    es_cobranza: bool
    mensaje: str
    n_cuota: int
    vence: str
    gps_disponible: bool
    pasos: list[Paso]
    verificado: bool


# ---------------- Herramientas ----------------

def historial_pagos(fila: dict) -> dict:
    return {k: _f(fila.get(k)) for k in ("atraso_prom", "atraso_ult2", "tendencia_atraso", "pendientes",
                                         "atraso_abierto_max", "parciales_4", "deriva_primer_pago",
                                         "fraccionadas", "pct_atraso7")}


def uso_vs_umbral(fila: dict) -> dict:
    ratio = _f(fila.get("ratio_km7"), 2)
    return {"km_dia_7d": _f(fila.get("km_dia7")), "umbral_km_dia": _f(fila.get("umbral_km_dia")),
            "ratio_km_7d": ratio, "caida_pct": round((1 - ratio) * 100) if ratio is not None else None,
            "dias_trabajados_7d": _f(fila.get("dias_trab7"), 0), "ratio_horas_7d": _f(fila.get("ratio_horas7"), 2)}


def silencios_gps(fila: dict) -> dict:
    return {"gps_descargado": bool(fila.get("gps_disponible")),
            "dias_con_datos_7d": _f(fila.get("dias_gps7"), 0),
            "horas_silencio_7d": _f(fila.get("horas_silencio7"), 0),
            "eventos_desconexion_7d": _f(fila.get("ev_desconexion7"), 0),
            "eventos_manipulacion_7d": _f(fila.get("ev_manipulacion7"), 0)}


def politica_vigente(politica: dict) -> dict:
    return {"dias_atraso": politica["alerta"]["dias_atraso"], "ventana_dias": politica["alerta"]["ventana_dias"],
            "caida_umbral": politica["uso"]["caida_umbral"],
            "silencio_horas_semana": politica["uso"]["silencio_horas_semana"],
            "prohibido": politica.get("prohibido", [])}


def redactar_gestion(caso: str, fila: dict, datos: dict, politica: dict) -> tuple[str, str]:
    """Devuelve (motivo, mensaje). Plantillas deterministas."""
    u, h, s = datos["uso"], datos["pagos"], datos["gps"]
    vence = fecha_corta(fila["vence"])
    if caso == "auto_quieto":
        motivo = (f"Bajó {u['caida_pct']} % sus km frente a sus semanas de pago puntual "
                  f"({u['km_dia_7d']:.0f} vs. {u['umbral_km_dia']:.0f} km/día). Cuota vence el {vence}.")
    elif caso == "gps_silencio":
        motivo = f"{s['horas_silencio_7d'] or 0:.0f} h sin reportes del GPS en los últimos 7 días"
        if s["eventos_desconexion_7d"]:
            motivo += f" y {s['eventos_desconexion_7d']:.0f} evento(s) de desconexión"
        motivo += ". Sin señal no es inactividad: no cobrar, revisar el equipo."
    elif caso == "rueda_no_paga":
        uso = (f"Rueda al {round(u['ratio_km_7d'] * 100)} % de su nivel habitual"
               if u["ratio_km_7d"] is not None else f"Rueda {u['km_dia_7d']:.0f} km/día")
        motivo = (f"{uso}, pero tiene {h['pendientes']:.0f} cuota(s) pendiente(s) y "
                  f"{h['atraso_ult2']:.0f} días de atraso reciente.")
    elif caso == "deriva_pago":
        partes = []
        if (h["deriva_primer_pago"] or 0) > 0:
            partes.append(f"sus últimos pagos llegan {h['deriva_primer_pago']:.0f} días más tarde que antes")
        if (h["parciales_4"] or 0) > 0:
            partes.append(f"tiene {h['parciales_4']:.0f} pago(s) parcial(es) en las últimas 4 cuotas")
        if (h["pendientes"] or 0) > 0:
            partes.append(f"debe {h['pendientes']:.0f} cuota(s) con hasta {h['atraso_abierto_max']:.0f} días de atraso")
        motivo = ("Riesgo por pagos: " + "; ".join(partes) + "." if partes else "Pagos cada vez más tarde.")
        if not s["gps_descargado"]:
            motivo += " Sin datos de GPS para confirmar el uso."
    else:
        motivo = (f"Sin señal de uso ni de deriva; {round((h['pct_atraso7'] or 0) * 100)} % de sus cuotas "
                  f"previas llegó a 7+ días de atraso.")
    caso_pol = politica["casos"][caso]
    mensaje = caso_pol["plantilla"].format(
        contrato=fila["contrato"], vence=vence, n_cuota=int(fila["n_cuota"]),
        pendientes=int(h["pendientes"] or 0), horas_silencio=s["horas_silencio_7d"] or 0)
    return motivo, mensaje


# ---------------- Verificación ----------------

def _numeros(texto: str) -> list[float]:
    return [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", texto)]


def verificar(motivo: str, pasos: list[Paso], fila: dict) -> bool:
    """Cada número del motivo debe salir de lo que devolvieron las herramientas."""
    permitidos: set[float] = set()
    for p in pasos:
        for v in p.resultado.values():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                for cand in (v, v * 100, (1 - v) * 100):
                    permitidos.update({round(cand), round(cand, 1), math.floor(cand), math.ceil(cand)})
    ts = pd.Timestamp(fila["vence"])
    permitidos.update({ts.day, 4, 7})  # 4 y 7: constantes de las plantillas ("últimas 4 cuotas", "7 días")
    return all(n in permitidos or round(n) in permitidos for n in _numeros(motivo))


# ---------------- Ejecución ----------------

def investigar(fila: dict, politica: dict) -> Ficha:
    datos = {"pagos": historial_pagos(fila), "uso": uso_vs_umbral(fila), "gps": silencios_gps(fila)}
    pol = politica_vigente(politica)
    caso, senales = clasificar(fila, politica)
    pasos = [
        Paso(herramienta="historial_pagos", resultado=datos["pagos"],
             conclusion=(f"{datos['pagos']['pendientes']:.0f} cuota(s) pendiente(s); atraso reciente de "
                         f"{datos['pagos']['atraso_ult2'] or 0:.0f} días.")),
        Paso(herramienta="silencios_gps", resultado=datos["gps"],
             conclusion=("Sin datos de GPS descargados para la última semana." if not datos["gps"]["gps_descargado"]
                         else f"{datos['gps']['horas_silencio_7d'] or 0:.0f} h sin señal y "
                              f"{datos['gps']['eventos_desconexion_7d'] or 0:.0f} desconexión(es) en 7 días.")),
        Paso(herramienta="uso_vs_umbral", resultado=datos["uso"],
             conclusion=("Sin umbral personal: faltan semanas puntuales con GPS." if datos["uso"]["ratio_km_7d"] is None
                         else f"Uso al {round(datos['uso']['ratio_km_7d'] * 100)} % de su umbral personal.")),
        Paso(herramienta="politica_vigente", resultado={k: v for k, v in pol.items() if k != "prohibido"},
             conclusion=(f"Caso: {politica['casos'][caso]['nombre']}. Señales que se cumplen: "
                         f"{', '.join(politica['casos'][s]['nombre'].lower() for s in senales) or 'ninguna'}.")),
    ]
    motivo, mensaje = redactar_gestion(caso, fila, datos, politica)
    ok = verificar(motivo, pasos, fila)
    if not ok:  # respaldo: plantilla mínima sin números
        motivo = f"{politica['casos'][caso]['nombre']}. Revisar la ficha completa."
    cp = politica["casos"][caso]
    pasos.append(Paso(herramienta="redactar_gestion", resultado={"canal": cp["canal"]},
                      conclusion=f"Acción sugerida: {cp['accion']}."))
    return Ficha(contrato=fila["contrato"], codigo=fila["codigo"], probabilidad=float(fila["prob_pulso"]),
                 prob_base=float(fila["prob_base"]), caso=caso, caso_nombre=cp["nombre"], motivo=motivo,
                 accion=cp["accion"], canal=cp["canal"], es_cobranza=bool(cp["es_cobranza"]), mensaje=mensaje,
                 n_cuota=int(fila["n_cuota"]), vence=pd.Timestamp(fila["vence"]).date().isoformat(),
                 gps_disponible=bool(fila.get("gps_disponible")), pasos=pasos, verificado=ok)

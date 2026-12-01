"""[1] Descarga del GPS desde la terminal (la web usa el mismo código vía /api/gps/sincronizar).

  python -m pipeline.descarga                    # todas las unidades faltantes (orden aleatorio, semilla 42)
  python -m pipeline.descarga --limite 5         # solo 5 unidades NUEVAS
  python -m pipeline.descarga --codigo LRMFIB2429
  python -m pipeline.descarga --sin-recalcular   # no corre el pipeline al terminar

Ritmo y hebras: MTK_RPM (180 por defecto, máximo 220) y MTK_HEBRAS (4) en .env.
Solo puede haber una descarga a la vez entre la web y la terminal.
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import date

from .config import FIN_SEMANA_NUEVA, INICIO_SEMANA_NUEVA
from .sincronizar import Sincronizador, pendientes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rpm", type=int, default=None, help="por defecto MTK_RPM")
    ap.add_argument("--hebras", type=int, default=None, help="por defecto MTK_HEBRAS")
    ap.add_argument("--limite", type=int, default=None)
    ap.add_argument("--codigo", action="append", help="una o más unidades concretas")
    ap.add_argument("--desde", type=str, default=None, help="YYYY-MM-DD (descarga incremental por rango)")
    ap.add_argument("--hasta", type=str, default=None, help="YYYY-MM-DD (descarga incremental por rango)")
    ap.add_argument("--semana-nueva", action="store_true", help="atajo: solo 2026-11-01..2026-11-08")
    ap.add_argument("--solo-plantilla", action="store_true", help="prioriza las 351 unidades del Entregable 2")
    ap.add_argument("--sin-recalcular", action="store_true")
    ap.add_argument("--informe", help="escribe las métricas finales en este JSON")
    a = ap.parse_args()

    desde = INICIO_SEMANA_NUEVA if a.semana_nueva else (date.fromisoformat(a.desde) if a.desde else None)
    hasta = FIN_SEMANA_NUEVA if a.semana_nueva else (date.fromisoformat(a.hasta) if a.hasta else None)

    from .correr import correr
    codigos = pendientes(a.limite, a.codigo, desde=desde, hasta=hasta, solo_plantilla=a.solo_plantilla)
    s = Sincronizador(al_terminar=None if a.sin_recalcular else correr)
    s.iniciar(codigos, rpm=a.rpm, hebras=a.hebras, desde=desde, hasta=hasta)
    time.sleep(0.5)
    try:
        while s.estado.activo:
            e = s.publico()
            resta = f", faltan ~{e['segundos_restantes'] // 60} min" if e["segundos_restantes"] else ""
            print(f"[{time.strftime('%H:%M:%S')}] {e['hechas']}/{e['total']} unidades, {e['peticiones']} peticiones, "
                  f"{e['mb']} MB, {e['rpm_real']} pet/min, {e['recibidos_429']} 429, {e['n_errores']} errores, "
                  f"{e['memoria_max_mb']} MB RAM{resta}{'  recalculando cola' if e['recalculando'] else ''}",
                  flush=True)
            time.sleep(30)
    except KeyboardInterrupt:
        print("\nDeteniendo: termina las unidades en curso…", flush=True)
        s.detener()
        while s.estado.activo:
            time.sleep(1)
    e = s.publico()
    print(f"{e['mensaje']}. {e['hechas']} unidades en {e['segundos']} s, {e['peticiones']} peticiones, "
          f"{e['mb']} MB, {e['seg_por_peticion']} s/petición, {e['recibidos_429']} 429, "
          f"memoria máx. {e['memoria_max_mb']} MB.", flush=True)
    for err in e["errores"]:
        print(f"  {err['codigo']}: {err['error']}")
    if a.informe:
        with open(a.informe, "w", encoding="utf-8") as f:
            json.dump(e, f, indent=2)


if __name__ == "__main__":
    main()

"""Descarga del GPS en segundo plano, con progreso para la web y la terminal.

- Todas las unidades del Excel en orden aleatorio con semilla 42 (muestra sin sesgo de riesgo).
- Reanudable: lo que ya está en caché nunca se vuelve a pedir. `limite` se aplica DESPUÉS de
  quitar las unidades en caché ("traer 25 más" trae 25 nuevas).
- Un solo proceso a la vez (web o terminal): candado de archivo a nivel de sistema operativo.
- Un solo limitador para todas las hebras (ver tracker.Limitador).
"""
from __future__ import annotations

import os
import queue
import random
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import date

from .config import DATA, FIN_GPS, INICIO_GPS, PLANTILLA_CUOTA, ruta_plantilla
from .tracker import (Cancelado, ClienteTracker, ErrorTracker, descargar_rango, descargar_unidad,
                      dias_tramo_configurado, en_cache, hebras_configuradas, rpm_configurado,
                      tiene_rango, tramos)

SEMILLA = 42
CANDADO = DATA / "gps.lock"
UNIDADES_A_LA_VEZ = 2  # cada unidad reparte sus tramos en el pool; 2 evita que el pool quede ocioso


def peticiones_por_unidad(desde: date = INICIO_GPS, hasta: date = FIN_GPS) -> int:
    """Peticiones por unidad para el rango [desde, hasta]."""
    return len(tramos(max(desde, INICIO_GPS), min(hasta, FIN_GPS), dias_tramo_configurado()))


def orden_unidades(solo_plantilla: bool = False) -> list[str]:
    """Unidades del Excel (o solo las 351 de la plantilla de cuotas), barajadas con semilla fija."""
    from .datos import cargar_cuotas
    cuotas = cargar_cuotas()
    if solo_plantilla:
        p = ruta_plantilla(PLANTILLA_CUOTA)
        if p is not None:
            import pandas as pd
            clientes = set(pd.read_csv(p)["codigo_cliente"])
            cuotas = cuotas[cuotas["contrato"].isin(clientes)]
    codigos = sorted(cuotas["codigo"].dropna().unique())
    random.Random(SEMILLA).shuffle(codigos)
    return codigos


def pendientes(limite: int | None = None, codigos: list[str] | None = None,
               desde: date | None = None, hasta: date | None = None,
               solo_plantilla: bool = False) -> list[str]:
    """Primero quita las que ya están descargadas (o tienen el rango); después recorta."""
    base = codigos if codigos is not None else orden_unidades(solo_plantilla=solo_plantilla)
    if desde is not None and hasta is not None:
        faltan = [c for c in base if not tiene_rango(c, desde, hasta)]
    else:
        faltan = [c for c in base if not en_cache(c)]
    return faltan[:limite] if limite else faltan


class CandadoProceso:
    """Candado exclusivo entre procesos. El SO lo libera si el proceso muere."""

    def __init__(self, ruta=CANDADO):
        self.ruta = ruta
        self.f = None

    def tomar(self) -> bool:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(self.ruta, "a+")
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            self.f.close()
            self.f = None
            return False

    def soltar(self):
        if not self.f:
            return
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_UN)
        finally:
            self.f.close()
            self.f = None


@dataclass
class Estado:
    activo: bool = False
    total: int = 0
    hechas: int = 0
    errores: list[dict] = field(default_factory=list)
    unidad_actual: list[str] = field(default_factory=list)
    inicio: float | None = None
    fin: float | None = None
    recalculando: bool = False
    mensaje: str = ""
    memoria_max_mb: float = 0.0


class Sincronizador:
    def __init__(self, al_terminar=None):
        self.estado = Estado()
        self.lock = threading.Lock()
        self.cancelar = threading.Event()
        self.al_terminar = al_terminar
        self.cliente: ClienteTracker | None = None
        self.metricas_finales: dict = {}
        self.desde: date | None = None
        self.hasta: date | None = None

    def publico(self) -> dict:
        with self.lock:
            e = asdict(self.estado)
        e["n_errores"] = len(e["errores"])
        e["errores"] = e["errores"][-10:]
        e["segundos"] = round((e["fin"] or time.time()) - e["inicio"], 1) if e["inicio"] else 0
        m = self.cliente.metricas() if (self.estado.activo and self.cliente) else self.metricas_finales
        e.update({"peticiones": 0, "recibidos_429": 0, "mb": 0.0, "rpm_objetivo": rpm_configurado(),
                  "rpm_real": 0, "seg_por_peticion": None, **m})
        if self.estado.activo:
            self._memoria()
            e["memoria_max_mb"] = self.estado.memoria_max_mb
        e["peticiones_por_unidad"] = ppu = peticiones_por_unidad(self.desde or INICIO_GPS, self.hasta or FIN_GPS)
        e["concurrencia"] = self.cliente.concurrencia if self.cliente else hebras_configuradas()
        total_pet = e["total"] * ppu
        # Tiempo restante a partir del ritmo observado (peticiones completadas / tiempo transcurrido).
        e["segundos_restantes"] = None
        if e["activo"] and e["peticiones"] and e["segundos"] > 0:
            ritmo = e["peticiones"] / e["segundos"]
            e["segundos_restantes"] = round(max(0, total_pet - e["peticiones"]) / ritmo)
        return e

    def iniciar(self, codigos: list[str], rpm: int | None = None, hebras: int | None = None,
                desde: date | None = None, hasta: date | None = None) -> dict:
        with self.lock:
            if self.estado.activo:
                return self.publico()
            self.desde, self.hasta = desde, hasta
            if desde is not None and hasta is not None:
                faltan = [c for c in codigos if not tiene_rango(c, desde, hasta)]
            else:
                faltan = [c for c in codigos if not en_cache(c)]
            self.estado = Estado(activo=True, total=len(faltan), inicio=time.time(),
                                 mensaje="Conectando con Millennium Tracker")
            self.cancelar.clear()
            self.metricas_finales = {}
        threading.Thread(target=self._correr, args=(faltan, rpm, hebras or hebras_configuradas()),
                         daemon=True).start()
        return self.publico()

    def detener(self):
        self.cancelar.set()

    def _memoria(self):
        try:
            import psutil
            mb = psutil.Process().memory_info().rss / 1e6
            with self.lock:
                self.estado.memoria_max_mb = round(max(self.estado.memoria_max_mb, mb), 1)
        except ImportError:
            pass

    def _una(self, cliente: ClienteTracker, codigo: str):
        with self.lock:
            self.estado.unidad_actual.append(codigo)
        try:
            if self.desde is not None and self.hasta is not None:
                descargar_rango(cliente, codigo, self.desde, self.hasta)
            else:
                descargar_unidad(cliente, codigo)
        except Cancelado:
            pass  # lo ya descargado quedó guardado por día; se reanuda en la próxima corrida
        except ErrorTracker as e:
            with self.lock:
                self.estado.errores.append({"codigo": codigo, "error": str(e)})
            if e.status in (401, 403):  # sin permiso: no tiene sentido seguir
                self.cancelar.set()
                with self.lock:
                    self.estado.mensaje = str(e)
        finally:
            self._memoria()
            with self.lock:
                self.estado.unidad_actual.remove(codigo)
                self.estado.hechas += 1

    def _correr(self, codigos: list[str], rpm: int | None, hebras: int):
        candado = CandadoProceso()
        if not candado.tomar():
            with self.lock:
                self.estado.activo, self.estado.fin = False, time.time()
                self.estado.mensaje = "Ya hay otra descarga en curso (en la web o en la terminal)."
            return
        try:
            try:
                cliente = self.cliente = ClienteTracker(rpm=rpm, concurrencia=hebras, cancelar=self.cancelar)
            except ErrorTracker as e:
                with self.lock:
                    self.estado.activo, self.estado.mensaje, self.estado.fin = False, str(e), time.time()
                return

            cola: queue.SimpleQueue[str] = queue.SimpleQueue()
            for c in codigos:
                cola.put(c)

            def trabajar():
                while not self.cancelar.is_set():
                    try:
                        c = cola.get_nowait()
                    except queue.Empty:
                        return
                    self._una(cliente, c)

            # Hebras daemon: si el servidor se apaga no se queda esperando la descarga.
            # `hebras` acota las PETICIONES en vuelo (pool del cliente); aquí solo se reparten unidades.
            hilos = [threading.Thread(target=trabajar, daemon=True)
                     for _ in range(min(UNIDADES_A_LA_VEZ, max(1, len(codigos))))]
            for h in hilos:
                h.start()
            for h in hilos:
                h.join()
            self.metricas_finales = cliente.metricas()
            cliente.cerrar()
        finally:
            candado.soltar()

        descargadas = self.estado.hechas - len(self.estado.errores)
        with self.lock:
            if not self.estado.mensaje.startswith("HTTP"):
                self.estado.mensaje = "Detenida" if self.cancelar.is_set() else "Descarga completa"
            self.estado.recalculando = descargadas > 0 and self.al_terminar is not None
        if self.estado.recalculando:
            try:
                self.al_terminar()
            finally:
                with self.lock:
                    self.estado.recalculando = False
        with self.lock:
            self.estado.activo, self.estado.fin = False, time.time()

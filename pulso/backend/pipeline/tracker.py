"""Cliente de la API de Millennium Tracker (Integrations v1, endpoint `code`).

Ver Api_Parametros.md. Este cliente:
- Se autentica con el header `X-API-Key` (el token nunca va en la URL ni en los logs).
- Respeta el límite de 240 solicitudes / 60 s por key, método y ruta: ritmo `MTK_RPM`
  (180 por defecto, tope 220) con un solo limitador para todas las hebras.
- Ante `429`: pausa a todas las hebras lo que diga `Retry-After`, baja el ritmo 25 % y
  reintenta la misma petición (la unidad no se pierde).
- Ante `422 range_too_large`: parte el rango a la mitad.
- Nunca pide datos posteriores a la fecha de corte.
- Guarda solo agregados diarios: coordenadas y rutas se descartan al recibirlas (Ley 29733).
"""
from __future__ import annotations

import json
import os
import queue
import threading
import time
from collections import defaultdict, deque
from concurrent.futures import Future, as_completed
from datetime import date, datetime, timedelta

import httpx
from dotenv import load_dotenv

from .config import BACKEND, FIN_GPS, GPS_DIR, INICIO_GPS

BASE = "https://millenniumtracker.com/api/integrations/v1/code/"
SILENCIO_MIN_HORAS = 1.0      # el equipo reporta cada minuto; más de 1 h sin puntos es silencio
EXCESO_KMH = 100              # velocidad desde la que se cuenta tiempo en exceso
UTC_A_LIMA = timedelta(hours=-5)
VERSION_CACHE = 2             # v2 agrega exceso de velocidad y truncamiento de eventos

RPM_DEFECTO, RPM_MAXIMO, RPM_MINIMO = 180, 220, 20
HEBRAS_DEFECTO = 4        # peticiones en vuelo a la vez (MTK_HEBRAS)
DIAS_TRAMO_DEFECTO = 1    # días por petición (MTK_DIAS_TRAMO). El servidor tarda ~9 s por día activo.

DESCONEXION_TIPOS = {"offline_duration", "unplugged"}
DESCONEXION_MENSAJES = {"energía externa desconectada", "desconexion", "bateria baja", "bateria gps",
                        "error de satelite"}
MANIPULACION_MENSAJES = {"posible manipulacion", "posible manipulacion towing"}
BRUSCOS = ("frenado brusco", "aceleracion brusca", "giro brusco")

# Campos diarios. Los de v2 quedan como "sin dato" (no 0) en cachés v1.
CAMPOS_V1 = ["km", "horas_mov", "km_noche", "reportes", "horas_silencio",
             "ev_desconexion", "ev_manipulacion", "ev_bruscos"]
CAMPOS_V2 = ["ev_exceso", "min_exceso", "vel_max", "eventos_truncados"]
CAMPOS = CAMPOS_V1 + CAMPOS_V2


class ErrorTracker(Exception):
    def __init__(self, status: int, codigo: str, mensaje: str):
        super().__init__(f"HTTP {status} {codigo}: {mensaje}")
        self.status, self.codigo = status, codigo


AYUDA = {
    "missing_api_key": "falta MTK_TOKEN en .env",
    "invalid_api_key": "el token no es válido",
    "forbidden": "el token no tiene el permiso `code`",
    "code_not_found": "la unidad no existe en el Tracker",
    "code_not_unique": "el código de unidad está duplicado en el Tracker",
    "route_history_failed": "el Tracker no pudo armar el historial",
    "no_user_context": "el Tracker no tiene contexto de usuario para la key",
}


def _cargar_env():
    for ruta in (BACKEND / ".env", BACKEND.parent.parent / ".env"):
        load_dotenv(ruta)


def leer_token() -> str:
    _cargar_env()
    token = os.environ.get("MTK_TOKEN", "").strip().strip("\"'")
    if not token or token in ("mtk_", "mtk_TU_TOKEN"):
        raise ErrorTracker(401, "missing_api_key", AYUDA["missing_api_key"])
    return token


def _entero_env(nombre: str, defecto: int, minimo: int, maximo: int) -> int:
    _cargar_env()
    try:
        v = int(os.environ.get(nombre, defecto))
    except ValueError:
        v = defecto
    return max(minimo, min(maximo, v))


def rpm_configurado() -> int:
    return _entero_env("MTK_RPM", RPM_DEFECTO, RPM_MINIMO, RPM_MAXIMO)


def hebras_configuradas() -> int:
    return _entero_env("MTK_HEBRAS", HEBRAS_DEFECTO, 1, 32)


def dias_tramo_configurado() -> int:
    return _entero_env("MTK_DIAS_TRAMO", DIAS_TRAMO_DEFECTO, 1, 7)


class Limitador:
    """Un solo limitador para todas las hebras: espaciado fijo, pausa global y ritmo adaptable."""

    def __init__(self, rpm: int):
        self.rpm = float(rpm)
        self.siguiente = 0.0
        self.pausa_hasta = 0.0
        self.lock = threading.Lock()
        self.marcas: deque[float] = deque()  # momentos de las peticiones del último minuto

    def esperar(self):
        with self.lock:
            ahora = time.monotonic()
            turno = max(ahora, self.siguiente, self.pausa_hasta)
            self.siguiente = turno + 60.0 / self.rpm
        espera = turno - time.monotonic()
        if espera > 0:
            time.sleep(espera)
        with self.lock:
            self.marcas.append(time.monotonic())

    def penalizar(self, segundos: float):
        """429: todas las hebras esperan `segundos` y el ritmo baja 25 %."""
        with self.lock:
            self.pausa_hasta = max(self.pausa_hasta, time.monotonic() + segundos)
            self.rpm = max(RPM_MINIMO, self.rpm * 0.75)

    def ritmo_real(self) -> int:
        """Peticiones iniciadas en los últimos 60 s."""
        with self.lock:
            limite = time.monotonic() - 60
            while self.marcas and self.marcas[0] < limite:
                self.marcas.popleft()
            return len(self.marcas)


class Cancelado(Exception):
    pass


class PoolDaemon:
    """Hebras daemon que ejecutan tramos. Acota cuántas peticiones están en vuelo a la vez.

    Daemon a propósito: si el servidor se reinicia, no se queda esperando la descarga.
    """

    def __init__(self, n: int, cancelar: threading.Event | None = None):
        self.cola: queue.SimpleQueue = queue.SimpleQueue()
        self.cancelar = cancelar or threading.Event()
        for _ in range(max(1, n)):
            threading.Thread(target=self._trabajar, daemon=True).start()

    def _trabajar(self):
        while True:
            fn, args, fut = self.cola.get()
            if fn is None:
                return
            if not fut.set_running_or_notify_cancel():
                continue
            if self.cancelar.is_set():
                fut.set_exception(Cancelado())
                continue
            try:
                fut.set_result(fn(*args))
            except BaseException as e:  # noqa: BLE001 — se entrega al que espera
                fut.set_exception(e)

    def enviar(self, fn, *args) -> Future:
        fut: Future = Future()
        self.cola.put((fn, args, fut))
        return fut


def tramos(desde: date, hasta: date, dias: int) -> list[tuple[date, date]]:
    """Bloques de `dias` días, del más reciente al más antiguo (lo reciente define la ficha)."""
    out, fin = [], hasta
    while fin >= desde:
        ini = max(desde, fin - timedelta(days=dias - 1))
        out.append((ini, fin))
        fin = ini - timedelta(days=1)
    return out


class ClienteTracker:
    def __init__(self, rpm: int | None = None, dias_por_peticion: int | None = None,
                 concurrencia: int | None = None, cancelar: threading.Event | None = None, timeout: float = 300):
        self.token = leer_token()
        self.lim = Limitador(rpm or rpm_configurado())
        self.dias = dias_por_peticion or dias_tramo_configurado()
        self.concurrencia = concurrencia or hebras_configuradas()
        self.http = httpx.Client(timeout=timeout, headers={"Accept": "application/json", "X-API-Key": self.token},
                                 limits=httpx.Limits(max_connections=self.concurrencia + 2))
        self.pool = PoolDaemon(self.concurrencia, cancelar)
        self.lock = threading.Lock()
        self.peticiones = 0
        self.recibidos_429 = 0
        self.bytes = 0
        self.segundos_red = 0.0

    def cerrar(self):
        self.http.close()

    def metricas(self) -> dict:
        with self.lock:
            return {"peticiones": self.peticiones, "recibidos_429": self.recibidos_429,
                    "mb": round(self.bytes / 1e6, 1), "rpm_objetivo": round(self.lim.rpm),
                    "rpm_real": self.lim.ritmo_real(),
                    "seg_por_peticion": round(self.segundos_red / self.peticiones, 1) if self.peticiones else None}

    def _get(self, codigo: str, desde: date, hasta: date) -> dict:
        params = {"from": f"{desde.isoformat()}T00:00:00-05:00",
                  "to": f"{(hasta + timedelta(days=1)).isoformat()}T00:00:00-05:00",
                  "limit": 2000}
        errores_red = 0
        intentos_429 = 0
        while True:
            self.lim.esperar()
            t0 = time.monotonic()
            try:
                r = self.http.get(BASE + codigo, params=params)
            except httpx.HTTPError as e:
                errores_red += 1
                if errores_red >= 5:
                    raise ErrorTracker(0, "sin_conexion", type(e).__name__)
                time.sleep(5 * errores_red)
                continue
            with self.lock:
                self.peticiones += 1
                self.bytes += len(r.content)
                self.segundos_red += time.monotonic() - t0
            if r.status_code == 200:
                return r.json()
            try:
                cuerpo = r.json()
            except ValueError:
                cuerpo = {}
            codigo_err = str(cuerpo.get("error") or cuerpo.get("code") or cuerpo.get("message") or r.status_code)
            if r.status_code == 429:
                with self.lock:
                    self.recibidos_429 += 1
                intentos_429 += 1
                if intentos_429 > 20:
                    raise ErrorTracker(429, "too_many_requests", "límite agotado tras 20 intentos")
                try:
                    espera = float(r.headers.get("Retry-After", 60))
                except ValueError:
                    espera = 60.0
                self.lim.penalizar(espera)
                continue
            if r.status_code in (500, 503) and errores_red < 4:
                errores_red += 1
                time.sleep(5 * errores_red)
                continue
            raise ErrorTracker(r.status_code, codigo_err, AYUDA.get(codigo_err, "revisa la respuesta"))

    def _tramo(self, codigo: str, desde: date, hasta: date) -> dict[str, dict]:
        """Pide un tramo y lo resume. Si la API dice range_too_large, lo parte en dos."""
        try:
            crudo = self._get(codigo, desde, hasta)
        except ErrorTracker as e:
            if e.status == 422 and "range" in e.codigo and hasta > desde:
                medio = desde + (hasta - desde) // 2
                return {**self._tramo(codigo, desde, medio), **self._tramo(codigo, medio + timedelta(days=1), hasta)}
            raise
        return resumir(crudo, desde, hasta)  # la respuesta cruda se descarta al salir

    def historial(self, codigo: str, desde: date, hasta: date, ya: dict | None = None,
                  al_recibir=None) -> dict[str, dict]:
        """Agregados diarios de `desde` a `hasta`, recortado a la fecha de corte.

        Los tramos de la unidad se piden EN PARALELO (acotados por `concurrencia` y el limitador),
        del más reciente al más antiguo. Se saltan los días que ya están en `ya`. `al_recibir(dias)`
        se llama con cada tramo que llega, para guardar el avance.
        """
        hasta = min(hasta, FIN_GPS)
        desde = max(desde, INICIO_GPS)
        ya = ya or {}
        pendientes = [(a, b) for a, b in tramos(desde, hasta, self.dias)
                      if any((a + timedelta(days=i)).isoformat() not in ya for i in range((b - a).days + 1))]
        futuros = [self.pool.enviar(self._tramo, codigo, a, b) for a, b in pendientes]
        dias: dict[str, dict] = dict(ya)
        error: BaseException | None = None
        for fut in as_completed(futuros):
            try:
                parte = fut.result()
            except BaseException as e:  # noqa: BLE001 — se espera al resto para no perder lo descargado
                error = error or e
                continue
            dias.update(parte)
            if al_recibir:
                al_recibir(parte)
        if error:
            raise error
        return dias


def _horas(valor) -> float:
    try:
        h, m, s = (int(x) for x in str(valor).split(":"))
        return h + m / 60 + s / 3600
    except ValueError:
        return 0.0


def _km(valor) -> float:
    try:
        return float(str(valor).split()[0])
    except (ValueError, IndexError):
        return 0.0


def _vacio() -> dict:
    d = {k: 0 for k in CAMPOS}
    d.update(km=0.0, horas_mov=0.0, km_noche=0.0, horas_silencio=0.0, min_exceso=0.0, vel_max=0.0)
    return d


def resumir(respuesta: dict, desde: date, hasta: date) -> dict[str, dict]:
    """Respuesta cruda del API → {dia: agregados}. Descarta coordenadas."""
    dias: dict[str, dict] = defaultdict(_vacio)
    puntos: list[tuple[datetime, float]] = []
    for item in (respuesta.get("historial") or {}).get("items") or []:
        for p in item.get("positions") or []:
            try:
                puntos.append((datetime.fromisoformat(p["t"]), float(p.get("s") or 0)))  # `t` en hora de Lima
            except (KeyError, TypeError, ValueError):
                pass
        if item.get("status") != "drive":
            continue
        try:  # el epoch del API viene desplazado; "formatted" es la hora local correcta
            inicio = datetime.strptime(item["start"]["time"]["formatted"], "%d-%m-%Y %H:%M:%S")
        except (KeyError, TypeError, ValueError):
            continue
        stats = {s["key"]: s["value"] for s in item.get("stats") or []}
        km = _km(stats.get("distance", "0"))
        d = dias[inicio.date().isoformat()]
        d["km"] += km
        d["horas_mov"] += _horas(stats.get("duration", "0:0:0"))
        if inicio.hour >= 22 or inicio.hour < 6:
            d["km_noche"] += km

    eventos = respuesta.get("eventos") or {}
    for ev in eventos.get("items") or []:
        try:
            t = datetime.fromisoformat(ev["time"]) + UTC_A_LIMA  # `time` viene en UTC
        except (KeyError, TypeError, ValueError):
            continue
        tipo, msg = str(ev.get("type", "")), str(ev.get("message", "")).strip().lower()
        d = dias[t.date().isoformat()]
        if tipo == "overspeed":
            d["ev_exceso"] += 1
        elif tipo in DESCONEXION_TIPOS or msg in DESCONEXION_MENSAJES:
            d["ev_desconexion"] += 1
        elif msg in MANIPULACION_MENSAJES:
            d["ev_manipulacion"] += 1
        elif any(b in msg for b in BRUSCOS):
            d["ev_bruscos"] += 1
    if eventos.get("hasMore"):  # la página de eventos quedó corta: se marca, no se pide otra (60 MB más)
        for dia in list(dias) or [desde.isoformat()]:
            dias[dia]["eventos_truncados"] = 1

    puntos = sorted(set(puntos))
    tiempos = [t for t, _ in puntos]
    for (t, v), siguiente in zip(puntos, tiempos[1:] + [None]):
        d = dias[t.date().isoformat()]
        d["reportes"] += 1
        d["vel_max"] = max(d["vel_max"], v)
        if v >= EXCESO_KMH and siguiente is not None:
            d["min_exceso"] += min((siguiente - t).total_seconds(), 60) / 60  # tramos de hasta 1 min
    # Silencios: huecos entre puntos, incluidos el inicio y el fin de la ventana pedida.
    inicio_v = datetime.combine(desde, datetime.min.time())
    fin_v = datetime.combine(hasta + timedelta(days=1), datetime.min.time())
    bordes = [inicio_v] + [t for t in tiempos if inicio_v <= t < fin_v] + [fin_v]
    for a, b in zip(bordes, bordes[1:]):
        if (b - a).total_seconds() / 3600 >= SILENCIO_MIN_HORAS:
            cursor = a
            while cursor < b:
                fin_dia = datetime.combine(cursor.date() + timedelta(days=1), datetime.min.time())
                tramo = min(b, fin_dia)
                dias[cursor.date().isoformat()]["horas_silencio"] += (tramo - cursor).total_seconds() / 3600
                cursor = tramo
    d = desde
    while d <= hasta:  # una fila por día pedido: sin puntos = silencio, no 0 km "real"
        dias[d.isoformat()]
        d += timedelta(days=1)
    return {k: {kk: round(vv, 3) for kk, vv in v.items()} for k, v in dias.items()
            if desde.isoformat() <= k <= hasta.isoformat()}


# ---------------- Caché por unidad ----------------

def ruta_cache(codigo: str):
    return GPS_DIR / f"{codigo}.json"


def en_cache(codigo: str) -> bool:
    return ruta_cache(codigo).exists()


def leer_cache(codigo: str) -> dict[str, dict]:
    """{dia: agregados}. Acepta el formato v1 (dict plano) y v2 ({"version", "dias"})."""
    crudo = json.loads(ruta_cache(codigo).read_text(encoding="utf-8"))
    return crudo["dias"] if "version" in crudo else crudo


def ruta_parcial(codigo: str):
    return GPS_DIR / "parcial" / f"{codigo}.json"


def _escribir(ruta, contenido: dict):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(contenido), encoding="utf-8")
    tmp.replace(ruta)  # escritura atómica: un corte no deja un archivo a medias


def tiene_rango(codigo: str, desde: date, hasta: date) -> bool:
    """True si ya están guardados en SQLite (o caché) todos los días de [desde, hasta]."""
    from . import almacen
    desde = max(desde, INICIO_GPS)
    hasta = min(hasta, FIN_GPS)
    esperados = {(desde + timedelta(days=i)).isoformat() for i in range((hasta - desde).days + 1)}
    ya = almacen.dias_guardados(codigo)
    if esperados.issubset(ya):
        return True
    if ruta_cache(codigo).exists():
        ya |= set(leer_cache(codigo).keys())
        return esperados.issubset(ya)
    return False


def descargar_rango(cliente: ClienteTracker, codigo: str, desde: date, hasta: date,
                    forzar: bool = False) -> dict[str, dict]:
    """Descarga incremental SOLO los días faltantes en [desde, hasta] sin re-descargar ni borrar
    días previos (p. ej. consulta solo la semana nueva 1-8 nov sin volver a pedir sep-oct).
    """
    from . import almacen

    desde = max(desde, INICIO_GPS)
    hasta = min(hasta, FIN_GPS)
    ruta = ruta_cache(codigo)
    parcial = ruta_parcial(codigo)
    ya: dict[str, dict] = {}
    if not forzar:
        if ruta.exists():
            ya.update(leer_cache(codigo))
        if parcial.exists():
            ya.update(json.loads(parcial.read_text(encoding="utf-8")).get("dias", {}))
        # También respeta días ya guardados en SQLite para evitar llamadas repetidas
        for d in almacen.dias_guardados(codigo):
            ya.setdefault(d, {})
    avance = {k: v for k, v in ya.items() if v}
    con = almacen.conectar()
    try:
        def al_recibir(parte: dict[str, dict]):
            avance.update(parte)
            _escribir(parcial, {"version": VERSION_CACHE, "dias": avance})
            almacen.guardar_dias(con, codigo, parte)

        dias = cliente.historial(codigo, desde, hasta, ya=ya, al_recibir=al_recibir)
        # Si ya existía caché completa de la unidad, actualízala con los días nuevos sin perder sep-oct
        if ruta.exists():
            fusion = {**leer_cache(codigo), **{k: v for k, v in dias.items() if v}}
            _escribir(ruta, {"version": VERSION_CACHE, "dias": fusion})
            almacen.guardar_unidad(con, codigo, fusion, VERSION_CACHE)
            parcial.unlink(missing_ok=True)
    finally:
        con.close()
    return dias


def descargar_unidad(cliente: ClienteTracker, codigo: str, forzar: bool = False) -> dict[str, dict]:
    """Trae todo el periodo del reto para una unidad y lo guarda resumido.

    Avance por día: cada tramo que llega se guarda en data/gps/parcial/ y en SQLite, así una
    descarga cortada se reanuda desde el día en que quedó y la ficha ve los días recientes primero.
    Al completar, el archivo pasa a data/gps/<codigo>.json (= unidad en caché).
    """
    from . import almacen

    ruta = ruta_cache(codigo)
    if ruta.exists() and not forzar:
        return leer_cache(codigo)
    parcial = ruta_parcial(codigo)
    ya: dict[str, dict] = {}
    if parcial.exists() and not forzar:
        ya = json.loads(parcial.read_text(encoding="utf-8")).get("dias", {})
    avance = dict(ya)
    con = almacen.conectar()
    try:
        def al_recibir(parte: dict[str, dict]):
            avance.update(parte)
            _escribir(parcial, {"version": VERSION_CACHE, "dias": avance})
            almacen.guardar_dias(con, codigo, parte)

        dias = cliente.historial(codigo, INICIO_GPS, FIN_GPS, ya=ya, al_recibir=al_recibir)
        _escribir(ruta, {"version": VERSION_CACHE, "dias": dias})
        almacen.guardar_unidad(con, codigo, dias, VERSION_CACHE)
        parcial.unlink(missing_ok=True)
    finally:
        con.close()
    return dias

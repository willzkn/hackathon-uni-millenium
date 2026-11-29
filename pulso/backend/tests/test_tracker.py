import json
import time
from datetime import date
from pathlib import Path

import pytest

from pipeline import tracker
from pipeline.config import FIN_GPS


class Falso(tracker.ClienteTracker):
    """Cliente sin red: registra los rangos pedidos y puede simular range_too_large."""

    def __init__(self, max_dias=None, dias=7, demora=0.0, concurrencia=4):
        import threading
        self.dias, self.peticiones, self.pedidos, self.max_dias = dias, 0, [], max_dias
        self.pool = tracker.PoolDaemon(concurrencia)
        self.demora, self.en_vuelo, self.max_en_vuelo = demora, 0, 0
        self._l = threading.Lock()

    def _get(self, codigo, desde, hasta):
        if self.max_dias and (hasta - desde).days + 1 > self.max_dias:
            raise tracker.ErrorTracker(422, "range_too_large", "")
        with self._l:
            self.pedidos.append((desde, hasta))
            self.en_vuelo += 1
            self.max_en_vuelo = max(self.max_en_vuelo, self.en_vuelo)
        time.sleep(self.demora)
        with self._l:
            self.en_vuelo -= 1
        return {}


def test_nunca_pide_despues_del_corte():
    c = Falso()
    dias = c.historial("AAAAAA0000", date(2026, 10, 20), date(2026, 11, 20))
    assert max(h for _, h in c.pedidos) == FIN_GPS
    assert max(dias) == FIN_GPS.isoformat()


def test_solo_pide_la_ventana_que_sirve_el_api():
    """El API responde 422 invalid_range fuera del 1 sep - 31 oct (hora de Lima)."""
    from pipeline.config import INICIO_GPS
    c = Falso(dias=1)
    dias = c.historial("AAAAAA0000", date(2026, 8, 25), date(2026, 11, 5))
    assert min(d for d, _ in c.pedidos) == INICIO_GPS == date(2026, 9, 1)
    assert max(h for _, h in c.pedidos) == FIN_GPS == date(2026, 10, 31)
    assert "2026-08-31" not in dias and "2026-11-01" not in dias


def test_parte_el_rango_si_es_muy_grande():
    c = Falso(max_dias=2)
    dias = c.historial("AAAAAA0000", date(2026, 10, 1), date(2026, 10, 10))
    assert all((h - d).days + 1 <= 2 for d, h in c.pedidos)
    assert len(dias) == 10  # no se pierde ningún día al partir


def test_tramos_del_mas_reciente_al_mas_antiguo():
    t = tracker.tramos(date(2026, 8, 31), date(2026, 11, 1), 1)
    assert len(t) == 63 and t[0] == (date(2026, 11, 1), date(2026, 11, 1)) and t[-1][0] == date(2026, 8, 31)
    assert len(tracker.tramos(date(2026, 8, 31), date(2026, 11, 1), 7)) == 9


def test_tramos_de_una_unidad_van_en_paralelo():
    c = Falso(dias=1, demora=0.2, concurrencia=8)
    t0 = time.monotonic()
    c.historial("AAAAAA0000", date(2026, 10, 1), date(2026, 10, 16))  # 16 tramos de 0.2 s
    assert c.max_en_vuelo == 8                 # nunca más que la concurrencia
    assert time.monotonic() - t0 < 16 * 0.2 / 2  # mucho menos que en serie


def test_reanuda_sin_volver_a_pedir_dias_guardados():
    c = Falso(dias=1)
    ya = {f"2026-10-{d:02d}": {"km": 1.0} for d in range(1, 6)}
    recibidos = []
    dias = c.historial("AAAAAA0000", date(2026, 10, 1), date(2026, 10, 10), ya=ya, al_recibir=recibidos.append)
    assert sorted(d.isoformat() for d, _ in c.pedidos) == [f"2026-10-{d:02d}" for d in range(6, 11)]
    assert len(dias) == 10 and dias["2026-10-01"] == {"km": 1.0}
    assert len(recibidos) == 5


def test_dias_sin_puntos_son_silencio_no_cero_km():
    dias = tracker.resumir({}, date(2026, 10, 1), date(2026, 10, 2))
    assert dias["2026-10-01"]["horas_silencio"] == 24
    assert dias["2026-10-01"]["reportes"] == 0


class Respuesta:
    def __init__(self, status, headers=None, cuerpo=None):
        self.status_code, self.headers, self._c = status, headers or {}, cuerpo or {}
        self.content = b"{}"

    def json(self):
        return self._c


def test_429_pausa_baja_ritmo_y_reintenta_la_misma_peticion(monkeypatch):
    c = tracker.ClienteTracker.__new__(tracker.ClienteTracker)
    c.lim, c.dias = tracker.Limitador(200), 7
    c.lock = __import__("threading").Lock()
    c.peticiones = c.recibidos_429 = c.bytes = 0
    c.segundos_red = 0.0
    pedidos = []
    respuestas = [Respuesta(429, {"Retry-After": "0.05"}, {"error": "too_many_requests"}),
                  Respuesta(200, cuerpo={"ok": True})]

    class Http:
        def get(self, url, params):
            pedidos.append(params["from"])
            return respuestas.pop(0)

    c.http = Http()
    assert c._get("AAAAAA0000", date(2026, 10, 1), date(2026, 10, 7)) == {"ok": True}
    assert len(pedidos) == 2 and pedidos[0] == pedidos[1]  # mismo tramo, no se pierde
    assert c.recibidos_429 == 1
    assert c.lim.rpm == 150  # 200 * 0.75


def test_rpm_respeta_tope(monkeypatch):
    monkeypatch.setenv("MTK_RPM", "999")
    assert tracker.rpm_configurado() == tracker.RPM_MAXIMO == 220
    monkeypatch.setenv("MTK_RPM", "abc")
    assert tracker.rpm_configurado() == 180


def test_limite_se_aplica_despues_de_quitar_la_cache(monkeypatch):
    from pipeline import sincronizar
    monkeypatch.setattr(sincronizar, "en_cache", lambda c: c in {"A", "B"})
    assert sincronizar.pendientes(2, ["A", "B", "C", "D", "E"]) == ["C", "D"]


def test_orden_aleatorio_es_reproducible():
    from pipeline import sincronizar
    try:
        a, b = sincronizar.orden_unidades(), sincronizar.orden_unidades()
    except FileNotFoundError:
        pytest.skip("Excel no disponible")
    assert a == b and a != sorted(a)


def test_un_solo_proceso_descarga_a_la_vez(tmp_path):
    from pipeline.sincronizar import CandadoProceso
    ruta = tmp_path / "gps.lock"
    uno, dos = CandadoProceso(ruta), CandadoProceso(ruta)
    assert uno.tomar()
    assert not dos.tomar()
    uno.soltar()
    assert dos.tomar()
    dos.soltar()


CRUDO = Path(__file__).resolve().parents[3] / "data" / "LRMFIB2429_2026-10-31.json"


@pytest.mark.skipif(not CRUDO.exists(), reason="respuesta real no disponible")
def test_resumen_real_cuadra_con_el_total_del_tracker():
    crudo = json.loads(CRUDO.read_text(encoding="utf-8"))
    d = tracker.resumir(crudo, date(2026, 10, 31), date(2026, 10, 31))["2026-10-31"]
    total = float(next(s["value"] for s in crudo["historial"]["stats"] if s["key"] == "distance").split()[0])
    assert abs(d["km"] - total) / total < 0.01
    assert d["ev_bruscos"] > 0
    assert "lat" not in json.dumps(d)  # sin coordenadas

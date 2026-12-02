"""Login: contraseñas con hash, sesión firmada y API cerrada sin sesión."""
import time

import pytest
from fastapi.testclient import TestClient

from app import auth

SECRETO = "s" * 40


@pytest.fixture
def entorno(monkeypatch):
    monkeypatch.setattr(auth, "_cargar_env", lambda: None)  # no leer los .env reales
    monkeypatch.setenv("PULSO_SECRETO", SECRETO)
    monkeypatch.setenv("PULSO_USUARIOS", f"Ana:{auth.hashear('clave-segura-1', iteraciones=1000)}")
    auth._INTENTOS.clear()


def test_hash_verifica_solo_la_clave_correcta():
    h = auth.hashear("clave-segura-1", iteraciones=1000)
    assert auth.verificar_clave("clave-segura-1", h)
    assert not auth.verificar_clave("otra", h)
    assert not auth.verificar_clave("clave-segura-1", "basura")


def test_autenticar_normaliza_usuario(entorno):
    assert auth.autenticar("  ANA ", "clave-segura-1") == "ana"
    assert auth.autenticar("ana", "mala") is None
    assert auth.autenticar("nadie", "clave-segura-1") is None


def test_sesion_alterada_vencida_o_de_usuario_eliminado_no_vale(entorno, monkeypatch):
    t = auth.crear_sesion("ana")
    assert auth.leer_sesion(t) == "ana"
    cuerpo, firma = t.rsplit(".", 1)
    assert auth.leer_sesion(cuerpo + "." + firma[::-1]) is None
    assert auth.leer_sesion(t, ahora=time.time() + auth.DURACION_S + 1) is None
    monkeypatch.setenv("PULSO_USUARIOS", "")
    assert auth.leer_sesion(t) is None


def test_sin_configuracion_falla_cerrado(monkeypatch):
    monkeypatch.setattr(auth, "_cargar_env", lambda: None)
    monkeypatch.delenv("PULSO_SECRETO", raising=False)
    monkeypatch.delenv("PULSO_USUARIOS", raising=False)
    with pytest.raises(auth.ConfigFaltante):
        auth.crear_sesion("ana")
    with pytest.raises(auth.ConfigFaltante):
        auth.autenticar("ana", "x")
    monkeypatch.setenv("PULSO_SECRETO", "CAMBIA_ESTO_POR_32_O_MAS_CARACTERES_ALEATORIOS")
    with pytest.raises(auth.ConfigFaltante):
        auth.crear_sesion("ana")


def test_bloqueo_tras_intentos_fallidos():
    auth._INTENTOS.clear()
    for _ in range(auth.MAX_INTENTOS):
        assert auth.bloqueado("ana|ip") == 0
        auth.registrar_fallo("ana|ip")
    assert auth.bloqueado("ana|ip") > 0
    assert auth.bloqueado("ana|otra-ip") == 0


def test_api_cerrada_sin_sesion_y_abierta_con_login(entorno):
    from app.main import app
    c = TestClient(app)
    assert c.get("/api/auth/sesion").status_code == 401
    assert c.get("/api/politica").status_code == 401
    assert c.post("/api/auth/login", json={"usuario": "ana", "clave": "mala"}).status_code == 401

    r = c.post("/api/auth/login", json={"usuario": "Ana", "clave": "clave-segura-1"})
    assert r.status_code == 200 and r.json() == {"usuario": "ana"}
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert c.get("/api/auth/sesion").json() == {"usuario": "ana"}
    assert c.get("/api/politica").status_code == 200

    c.post("/api/auth/logout")
    assert c.get("/api/politica").status_code == 401

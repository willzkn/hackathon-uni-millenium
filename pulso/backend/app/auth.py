"""Login de PULSO: usuarios en variables de entorno, sesión en una cookie firmada.

Configuración (en .env de la raíz o del backend, o en las variables del proyecto en Vercel):
  PULSO_SECRETO   clave para firmar las sesiones (32+ caracteres aleatorios)
  PULSO_USUARIOS  usuarios separados por «;» con el formato usuario:hash

Crear o cambiar un usuario (imprime la línea a pegar en PULSO_USUARIOS):
  python -m app.auth usuario

Sin estado en el servidor: la cookie lleva usuario y vencimiento firmados con HMAC, así que
funciona igual con un proceso local que con varias instancias serverless.
"""
from __future__ import annotations

import base64
import getpass
import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time

from pipeline.tracker import _cargar_env

COOKIE = "pulso_sesion"
DURACION_S = 12 * 3600          # una jornada de trabajo
ITERACIONES = 310_000           # PBKDF2-SHA256 (recomendación OWASP)
MAX_INTENTOS = 5                # fallidos por usuario+IP antes de bloquear
BLOQUEO_S = 15 * 60


class ConfigFaltante(RuntimeError):
    pass


# ---------------- Contraseñas ----------------

def hashear(clave: str, sal: bytes | None = None, iteraciones: int = ITERACIONES) -> str:
    sal = sal or secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", clave.encode(), sal, iteraciones)
    return f"pbkdf2_sha256${iteraciones}${sal.hex()}${h.hex()}"


def verificar_clave(clave: str, guardado: str) -> bool:
    try:
        algoritmo, it, sal, h = guardado.split("$")
        if algoritmo != "pbkdf2_sha256":
            return False
        calculado = hashlib.pbkdf2_hmac("sha256", clave.encode(), bytes.fromhex(sal), int(it))
        return hmac.compare_digest(calculado.hex(), h)
    except (ValueError, TypeError):
        return False


# Hash de relleno: si el usuario no existe se verifica igual, para no revelar qué usuarios existen
# por el tiempo de respuesta.
_HASH_FALSO = hashear(secrets.token_urlsafe(16))


def usuarios() -> dict[str, str]:
    _cargar_env()
    crudo = os.environ.get("PULSO_USUARIOS", "").strip().strip("\"'")
    out = {}
    for parte in filter(None, (p.strip() for p in crudo.split(";"))):
        nombre, _, h = parte.partition(":")
        if nombre and h:
            out[nombre.strip().lower()] = h.strip()
    return out


def autenticar(usuario: str, clave: str) -> str | None:
    """Devuelve el usuario normalizado si la clave es correcta."""
    if not usuarios():
        raise ConfigFaltante("No hay usuarios configurados (PULSO_USUARIOS). Crea uno con: python -m app.auth usuario")
    u = usuario.strip().lower()
    guardado = usuarios().get(u)
    ok = verificar_clave(clave, guardado or _HASH_FALSO)
    return u if ok and guardado else None


# ---------------- Sesión firmada ----------------

def _secreto() -> bytes:
    _cargar_env()
    s = os.environ.get("PULSO_SECRETO", "").strip().strip("\"'")
    # El valor de ejemplo de .env.example es público: aceptarlo permitiría falsificar sesiones.
    if len(s) < 32 or s.startswith("CAMBIA_ESTO"):
        raise ConfigFaltante("Falta PULSO_SECRETO (32+ caracteres). Genera uno con: "
                             "python -c \"import secrets; print(secrets.token_urlsafe(48))\"")
    return s.encode()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def crear_sesion(usuario: str, ahora: float | None = None) -> str:
    cuerpo = _b64(json.dumps({"u": usuario, "exp": int((ahora or time.time()) + DURACION_S)}).encode())
    firma = _b64(hmac.new(_secreto(), cuerpo.encode(), hashlib.sha256).digest())
    return f"{cuerpo}.{firma}"


def leer_sesion(token: str | None, ahora: float | None = None) -> str | None:
    """Usuario de una sesión válida y vigente; None si falta, está alterada o venció."""
    if not token or "." not in token:
        return None
    cuerpo, firma = token.rsplit(".", 1)
    esperada = _b64(hmac.new(_secreto(), cuerpo.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(firma, esperada):
        return None
    try:
        datos = json.loads(_unb64(cuerpo))
    except (ValueError, json.JSONDecodeError):
        return None
    if datos.get("exp", 0) < (ahora or time.time()):
        return None
    # Un usuario eliminado de PULSO_USUARIOS pierde el acceso aunque su cookie siga vigente.
    return datos.get("u") if datos.get("u") in usuarios() else None


# ---------------- Freno a la fuerza bruta (por proceso) ----------------

_INTENTOS: dict[str, list[float]] = {}
_LOCK = threading.Lock()


def bloqueado(clave: str, ahora: float | None = None) -> int:
    """Segundos de bloqueo restantes para esta clave (usuario+IP); 0 si puede intentar."""
    ahora = ahora or time.time()
    with _LOCK:
        recientes = [t for t in _INTENTOS.get(clave, []) if ahora - t < BLOQUEO_S]
        _INTENTOS[clave] = recientes
        if len(recientes) >= MAX_INTENTOS:
            return int(BLOQUEO_S - (ahora - recientes[0])) + 1
        return 0


def registrar_fallo(clave: str, ahora: float | None = None) -> None:
    with _LOCK:
        _INTENTOS.setdefault(clave, []).append(ahora or time.time())


def limpiar_fallos(clave: str) -> None:
    with _LOCK:
        _INTENTOS.pop(clave, None)


# ---------------- CLI ----------------

def _cli() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        print("Uso: python -m app.auth <usuario>")
        sys.exit(1)
    nombre = sys.argv[1].strip().lower()
    if ":" in nombre or ";" in nombre:
        print("El usuario no puede tener «:» ni «;».")
        sys.exit(1)
    clave = getpass.getpass(f"Contraseña para {nombre}: ")
    if len(clave) < 10:
        print("Usa al menos 10 caracteres.")
        sys.exit(1)
    if getpass.getpass("Repite la contraseña: ") != clave:
        print("No coinciden.")
        sys.exit(1)
    print("\nAgrega esto a PULSO_USUARIOS (separa varios usuarios con «;»):\n")
    print(f"{nombre}:{hashear(clave)}")


if __name__ == "__main__":
    _cli()

"""Prueba de la API de Millennium Tracker para una unidad. Solo usa la librería estándar.

Uso:
  1. Crea un archivo .env junto a este script con:  MTK_TOKEN=mtk_...
  2. python prueba_gps.py                          (LRMFIB2429, 31 de octubre)
     python prueba_gps.py CODIGO DESDE HASTA       (fechas ISO con -05:00)
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://millenniumtracker.com/api/integrations/v1/code/"
CARPETA = Path(__file__).resolve().parent


def leer_token():
    token = os.environ.get("MTK_TOKEN", "")
    env = CARPETA / ".env"
    if not token and env.exists():
        for linea in env.read_text(encoding="utf-8-sig").splitlines():
            clave, _, valor = linea.partition("=")
            if clave.strip() == "MTK_TOKEN":
                token = valor.strip().strip("\"'")
    if not token or token == "mtk_TU_TOKEN":
        sys.exit("Falta el token. Pon MTK_TOKEN=... en el archivo .env")
    return token


def buscar_registros(nodo):
    """Devuelve la lista de objetos más larga dentro de la respuesta."""
    mejor = []
    if isinstance(nodo, list):
        if nodo and all(isinstance(x, dict) for x in nodo):
            mejor = nodo
        hijos = nodo
    elif isinstance(nodo, dict):
        hijos = nodo.values()
    else:
        return mejor
    for hijo in hijos:
        candidato = buscar_registros(hijo)
        if len(candidato) > len(mejor):
            mejor = candidato
    return mejor


def aplanar(registro):
    plano = {}
    for clave, valor in registro.items():
        if isinstance(valor, dict):
            plano.update(aplanar(valor))
        else:
            plano[clave.lower()] = valor
    return plano


def numeros(filas, campo):
    salida = []
    for fila in filas:
        try:
            salida.append(float(fila[campo]))
        except (KeyError, TypeError, ValueError):
            pass
    return salida


def main():
    args = sys.argv[1:]
    codigo = args[0] if args else "LRMFIB2429"
    desde = args[1] if len(args) > 1 else "2026-10-31T00:00:00-05:00"
    hasta = args[2] if len(args) > 2 else "2026-11-01T00:00:00-05:00"
    consulta = urllib.parse.urlencode({"from": desde, "to": hasta, "api_key": leer_token()})
    url = f"{BASE}{urllib.parse.quote(codigo, safe='')}?{consulta}"

    print(f"Consultando {codigo} desde {desde} hasta {hasta}")
    try:
        pedido = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(pedido, timeout=60) as r:
            estado, cuerpo = r.status, r.read()
    except urllib.error.HTTPError as e:
        # No se imprime la URL porque contiene el token.
        ayuda = {401: "revisa el token", 403: "token sin permiso", 404: "revisa el código o la ruta",
                 429: "límite de peticiones, espera un minuto"}.get(e.code, "revisa la respuesta")
        sys.exit(f"Error HTTP {e.code}: {ayuda}")
    except (urllib.error.URLError, TimeoutError) as e:
        sys.exit(f"No se pudo conectar: {getattr(e, 'reason', e)}")

    try:
        datos = json.loads(cuerpo)
    except ValueError:
        sys.exit(f"HTTP {estado}, pero la respuesta no es JSON ({len(cuerpo)} bytes)")

    salida = CARPETA / "data"
    salida.mkdir(exist_ok=True)
    nombre = "".join(c for c in f"{codigo}_{desde[:10]}" if c.isalnum() or c in "-_")
    archivo = salida / f"{nombre}.json"
    archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")

    filas = [aplanar(x) for x in buscar_registros(datos)]
    print(f"HTTP {estado} | {len(cuerpo)} bytes | guardado en data/{archivo.name}")
    if isinstance(datos, dict):
        print("Claves principales:", ", ".join(datos))
    print("Registros encontrados:", len(filas))
    if not filas:
        print("Sin registros: es falta de señal o de datos, no equivale a 0 km.")
        return
    campos = sorted(set().union(*filas))
    print("Campos:", ", ".join(campos))
    odometro = [v for v in numeros(filas, "io16") if v > 0]
    if odometro:
        print(f"Km según odómetro (io16, máx - mín): {(max(odometro) - min(odometro)) / 1000:.1f}")
    distancia = numeros(filas, "distance")
    if distancia:
        print(f"Suma de 'distance' (confirma la unidad): {sum(distancia):.1f}")


if __name__ == "__main__":
    main()
"""API de PULSO.  uvicorn app.main:app --reload --port 8000"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from functools import lru_cache
from typing import Literal

import pandas as pd
import yaml
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from app import auth
from pipeline.config import (CORTE_FINAL, DATA, DB, INICIO_GPS, POLITICA, SALIDA_CONTRATO, SALIDA_CUOTA,
                             ruta_excel)
from pipeline.correr import conectar, correr
from pipeline.sincronizar import Sincronizador, pendientes
from pipeline.tracker import RPM_MAXIMO, RPM_MINIMO, ErrorTracker, leer_token
from pipeline import almacen, plantillas
from pipeline.datos import cargar_cuotas, estado_al_corte

app = FastAPI(title="PULSO", version="0.1.0")

# Rutas de /api que se pueden usar sin sesión.
RUTAS_PUBLICAS = {"/api/auth/login", "/api/auth/logout"}


@app.middleware("http")
async def exigir_sesion(request: Request, call_next):
    """Toda ruta /api/* (salvo login/logout) exige una sesión válida. Se registra antes que CORS para
    que CORS quede por fuera y también las respuestas 401 lleven sus cabeceras."""
    ruta = request.url.path
    if request.method == "OPTIONS" or not ruta.startswith("/api/") or ruta in RUTAS_PUBLICAS:
        return await call_next(request)
    try:
        usuario = auth.leer_sesion(request.cookies.get(auth.COOKIE))
    except auth.ConfigFaltante as e:
        return JSONResponse({"detail": str(e)}, status_code=500)
    if not usuario:
        return JSONResponse({"detail": "Sesión no iniciada o vencida"}, status_code=401)
    request.state.usuario = usuario
    return await call_next(request)


app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["*"], allow_headers=["*"], allow_credentials=True)


class Credenciales(BaseModel):
    usuario: str
    clave: str


def _es_https(request: Request) -> bool:
    return request.headers.get("x-forwarded-proto", request.url.scheme) == "https"


@app.post("/api/auth/login")
def login(c: Credenciales, request: Request, response: Response):
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "").split(",")[0]
    llave = f"{c.usuario.strip().lower()}|{ip}"
    espera = auth.bloqueado(llave)
    if espera:
        raise HTTPException(429, f"Demasiados intentos fallidos. Intenta de nuevo en {-(-espera // 60)} min.")
    try:
        usuario = auth.autenticar(c.usuario, c.clave)
        token = auth.crear_sesion(usuario) if usuario else None
    except auth.ConfigFaltante as e:
        raise HTTPException(500, str(e))
    if not usuario:
        auth.registrar_fallo(llave)
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    auth.limpiar_fallos(llave)
    response.set_cookie(auth.COOKIE, token, max_age=auth.DURACION_S, httponly=True, samesite="lax",
                        secure=_es_https(request), path="/")
    return {"usuario": usuario}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    response.delete_cookie(auth.COOKIE, path="/", httponly=True, samesite="lax", secure=_es_https(request))
    return {"ok": True}


@app.get("/api/auth/sesion")
def sesion(request: Request):
    return {"usuario": request.state.usuario}


_LOCAL = threading.local()


def _db() -> sqlite3.Connection:
    """Una conexión por hebra: FastAPI atiende en paralelo y SQLite no comparte cursores entre hebras."""
    con = getattr(_LOCAL, "con", None)
    if con is None:
        conectar().close()  # crea las tablas si no existen
        con = _LOCAL.con = sqlite3.connect(DB)
    return con


def _ultima(con) -> tuple[int, dict]:
    fila = con.execute("SELECT id, metricas FROM corrida ORDER BY id DESC LIMIT 1").fetchone()
    if not fila:
        correr()
        fila = con.execute("SELECT id, metricas FROM corrida ORDER BY id DESC LIMIT 1").fetchone()
    return fila[0], json.loads(fila[1])


def _decisiones(con, cid: int) -> dict[str, dict]:
    """Decisión vigente por contrato: la última tomada sobre el MISMO caso que tiene en la corrida `cid`.

    Si el contrato cambió de caso (nuevo GPS, otra política), la decisión anterior ya no aplica
    y el contrato vuelve a quedar pendiente.
    """
    filas = con.execute(
        "SELECT d.contrato, d.decision, d.mensaje, d.nota, d.fecha FROM decisiones d "
        "JOIN cola c ON c.contrato = d.contrato AND c.caso = d.caso AND c.corrida_id = ? ORDER BY d.id",
        (cid,)).fetchall()
    return {c: {"decision": d, "mensaje": m, "nota": n, "fecha": f} for c, d, m, n, f in filas}


_LOCK_CUOTAS = threading.Lock()


def _cuotas() -> pd.DataFrame:
    """Cuotas del Excel; si el archivo cambió en disco se invalidan las cachés que dependen de él.

    Con candado: la web pide varios endpoints a la vez y dos lecturas simultáneas del Excel
    en frío chocan al importar openpyxl.
    """
    with _LOCK_CUOTAS:
        mtime = ruta_excel().stat().st_mtime
        if getattr(_cuotas, "mtime", None) != mtime:
            cargar_cuotas.cache_clear()
            _estado_corte.cache_clear()
            _kpis_cartera.cache_clear()
            _cuotas.mtime = mtime
        df = cargar_cuotas()
        _estado_corte()
        return df


DIAS_ES = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


@lru_cache(maxsize=4)
def _kpis_cartera(ventana_dias: int) -> dict:
    """KPIs de la cartera activa al corte.

    Cartera activa = contratos con alguna cuota que vence después del corte (los mismos que se
    predicen y entran a la cola). Mora = alguna cuota vencida hace `dias_atraso`+ días sin completar.
    """
    from pipeline.datos import contratos_en_mora_al_corte
    c = pd.Timestamp(CORTE_FINAL)
    todas = cargar_cuotas()
    activos = set(todas.loc[todas["vence"] > c, "contrato"])
    cuotas = todas[todas["contrato"].isin(activos)]
    total = len(activos)
    en_mora = contratos_en_mora_al_corte(cuotas, CORTE_FINAL, dias=7)
    al_dia = total - len(en_mora)
    fin = c + pd.Timedelta(days=ventana_dias)
    ventana = cuotas[(cuotas["vence"] > c) & (cuotas["vence"] <= fin)]
    conteo_dia = ventana.groupby(ventana["vence"].dt.date).size().to_dict()
    dias = [(c + pd.Timedelta(days=i)).date() for i in range(1, ventana_dias + 1)]
    return {
        "total_contratos": total,
        "contratos_fuera_cartera": int(todas["contrato"].nunique() - total),
        "pagos_al_dia": al_dia,
        "pagos_al_dia_pct": round(al_dia / total, 4) if total else 0.0,
        "en_mora": len(en_mora),
        "en_mora_pct": round(len(en_mora) / total, 4) if total else 0.0,
        "ventana_dias": ventana_dias,
        "ventana_desde": dias[0].isoformat(),
        "ventana_hasta": dias[-1].isoformat(),
        "cuotas_por_vencer": int(len(ventana)),
        "contratos_por_vencer": int(ventana["contrato"].nunique()),
        "vencimientos": [{"dia": d.isoformat(), "etiqueta": f"{DIAS_ES[d.weekday()]} {d.day}",
                          "cuotas": int(conteo_dia.get(d, 0))} for d in dias],
        "_en_mora_set": en_mora,
    }


@app.get("/api/resumen")
def resumen():
    con = _db()
    cid, metricas = _ultima(con)
    previa = con.execute("SELECT id FROM corrida WHERE id < ? ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
    politica = yaml.safe_load(POLITICA.read_text(encoding="utf-8"))
    _cuotas()
    base = _kpis_cartera(int(politica["alerta"]["ventana_dias"]))
    en_mora = base["_en_mora_set"]
    kpis = {k: v for k, v in base.items() if not k.startswith("_")}

    cola_actual = con.execute("SELECT contrato, ficha FROM cola WHERE corrida_id = ? AND en_cola = 1",
                              (cid,)).fetchall()
    en_cola = {c for c, _ in cola_actual}
    # Cuotas de la cola (la más riesgosa de cada contrato) por día de vencimiento, para el gráfico.
    vence_cola: dict[str, int] = {}
    for _, f in cola_actual:
        v = json.loads(f)["vence"]
        vence_cola[v] = vence_cola.get(v, 0) + 1
    kpis["vencimientos"] = [d | {"en_cola": vence_cola.get(d["dia"], 0)} for d in kpis["vencimientos"]]
    kpis |= {"en_cola": len(en_cola),
             "cola_en_mora": len(en_cola & en_mora),
             "mora_fuera_cola": len(en_mora - en_cola)}
    decididos = len(set(_decisiones(con, cid)) & en_cola)
    nombres = {k: v["nombre"] for k, v in politica["casos"].items()}
    return {"corrida_id": cid, "corte": CORTE_FINAL.isoformat(), "metricas": metricas,
            "kpis": kpis, "nombres_casos": nombres, "corrida_previa": previa[0] if previa else None,
            "decididos": decididos}


TAMANOS = (10, 25, 50)


@app.get("/api/cola")
def cola(pagina: int = 1, tamano: int = 25, caso: str | None = None, todos: bool = False,
         pendientes_solo: bool = False, buscar: str | None = None):
    """Cola paginada. `total` y `conteo_casos` se calculan sobre la cola completa (sin paginar)."""
    if tamano not in TAMANOS:
        raise HTTPException(422, f"tamano debe ser uno de {TAMANOS}")
    con = _db()
    cid, _ = _ultima(con)
    dec = _decisiones(con, cid)
    decididos = set(dec)
    base = "FROM cola WHERE corrida_id = ?" + ("" if todos else " AND en_cola = 1")
    args: list = [cid]
    if buscar and buscar.strip():
        q = f"%{buscar.strip().upper()}%"
        base += " AND (UPPER(contrato) LIKE ? OR UPPER(json_extract(ficha, '$.codigo')) LIKE ?)"
        args += [q, q]
    # Contadores de los filtros: respetan la búsqueda, no el caso ni "pendientes" (son los botones).
    vista = [c for (c,) in con.execute(f"SELECT contrato {base}", args)]
    conteo = dict(con.execute(f"SELECT caso, COUNT(*) {base} GROUP BY caso", args).fetchall())
    casos = [c for c in (caso or "").split(",") if c]
    if casos:
        base += f" AND caso IN ({','.join('?' * len(casos))})"
        args += casos
    if pendientes_solo and decididos:
        base += f" AND contrato NOT IN ({','.join('?' * len(decididos))})"
        args += sorted(decididos)
    total = con.execute(f"SELECT COUNT(*) {base}", args).fetchone()[0]
    paginas = max(1, -(-total // tamano))
    pagina = min(max(1, pagina), paginas)
    filas = con.execute(f"SELECT rango, contrato, en_cola, ficha {base} ORDER BY rango LIMIT ? OFFSET ?",
                        [*args, tamano, (pagina - 1) * tamano]).fetchall()
    previa = con.execute("SELECT id FROM corrida WHERE id < ? ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
    contratos = [f[1] for f in filas]
    rango_prev = {}
    if previa and contratos:
        rango_prev = dict(con.execute(
            f"SELECT contrato, rango FROM cola WHERE corrida_id = ? AND contrato IN ({','.join('?' * len(contratos))})",
            [previa[0], *contratos]).fetchall())
    items = []
    for rango, contrato_, en_cola, ficha in filas:
        f = json.loads(ficha)
        f.pop("pasos", None)
        items.append({**f, "rango": rango, "en_cola": bool(en_cola), "rango_previo": rango_prev.get(contrato_),
                      "decision": dec.get(contrato_)})
    return {"items": items, "total": total, "pagina": pagina, "tamano": tamano, "paginas": paginas,
            "conteo_casos": conteo, "total_cola": len(vista), "pendientes": len(set(vista) - decididos)}


@lru_cache(maxsize=1)
def _estado_corte() -> pd.DataFrame:
    return estado_al_corte(cargar_cuotas(), CORTE_FINAL)


@app.get("/api/contratos/{contrato}")
def contrato(contrato: str):
    con = _db()
    cid, _ = _ultima(con)
    fila = con.execute("SELECT rango, en_cola, ficha FROM cola WHERE corrida_id = ? AND contrato = ?",
                       (cid, contrato)).fetchone()
    if not fila:
        raise HTTPException(404, "Contrato no encontrado en la última corrida")
    ficha = json.loads(fila[2])

    _cuotas()
    v = _estado_corte()
    v = v[v["contrato"] == contrato]
    g = almacen.leer(ficha["codigo"])  # solo esta unidad, por índice; GPS acotado al corte como el modelo
    corte = pd.Timestamp(CORTE_FINAL)
    desde = pd.Timestamp(INICIO_GPS)
    hasta = v["vence"].max() if len(v) else corte
    semanas = []
    for lunes in pd.date_range(desde - pd.Timedelta(days=desde.weekday()),
                               hasta - pd.Timedelta(days=hasta.weekday()), freq="7D"):
        domingo = lunes + pd.Timedelta(days=6)
        w = g[(g["dia"] >= lunes) & (g["dia"] <= domingo)]
        q = v[(v["vence"] >= lunes) & (v["vence"] <= domingo)]
        atraso, pagada, vence, refinanciada = None, None, None, False
        if len(q):
            r = q.iloc[0]
            atraso = r["atraso"] if pd.notna(r["atraso"]) else r["atraso_abierto"]
            pagada = bool(r["pagada"]) if r["vence"] <= corte else None
            vence = r["vence"].date().isoformat()
            refinanciada = bool(r["refinanciada"])
        horas_senal = len(w) * 24 - w["horas_silencio"].sum()
        semanas.append({
            "semana": lunes.date().isoformat(),
            "km_dia": round(float(w["km"].sum() / (horas_senal / 24)), 1) if len(w) and horas_senal >= 24 else None,
            "dias_gps": int(len(w)),
            "horas_silencio": round(float(w["horas_silencio"].sum()), 1) if len(w) else None,
            "atraso": None if atraso is None or pd.isna(atraso) else int(atraso),
            "pagada": pagada,
            "vence": vence,
            "refinanciada": refinanciada,
            "futura": bool(lunes > corte),
            "comentario": q.iloc[0]["comentario"] if len(q) else "",
        })
    uso = next((p["resultado"] for p in ficha["pasos"] if p["herramienta"] == "uso_vs_umbral"), {})
    return {**ficha, "rango": fila[0], "en_cola": bool(fila[1]), "semanas": semanas,
            "umbral_km_dia": uso.get("umbral_km_dia"), "decision": _decisiones(con, cid).get(contrato)}


class Decision(BaseModel):
    decision: Literal["aprobada", "editada", "descartada"]
    mensaje: str = ""
    nota: str = ""


@app.post("/api/contratos/{contrato}/decision")
def decidir(contrato: str, d: Decision):
    con = _db()
    cid, _ = _ultima(con)
    fila = con.execute("SELECT caso FROM cola WHERE corrida_id = ? AND contrato = ?", (cid, contrato)).fetchone()
    if not fila:
        raise HTTPException(404, "Contrato no encontrado")
    with con:
        con.execute("INSERT INTO decisiones (corrida_id, contrato, caso, decision, mensaje, nota, fecha) "
                    "VALUES (?,?,?,?,?,?,?)", (cid, contrato, fila[0], d.decision, d.mensaje, d.nota,
                                               datetime.now().isoformat(timespec="seconds")))
    return {"ok": True}


@app.get("/api/politica")
def leer_politica():
    return {"texto": POLITICA.read_text(encoding="utf-8")}


class Politica(BaseModel):
    texto: str


@app.put("/api/politica")
def guardar_politica(p: Politica):
    try:
        pol = yaml.safe_load(p.texto)
        assert isinstance(pol, dict)
        for clave in ("alerta", "uso", "pagos", "casos"):
            assert clave in pol, f"Falta la sección «{clave}»"
        for caso in ("gps_silencio", "auto_quieto", "rueda_no_paga", "deriva_pago", "sano"):
            assert caso in pol["casos"], f"Falta el caso «{caso}»"
    except (yaml.YAMLError, AssertionError) as e:
        raise HTTPException(422, f"La política no es válida: {e}")
    resultado = correr(p.texto)  # primero corre; solo si funciona se guarda
    POLITICA.write_text(p.texto, encoding="utf-8")
    return resultado


# ---------------- GPS: conexión con Millennium Tracker ----------------

SINC = Sincronizador(al_terminar=correr)


class PedidoSync(BaseModel):
    limite: int | None = None      # cuántas unidades NUEVAS (orden aleatorio, semilla 42); None = todas
    rpm: int | None = None         # por defecto MTK_RPM (180); tope 220 de las 240/min por key


@app.get("/api/gps/estado")
def gps_estado():
    """Solo lee estado local: nunca llama a Millennium."""
    almacen.importar_pendientes()  # incluye lo que haya bajado la terminal
    todas = set(_cuotas()["codigo"].dropna().unique())
    return {**SINC.publico(), "gps_disponible": len(almacen.unidades_cargadas() & todas), "unidades": len(todas),
            "otra_descarga": _otra_descarga()}


def _otra_descarga() -> bool:
    """True si otro proceso (p. ej. la terminal) tiene el candado de descarga."""
    if SINC.estado.activo:
        return False
    from pipeline.sincronizar import CandadoProceso
    c = CandadoProceso()
    if c.tomar():
        c.soltar()
        return False
    return True


@app.post("/api/gps/sincronizar")
def gps_sincronizar(p: PedidoSync):
    if p.rpm is not None and not RPM_MINIMO <= p.rpm <= RPM_MAXIMO:
        raise HTTPException(422, f"rpm debe estar entre {RPM_MINIMO} y {RPM_MAXIMO} (límite: 240/min por key)")
    if p.limite is not None and p.limite < 1:
        raise HTTPException(422, "limite debe ser 1 o más")
    try:
        leer_token()
    except ErrorTracker as e:
        raise HTTPException(400, str(e))
    return SINC.iniciar(pendientes(p.limite), rpm=p.rpm)


@app.post("/api/gps/detener")
def gps_detener():
    SINC.detener()
    return SINC.publico()


@app.post("/api/contratos/{contrato}/gps")
def gps_contrato(contrato: str):
    """Trae el recorrido de una sola unidad desde el Tracker y recalcula la cola."""
    cuotas = _cuotas()
    fila = cuotas[cuotas["contrato"] == contrato]
    if fila.empty:
        raise HTTPException(404, "Contrato no encontrado")
    try:
        leer_token()
    except ErrorTracker as e:
        raise HTTPException(400, str(e))
    return SINC.iniciar([fila.iloc[0]["codigo"]])


@app.post("/api/correr")
def recorrer():
    return correr()


@app.get("/api/cola.csv")
def csv_cola():
    """Exactamente lo que muestra la cola: un contrato por fila, con la cuota y la probabilidad de la pantalla."""
    con = _db()
    cid, _ = _ultima(con)
    dec = _decisiones(con, cid)
    filas = []
    for rango, contrato_, ficha in con.execute(
            "SELECT rango, contrato, ficha FROM cola WHERE corrida_id = ? AND en_cola = 1 ORDER BY rango", (cid,)):
        f = json.loads(ficha)
        filas.append({"rango": rango, "contrato": contrato_, "unidad": f["codigo"], "n_cuota": f["n_cuota"],
                      "vence": f["vence"], "probabilidad": round(f["probabilidad"], 6), "caso": f["caso_nombre"],
                      "accion": f["accion"], "decision": (dec.get(contrato_) or {}).get("decision", "pendiente")})
    ruta = DATA / "cola.csv"
    pd.DataFrame(filas).to_csv(ruta, index=False)
    return FileResponse(ruta, media_type="text/csv", filename="pulso_cola.csv")


@app.get("/api/predicciones.csv")
def csv():
    ruta = DATA / "predicciones.csv"
    if not ruta.exists():
        correr()
    return FileResponse(ruta, media_type="text/csv", filename="pulso_predicciones.csv")


# ---------------- Plantillas de predicciones subidas desde la web ----------------

class PlantillaSubida(BaseModel):
    nombre: str
    contenido: str  # texto del CSV (sin multipart: no requiere python-multipart)


@app.get("/api/plantillas")
def ver_plantillas():
    return {"plantillas": plantillas.estado()}


@app.post("/api/plantillas")
def subir_plantilla(p: PlantillaSubida):
    """Valida la plantilla, la deja como vigente para su tipo y recalcula para llenarla.

    Si el recálculo falla se restaura la plantilla anterior: nunca queda una plantilla que no se pueda llenar.
    """
    politica = yaml.safe_load(POLITICA.read_text(encoding="utf-8"))
    try:
        tipo, df = plantillas.validar(p.contenido, _cuotas(), int(politica["alerta"]["ventana_dias"]))
    except plantillas.PlantillaInvalida as e:
        raise HTTPException(422, str(e))
    anterior = plantillas.respaldo(tipo)
    plantillas.guardar(tipo, p.contenido, p.nombre)
    try:
        correr()
    except Exception as e:  # noqa: BLE001
        plantillas.restaurar(tipo, anterior)
        raise HTTPException(500, f"No se pudo llenar la plantilla; se restauró la anterior. Detalle: {e}")
    return {"tipo": tipo, "filas": len(df), "plantillas": plantillas.estado()}


@app.delete("/api/plantillas/{tipo}")
def restaurar_plantilla_oficial(tipo: Literal["contrato", "cuota"]):
    """Descarta la plantilla subida y vuelve a llenar la oficial."""
    if plantillas.eliminar(tipo):
        correr()
    return {"plantillas": plantillas.estado()}


@app.get("/api/predicciones_cuota.csv")
def csv_cuota():
    """Entregable 2: plantilla_predicciones_cuota.csv llena."""
    if not SALIDA_CUOTA.exists():
        correr()
    return FileResponse(SALIDA_CUOTA, media_type="text/csv", filename=SALIDA_CUOTA.name)


@app.get("/api/predicciones_contrato.csv")
def csv_contrato():
    """Entregable 1: plantilla_predicciones.csv llena."""
    if not SALIDA_CONTRATO.exists():
        correr()
    return FileResponse(SALIDA_CONTRATO, media_type="text/csv", filename=SALIDA_CONTRATO.name)

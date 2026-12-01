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
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from pipeline.config import CORTE_FINAL, DATA, DB, POLITICA
from pipeline.correr import conectar, correr
from pipeline.sincronizar import Sincronizador, pendientes
from pipeline.tracker import RPM_MAXIMO, RPM_MINIMO, ErrorTracker, leer_token
from pipeline import almacen
from pipeline.datos import cargar_cuotas, estado_al_corte

app = FastAPI(title="PULSO", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["*"], allow_headers=["*"])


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


def _decisiones(con) -> dict[str, dict]:
    filas = con.execute("SELECT contrato, decision, mensaje, nota, fecha FROM decisiones ORDER BY id").fetchall()
    return {c: {"decision": d, "mensaje": m, "nota": n, "fecha": f} for c, d, m, n, f in filas}


@lru_cache(maxsize=1)
def _kpis_cartera() -> dict:
    """KPIs ejecutivos de cartera al corte (total, al día, en mora/riesgo, por vencer en 7 días)."""
    from pipeline.datos import contratos_en_mora_al_corte
    cuotas = cargar_cuotas()
    total_contratos = int(cuotas["contrato"].nunique())
    en_mora = contratos_en_mora_al_corte(cuotas, CORTE_FINAL, dias=7)
    c = pd.Timestamp(CORTE_FINAL)
    prox7 = cuotas[(cuotas["vence"] > c) & (cuotas["vence"] <= c + pd.Timedelta(days=7))]
    por_vencer_7d = int(prox7["contrato"].nunique())
    al_dia = max(0, total_contratos - len(en_mora))
    return {
        "total_contratos": total_contratos,
        "pagos_al_dia": al_dia,
        "pagos_al_dia_pct": round(al_dia / total_contratos, 4) if total_contratos else 0.0,
        "en_riesgo_mora": len(en_mora),
        "en_riesgo_pct": round(len(en_mora) / total_contratos, 4) if total_contratos else 0.0,
        "por_vencer_7d": por_vencer_7d,
    }


@app.get("/api/resumen")
def resumen():
    con = _db()
    cid, metricas = _ultima(con)
    previa = con.execute("SELECT id FROM corrida WHERE id < ? ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
    decididos = con.execute("SELECT COUNT(DISTINCT contrato) FROM decisiones").fetchone()[0]
    kpis = _kpis_cartera() | {"en_cola": int(metricas.get("en_cola", 0))}
    return {"corrida_id": cid, "corte": CORTE_FINAL.isoformat(), "metricas": metricas,
            "kpis": kpis, "corrida_previa": previa[0] if previa else None, "decididos": decididos}


TAMANOS = (10, 25, 50)


@app.get("/api/cola")
def cola(pagina: int = 1, tamano: int = 25, caso: str | None = None, todos: bool = False,
         pendientes_solo: bool = False, buscar: str | None = None):
    """Cola paginada. `total` y `conteo_casos` se calculan sobre la cola completa (sin paginar)."""
    if tamano not in TAMANOS:
        raise HTTPException(422, f"tamano debe ser uno de {TAMANOS}")
    con = _db()
    cid, _ = _ultima(con)
    base = "FROM cola WHERE corrida_id = ?" + ("" if todos else " AND en_cola = 1")
    args: list = [cid]
    conteo = dict(con.execute(f"SELECT caso, COUNT(*) {base} GROUP BY caso", args).fetchall())
    decididos = {c for (c,) in con.execute("SELECT DISTINCT contrato FROM decisiones")}
    if caso:
        base += " AND caso = ?"
        args.append(caso)
    if buscar and buscar.strip():
        q = f"%{buscar.strip().upper()}%"
        base += " AND (UPPER(contrato) LIKE ? OR UPPER(ficha) LIKE ?)"
        args += [q, q]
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
    dec = _decisiones(con)
    items = []
    for rango, contrato_, en_cola, ficha in filas:
        f = json.loads(ficha)
        f.pop("pasos", None)
        items.append({**f, "rango": rango, "en_cola": bool(en_cola), "rango_previo": rango_prev.get(contrato_),
                      "decision": dec.get(contrato_)})
    vista = set(_contratos_en_vista(con, cid, todos))
    return {"items": items, "total": total, "pagina": pagina, "tamano": tamano, "paginas": paginas,
            "conteo_casos": conteo, "total_cola": len(vista), "pendientes": len(vista - decididos)}


def _contratos_en_vista(con, cid, todos) -> list[str]:
    sql = "SELECT contrato FROM cola WHERE corrida_id = ?" + ("" if todos else " AND en_cola = 1")
    return [c for (c,) in con.execute(sql, (cid,))]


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

    v = _estado_corte()
    v = v[v["contrato"] == contrato]
    g = almacen.leer(ficha["codigo"])  # solo esta unidad, por índice
    semanas = []
    for lunes in pd.date_range("2026-08-31", "2026-11-09", freq="7D"):
        domingo = lunes + pd.Timedelta(days=6)
        w = g[(g["dia"] >= lunes) & (g["dia"] <= domingo)]
        q = v[(v["vence"] >= lunes) & (v["vence"] <= domingo)]
        atraso, pagada = None, None
        if len(q):
            r = q.iloc[0]
            atraso = r["atraso"] if pd.notna(r["atraso"]) else r["atraso_abierto"]
            pagada = bool(r["pagada"]) if r["vence"] <= pd.Timestamp(CORTE_FINAL) else None
        horas_senal = len(w) * 24 - w["horas_silencio"].sum()
        semanas.append({
            "semana": lunes.date().isoformat(),
            "km_dia": round(float(w["km"].sum() / (horas_senal / 24)), 1) if len(w) and horas_senal >= 24 else None,
            "dias_gps": int(len(w)),
            "horas_silencio": round(float(w["horas_silencio"].sum()), 1) if len(w) else None,
            "atraso": None if atraso is None or pd.isna(atraso) else int(atraso),
            "pagada": pagada,
            "futura": bool(lunes > pd.Timestamp(CORTE_FINAL)),
            "comentario": q.iloc[0]["comentario"] if len(q) else "",
        })
    uso = next((p["resultado"] for p in ficha["pasos"] if p["herramienta"] == "uso_vs_umbral"), {})
    return {**ficha, "rango": fila[0], "en_cola": bool(fila[1]), "semanas": semanas,
            "umbral_km_dia": uso.get("umbral_km_dia"), "decision": _decisiones(con).get(contrato)}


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
    todas = set(cargar_cuotas()["codigo"].dropna().unique())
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
    cuotas = cargar_cuotas()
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


@app.get("/api/predicciones.csv")
def csv():
    ruta = DATA / "predicciones.csv"
    if not ruta.exists():
        correr()
    return FileResponse(ruta, media_type="text/csv", filename="pulso_predicciones.csv")


@app.get("/api/predicciones_cuota.csv")
def csv_cuota():
    ruta = DATA / "predicciones_cuota.csv"
    if not ruta.exists():
        correr()
    return FileResponse(ruta, media_type="text/csv", filename="predicciones_cuota.csv")


@app.get("/api/predicciones_contrato.csv")
def csv_contrato():
    ruta = DATA / "predicciones_contrato.csv"
    if not ruta.exists():
        correr()
    return FileResponse(ruta, media_type="text/csv", filename="predicciones_contrato.csv")

"use client";

import { useEffect, useState } from "react";
import { EstadoDecision, FichaCompleta, api, fecha } from "@/lib/api";
import GraficaUso from "./GraficaUso";

const CANAL: Record<string, string> = {
  whatsapp: "WhatsApp",
  llamada: "Llamada",
  tecnico: "Revisión técnica",
  ninguno: "Sin canal",
};

const CONFIRMACION: Record<EstadoDecision, string> = {
  aprobada: "Gestión aprobada.",
  editada: "Gestión editada y aprobada.",
  descartada: "Gestión descartada.",
};

export default function Ficha({
  contrato,
  onDecidido,
  gpsOcupado,
  onTraerGps,
}: {
  contrato: string;
  onDecidido: () => void;
  gpsOcupado: boolean;
  onTraerGps: () => void;
}) {
  const [ficha, setFicha] = useState<FichaCompleta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mensaje, setMensaje] = useState("");
  const [editando, setEditando] = useState(false);
  const [guardando, setGuardando] = useState(false);
  const [verDetalle, setVerDetalle] = useState(false);
  const [copiado, setCopiado] = useState(false);

  useEffect(() => {
    let vivo = true;
    api
      .ficha(contrato)
      .then((f) => {
        if (vivo) {
          setFicha(f);
          setMensaje(f.decision?.mensaje || f.mensaje);
        }
      })
      .catch((e) => vivo && setError(e.message));
    return () => {
      vivo = false;
    };
  }, [contrato]);

  async function decidir(d: EstadoDecision) {
    if (!ficha) return;
    setGuardando(true);
    try {
      await api.decidir(ficha.contrato, d, d === "descartada" ? "" : mensaje);
      setFicha({ ...ficha, decision: { decision: d, mensaje, nota: "", fecha: new Date().toISOString() } });
      setEditando(false);
      onDecidido();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setGuardando(false);
    }
  }

  if (error) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200/80 p-8 text-sm text-rose-600" role="alert">
        No se pudo abrir la ficha: {error}
      </div>
    );
  }
  if (!ficha) {
    return (
      <div className="bg-white rounded-2xl border border-slate-200/80 p-8 text-sm text-slate-400">
        Cargando contrato {contrato}…
      </div>
    );
  }

  const pctRiesgo = Math.min(99, Math.round(ficha.probabilidad * 100));
  const decidido = ficha.decision;
  const tieneGps = ficha.semanas.some((s) => s.dias_gps > 0);
  const badgeEstado =
    ficha.caso === "sano"
      ? { txt: "Al día", cls: "bg-emerald-50 text-emerald-700" }
      : ficha.caso === "gps_silencio"
        ? { txt: "Revisar GPS", cls: "bg-sky-50 text-sky-700" }
        : { txt: "En riesgo", cls: "bg-amber-50 text-amber-700" };

  return (
    <article
      className="bg-white rounded-2xl border border-slate-200/80 p-6 shadow-xs space-y-5"
      aria-labelledby="titulo-ficha"
    >
      {/* Cabecera simple (sin botón "Contactar cliente") */}
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs font-medium text-slate-400">Contrato · Unidad {ficha.codigo}</p>
          <div className="flex items-center gap-3 mt-0.5">
            <h2 id="titulo-ficha" className="text-2xl font-bold text-[#13243E] tracking-tight">
              {ficha.contrato}
            </h2>
            <span className={`text-xs font-semibold px-2.5 py-0.5 rounded-full ${badgeEstado.cls}`}>
              {badgeEstado.txt}
            </span>
          </div>
        </div>
        <span className="text-xs font-medium text-slate-500 bg-slate-100 px-3 py-1 rounded-full">
          Puesto #{ficha.rango} en cola
        </span>
      </header>

      {/* Franja de 3 indicadores clave */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 rounded-xl bg-slate-50/80 border border-slate-200/70 p-4">
        <div className="flex flex-col items-center justify-center sm:border-r sm:border-slate-200/70 sm:pr-4">
          <GaugeRiesgo valor={pctRiesgo} />
          <p className="text-xs text-slate-500 mt-1">Probabilidad de atraso</p>
        </div>
        <div className="flex items-center gap-3 sm:border-r sm:border-slate-200/70 sm:px-3">
          <div className="size-10 rounded-xl bg-blue-50 text-[#13243E] grid place-items-center shrink-0">
            <svg className="size-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9L18 10l-2-4H8L6 10l-2.5 1.1C2.7 11.3 2 12.1 2 13v3c0 .6.4 1 1 1h2" />
              <circle cx="7" cy="17" r="2" />
              <circle cx="17" cy="17" r="2" />
            </svg>
          </div>
          <div className="min-w-0">
            <p className="text-sm font-bold text-[#13243E] truncate">{ficha.caso_nombre}</p>
            <p className="text-xs text-slate-500 truncate">
              {ficha.es_cobranza ? "Requiere seguimiento" : "Verificación operativa"}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3 sm:pl-2">
          <div className="size-10 rounded-xl bg-violet-50 text-violet-700 grid place-items-center shrink-0">
            <svg className="size-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="3" y="4" width="18" height="18" rx="2" />
              <path d="M16 2v4M8 2v4M3 10h18" strokeLinecap="round" />
            </svg>
          </div>
          <div className="min-w-0">
            <p className="text-sm font-bold text-[#13243E] truncate">Vence {fecha(ficha.vence, false)}</p>
            <p className="text-xs text-slate-500">Cuota N° {ficha.n_cuota}</p>
          </div>
        </div>
      </div>

      {/* Centro: Gráfica + Resumen clave simplificado */}
      <div className="grid grid-cols-1 xl:grid-cols-[1.55fr_1fr] gap-5">
        <section className="rounded-xl border border-slate-200/80 p-4">
          <div className="flex items-center justify-between gap-2 mb-3">
            <h3 className="text-sm font-bold text-[#13243E]">Historial de uso y pagos</h3>
            {!tieneGps && (
              <button
                onClick={onTraerGps}
                disabled={gpsOcupado}
                className="text-xs font-semibold px-2.5 py-1 rounded-lg border border-slate-200 text-[#13243E] hover:bg-slate-50 disabled:opacity-50"
              >
                {gpsOcupado ? "Trayendo GPS…" : "Traer GPS"}
              </button>
            )}
          </div>
          <GraficaUso semanas={ficha.semanas} umbral={ficha.umbral_km_dia} />
        </section>

        <section className="rounded-xl bg-slate-50/70 border border-slate-200/70 p-4 flex flex-col justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-[#13243E] mb-3">Resumen clave</h3>
            <ul className="space-y-2.5 text-sm text-slate-600">
              <li className="flex items-start gap-2">
                <span className="size-5 rounded-full bg-emerald-100 text-emerald-700 grid place-items-center text-xs shrink-0 mt-0.5">✓</span>
                <span>{ficha.motivo}</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="size-5 rounded-full bg-blue-100 text-blue-700 grid place-items-center text-xs shrink-0 mt-0.5">✓</span>
                <span>
                  Telemetría GPS: <b className="text-[#13243E]">{tieneGps ? "Disponible" : "Sin descargar aún"}</b>.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="size-5 rounded-full bg-amber-100 text-amber-700 grid place-items-center text-xs shrink-0 mt-0.5">✓</span>
                <span>
                  Acción sugerida: <b className="text-[#13243E]">{ficha.accion}</b> ({CANAL[ficha.canal] ?? ficha.canal}).
                </span>
              </li>
            </ul>
          </div>

          <div>
            <button
              onClick={() => setVerDetalle((v) => !v)}
              className="text-xs font-medium text-blue-700 hover:underline"
            >
              {verDetalle ? "Ocultar detalle del análisis" : "Ver detalle del análisis"}
            </button>
            {verDetalle && (
              <ul className="mt-2.5 space-y-1.5 border-t border-slate-200 pt-2.5 text-xs text-slate-500">
                {ficha.pasos.map((p, idx) => (
                  <li key={idx}>• {p.conclusion}</li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>

      {/* Recomendación y aprobación humana */}
      <section className="rounded-xl bg-blue-50/40 border border-blue-200/70 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-bold text-[#13243E]">✦ Recomendación: {ficha.accion}</h3>
          <span className="text-xs text-slate-500">Canal: {CANAL[ficha.canal] ?? ficha.canal}</span>
        </div>

        {editando ? (
          <textarea
            value={mensaje}
            onChange={(e) => setMensaje(e.target.value)}
            rows={3}
            aria-label="Mensaje para el cliente"
            className="w-full rounded-xl border border-blue-300 bg-white p-3 text-sm text-[#13243E] focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
        ) : (
          <p className="text-sm text-slate-700 bg-white rounded-xl border border-slate-200/80 p-3 whitespace-pre-wrap">
            {mensaje}
          </p>
        )}

        {decidido ? (
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1" role="status">
            <span className="text-sm font-semibold text-emerald-700">{CONFIRMACION[decidido.decision]}</span>
            {decidido.decision !== "descartada" && (
              <button
                className="text-xs font-semibold text-blue-700 hover:underline"
                onClick={() => {
                  navigator.clipboard.writeText(mensaje);
                  setCopiado(true);
                  setTimeout(() => setCopiado(false), 1800);
                }}
              >
                {copiado ? "Copiado ✓" : "Copiar mensaje"}
              </button>
            )}
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2 pt-1">
            {editando ? (
              <>
                <button
                  disabled={guardando}
                  onClick={() => decidir("editada")}
                  className="px-4 py-2 rounded-lg text-sm font-semibold bg-[#1D4ED8] text-white hover:bg-[#1E40AF] disabled:opacity-50"
                >
                  Aprobar con cambios
                </button>
                <button
                  disabled={guardando}
                  onClick={() => {
                    setMensaje(ficha.mensaje);
                    setEditando(false);
                  }}
                  className="px-3.5 py-2 rounded-lg text-sm font-medium bg-white border border-slate-200 text-slate-600 hover:bg-slate-50"
                >
                  Cancelar
                </button>
              </>
            ) : (
              <>
                <button
                  disabled={guardando}
                  onClick={() => decidir("aprobada")}
                  className="px-4 py-2 rounded-lg text-sm font-semibold bg-[#1D4ED8] text-white hover:bg-[#1E40AF] disabled:opacity-50"
                >
                  Aprobar gestión
                </button>
                <button
                  disabled={guardando}
                  onClick={() => setEditando(true)}
                  className="px-3.5 py-2 rounded-lg text-sm font-medium bg-white border border-slate-200 text-[#13243E] hover:bg-slate-50"
                >
                  Editar
                </button>
                <button
                  disabled={guardando}
                  onClick={() => decidir("descartada")}
                  className="px-3.5 py-2 rounded-lg text-sm font-medium bg-white border border-slate-200 text-slate-500 hover:bg-slate-50"
                >
                  Descartar
                </button>
              </>
            )}
          </div>
        )}
      </section>
    </article>
  );
}

function GaugeRiesgo({ valor }: { valor: number }) {
  const radio = 34;
  const circ = Math.PI * radio;
  const offset = circ * (1 - valor / 100);
  const trazo = valor >= 70 ? "#F59E0B" : valor >= 40 ? "#2563EB" : "#10B981";
  return (
    <div className="relative w-24 h-14 flex items-end justify-center">
      <svg className="w-24 h-14 overflow-visible" viewBox="0 0 80 46" aria-hidden>
        <path
          d="M 6 40 A 34 34 0 0 1 74 40"
          fill="none"
          stroke="#E2E8F0"
          strokeWidth="7"
          strokeLinecap="round"
        />
        <path
          d="M 6 40 A 34 34 0 0 1 74 40"
          fill="none"
          stroke={trazo}
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={offset}
        />
      </svg>
      <span className="absolute bottom-0 text-xl font-bold text-[#13243E] tabular-nums">{valor} %</span>
    </div>
  );
}

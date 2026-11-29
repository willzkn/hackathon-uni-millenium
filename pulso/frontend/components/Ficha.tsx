"use client";

import { useEffect, useState } from "react";
import { EstadoDecision, FichaCompleta, api, fecha } from "@/lib/api";
import GraficaUso from "./GraficaUso";
import { MarcaCaso } from "./Cola";

const HERRAMIENTA: Record<string, string> = {
  historial_pagos: "Revisó el historial de pagos",
  silencios_gps: "Buscó silencios del GPS",
  uso_vs_umbral: "Comparó el uso con su umbral personal",
  politica_vigente: "Aplicó la política vigente",
  redactar_gestion: "Redactó la gestión",
};

const CANAL: Record<string, string> = {
  whatsapp: "Mensaje de WhatsApp",
  llamada: "Guion de llamada",
  tecnico: "Nota para el equipo técnico",
  ninguno: "Sin mensaje",
};

const CONFIRMACION: Record<EstadoDecision, string> = {
  aprobada: "Gestión aprobada. El mensaje quedó listo para enviar.",
  editada: "Gestión editada y aprobada. Se guardó tu versión del mensaje.",
  descartada: "Gestión descartada. Quedó registrada para medir qué funcionó.",
};

function valor(v: unknown) {
  if (v == null) return "sin dato";
  if (typeof v === "boolean") return v ? "sí" : "no";
  return String(v);
}

export default function Ficha({ contrato, onDecidido, gpsOcupado, onTraerGps }: {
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
  const [abierto, setAbierto] = useState<number | null>(null);
  const [copiado, setCopiado] = useState(false);

  useEffect(() => {
    // El componente se monta con key={contrato}, así que el estado ya empieza limpio.
    let vivo = true;
    api.ficha(contrato)
      .then((f) => { if (vivo) { setFicha(f); setMensaje(f.decision?.mensaje || f.mensaje); } })
      .catch((e) => vivo && setError(e.message));
    return () => { vivo = false; };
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

  if (error) return <p className="p-8" role="alert">No se pudo abrir la ficha: {error}</p>;
  if (!ficha) return <p className="p-8 text-marino-60">Abriendo la ficha de {contrato}…</p>;

  const diferencia = ficha.probabilidad - ficha.prob_base;
  const decidido = ficha.decision;

  return (
    <article className="px-6 lg:px-10 py-7 max-w-3xl" aria-labelledby="titulo-ficha">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm text-marino-60">
            Puesto {ficha.rango} de la cola, unidad {ficha.codigo}
          </p>
          <h2 id="titulo-ficha" className="ancho text-3xl font-bold tracking-tight mt-1">{ficha.contrato}</h2>
          <p className="flex items-center gap-2 mt-2 font-medium">
            <MarcaCaso caso={ficha.caso} size={14} /> {ficha.caso_nombre}
          </p>
        </div>
        <div className="text-right">
          <p className="ancho text-5xl font-bold leading-none">
            {Math.min(99, Math.round(ficha.probabilidad * 100))}<span className="text-xl font-medium"> %</span>
          </p>
          <p className="text-sm text-marino-60 mt-1.5">
            de llegar a 7+ días de atraso
            {Math.abs(diferencia) >= 0.01 && (
              <> ({diferencia > 0 ? "+" : ""}{Math.round(diferencia * 100)} pts por el uso del vehículo)</>
            )}
          </p>
        </div>
      </header>

      <div className="carril mt-5"><span style={{ width: `${ficha.probabilidad * 100}%` }} /></div>

      <p className="text-xl leading-relaxed mt-6 max-w-[62ch]">{ficha.motivo}</p>
      {!ficha.verificado && (
        <p className="text-sm mt-2 text-marino-60">
          Un número del motivo no coincidió con los datos, así que se muestra la versión corta.
        </p>
      )}

      {!ficha.es_cobranza && ficha.caso === "gps_silencio" && (
        <p className="mt-5 border-l-4 border-cielo bg-cielo-10 px-4 py-3 max-w-[62ch]">
          No llames a cobrar: primero hay que revisar el rastreador. Sin señal no significa que el auto esté parado.
        </p>
      )}

      <section className="mt-8" aria-labelledby="t-grafica">
        <h3 id="t-grafica" className="font-semibold mb-3">Uso del vehículo y pagos por semana</h3>
        <GraficaUso semanas={ficha.semanas} umbral={ficha.umbral_km_dia} />
        {!ficha.semanas.some((s) => s.dias_gps > 0) && (
          <button
            onClick={onTraerGps}
            disabled={gpsOcupado}
            className="mt-3 px-4 py-2 rounded border-2 border-marino font-semibold hover:bg-marino hover:text-blanco disabled:opacity-50"
          >
            {gpsOcupado ? "Trayendo GPS…" : `Traer recorrido de ${ficha.codigo} desde Millennium Tracker`}
          </button>
        )}
      </section>

      <section className="mt-8" aria-labelledby="t-agente">
        <h3 id="t-agente" className="font-semibold mb-3">Cómo llegó el agente a esta recomendación</h3>
        <ol className="border-l-2 border-marino-15 ml-2">
          {ficha.pasos.map((p, i) => (
            <li key={i} className="relative pl-6 pb-4 last:pb-0">
              <span className="ancho absolute -left-[11px] top-0 grid place-items-center size-5 rounded-full bg-marino text-blanco text-[10px] font-bold">
                {i + 1}
              </span>
              <button
                className="text-left w-full group"
                aria-expanded={abierto === i}
                onClick={() => setAbierto(abierto === i ? null : i)}
              >
                <span className="text-sm text-marino-60 group-hover:underline">{HERRAMIENTA[p.herramienta] ?? p.herramienta}</span>
                <span className="block">{p.conclusion}</span>
              </button>
              {abierto === i && (
                <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 text-sm bg-marino-8 rounded px-3 py-2 w-fit">
                  {Object.entries(p.resultado).map(([k, v]) => (
                    <div key={k} className="contents">
                      <dt className="text-marino-60">{k.replaceAll("_", " ")}</dt>
                      <dd className="tabular-nums">{Array.isArray(v) ? v.join(", ") : valor(v)}</dd>
                    </div>
                  ))}
                </dl>
              )}
            </li>
          ))}
        </ol>
      </section>

      <section className="mt-8 border-2 border-marino rounded-md" aria-labelledby="t-gestion">
        <div className="flex flex-wrap items-baseline justify-between gap-2 px-5 pt-4">
          <h3 id="t-gestion" className="font-semibold">{ficha.accion}</h3>
          <span className="text-sm text-marino-60">{CANAL[ficha.canal] ?? ficha.canal}, cuota {ficha.n_cuota} vence el {fecha(ficha.vence)}</span>
        </div>
        <div className="px-5 py-4">
          {editando ? (
            <textarea
              value={mensaje}
              onChange={(e) => setMensaje(e.target.value)}
              rows={4}
              aria-label="Mensaje para el cliente"
              className="w-full border border-marino rounded p-3 leading-relaxed focus:outline-none focus:ring-2 focus:ring-ambar"
            />
          ) : (
            <p className="leading-relaxed bg-cielo-10 rounded p-3 whitespace-pre-wrap">{mensaje}</p>
          )}
        </div>

        {decidido ? (
          <div className="flex flex-wrap items-center gap-3 px-5 pb-4" role="status">
            <p className="font-medium">{CONFIRMACION[decidido.decision]}</p>
            {decidido.decision !== "descartada" && (
              <button
                className="text-sm underline"
                onClick={() => { navigator.clipboard.writeText(mensaje); setCopiado(true); setTimeout(() => setCopiado(false), 1800); }}
              >
                {copiado ? "Copiado" : "Copiar mensaje"}
              </button>
            )}
          </div>
        ) : (
          <div className="flex flex-wrap gap-2 px-5 pb-5">
            {editando ? (
              <>
                <Boton principal disabled={guardando} onClick={() => decidir("editada")}>Aprobar con cambios</Boton>
                <Boton disabled={guardando} onClick={() => { setMensaje(ficha.mensaje); setEditando(false); }}>Deshacer cambios</Boton>
              </>
            ) : (
              <>
                <Boton principal disabled={guardando} onClick={() => decidir("aprobada")}>Aprobar</Boton>
                <Boton disabled={guardando} onClick={() => setEditando(true)}>Editar</Boton>
                <Boton disabled={guardando} onClick={() => decidir("descartada")}>Descartar</Boton>
              </>
            )}
          </div>
        )}
      </section>
      <p className="text-xs text-marino-60 mt-3 max-w-[62ch]">
        Nada se envía solo. PULSO nunca propone bloquear el vehículo ni sanciones.
      </p>
    </article>
  );
}

function Boton({ principal, children, ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { principal?: boolean }) {
  return (
    <button
      {...props}
      className={`px-4 py-2 rounded font-semibold transition-colors disabled:opacity-50
        ${principal ? "bg-ambar text-marino hover:bg-[#ffd23f] border-2 border-ambar" : "border-2 border-marino hover:bg-marino hover:text-blanco"}`}
    >
      {children}
    </button>
  );
}

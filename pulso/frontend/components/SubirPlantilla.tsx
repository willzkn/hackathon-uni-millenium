"use client";

import { useEffect, useRef, useState } from "react";
import { EstadoPlantilla, TipoPlantilla, api, fecha } from "@/lib/api";

const cuando = (iso: string | null) => (iso ? `${fecha(iso.slice(0, 10), false)}, ${iso.slice(11, 16)}` : "");

type Estado = { fase: "" | "subiendo" | "restaurando" | "ok"; mensaje?: string };

export default function SubirPlantilla({ abierto, onCerrar, onAplicada }: {
  abierto: boolean;
  onCerrar: () => void;
  onAplicada: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [plantillas, setPlantillas] = useState<EstadoPlantilla[]>([]);
  const [archivo, setArchivo] = useState<File | null>(null);
  const [arrastrando, setArrastrando] = useState(false);
  const [estado, setEstado] = useState<Estado>({ fase: "" });
  const [error, setError] = useState<string | null>(null);
  const ocupado = estado.fase === "subiendo" || estado.fase === "restaurando";

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (abierto && !d.open) {
      d.showModal();
      api.plantillas().then((r) => setPlantillas(r.plantillas)).catch((e) => setError(e.message));
    } else if (!abierto && d.open) {
      d.close();
    }
  }, [abierto]);

  function elegir(f: File | undefined | null) {
    setError(null);
    setEstado({ fase: "" });
    if (!f) return;
    if (!f.name.toLowerCase().endsWith(".csv")) {
      setError("El archivo debe ser un CSV.");
      return;
    }
    setArchivo(f);
  }

  async function subir() {
    if (!archivo) return;
    setEstado({ fase: "subiendo" });
    setError(null);
    try {
      const r = await api.subirPlantilla(archivo.name, await archivo.text());
      setPlantillas(r.plantillas);
      const t = r.plantillas.find((p) => p.tipo === r.tipo);
      setEstado({ fase: "ok", mensaje: `${t?.titulo ?? r.tipo}: ${r.filas} filas llenas y listas para descargar.` });
      setArchivo(null);
      if (inputRef.current) inputRef.current.value = "";
      onAplicada();
    } catch (e) {
      setError((e as Error).message);
      setEstado({ fase: "" });
    }
  }

  async function restaurar(tipo: TipoPlantilla) {
    setEstado({ fase: "restaurando" });
    setError(null);
    try {
      const r = await api.restaurarPlantilla(tipo);
      setPlantillas(r.plantillas);
      setEstado({ fase: "ok", mensaje: "Se volvió a la plantilla oficial y se llenó de nuevo." });
      onAplicada();
    } catch (e) {
      setError((e as Error).message);
      setEstado({ fase: "" });
    }
  }

  return (
    <dialog
      ref={ref}
      onClose={() => { setEstado({ fase: "" }); setError(null); setArchivo(null); onCerrar(); }}
      onCancel={(e) => ocupado && e.preventDefault()}
      aria-labelledby="t-plantilla"
      className="m-0 ml-auto h-dvh max-h-dvh w-full max-w-xl p-0 bg-[#F4F7FB] text-[#13243E] backdrop:bg-[#13243E]/40"
    >
      <div className="flex flex-col h-full">
        <header className="bg-[#13243E] text-white px-6 py-4 flex items-start justify-between gap-4">
          <div>
            <h2 id="t-plantilla" className="text-xl font-bold">Plantilla de predicciones</h2>
            <p className="text-sm text-sky-200 mt-1 max-w-[46ch]">
              Sube una plantilla vacía; PULSO detecta su tipo, la valida y la devuelve con las probabilidades llenas.
            </p>
          </div>
          <button onClick={onCerrar} disabled={ocupado} className="text-sm underline shrink-0 disabled:opacity-50">
            Cerrar
          </button>
        </header>

        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {/* Zona de carga */}
          <section className="space-y-3">
            <label
              onDragOver={(e) => { e.preventDefault(); setArrastrando(true); }}
              onDragLeave={() => setArrastrando(false)}
              onDrop={(e) => { e.preventDefault(); setArrastrando(false); elegir(e.dataTransfer.files[0]); }}
              className={`flex flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed px-6 py-8 text-center cursor-pointer transition-colors
                ${arrastrando ? "border-[#1D4ED8] bg-blue-50" : "border-slate-300 bg-white hover:border-[#1D4ED8]/60"}
                ${ocupado ? "pointer-events-none opacity-60" : ""}`}
            >
              <svg className="size-8 text-[#1D4ED8]" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <span className="text-sm font-semibold">
                {archivo ? archivo.name : "Arrastra el CSV aquí o haz clic para elegirlo"}
              </span>
              <span className="text-xs text-slate-500">
                {archivo ? `${(archivo.size / 1024).toFixed(1)} KB` : "Formato por contrato o por cuota · máximo 2 MB"}
              </span>
              <input
                ref={inputRef}
                type="file"
                accept=".csv,text/csv"
                className="sr-only"
                onChange={(e) => elegir(e.target.files?.[0])}
              />
            </label>

            <button
              onClick={subir}
              disabled={!archivo || ocupado}
              className="w-full py-2.5 rounded-xl bg-[#1D4ED8] text-white text-sm font-semibold hover:bg-[#1E40AF] disabled:opacity-50"
            >
              {estado.fase === "subiendo" ? "Validando y llenando… (puede tardar un minuto)" : "Subir y llenar plantilla"}
            </button>

            {estado.fase === "ok" && (
              <p role="status" className="rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-3 text-sm text-emerald-800">
                {estado.mensaje}
              </p>
            )}
            {error && (
              <p role="alert" className="rounded-xl bg-rose-50 border border-rose-200 px-4 py-3 text-sm text-rose-700 whitespace-pre-line">
                {error}
              </p>
            )}
          </section>

          {/* Plantillas vigentes */}
          <section className="space-y-3">
            <h3 className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Plantillas vigentes</h3>
            {plantillas.length === 0 && !error && <p className="text-sm text-slate-400">Cargando…</p>}
            {plantillas.map((p) => (
              <article key={p.tipo} className="bg-white rounded-2xl border border-slate-200/80 p-4 shadow-xs space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-bold">{p.titulo}</p>
                    <p className="text-xs text-slate-500 truncate" title={p.nombre}>{p.nombre}</p>
                  </div>
                  <span
                    className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full shrink-0 ${
                      p.origen === "subida"
                        ? "bg-blue-50 text-blue-700"
                        : p.origen === "oficial"
                          ? "bg-slate-100 text-slate-600"
                          : "bg-amber-50 text-amber-700"
                    }`}
                  >
                    {p.origen === "subida" ? "Subida" : p.origen === "oficial" ? "Oficial" : "Sin plantilla"}
                  </span>
                </div>

                <dl className="grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded-lg bg-slate-50 px-3 py-2">
                    <dt className="text-slate-400">Plantilla</dt>
                    <dd className="font-semibold tabular-nums">
                      {p.filas_plantilla != null ? `${p.filas_plantilla} filas` : "—"}
                    </dd>
                    {p.origen === "subida" && (
                      <dd className="text-slate-500 truncate" title={p.archivo_subido ?? ""}>
                        {p.archivo_subido} · {cuando(p.subida_el)}
                      </dd>
                    )}
                  </div>
                  <div className="rounded-lg bg-slate-50 px-3 py-2">
                    <dt className="text-slate-400">Llena</dt>
                    <dd className="font-semibold tabular-nums">{p.filas_llenas != null ? `${p.filas_llenas} filas` : "—"}</dd>
                    {p.llena_el && <dd className="text-slate-500">{cuando(p.llena_el)}</dd>}
                  </div>
                </dl>

                <p className="text-[11px] text-slate-500">
                  Columnas: <code className="text-slate-700">{p.columnas.join(", ")}</code>
                </p>

                <div className="flex flex-wrap items-center gap-2">
                  <a
                    href={api.csvPlantilla[p.tipo]}
                    aria-disabled={p.filas_llenas == null}
                    className={`text-xs font-semibold px-3 py-1.5 rounded-lg bg-blue-50 text-[#1D4ED8] hover:bg-blue-100 ${
                      p.filas_llenas == null ? "pointer-events-none opacity-50" : ""
                    }`}
                  >
                    Descargar llena
                  </a>
                  {p.origen === "subida" && (
                    <button
                      onClick={() => restaurar(p.tipo)}
                      disabled={ocupado}
                      className="text-xs font-medium px-3 py-1.5 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 disabled:opacity-50"
                    >
                      {estado.fase === "restaurando" ? "Restaurando…" : "Volver a la oficial"}
                    </button>
                  )}
                </div>
              </article>
            ))}
          </section>
        </div>
      </div>
    </dialog>
  );
}

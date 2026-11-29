"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

export default function Politica({ abierto, onCerrar, onAplicada }: {
  abierto: boolean;
  onCerrar: () => void;
  onAplicada: () => void;
}) {
  const [texto, setTexto] = useState("");
  const [original, setOriginal] = useState("");
  const [estado, setEstado] = useState<"" | "guardando" | "ok">("");
  const [error, setError] = useState<string | null>(null);
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (abierto && !d.open) {
      d.showModal();
      api.politica().then((p) => { setTexto(p.texto); setOriginal(p.texto); }).catch((e) => setError(e.message));
    } else if (!abierto && d.open) {
      d.close();
    }
  }, [abierto]);

  async function aplicar() {
    setEstado("guardando");
    setError(null);
    try {
      await api.guardarPolitica(texto);
      setOriginal(texto);
      setEstado("ok");
      onAplicada();
    } catch (e) {
      setError((e as Error).message);
      setEstado("");
    }
  }

  return (
    <dialog
      ref={ref}
      onClose={() => { setEstado(""); setError(null); onCerrar(); }}
      aria-labelledby="t-politica"
      className="m-0 ml-auto h-dvh max-h-dvh w-full max-w-xl p-0 bg-blanco text-marino backdrop:bg-marino/40"
    >
      <div className="flex flex-col h-full">
        <header className="bg-marino text-blanco px-6 py-4 flex items-start justify-between gap-4">
          <div>
            <h2 id="t-politica" className="ancho text-xl font-bold">Política de cobranzas</h2>
            <p className="text-sm text-cielo mt-1 max-w-[46ch]">
              Cambia umbrales, ventana o textos. Al guardar, PULSO recalcula y reordena la cola.
            </p>
          </div>
          <button onClick={onCerrar} className="text-sm underline shrink-0">Cerrar</button>
        </header>
        <textarea
          value={texto}
          onChange={(e) => { setTexto(e.target.value); setEstado(""); }}
          spellCheck={false}
          wrap="off"
          aria-label="Contenido de politica.yaml"
          className="flex-1 font-[ui-monospace,Consolas,monospace] text-[13px] leading-relaxed p-5 bg-cielo-10 resize-none focus:outline-none"
        />
        <footer className="border-t border-marino-15 px-6 py-4 flex flex-wrap items-center gap-3">
          <button
            onClick={aplicar}
            disabled={estado === "guardando" || texto === original}
            className="px-4 py-2 rounded font-semibold bg-ambar border-2 border-ambar disabled:opacity-50"
          >
            {estado === "guardando" ? "Recalculando la cola…" : "Guardar y recalcular cola"}
          </button>
          {texto !== original && estado !== "guardando" && (
            <button onClick={() => setTexto(original)} className="text-sm underline">Deshacer cambios</button>
          )}
          {estado === "ok" && <p role="status">Cola recalculada con la nueva política.</p>}
          {error && <p role="alert" className="w-full text-sm">{error}</p>}
        </footer>
      </div>
    </dialog>
  );
}

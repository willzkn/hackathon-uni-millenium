"use client";

import Image from "next/image";
import { useCallback, useEffect, useState } from "react";
import Cola from "@/components/Cola";
import Ficha from "@/components/Ficha";
import Politica from "@/components/Politica";
import SincroGps, { useEstadoGps } from "@/components/SincroGps";
import { FiltroCola, PaginaCola, Resumen, api, fecha, pct } from "@/lib/api";

const FILTRO_INICIAL: FiltroCola = { pagina: 1, tamano: 25, caso: null, soloPendientes: false };

export default function Inicio() {
  const [resumen, setResumen] = useState<Resumen | null>(null);
  const [cola, setCola] = useState<PaginaCola | null>(null);
  const [filtro, setFiltro] = useState<FiltroCola>(FILTRO_INICIAL);
  const [seleccionado, setSeleccionado] = useState<string | null>(null);
  const [politica, setPolitica] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const cargar = useCallback(async () => {
    try {
      const [r, c] = await Promise.all([api.resumen(), api.cola(filtro)]);
      if (!c || !Array.isArray(c.items)) {
        throw new Error("La API respondió la cola en un formato antiguo. Reinicia el backend para cargar la versión nueva");
      }
      setResumen(r);
      setCola(c);
      setError(null);
      setSeleccionado((s) => s ?? c.items[0]?.contrato ?? null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [filtro]);

  useEffect(() => {
    const t = setTimeout(cargar, 0);
    return () => clearTimeout(t);
  }, [cargar]);

  const gps = useEstadoGps(cargar);
  const m = resumen?.metricas;

  return (
    <div className="min-h-dvh lg:h-dvh flex flex-col">
      <header className="bg-marino text-blanco">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3 px-5 lg:px-8 py-3">
          <Image src="/millenniummobility.png" alt="Millennium Mobility" width={168} height={94}
            className="h-9 w-auto" preload />
          <div className="flex items-baseline gap-3 border-l border-white/25 pl-6">
            <h1 className="ancho text-2xl font-bold tracking-tight">Pulso</h1>
            {resumen && (
              <span className="text-sm text-cielo hidden sm:inline">
                Cola del lunes {fecha(nextDay(resumen.corte), false)}, con datos al {fecha(resumen.corte, false)}
              </span>
            )}
          </div>
          <nav className="ml-auto flex items-center gap-2" aria-label="Acciones">
            <a href={api.csv} className="text-sm px-3 py-1.5 rounded border border-white/40 hover:bg-white/10">
              Descargar CSV
            </a>
            <button onClick={() => setPolitica(true)}
              className="text-sm px-3 py-1.5 rounded bg-ambar text-marino font-semibold">
              Editar política
            </button>
          </nav>
        </div>
        {m && (
          <p className="px-5 lg:px-8 pb-3 text-[15px] max-w-5xl leading-snug">
            Del {m.porcentaje_cola} % de contratos con más riesgo, PULSO anticipó{" "}
            <b className="ancho text-ambar">{pct(m.captura_pulso)}</b> de los atrasos de 7+ días; solo con pagos
            se anticipa <b className="ancho">{pct(m.captura_base)}</b>.{" "}
            <span className="text-cielo">Validado con el corte del {fecha(m.corte_validacion, false)}.</span>
          </p>
        )}
        <div className="px-5 lg:px-8 pb-3">
          <SincroGps gps={gps} />
        </div>
      </header>

      {error ? (
        <main className="p-10 max-w-prose">
          <h2 className="ancho text-2xl font-bold">La API no responde</h2>
          <p className="mt-3">{error}.</p>
          <p className="mt-3">
            Inicia el backend con <code className="bg-cielo-10 px-1.5 rounded">uvicorn app.main:app --port 8000</code> dentro de
            <code className="bg-cielo-10 px-1.5 rounded">pulso/backend</code> y vuelve a cargar.
          </p>
          <button onClick={cargar} className="mt-5 px-4 py-2 rounded bg-ambar font-semibold">Reintentar</button>
        </main>
      ) : (
        <main className="flex-1 min-h-0 grid lg:grid-cols-[minmax(340px,420px)_1fr]">
          <div className="flex flex-col min-h-0 border-r border-marino-15 max-lg:max-h-[50dvh]">
            <div className="px-5 py-3 flex items-baseline justify-between border-b border-marino-15">
              <h2 className="font-semibold">Contactar esta semana</h2>
              <span className="text-sm text-marino-60">
                {cola ? `${cola.pendientes} por decidir de ${cola.total_cola}` : ""}
              </span>
            </div>
            {resumen && cola ? (
              <Cola datos={cola} seleccionado={seleccionado} onSeleccionar={setSeleccionado}
                filtro={filtro} onFiltro={setFiltro} />
            ) : (
              <p className="p-5 text-marino-60">Cargando la cola…</p>
            )}
          </div>
          <div className="lg:overflow-y-auto min-h-0">
            {seleccionado ? (
              <Ficha
                key={`${seleccionado}-${resumen?.corrida_id}`}
                contrato={seleccionado}
                onDecidido={cargar}
                gpsOcupado={!!gps.estado?.activo}
                onTraerGps={() => gps.sincronizarContrato(seleccionado)}
              />
            ) : (
              <p className="p-10 text-marino-60">{resumen ? "Elige un contrato de la cola para ver su ficha." : "Cargando la cola…"}</p>
            )}
          </div>
        </main>
      )}

      <Politica abierto={politica} onCerrar={() => setPolitica(false)} onAplicada={cargar} />
    </div>
  );
}

function nextDay(iso: string) {
  const d = new Date(iso + "T00:00:00");
  d.setDate(d.getDate() + 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

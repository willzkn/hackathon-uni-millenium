"use client";

import Image from "next/image";
import { useCallback, useEffect, useState } from "react";
import Cola from "@/components/Cola";
import Dashboard from "@/components/Dashboard";
import Ficha from "@/components/Ficha";
import Politica from "@/components/Politica";
import { useEstadoGps } from "@/components/SincroGps";
import { Caso, FiltroCola, PaginaCola, Resumen, api } from "@/lib/api";
import logo from "@/assets/img/millenniummobility.png";

type Seccion = "dashboard" | "cobranza";

const FILTRO_INICIAL: FiltroCola = { pagina: 1, tamano: 25, casos: [], soloPendientes: false, buscar: "" };
/** El Dashboard siempre lee la cola completa, sin los filtros que el usuario dejó en Cobranza. */
const FILTRO_DASHBOARD: FiltroCola = { ...FILTRO_INICIAL, tamano: 10 };

export default function Inicio() {
  const [seccion, setSeccion] = useState<Seccion>("dashboard");
  const [resumen, setResumen] = useState<Resumen | null>(null);
  const [cola, setCola] = useState<PaginaCola | null>(null);
  const [colaDashboard, setColaDashboard] = useState<PaginaCola | null>(null);
  const [filtro, setFiltro] = useState<FiltroCola>(FILTRO_INICIAL);
  const [seleccionado, setSeleccionado] = useState<string | null>(null);
  const [politica, setPolitica] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const cargar = useCallback(async () => {
    try {
      const [r, c, d] = await Promise.all([api.resumen(), api.cola(filtro), api.cola(FILTRO_DASHBOARD)]);
      if (!c || !Array.isArray(c.items) || !r?.kpis?.ventana_desde || !Array.isArray(r.kpis.vencimientos)) {
        throw new Error("La API respondió en un formato antiguo. Reinicia el backend para cargar la versión nueva");
      }
      setResumen(r);
      setCola(c);
      setColaDashboard(d);
      setError(null);
      setSeleccionado((s) => (s && c.items.some((x) => x.contrato === s) ? s : c.items[0]?.contrato ?? null));
    } catch (e) {
      setError((e as Error).message);
    }
  }, [filtro]);

  useEffect(() => {
    const t = setTimeout(cargar, 0);
    return () => clearTimeout(t);
  }, [cargar]);

  const gps = useEstadoGps(cargar);

  function irACobranza(casos: Caso[] = [], contrato: string | null = null) {
    setFiltro({ ...FILTRO_INICIAL, casos });
    if (contrato) setSeleccionado(contrato);
    setSeccion("cobranza");
  }

  return (
    <div className="min-h-dvh lg:h-dvh flex flex-col lg:flex-row bg-[#F4F7FB] text-[#13243E]">
      {/* Barra lateral (sin apartado de "Configuración") */}
      <aside className="bg-[#13243E] text-white lg:w-60 shrink-0 flex flex-row lg:flex-col items-center lg:items-stretch justify-between px-4 py-3 lg:py-6 gap-4">
        <div className="flex items-center lg:flex-col lg:items-start gap-3 lg:px-2">
          <Image
            src={logo}
            alt="Millennium Mobility"
            width={150}
            height={84}
            className="h-8 lg:h-9 w-auto"
            preload
          />
          <span className="text-xs uppercase tracking-widest text-sky-300 font-semibold hidden sm:inline">
            PULSO · Cobranza
          </span>
        </div>

        <nav className="flex lg:flex-col gap-1.5 lg:mt-6 lg:flex-1" aria-label="Navegación principal">
          <NavItem
            activo={seccion === "dashboard"}
            onClick={() => setSeccion("dashboard")}
            icono={
              <svg className="size-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="3" y="3" width="7" height="7" rx="1" />
                <rect x="14" y="3" width="7" height="7" rx="1" />
                <rect x="3" y="14" width="7" height="7" rx="1" />
                <rect x="14" y="14" width="7" height="7" rx="1" />
              </svg>
            }
          >
            Dashboard
          </NavItem>
          <NavItem
            activo={seccion === "cobranza"}
            onClick={() => setSeccion("cobranza")}
            icono={
              <svg className="size-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M18 20V10M12 20V4M6 20v-6" strokeLinecap="round" />
              </svg>
            }
          >
            Cobranza
          </NavItem>
        </nav>

        <div className="hidden lg:block pt-4 border-t border-white/10">
          <button
            onClick={() => setPolitica(true)}
            className="w-full text-left text-xs font-medium px-3 py-2 rounded-lg text-sky-200 hover:bg-white/10 transition-colors"
          >
            Reglas de política
          </button>
        </div>
      </aside>

      {/* Contenido principal */}
      <div className="flex-1 min-w-0 lg:overflow-y-auto">
        {error ? (
          <main className="p-10 max-w-prose">
            <h2 className="text-2xl font-bold text-[#13243E]">La API no responde</h2>
            <p className="mt-3 text-slate-600">{error}.</p>
            <button
              onClick={cargar}
              className="mt-5 px-4 py-2 rounded-lg bg-[#1D4ED8] text-white font-semibold"
            >
              Reintentar
            </button>
          </main>
        ) : !resumen ? (
          <main className="p-10 text-sm text-slate-500">Cargando PULSO…</main>
        ) : seccion === "dashboard" ? (
          <Dashboard
            resumen={resumen}
            cola={colaDashboard}
            onIrCobranza={irACobranza}
          />
        ) : (
          <main className="w-full p-5 lg:px-8 lg:py-5 flex flex-col lg:h-full gap-4">
            <header className="flex flex-wrap items-center justify-between gap-3 shrink-0">
              <div>
                <h1 className="text-2xl font-bold text-[#13243E] tracking-tight">Panel de Cobranza</h1>
                <p className="text-sm text-slate-500 mt-0.5">
                  Revisa los contratos priorizados y aprueba la gestión sugerida.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <a
                  href={api.csvCola}
                  title="Descarga la cola tal como se ve: contrato, cuota, probabilidad, caso y decisión"
                  className="text-sm font-medium px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-[#13243E] hover:bg-slate-50 shadow-xs"
                >
                  Exportar cola
                </a>
                <button
                  onClick={() => setPolitica(true)}
                  className="text-sm font-semibold px-3.5 py-2 rounded-lg bg-[#FFC400] text-[#13243E] hover:bg-[#f2ba00]"
                >
                  Política
                </button>
              </div>
            </header>

            <div className="flex-1 min-h-0 grid lg:grid-cols-[340px_1fr] gap-5">
              {cola ? (
                <Cola
                  datos={cola}
                  seleccionado={seleccionado}
                  onSeleccionar={setSeleccionado}
                  filtro={filtro}
                  onFiltro={setFiltro}
                  nombres={resumen.nombres_casos}
                />
              ) : (
                <div className="bg-white rounded-2xl border border-slate-200 p-6 text-sm text-slate-400">
                  Cargando cola…
                </div>
              )}

              <div className="lg:overflow-y-auto min-h-0">
                {seleccionado ? (
                  <Ficha
                    key={`${seleccionado}-${resumen.corrida_id}`}
                    contrato={seleccionado}
                    onDecidido={cargar}
                    gpsOcupado={!!gps.estado?.activo}
                    onTraerGps={() => gps.sincronizarContrato(seleccionado)}
                  />
                ) : (
                  <div className="bg-white rounded-2xl border border-slate-200 p-8 text-sm text-slate-500">
                    Selecciona un contrato de la lista para ver su información.
                  </div>
                )}
              </div>
            </div>
          </main>
        )}
      </div>

      <Politica abierto={politica} onCerrar={() => setPolitica(false)} onAplicada={cargar} />
    </div>
  );
}

function NavItem({
  activo,
  onClick,
  icono,
  children,
}: {
  activo: boolean;
  onClick: () => void;
  icono: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      aria-current={activo ? "page" : undefined}
      className={`flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-colors
        ${activo ? "bg-[#1D4ED8] text-white shadow-xs" : "text-slate-300 hover:bg-white/10 hover:text-white"}`}
    >
      {icono}
      <span>{children}</span>
    </button>
  );
}

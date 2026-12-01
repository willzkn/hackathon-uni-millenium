"use client";

import { Caso, PaginaCola, Resumen, api, fecha, pct } from "@/lib/api";
import SincroGps, { useEstadoGps } from "./SincroGps";

const NOMBRE_CASO: Record<Caso, string> = {
  auto_quieto: "Auto quieto",
  gps_silencio: "GPS en silencio",
  rueda_no_paga: "Rueda pero no paga",
  deriva_pago: "Deriva de pago",
  sano: "Sano",
};

const COLOR_CASO: Record<Caso, string> = {
  rueda_no_paga: "bg-amber-500",
  deriva_pago: "bg-[#233D62]",
  auto_quieto: "bg-orange-500",
  gps_silencio: "bg-sky-400",
  sano: "bg-emerald-500",
};

export default function Dashboard({
  resumen,
  cola,
  gps,
  onIrCobranza,
  onAbrirPolitica,
}: {
  resumen: Resumen;
  cola: PaginaCola | null;
  gps: ReturnType<typeof useEstadoGps>;
  onIrCobranza: (caso?: Caso | null) => void;
  onAbrirPolitica: () => void;
}) {
  const m = resumen.metricas;
  const k = resumen.kpis;
  const totalContratos = k?.total_contratos ?? m.contratos;
  const alDiaPct = k ? Math.round(k.pagos_al_dia_pct * 100) : 70;
  const alDiaCount = k?.pagos_al_dia ?? Math.round(totalContratos * 0.7);
  const enRiesgoPct = k ? Math.round(k.en_riesgo_pct * 100) : 30;
  const enRiesgoCount = k?.en_riesgo_mora ?? m.en_cola;
  const porVencer = k?.por_vencer_7d ?? m.contratos;

  const conteo = cola?.conteo_casos ?? (m.casos_cola as Partial<Record<Caso, number>>);
  const totalCola = cola?.total_cola ?? m.en_cola;
  const casosOrdenados = (Object.keys(NOMBRE_CASO) as Caso[])
    .map((c) => ({ caso: c, n: conteo[c] ?? 0 }))
    .filter((x) => x.n > 0)
    .sort((a, b) => b.n - a.n);

  return (
    <div className="p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
      {/* Cabecera */}
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl lg:text-3xl font-bold text-[#13243E] tracking-tight">Dashboard</h1>
          <p className="text-sm text-slate-500 mt-1">
            Resumen general de la cartera al {fecha(resumen.corte, false)} · {resumen.decididos} de {totalCola} alertas gestionadas.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <a
            href={api.csvCuota}
            className="inline-flex items-center gap-2 text-sm font-medium px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-[#13243E] hover:bg-slate-50 shadow-xs transition-colors"
          >
            <IconoDescargar /> Exportar cuotas (702)
          </a>
          <a
            href={api.csvContrato}
            className="inline-flex items-center gap-2 text-sm font-medium px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-[#13243E] hover:bg-slate-50 shadow-xs transition-colors"
          >
            <IconoDescargar /> Exportar contratos (492)
          </a>
          <button
            onClick={() => onIrCobranza(null)}
            className="inline-flex items-center gap-2 text-sm font-semibold px-4 py-2 rounded-lg bg-[#1D4ED8] text-white hover:bg-[#1E40AF] shadow-xs transition-colors"
          >
            Ir a Cobranza →
          </button>
        </div>
      </header>

      {/* 4 KPI Cards (Total de contratos, Pagos al día, En riesgo, Por vencer) */}
      <section aria-label="Indicadores principales" className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <KpiCard
          titulo="Total de contratos"
          valor={String(totalContratos)}
          subtitulo={`${m.en_cola} en cola prioritaria`}
          colorBadge="bg-blue-50 text-blue-600"
          colorLinea="#3B82F6"
          puntos="0,24 14,19 28,22 42,14 56,17 70,9 84,12 98,5"
          icono={
            <svg className="size-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <ellipse cx="12" cy="5" rx="8" ry="3" />
              <path d="M4 5v6c0 1.66 3.58 3 8 3s8-1.34 8-3V5" />
              <path d="M4 11v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6" />
            </svg>
          }
        />
        <KpiCard
          titulo="Pagos al día"
          valor={`${alDiaPct} %`}
          subtitulo={`${alDiaCount} contratos sin mora`}
          colorBadge="bg-emerald-50 text-emerald-600"
          colorLinea="#10B981"
          puntos="0,22 14,18 28,20 42,13 56,15 70,8 84,11 98,6"
          icono={
            <svg className="size-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
              <circle cx="12" cy="12" r="9" />
              <path d="m9 12 2 2 4-4" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          }
        />
        <KpiCard
          titulo="En riesgo"
          valor={`${enRiesgoPct} %`}
          subtitulo={`${enRiesgoCount} contratos en mora al corte`}
          colorBadge="bg-amber-50 text-amber-600"
          colorLinea="#F97316"
          puntos="0,12 14,17 28,13 42,19 56,14 70,21 84,16 98,23"
          icono={
            <svg className="size-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
              <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z" />
              <path d="M12 9v4M12 17h.01" strokeLinecap="round" />
            </svg>
          }
        />
        <KpiCard
          titulo="Por vencer (7 días)"
          valor={String(porVencer)}
          subtitulo="Cuotas del 2 al 8 de nov"
          colorBadge="bg-violet-50 text-violet-600"
          colorLinea="#8B5CF6"
          puntos="0,23 14,20 28,15 42,18 56,11 70,14 84,8 98,5"
          icono={
            <svg className="size-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="3" y="4" width="18" height="18" rx="2" />
              <path d="M16 2v4M8 2v4M3 10h18" strokeLinecap="round" />
            </svg>
          }
        />
      </section>

      {/* Fila inferior: Distribución por caso + Modelo & Telemetría */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <section className="bg-white rounded-2xl border border-slate-200/80 p-6 shadow-xs">
          <div className="flex items-center justify-between gap-2 mb-5">
            <div>
              <h2 className="text-base font-bold text-[#13243E]">Casos en cola prioritaria</h2>
              <p className="text-xs text-slate-500 mt-0.5">Haz clic en un caso para filtrarlo en Cobranza</p>
            </div>
            <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-slate-100 text-slate-600">
              {totalCola} contratos
            </span>
          </div>

          <div className="space-y-3.5">
            {casosOrdenados.map(({ caso, n }) => {
              const p = totalCola ? Math.round((n / totalCola) * 100) : 0;
              return (
                <button
                  key={caso}
                  onClick={() => onIrCobranza(caso)}
                  className="w-full text-left group"
                >
                  <div className="flex items-center justify-between text-sm mb-1.5">
                    <span className="font-medium text-[#13243E] group-hover:text-[#1D4ED8] transition-colors">
                      {NOMBRE_CASO[caso]}
                    </span>
                    <span className="tabular-nums text-slate-600">
                      <b className="text-[#13243E]">{n}</b> <span className="text-xs text-slate-400">({p}%)</span>
                    </span>
                  </div>
                  <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className={`h-full rounded-full ${COLOR_CASO[caso]} transition-all`}
                      style={{ width: `${Math.max(4, p)}%` }}
                    />
                  </div>
                </button>
              );
            })}
          </div>
        </section>

        <section className="bg-white rounded-2xl border border-slate-200/80 p-6 shadow-xs flex flex-col justify-between gap-5">
          <div>
            <div className="flex items-center justify-between gap-2 mb-4">
              <div>
                <h2 className="text-base font-bold text-[#13243E]">Desempeño del modelo (Recall@20%)</h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Validación temporal al {fecha(m.corte_validacion, false)}
                </p>
              </div>
              <button
                onClick={onAbrirPolitica}
                className="text-xs font-semibold px-3 py-1.5 rounded-lg bg-amber-100 text-[#13243E] hover:bg-amber-200 transition-colors"
              >
                Reglas de cobranza
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-slate-50 border border-slate-200/70 p-4">
                <p className="text-xs font-medium text-slate-500">Entregable 1 · Contratos</p>
                <p className="text-2xl font-bold text-[#13243E] mt-1 tabular-nums">{pct(m.captura_pulso)}</p>
                <p className="text-xs text-slate-500 mt-1">Base solo pagos: {pct(m.captura_base)}</p>
              </div>
              <div className="rounded-xl bg-blue-50/60 border border-blue-200/70 p-4">
                <p className="text-xs font-medium text-blue-700">Entregable 2 · Cuotas (sin mora)</p>
                <p className="text-2xl font-bold text-[#13243E] mt-1 tabular-nums">
                  {pct(m.entregable_2?.captura_elegido_e2 ?? m.captura_pulso, 1)}
                </p>
                <p className="text-xs text-slate-500 mt-1">
                  Modelo: {m.entregable_2?.modelo_elegido_e2 ?? "logreg"} · 702 cuotas
                </p>
              </div>
            </div>
          </div>

          <div className="rounded-xl bg-[#13243E] text-white p-4">
            <p className="text-xs font-semibold uppercase tracking-wider text-sky-300 mb-2">
              Telemetría Millennium Tracker
            </p>
            <SincroGps gps={gps} />
          </div>
        </section>
      </div>
    </div>
  );
}

function KpiCard({
  titulo,
  valor,
  subtitulo,
  colorBadge,
  colorLinea,
  puntos,
  icono,
}: {
  titulo: string;
  valor: string;
  subtitulo: string;
  colorBadge: string;
  colorLinea: string;
  puntos: string;
  icono: React.ReactNode;
}) {
  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-xs flex items-center justify-between gap-3">
      <div className="flex items-start gap-3.5 min-w-0">
        <div className={`size-11 rounded-xl grid place-items-center shrink-0 ${colorBadge}`}>
          {icono}
        </div>
        <div className="min-w-0">
          <p className="text-xs font-medium text-slate-500 truncate">{titulo}</p>
          <p className="text-2xl font-bold text-[#13243E] tabular-nums leading-tight mt-0.5">{valor}</p>
          <p className="text-[11px] text-slate-400 mt-1 truncate">{subtitulo}</p>
        </div>
      </div>
      <svg className="w-16 h-8 shrink-0" viewBox="0 0 100 28" fill="none" aria-hidden>
        <polyline
          points={puntos}
          stroke={colorLinea}
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </div>
  );
}

function IconoDescargar() {
  return (
    <svg className="size-4 text-slate-500" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

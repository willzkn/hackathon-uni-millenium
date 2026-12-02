"use client";

import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Caso, PaginaCola, Resumen, api, fecha, pct } from "@/lib/api";
import { BADGE_CASO, CASOS, CASOS_COBRANZA, COLOR_CASO, nombreCaso, pctRiesgo } from "@/lib/casos";

export default function Dashboard({
  resumen,
  cola,
  onIrCobranza,
}: {
  resumen: Resumen;
  /** Primera página de la cola SIN filtros (no la que el usuario tiene filtrada en Cobranza). */
  cola: PaginaCola | null;
  onIrCobranza: (casos?: Caso[], contrato?: string | null) => void;
}) {
  const m = resumen.metricas;
  const k = resumen.kpis;
  const nombres = resumen.nombres_casos;
  const rangoVentana = `${fecha(k.ventana_desde, false)} al ${fecha(k.ventana_hasta, false)}`;

  const conteo = cola?.conteo_casos ?? (m.casos_cola as Partial<Record<Caso, number>>);
  const totalCola = cola?.total_cola ?? k.en_cola;
  const casosOrdenados = CASOS.map((c) => ({ caso: c, n: conteo[c] ?? 0 }))
    .filter((x) => x.n > 0)
    .sort((a, b) => b.n - a.n);

  const topUrgentes = (cola?.items ?? []).slice(0, 5);
  const gestionados = resumen.decididos;
  const pendientes = cola?.pendientes ?? Math.max(0, totalCola - gestionados);
  const pctGestion = totalCola ? Math.round((gestionados / totalCola) * 100) : 0;

  const gestionCobranza = CASOS_COBRANZA.reduce((a, c) => a + (conteo[c] ?? 0), 0);
  const revisionGps = conteo.gps_silencio ?? 0;
  const monitoreoSano = conteo.sano ?? 0;
  const cuotasE2 = m.entregable_2?.filas_pred_e2;

  return (
    <div className="w-full p-5 lg:px-8 lg:py-5 lg:h-full flex flex-col gap-4 lg:overflow-hidden">
      {/* Cabecera */}
      <header className="flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div>
          <h1 className="text-2xl font-bold text-[#13243E] tracking-tight leading-tight">Dashboard</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Cartera activa al corte del {fecha(resumen.corte, false)} · {gestionados} de {totalCola} alertas gestionadas.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <a
            href={api.csvCuota}
            className="inline-flex items-center gap-2 text-xs font-medium px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-[#13243E] hover:bg-slate-50 shadow-xs transition-colors"
          >
            <IconoDescargar /> Exportar cuotas E2{cuotasE2 != null ? ` (${cuotasE2})` : ""}
          </a>
          <a
            href={api.csvContrato}
            className="inline-flex items-center gap-2 text-xs font-medium px-3.5 py-2 rounded-lg bg-white border border-slate-200 text-[#13243E] hover:bg-slate-50 shadow-xs transition-colors"
          >
            <IconoDescargar /> Exportar contratos E1 ({m.contratos})
          </a>
          <button
            onClick={() => onIrCobranza([], null)}
            className="inline-flex items-center gap-2 text-xs font-semibold px-4 py-2 rounded-lg bg-[#1D4ED8] text-white hover:bg-[#1E40AF] shadow-xs transition-colors"
          >
            Ir a Cobranza →
          </button>
        </div>
      </header>

      {/* Fila 1: 4 KPI Cards */}
      <section aria-label="Indicadores principales" className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 shrink-0">
        <KpiCard
          titulo="Contratos en cartera activa"
          valor={String(k.total_contratos)}
          subtitulo={`${k.en_cola} en cola prioritaria${k.contratos_fuera_cartera ? ` · ${k.contratos_fuera_cartera} sin cuotas por vencer (excluidos)` : ""}`}
          colorBadge="bg-blue-50 text-blue-600"
          icono={
            <svg className="size-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <ellipse cx="12" cy="5" rx="8" ry="3" />
              <path d="M4 5v6c0 1.66 3.58 3 8 3s8-1.34 8-3V5" />
              <path d="M4 11v6c0 1.66 3.58 3 8 3s8-1.34 8-3v-6" />
            </svg>
          }
        />
        <KpiCard
          titulo="Sin mora al corte"
          valor={pct(k.pagos_al_dia_pct)}
          subtitulo={`${k.pagos_al_dia} sin cuotas vencidas hace 7+ días`}
          colorBadge="bg-emerald-50 text-emerald-600"
          icono={
            <svg className="size-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
              <circle cx="12" cy="12" r="9" />
              <path d="m9 12 2 2 4-4" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          }
        />
        <KpiCard
          titulo="En mora al corte"
          valor={pct(k.en_mora_pct)}
          subtitulo={`${k.en_mora} con cuota vencida hace 7+ días`}
          colorBadge="bg-rose-50 text-rose-600"
          icono={
            <svg className="size-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
              <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z" />
              <path d="M12 9v4M12 17h.01" strokeLinecap="round" />
            </svg>
          }
        />
        <KpiCard
          titulo={`Cuotas por vencer (${k.ventana_dias} días)`}
          valor={String(k.cuotas_por_vencer)}
          subtitulo={`${k.contratos_por_vencer} contratos · ${rangoVentana}`}
          colorBadge="bg-violet-50 text-violet-600"
          icono={
            <svg className="size-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="3" y="4" width="18" height="18" rx="2" />
              <path d="M16 2v4M8 2v4M3 10h18" strokeLinecap="round" />
            </svg>
          }
        />
      </section>

      {/* Filas 2 y 3: se reparten el alto restante de forma proporcional y sin espacios vacíos */}
      <div className="flex-1 min-h-0 grid grid-rows-1 lg:grid-rows-[1fr_1.05fr] gap-4">
        {/* Fila 2: Casos en cola prioritaria + Vencimientos por día */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 min-h-0">
          <section className="bg-white rounded-2xl border border-slate-200/80 px-6 py-4 shadow-xs flex flex-col min-h-0">
            <div className="flex items-center justify-between gap-2 mb-3 shrink-0">
              <div>
                <h2 className="text-sm font-bold text-[#13243E]">Casos en cola prioritaria</h2>
                <p className="text-xs text-slate-500">
                  Top {m.porcentaje_cola} % por probabilidad · {k.cola_en_mora} ya en mora · {k.mora_fuera_cola} en mora quedan fuera
                </p>
              </div>
              <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-600">
                {totalCola} contratos
              </span>
            </div>

            <div className="flex-1 flex flex-col justify-evenly gap-2 min-h-0">
              {casosOrdenados.map(({ caso, n }) => {
                const p = totalCola ? Math.round((n / totalCola) * 100) : 0;
                return (
                  <button
                    key={caso}
                    onClick={() => onIrCobranza([caso], null)}
                    className="w-full text-left group"
                  >
                    <div className="flex items-center justify-between text-xs mb-1">
                      <span className="font-medium text-[#13243E] group-hover:text-[#1D4ED8] transition-colors">
                        {nombreCaso(caso, nombres)}
                      </span>
                      <span className="tabular-nums text-slate-600">
                        <b className="text-[#13243E]">{n}</b> <span className="text-[11px] text-slate-400">({p}%)</span>
                      </span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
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

          <section className="bg-white rounded-2xl border border-slate-200/80 px-6 py-4 shadow-xs flex flex-col min-h-0">
            <div className="flex items-center justify-between gap-2 mb-2 shrink-0">
              <div>
                <h2 className="text-sm font-bold text-[#13243E]">Vencimientos en la ventana de predicción</h2>
                <p className="text-xs text-slate-500">Cuotas del {rangoVentana} y las que están en la cola prioritaria</p>
              </div>
              <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-violet-50 text-violet-700">
                {k.cuotas_por_vencer} cuotas
              </span>
            </div>

            <div className="flex-1 min-h-[150px]">
              {k.vencimientos.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={k.vencimientos} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E8F0" />
                    <XAxis dataKey="etiqueta" tick={{ fontSize: 11, fill: "#64748B" }} interval={0}
                      tickFormatter={(v: string) => v.split(" ")[1] ?? v} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fontSize: 12, fill: "#94A3B8" }} axisLine={false} tickLine={false} />
                    <Tooltip
                      cursor={{ fill: "#F1F5F9" }}
                      contentStyle={{
                        borderRadius: 10,
                        border: "1px solid #E2E8F0",
                        fontSize: 12,
                        boxShadow: "0 4px 12px rgba(15,23,42,0.06)",
                      }}
                      formatter={(val, nombre) => [`${val} cuotas`, nombre]}
                    />
                    <Legend iconSize={10} wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="cuotas" name="Por vencer" fill="#BFDBFE" radius={[6, 6, 0, 0]} maxBarSize={34} />
                    <Bar dataKey="en_cola" name="En cola prioritaria" fill="#1D4ED8" radius={[6, 6, 0, 0]} maxBarSize={34} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <p className="text-xs text-slate-400 pt-8 text-center">Sin cuotas por vencer en la ventana.</p>
              )}
            </div>
          </section>
        </div>

        {/* Fila 3: Top 5 contratos urgentes + Avance de gestión */}
        <div className="grid grid-cols-1 lg:grid-cols-[1.85fr_1fr] gap-4 min-h-0">
          <section className="bg-white rounded-2xl border border-slate-200/80 px-6 py-4 shadow-xs flex flex-col min-h-0">
            <div className="flex items-center justify-between gap-2 mb-3 shrink-0">
              <div>
                <h2 className="text-sm font-bold text-[#13243E]">Contratos prioritarios por atender</h2>
                <p className="text-xs text-slate-500">Top 5 con mayor probabilidad de atraso</p>
              </div>
              <button
                onClick={() => onIrCobranza([], null)}
                className="text-xs font-semibold text-[#1D4ED8] hover:underline"
              >
                Ver todos ({totalCola})
              </button>
            </div>

            <div className="flex-1 flex flex-col justify-between overflow-x-auto min-h-0">
              <table className="w-full h-full text-sm text-left">
                <thead>
                  <tr className="border-b border-slate-100 text-xs text-slate-400 font-medium">
                    <th className="pb-2 pr-3">#</th>
                    <th className="pb-2 pr-3">Contrato</th>
                    <th className="pb-2 pr-3">Caso</th>
                    <th className="pb-2 pr-3">Vence</th>
                    <th className="pb-2 pr-3 text-right">Riesgo</th>
                    <th className="pb-2 text-right">Acción</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {topUrgentes.map((item) => {
                    const p = pctRiesgo(item.probabilidad);
                    return (
                      <tr key={item.contrato} className="hover:bg-slate-50/80 transition-colors">
                        <td className="py-2 pr-3 font-bold text-slate-400 tabular-nums">{item.rango}</td>
                        <td className="py-2 pr-3 font-bold text-[#13243E]">{item.contrato}</td>
                        <td className="py-2 pr-3">
                          <span className={`inline-block text-xs font-medium px-2.5 py-0.5 rounded-full ${BADGE_CASO[item.caso]}`}>
                            {nombreCaso(item.caso, nombres)}
                          </span>
                        </td>
                        <td className="py-2 pr-3 text-slate-500 whitespace-nowrap">{fecha(item.vence, false)}</td>
                        <td className="py-2 pr-3 text-right font-bold text-[#13243E] tabular-nums">{p} %</td>
                        <td className="py-2 text-right">
                          <button
                            onClick={() => onIrCobranza([], item.contrato)}
                            className="text-xs font-semibold px-3 py-1 rounded-lg bg-blue-50 text-[#1D4ED8] hover:bg-blue-100 transition-colors"
                          >
                            Ver ficha →
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section className="bg-white rounded-2xl border border-slate-200/80 px-6 py-4 shadow-xs flex flex-col justify-between gap-3 min-h-0">
            <div className="flex items-start justify-between gap-2 shrink-0">
              <div>
                <h2 className="text-sm font-bold text-[#13243E]">Avance de gestión semanal</h2>
                <p className="text-xs text-slate-500">Estado de las alertas prioritarias</p>
              </div>
              <span className="text-[11px] font-semibold px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-700">
                {pendientes === 0 && totalCola > 0 ? "Completado" : gestionados === 0 ? "Sin iniciar" : "En curso"}
              </span>
            </div>

            <div className="rounded-xl bg-slate-50/90 border border-slate-200/60 p-3.5 flex items-center gap-4">
              <AnilloAvance porcentaje={pctGestion} />
              <div className="flex-1 min-w-0 space-y-1.5">
                <div className="flex items-baseline justify-between gap-2">
                  <p className="text-sm font-bold text-[#13243E] tabular-nums">
                    {gestionados} <span className="font-normal text-xs text-slate-500">de {totalCola}</span>
                  </p>
                  <span className="text-xs font-medium text-slate-500 tabular-nums">
                    {pendientes} pendientes
                  </span>
                </div>
                <div className="h-2 w-full rounded-full bg-slate-200/80 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[#1D4ED8] transition-all"
                    style={{ width: `${Math.max(gestionados > 0 ? 4 : 0, pctGestion)}%` }}
                  />
                </div>
                <p className="text-[11px] text-slate-500">
                  Ningún mensaje se envía sin aprobación humana.
                </p>
              </div>
            </div>

            <div className="space-y-2 shrink-0">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Tipo de acción en cola ({totalCola})
              </p>
              <div className="grid grid-cols-3 gap-2">
                <button
                  onClick={() => onIrCobranza(CASOS_COBRANZA, null)}
                  className="rounded-xl bg-amber-50/70 border border-amber-200/60 px-2.5 py-2.5 text-left hover:bg-amber-50 transition-colors"
                >
                  <p className="text-lg font-bold text-amber-700 tabular-nums leading-tight">{gestionCobranza}</p>
                  <p className="text-[11px] font-medium text-amber-900/70 mt-0.5">Cobranza</p>
                </button>
                <button
                  onClick={() => onIrCobranza(["gps_silencio"], null)}
                  className="rounded-xl bg-sky-50/70 border border-sky-200/60 px-2.5 py-2.5 text-left hover:bg-sky-50 transition-colors"
                >
                  <p className="text-lg font-bold text-sky-700 tabular-nums leading-tight">{revisionGps}</p>
                  <p className="text-[11px] font-medium text-sky-900/70 mt-0.5">Revisión GPS</p>
                </button>
                <button
                  onClick={() => onIrCobranza(["sano"], null)}
                  className="rounded-xl bg-emerald-50/70 border border-emerald-200/60 px-2.5 py-2.5 text-left hover:bg-emerald-50 transition-colors"
                >
                  <p className="text-lg font-bold text-emerald-700 tabular-nums leading-tight">{monitoreoSano}</p>
                  <p className="text-[11px] font-medium text-emerald-900/70 mt-0.5">Monitoreo</p>
                </button>
              </div>
            </div>

            <button
              onClick={() => onIrCobranza([], null)}
              className="w-full py-2 rounded-xl bg-[#13243E] text-white text-xs font-semibold hover:bg-[#1e365c] transition-colors shrink-0"
            >
              Gestionar alertas pendientes →
            </button>
          </section>
        </div>
      </div>
    </div>
  );
}

function AnilloAvance({ porcentaje }: { porcentaje: number }) {
  const radio = 30;
  const circ = 2 * Math.PI * radio;
  const offset = circ * (1 - Math.min(100, porcentaje) / 100);
  return (
    <div className="relative size-20 shrink-0 grid place-items-center">
      <svg className="size-20 -rotate-90" viewBox="0 0 72 72" aria-hidden>
        <circle cx="36" cy="36" r={radio} fill="none" stroke="#E2E8F0" strokeWidth="7" />
        <circle
          cx="36"
          cy="36"
          r={radio}
          fill="none"
          stroke="#1D4ED8"
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={offset}
        />
      </svg>
      <span className="absolute text-sm font-bold text-[#13243E] tabular-nums">{porcentaje} %</span>
    </div>
  );
}

function KpiCard({
  titulo,
  valor,
  subtitulo,
  colorBadge,
  icono,
}: {
  titulo: string;
  valor: string;
  subtitulo: string;
  colorBadge: string;
  icono: React.ReactNode;
}) {
  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 px-5 py-4 shadow-xs flex items-center gap-3.5 min-w-0">
      <div className={`size-10 rounded-xl grid place-items-center shrink-0 ${colorBadge}`}>{icono}</div>
      <div className="min-w-0">
        <p className="text-xs font-medium text-slate-500 truncate">{titulo}</p>
        <p className="text-2xl font-bold text-[#13243E] tabular-nums leading-tight">{valor}</p>
        <p className="text-[11px] text-slate-400 truncate mt-0.5" title={subtitulo}>{subtitulo}</p>
      </div>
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

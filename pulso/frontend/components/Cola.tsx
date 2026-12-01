"use client";

import { useState } from "react";
import { Caso, FiltroCola, PaginaCola, fecha } from "@/lib/api";

const NOMBRE: Record<Caso, string> = {
  auto_quieto: "Auto quieto",
  gps_silencio: "GPS en silencio",
  rueda_no_paga: "Rueda pero no paga",
  deriva_pago: "Deriva de pago",
  sano: "Sano",
};

/** Marca visual accesible por caso. */
export function MarcaCaso({ caso, size = 10 }: { caso: Caso; size?: number }) {
  const color =
    caso === "sano"
      ? "bg-emerald-500"
      : caso === "gps_silencio"
        ? "bg-sky-400"
        : caso === "auto_quieto"
          ? "bg-orange-500"
          : caso === "rueda_no_paga"
            ? "bg-amber-500"
            : "bg-blue-600";
  return (
    <span
      className={`inline-block rounded-full shrink-0 ${color}`}
      style={{ width: size, height: size }}
      aria-hidden
    />
  );
}

function colorBarra(prob: number) {
  if (prob >= 0.7) return "bg-amber-500";
  if (prob >= 0.4) return "bg-blue-600";
  return "bg-emerald-500";
}

export default function Cola({
  datos,
  seleccionado,
  onSeleccionar,
  filtro,
  onFiltro,
}: {
  datos: PaginaCola;
  seleccionado: string | null;
  onSeleccionar: (c: string) => void;
  filtro: FiltroCola;
  onFiltro: (f: FiltroCola) => void;
}) {
  const [busqueda, setBusqueda] = useState(filtro.buscar ?? "");
  const visibles = datos.items;
  const conteo = datos.conteo_casos;
  const cambiar = (p: Partial<FiltroCola>) => onFiltro({ ...filtro, pagina: 1, ...p });

  return (
    <section
      aria-label="Cola priorizada"
      className="flex flex-col min-h-0 bg-white rounded-2xl border border-slate-200/80 shadow-xs overflow-hidden"
    >
      {/* Buscador y filtros simples */}
      <div className="p-4 border-b border-slate-100 space-y-3">
        <div className="relative">
          <svg
            className="size-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
          >
            <circle cx="11" cy="11" r="8" />
            <path d="m21 21-4.3-4.3" strokeLinecap="round" />
          </svg>
          <input
            type="search"
            value={busqueda}
            onChange={(e) => {
              const v = e.target.value;
              setBusqueda(v);
              cambiar({ buscar: v });
            }}
            placeholder="Buscar por contrato o unidad..."
            className="w-full pl-9 pr-3 py-2 text-sm rounded-xl border border-slate-200 bg-slate-50/70 text-[#13243E] placeholder:text-slate-400 focus:bg-white focus:border-blue-500 focus:outline-none transition-colors"
          />
        </div>

        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filtrar por caso">
          <Pill activo={filtro.caso === null && !filtro.soloPendientes} onClick={() => cambiar({ caso: null, soloPendientes: false })}>
            Todos <span className="opacity-80">{datos.total_cola}</span>
          </Pill>
          <Pill activo={filtro.soloPendientes} onClick={() => cambiar({ soloPendientes: !filtro.soloPendientes })}>
            Pendientes <span className="opacity-80">{datos.pendientes}</span>
          </Pill>
          {(Object.keys(NOMBRE) as Caso[])
            .filter((c) => conteo[c])
            .map((c) => (
              <Pill key={c} activo={filtro.caso === c} onClick={() => cambiar({ caso: filtro.caso === c ? null : c })}>
                {NOMBRE[c]} <span className="opacity-80">{conteo[c]}</span>
              </Pill>
            ))}
        </div>
      </div>

      {/* Lista de contratos */}
      <ol className="overflow-y-auto flex-1 min-h-0 divide-y divide-slate-100">
        {visibles.length === 0 && (
          <li className="p-8 text-sm text-center text-slate-500">
            No se encontraron contratos con este filtro.
          </li>
        )}
        {visibles.map((i) => {
          const activo = i.contrato === seleccionado;
          const pctRiesgo = Math.min(99, Math.round(i.probabilidad * 100));
          return (
            <li key={i.contrato}>
              <button
                onClick={() => onSeleccionar(i.contrato)}
                aria-current={activo}
                className={`w-full text-left flex items-center gap-3 px-4 py-3.5 transition-colors relative
                  ${activo ? "bg-blue-50/80" : "hover:bg-slate-50"}
                  ${i.decision ? "opacity-60" : ""}`}
              >
                {activo && <span className="absolute left-0 top-2 bottom-2 w-1 rounded-r bg-[#1D4ED8]" aria-hidden />}
                <span className="w-6 text-sm font-bold text-slate-400 tabular-nums shrink-0">{i.rango}</span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <MarcaCaso caso={i.caso} size={8} />
                    <span className="font-bold text-sm text-[#13243E] truncate">{i.contrato}</span>
                    {i.decision && (
                      <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-700">
                        {i.decision.decision}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5 truncate">{i.caso_nombre}</p>
                  <div className="mt-2 h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className={`h-full rounded-full ${colorBarra(i.probabilidad)}`}
                      style={{ width: `${Math.max(8, pctRiesgo)}%` }}
                    />
                  </div>
                </div>
                <div className="text-right shrink-0 pl-2">
                  <span className="block text-sm font-bold text-[#13243E] tabular-nums">{pctRiesgo} %</span>
                  <span className="block text-[11px] text-slate-400 mt-0.5">
                    Vence: {fecha(i.vence, false)}
                  </span>
                </div>
              </button>
            </li>
          );
        })}
      </ol>

      {/* Paginación compacta */}
      <nav aria-label="Páginas de la cola" className="flex items-center justify-center gap-3 px-4 py-2.5 border-t border-slate-100 bg-slate-50/50 text-xs text-slate-600">
        <button
          onClick={() => onFiltro({ ...filtro, pagina: datos.pagina - 1 })}
          disabled={datos.pagina <= 1}
          className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white disabled:opacity-40 hover:bg-slate-50"
          aria-label="Página anterior"
        >
          ‹
        </button>
        <span className="tabular-nums font-medium">
          {datos.pagina} de {datos.paginas} ({datos.total})
        </span>
        <button
          onClick={() => onFiltro({ ...filtro, pagina: datos.pagina + 1 })}
          disabled={datos.pagina >= datos.paginas}
          className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white disabled:opacity-40 hover:bg-slate-50"
          aria-label="Página siguiente"
        >
          ›
        </button>
      </nav>
    </section>
  );
}

function Pill({ activo, onClick, children }: { activo: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      aria-pressed={activo}
      className={`inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full transition-colors
        ${activo ? "bg-[#1D4ED8] text-white" : "bg-slate-100 text-slate-600 hover:bg-slate-200/70"}`}
    >
      {children}
    </button>
  );
}

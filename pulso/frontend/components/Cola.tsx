"use client";

import { Caso, FiltroCola, PaginaCola, TAMANOS, fecha } from "@/lib/api";

const NOMBRE: Record<Caso, string> = {
  auto_quieto: "Auto quieto",
  gps_silencio: "GPS en silencio",
  rueda_no_paga: "Rueda pero no paga",
  deriva_pago: "Deriva de pago",
  sano: "Sano",
};

/** Cada caso tiene forma propia, no solo color: se distingue también en blanco y negro. */
export function MarcaCaso({ caso, size = 12 }: { caso: Caso; size?: number }) {
  const s = size;
  const comun = { width: s, height: s, viewBox: "0 0 12 12", "aria-hidden": true } as const;
  switch (caso) {
    case "auto_quieto":
      return <svg {...comun}><rect x="1" y="1" width="10" height="10" rx="1.5" fill="var(--ambar)" stroke="var(--marino)" strokeWidth="1.2" /></svg>;
    case "gps_silencio":
      return <svg {...comun}><circle cx="6" cy="6" r="4.6" fill="none" stroke="var(--marino)" strokeWidth="1.4" strokeDasharray="2 1.6" /></svg>;
    case "rueda_no_paga":
      return <svg {...comun}><path d="M6 1.2 11 10.6H1Z" fill="var(--marino)" /></svg>;
    case "deriva_pago":
      return <svg {...comun}><path d="M1 9.5 5 5.5l2 2L11 3" fill="none" stroke="var(--marino)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>;
    default:
      return <svg {...comun}><circle cx="6" cy="6" r="4.6" fill="var(--cielo)" stroke="var(--marino)" strokeWidth="1" /></svg>;
  }
}

function Movimiento({ actual, previo }: { actual: number; previo: number | null }) {
  if (previo == null || previo === actual) return null;
  const sube = previo > actual;
  return (
    <span
      className={`ancho text-[11px] font-semibold px-1 rounded-sm ${sube ? "bg-ambar text-marino" : "text-marino-60"}`}
      title={`Antes estaba en el puesto ${previo}`}
    >
      {sube ? "▲" : "▼"}
      {Math.abs(previo - actual)}
    </span>
  );
}

const ETIQUETA_DECISION = { aprobada: "Aprobada", editada: "Editada y aprobada", descartada: "Descartada" };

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
  const visibles = datos.items;
  const conteo = datos.conteo_casos;
  const cambiar = (p: Partial<FiltroCola>) => onFiltro({ ...filtro, pagina: 1, ...p });

  return (
    <section aria-label="Cola priorizada" className="flex flex-col min-h-0">
      <div className="px-5 pt-4 pb-3 border-b border-marino-15 space-y-3">
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filtrar por caso">
          <Filtro activo={filtro.caso === null} onClick={() => cambiar({ caso: null })}>
            Todos <b className="ancho">{datos.total_cola}</b>
          </Filtro>
          {(Object.keys(NOMBRE) as Caso[]).filter((c) => conteo[c]).map((c) => (
            <Filtro key={c} activo={filtro.caso === c} onClick={() => cambiar({ caso: c })}>
              <MarcaCaso caso={c} /> {NOMBRE[c]} <b className="ancho">{conteo[c]}</b>
            </Filtro>
          ))}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="flex items-center gap-2 text-sm text-marino-60 cursor-pointer w-fit">
            <input type="checkbox" checked={filtro.soloPendientes}
              onChange={(e) => cambiar({ soloPendientes: e.target.checked })} className="accent-marino size-4" />
            Ocultar los que ya decidí
          </label>
          <label className="flex items-center gap-2 text-sm text-marino-60">
            Ver
            <select
              value={filtro.tamano}
              onChange={(e) => cambiar({ tamano: Number(e.target.value) as FiltroCola["tamano"] })}
              className="border border-marino-15 rounded px-1.5 py-0.5 text-marino bg-blanco"
            >
              {TAMANOS.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
            por página
          </label>
        </div>
      </div>

      <ol className="overflow-y-auto flex-1 min-h-0">
        {visibles.length === 0 && (
          <li className="p-8 text-marino-60">
            No queda ningún contrato con este filtro. Quita el filtro para ver toda la cola.
          </li>
        )}
        {visibles.map((i) => {
          const activo = i.contrato === seleccionado;
          return (
            <li key={i.contrato}>
              <button
                onClick={() => onSeleccionar(i.contrato)}
                aria-current={activo}
                className={`w-full text-left grid grid-cols-[2.75rem_1fr_auto] gap-x-3 px-5 py-3 border-b border-marino-8 transition-colors
                  ${activo ? "bg-cielo-10 shadow-[inset_4px_0_0_var(--ambar)]" : "hover:bg-marino-8"}
                  ${i.decision ? "opacity-55" : ""}`}
              >
                <span className="ancho text-2xl font-semibold leading-none pt-0.5 text-marino">{i.rango}</span>
                <span className="min-w-0">
                  <span className="flex items-center gap-2">
                    <span className="font-semibold">{i.contrato}</span>
                    <Movimiento actual={i.rango} previo={i.rango_previo} />
                  </span>
                  <span className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-sm text-marino-60 mt-0.5 whitespace-nowrap">
                    <MarcaCaso caso={i.caso} /> {i.caso_nombre}
                    {i.decision && (
                      <span className="ml-1 text-xs border border-marino-15 rounded px-1.5">
                        {ETIQUETA_DECISION[i.decision.decision]}
                      </span>
                    )}
                  </span>
                  <span className="carril mt-2 block" role="img" aria-label={`Riesgo ${Math.round(i.probabilidad * 100)} %`}>
                    <span style={{ width: `${i.probabilidad * 100}%` }} />
                  </span>
                </span>
                <span className="text-right">
                  <span className="ancho block text-lg font-semibold leading-none">
                    {Math.min(99, Math.round(i.probabilidad * 100))}<span className="text-xs font-normal"> %</span>
                  </span>
                  <span className="block text-xs text-marino-60 mt-1.5">vence {fecha(i.vence)}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>

      {datos.paginas > 1 && (
        <nav aria-label="Páginas de la cola" className="flex items-center justify-between gap-2 px-5 py-2.5 border-t border-marino-15 text-sm">
          <button
            onClick={() => onFiltro({ ...filtro, pagina: datos.pagina - 1 })}
            disabled={datos.pagina <= 1}
            className="px-2.5 py-1 rounded border border-marino-15 disabled:opacity-40 hover:border-marino"
          >
            Anterior
          </button>
          <span className="text-marino-60">
            Página {datos.pagina} de {datos.paginas}, {datos.total} contratos
          </span>
          <button
            onClick={() => onFiltro({ ...filtro, pagina: datos.pagina + 1 })}
            disabled={datos.pagina >= datos.paginas}
            className="px-2.5 py-1 rounded border border-marino-15 disabled:opacity-40 hover:border-marino"
          >
            Siguiente
          </button>
        </nav>
      )}
    </section>
  );
}

function Filtro({ activo, onClick, children }: { activo: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      aria-pressed={activo}
      className={`inline-flex items-center gap-1.5 text-sm px-2.5 py-1 rounded-full border transition-colors
        ${activo ? "bg-ambar border-marino" : "border-marino-15 hover:border-marino"}`}
    >
      {children}
    </button>
  );
}

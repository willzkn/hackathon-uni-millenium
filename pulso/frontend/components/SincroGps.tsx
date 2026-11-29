"use client";

import { useEffect, useRef, useState } from "react";
import { EstadoGps, api } from "@/lib/api";

/** Estado de la conexión con Millennium Tracker. Avisa con `onTermino` cuando la cola se recalculó. */
export function useEstadoGps(onTermino: () => void) {
  const [estado, setEstado] = useState<EstadoGps | null>(null);
  const [error, setError] = useState<string | null>(null);
  const activoAntes = useRef(false);
  const termino = useRef(onTermino);

  useEffect(() => { termino.current = onTermino; }, [onTermino]);

  useEffect(() => {
    let vivo = true;
    let t: ReturnType<typeof setTimeout>;
    async function consultar() {
      try {
        const e = await api.gpsEstado();
        if (!vivo) return;
        setEstado(e);
        if (activoAntes.current && !e.activo) termino.current();
        activoAntes.current = e.activo;
        t = setTimeout(consultar, e.activo ? 2000 : 15000);
      } catch {
        if (vivo) t = setTimeout(consultar, 15000);
      }
    }
    consultar();
    return () => { vivo = false; clearTimeout(t); };
  }, []);

  async function ejecutar(p: Promise<EstadoGps>) {
    setError(null);
    try {
      const e = await p;
      setEstado((prev) => (prev ? { ...prev, ...e } : prev));
      activoAntes.current = e.activo;
      // fuerza una consulta pronta para empezar a mostrar progreso
      setTimeout(async () => setEstado(await api.gpsEstado()), 800);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return {
    estado, error,
    sincronizarMas: (n: number) => ejecutar(api.gpsSincronizar(n)),
    sincronizarContrato: (c: string) => ejecutar(api.gpsContrato(c)),
    detener: () => ejecutar(api.gpsDetener()),
  };
}

function duracion(seg: number | null) {
  if (seg == null) return "calculando";
  if (seg < 90) return "menos de 2 min";
  const min = Math.round(seg / 60);
  return min < 90 ? `${min} min` : `${(min / 60).toFixed(1)} h`;
}

export default function SincroGps({ gps }: { gps: ReturnType<typeof useEstadoGps> }) {
  const e = gps.estado;
  if (!e) return null;
  const faltan = e.unidades - e.gps_disponible;
  const totalPeticiones = e.total * (e.peticiones_por_unidad || 9);
  const avance = totalPeticiones ? Math.min(1, e.peticiones / totalPeticiones) : 0;

  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm" aria-live="polite">
      <span className="text-cielo">
        GPS disponible: <b className="ancho text-blanco">{e.gps_disponible}</b> de {e.unidades} unidades
      </span>
      {e.activo ? (
        <>
          <span className="w-28 h-1.5 bg-white/20 rounded-full overflow-hidden" aria-hidden>
            <span className="block h-full bg-cielo transition-[width] duration-500" style={{ width: `${avance * 100}%` }} />
          </span>
          {e.recalculando ? (
            <span>Recalculando la cola con el GPS nuevo…</span>
          ) : (
            <>
              <span>
                Trayendo {e.hechas} de {e.total} unidades, quedan {duracion(e.segundos_restantes)}
              </span>
              <span className="text-cielo">
                {e.rpm_real} pet/min (tope {e.rpm_objetivo}), {e.recibidos_429} avisos de límite, {e.mb} MB
              </span>
              <button onClick={gps.detener} className="underline">Detener</button>
            </>
          )}
        </>
      ) : e.otra_descarga ? (
        <span>La terminal está descargando GPS; aquí verás las unidades a medida que terminen.</span>
      ) : (
        faltan > 0 && (
          <span className="flex items-center gap-1.5" role="group" aria-label="Traer más GPS">
            Traer GPS de
            {[10, 25, 50].map((n) => (
              <button key={n} onClick={() => gps.sincronizarMas(n)}
                className="px-2 py-0.5 rounded border border-cielo text-cielo hover:bg-cielo hover:text-marino">
                {Math.min(n, faltan)}
              </button>
            ))}
            más
          </span>
        )
      )}
      {!e.activo && e.n_errores > 0 && (
        <span title={e.errores.map((x) => `${x.codigo}: ${x.error}`).join("\n")}>
          {e.n_errores} unidad(es) sin respuesta del Tracker en la última descarga
        </span>
      )}
      {(gps.error || (!e.activo && (e.mensaje.startsWith("HTTP") || e.mensaje.startsWith("Ya hay")))) && (
        <span role="alert" className="text-ambar">{gps.error ?? e.mensaje}</span>
      )}
    </div>
  );
}

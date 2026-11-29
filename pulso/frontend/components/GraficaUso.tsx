"use client";

import {
  Bar, CartesianGrid, ComposedChart, Line, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { Semana, fecha } from "@/lib/api";

const MARINO = "#233D62";
const CIELO = "#8ECDF0";
const AMBAR = "#FFC400";

export default function GraficaUso({
  semanas, umbral, diasAtraso = 7,
}: { semanas: Semana[]; umbral: number | null; diasAtraso?: number }) {
  const datos = semanas.map((s) => ({ ...s, etiqueta: fecha(s.semana, false) }));
  const hayGps = semanas.some((s) => s.km_dia != null);
  const futuras = datos.filter((d) => d.futura);

  return (
    <figure>
      <figcaption className="flex flex-wrap items-center gap-x-5 gap-y-1 text-sm text-marino-60 mb-2">
        <span className="flex items-center gap-1.5"><i className="inline-block w-3 h-3 bg-cielo" />km por día con señal</span>
        <span className="flex items-center gap-1.5"><i className="inline-block w-4 h-0.5 bg-marino" />días de atraso de la cuota</span>
        <span className="flex items-center gap-1.5"><i className="inline-block size-2.5 rounded-full bg-ambar border border-marino" />sin pagar al corte, sigue sumando días</span>
        {umbral != null && (
          <span className="flex items-center gap-1.5"><i className="inline-block w-4 border-t-2 border-dashed border-ambar" />umbral personal {umbral.toFixed(0)} km/día</span>
        )}
      </figcaption>
      <div className="h-56" role="img" aria-label="Uso semanal del vehículo y atraso de cada cuota">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={datos} margin={{ top: 8, right: 4, bottom: 0, left: -12 }}>
            <CartesianGrid vertical={false} stroke="#E3E8EF" />
            <XAxis dataKey="etiqueta" tick={{ fill: MARINO, fontSize: 11 }} tickLine={false} axisLine={{ stroke: MARINO }} />
            <YAxis yAxisId="km" tick={{ fill: MARINO, fontSize: 11 }} tickLine={false} axisLine={false} />
            <YAxis yAxisId="atraso" orientation="right" tick={{ fill: MARINO, fontSize: 11 }} tickLine={false}
              axisLine={false} allowDecimals={false} />
            {futuras.length > 0 && (
              <ReferenceArea yAxisId="km" x1={futuras[0].etiqueta} x2={futuras[futuras.length - 1].etiqueta}
                fill={CIELO} fillOpacity={0.14} label={{ value: "a predecir", fill: MARINO, fontSize: 11, position: "insideTop" }} />
            )}
            <Bar yAxisId="km" dataKey="km_dia" fill={CIELO} radius={[2, 2, 0, 0]} maxBarSize={26} name="km/día" />
            {umbral != null && <ReferenceLine yAxisId="km" y={umbral} stroke={AMBAR} strokeWidth={2.5} strokeDasharray="6 4" />}
            <ReferenceLine yAxisId="atraso" y={diasAtraso} stroke={MARINO} strokeOpacity={0.35} strokeDasharray="2 3" />
            <Line yAxisId="atraso" dataKey="atraso" stroke={MARINO} strokeWidth={2}
              dot={(p: { cx?: number; cy?: number; index?: number; payload?: Semana }) =>
                p.cx == null || p.cy == null || p.payload?.atraso == null ? <g key={p.index} /> : (
                  <circle key={p.index} cx={p.cx} cy={p.cy} r={p.payload.pagada === false ? 5 : 3}
                    fill={p.payload.pagada === false ? AMBAR : MARINO} stroke={MARINO} strokeWidth={1.5} />
                )}
              connectNulls={false} name="días de atraso" isAnimationActive={false} />
            <Tooltip
              contentStyle={{ border: `1px solid ${MARINO}`, borderRadius: 4, fontSize: 12 }}
              formatter={(v, n) => [v == null ? "sin dato" : v, n]}
              labelFormatter={(l) => `Semana del ${l}`}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      {!hayGps && (
        <p className="text-sm text-marino-60 mt-2 max-w-prose">
          Aún no hay recorrido de esta unidad. Una semana sin datos no es una semana sin uso.
        </p>
      )}
    </figure>
  );
}

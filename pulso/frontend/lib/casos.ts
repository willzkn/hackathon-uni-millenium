import type { Caso, EstadoDecision } from "./api";

/** Única fuente de nombres y colores por caso. Los nombres de politica.yaml (vía API) tienen prioridad. */
export const CASOS: Caso[] = ["rueda_no_paga", "deriva_pago", "auto_quieto", "gps_silencio", "sano"];

export const NOMBRE_CASO: Record<Caso, string> = {
  auto_quieto: "Auto quieto",
  gps_silencio: "GPS en silencio",
  rueda_no_paga: "Rueda pero no paga",
  deriva_pago: "Deriva de pago",
  sano: "Sano",
};

/** Casos que generan gestión de cobranza (es_cobranza: true en la política por defecto). */
export const CASOS_COBRANZA: Caso[] = ["rueda_no_paga", "deriva_pago", "auto_quieto"];

export const nombreCaso = (c: Caso, nombres?: Partial<Record<Caso, string>>) => nombres?.[c] ?? NOMBRE_CASO[c];

/** Punto / barra sólida. */
export const COLOR_CASO: Record<Caso, string> = {
  rueda_no_paga: "bg-amber-500",
  deriva_pago: "bg-blue-600",
  auto_quieto: "bg-orange-500",
  gps_silencio: "bg-sky-400",
  sano: "bg-emerald-500",
};

/** Etiqueta (fondo claro + texto). */
export const BADGE_CASO: Record<Caso, string> = {
  rueda_no_paga: "bg-amber-50 text-amber-700",
  deriva_pago: "bg-blue-50 text-blue-700",
  auto_quieto: "bg-orange-50 text-orange-700",
  gps_silencio: "bg-sky-50 text-sky-700",
  sano: "bg-emerald-50 text-emerald-700",
};

/** Escala de riesgo única para barras, medidor y porcentajes: alto = rojo, medio = ámbar, bajo = verde. */
export function nivelRiesgo(pct: number) {
  if (pct >= 70) return { barra: "bg-rose-500", trazo: "#F43F5E" };
  if (pct >= 40) return { barra: "bg-amber-500", trazo: "#F59E0B" };
  return { barra: "bg-emerald-500", trazo: "#10B981" };
}

/** Probabilidad (0–1) a porcentaje entero mostrado, con tope 99 % (nunca se afirma certeza). */
export const pctRiesgo = (p: number) => Math.min(99, Math.round(p * 100));

export const DECISION: Record<EstadoDecision, { txt: string; cls: string }> = {
  aprobada: { txt: "Aprobada", cls: "bg-emerald-100 text-emerald-700" },
  editada: { txt: "Editada", cls: "bg-blue-100 text-blue-700" },
  descartada: { txt: "Descartada", cls: "bg-slate-200 text-slate-600" },
};

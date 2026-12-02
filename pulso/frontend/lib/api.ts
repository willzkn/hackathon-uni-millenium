/**
 * Base de la API. Por defecto vacía: el navegador llama a `/api/...` en el mismo dominio.
 * - En Vercel, el rewrite público `/api/(.*)` de vercel.json lo envía al servicio `backend`.
 * - En local con `npm run dev`, next.config.ts reenvía `/api/...` a uvicorn (127.0.0.1:8000).
 * `NEXT_PUBLIC_API_URL` solo hace falta para apuntar a una API en otro dominio.
 */
export const API = process.env.NEXT_PUBLIC_API_URL ?? "";

export type Caso = "gps_silencio" | "auto_quieto" | "rueda_no_paga" | "deriva_pago" | "sano";
export type EstadoDecision = "aprobada" | "editada" | "descartada";

export interface Decision {
  decision: EstadoDecision;
  mensaje: string;
  nota: string;
  fecha: string;
}

export interface ItemCola {
  contrato: string;
  codigo: string;
  probabilidad: number;
  prob_base: number;
  caso: Caso;
  caso_nombre: string;
  motivo: string;
  accion: string;
  canal: string;
  es_cobranza: boolean;
  mensaje: string;
  n_cuota: number;
  vence: string;
  gps_disponible: boolean;
  verificado: boolean;
  rango: number;
  rango_previo: number | null;
  en_cola: boolean;
  decision: Decision | null;
}

export interface Paso {
  herramienta: string;
  resultado: Record<string, unknown>;
  conclusion: string;
}

export interface Semana {
  semana: string;
  km_dia: number | null;
  dias_gps: number;
  horas_silencio: number | null;
  atraso: number | null;
  pagada: boolean | null;
  vence: string | null;
  refinanciada: boolean;
  futura: boolean;
  comentario: string;
}

export interface FichaCompleta extends ItemCola {
  pasos: Paso[];
  semanas: Semana[];
  umbral_km_dia: number | null;
}

export interface MetricasE2 {
  corte_validacion: string;
  filas_val_e2: number;
  positivos_val_e2: number;
  filas_pred_e2: number;
  contratos_pred_e2: number;
  modelo_elegido_e2: string;
  captura_base_e2: number | null;
  captura_elegido_e2: number | null;
}

export interface Metricas {
  corte_validacion: string;
  positivos_val: number;
  porcentaje_cola: number;
  captura_base: number | null;
  captura_pulso: number | null;
  cobertura_gps_val: number;
  contratos: number;
  en_cola: number;
  casos_cola: Record<string, number>;
  segundos: number;
  unidades_con_gps: number;
  unidades_con_gps_semana_nueva?: number;
  tasa_atraso_historica: number;
  entregable_2?: MetricasE2;
}

export interface VencimientoDia {
  dia: string;
  etiqueta: string;
  cuotas: number;
  en_cola: number;
}

/** KPIs sobre la cartera activa (contratos con cuotas por vencer después del corte). */
export interface KpisCartera {
  total_contratos: number;
  contratos_fuera_cartera: number;
  pagos_al_dia: number;
  pagos_al_dia_pct: number;
  en_mora: number;
  en_mora_pct: number;
  ventana_dias: number;
  ventana_desde: string;
  ventana_hasta: string;
  cuotas_por_vencer: number;
  contratos_por_vencer: number;
  vencimientos: VencimientoDia[];
  en_cola: number;
  cola_en_mora: number;
  mora_fuera_cola: number;
}

export interface Resumen {
  corrida_id: number;
  corte: string;
  metricas: Metricas;
  kpis: KpisCartera;
  nombres_casos: Partial<Record<Caso, string>>;
  corrida_previa: number | null;
  decididos: number;
}

export interface EstadoGps {
  activo: boolean;
  total: number;
  hechas: number;
  n_errores: number;
  errores: { codigo: string; error: string }[];
  unidad_actual: string[];
  peticiones: number;
  peticiones_por_unidad: number;
  recibidos_429: number;
  mb: number;
  rpm_objetivo: number;
  rpm_real: number;
  seg_por_peticion: number | null;
  segundos: number;
  segundos_restantes: number | null;
  memoria_max_mb: number;
  recalculando: boolean;
  mensaje: string;
  gps_disponible: number;
  unidades: number;
  otra_descarga: boolean;
}

export interface PaginaCola {
  items: ItemCola[];
  total: number;
  pagina: number;
  tamano: number;
  paginas: number;
  conteo_casos: Partial<Record<Caso, number>>;
  total_cola: number;
  pendientes: number;
}

export type TipoPlantilla = "contrato" | "cuota";

export interface EstadoPlantilla {
  tipo: TipoPlantilla;
  titulo: string;
  nombre: string;
  columnas: string[];
  /** subida: la cargada desde la web; oficial: la de data/ entregada por Millennium. */
  origen: "subida" | "oficial" | "ninguna";
  archivo_subido: string | null;
  subida_el: string | null;
  filas_plantilla: number | null;
  filas_llenas: number | null;
  llena_el: string | null;
}

export const TAMANOS = [10, 25, 50] as const;

export interface FiltroCola {
  pagina: number;
  tamano: (typeof TAMANOS)[number];
  /** Vacío = todos los casos. */
  casos: Caso[];
  soloPendientes: boolean;
  buscar?: string;
}

async function pedir<T>(ruta: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`${API}${ruta}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
      cache: "no-store",
      credentials: "include", // cookie de sesión (también si la API vive en otro dominio)
    });
  } catch {
    throw new Error(`No hay conexión con la API en ${API || "/api"}`);
  }
  // Sesión vencida o inexistente: al login, y de vuelta a esta página al entrar.
  if (r.status === 401 && !ruta.startsWith("/api/auth/") && typeof window !== "undefined") {
    irAlLogin();
    throw new Error("Tu sesión terminó. Inicia sesión de nuevo");
  }
  if (!r.ok) {
    const cuerpo = await r.json().catch(() => ({}));
    throw Object.assign(new Error(cuerpo.detail ?? `El servidor respondió ${r.status}`), { status: r.status });
  }
  return r.json();
}

/** Fuera de React (no hay router): navegación completa, con `replace` para no dejar en el
 *  historial una página que ya no tiene sesión. */
export function irAlLogin() {
  const aqui = window.location.pathname + window.location.search;
  if (window.location.pathname === "/login") return;
  window.location.replace(`/login?siguiente=${encodeURIComponent(aqui)}`);
}

export const api = {
  login: (usuario: string, clave: string) =>
    pedir<{ usuario: string }>("/api/auth/login", { method: "POST", body: JSON.stringify({ usuario, clave }) }),
  logout: () => pedir<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  /** Usuario con sesión activa, o null si no hay sesión. Otros errores (API caída) se propagan. */
  sesion: () =>
    pedir<{ usuario: string }>("/api/auth/sesion").catch((e: Error & { status?: number }) => {
      if (e.status === 401) return null;
      throw e;
    }),
  resumen: () => pedir<Resumen>("/api/resumen"),
  cola: (f: FiltroCola) => {
    const q = new URLSearchParams({ pagina: String(f.pagina), tamano: String(f.tamano) });
    if (f.casos.length) q.set("caso", f.casos.join(","));
    if (f.soloPendientes) q.set("pendientes_solo", "true");
    if (f.buscar && f.buscar.trim()) q.set("buscar", f.buscar.trim());
    return pedir<PaginaCola>(`/api/cola?${q}`);
  },
  ficha: (contrato: string) => pedir<FichaCompleta>(`/api/contratos/${contrato}`),
  decidir: (contrato: string, decision: EstadoDecision, mensaje: string, nota = "") =>
    pedir<{ ok: boolean }>(`/api/contratos/${contrato}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, mensaje, nota }),
    }),
  politica: () => pedir<{ texto: string }>("/api/politica"),
  guardarPolitica: (texto: string) =>
    pedir<Metricas>("/api/politica", { method: "PUT", body: JSON.stringify({ texto }) }),
  gpsEstado: () => pedir<EstadoGps>("/api/gps/estado"),
  gpsSincronizar: (limite: number) =>
    pedir<EstadoGps>("/api/gps/sincronizar", { method: "POST", body: JSON.stringify({ limite }) }),
  gpsDetener: () => pedir<EstadoGps>("/api/gps/detener", { method: "POST" }),
  gpsContrato: (contrato: string) => pedir<EstadoGps>(`/api/contratos/${contrato}/gps`, { method: "POST" }),
  plantillas: () => pedir<{ plantillas: EstadoPlantilla[] }>("/api/plantillas"),
  subirPlantilla: (nombre: string, contenido: string) =>
    pedir<{ tipo: TipoPlantilla; filas: number; plantillas: EstadoPlantilla[] }>("/api/plantillas", {
      method: "POST",
      body: JSON.stringify({ nombre, contenido }),
    }),
  restaurarPlantilla: (tipo: TipoPlantilla) =>
    pedir<{ plantillas: EstadoPlantilla[] }>(`/api/plantillas/${tipo}`, { method: "DELETE" }),
  csvPlantilla: { contrato: `${API}/api/predicciones_contrato.csv`, cuota: `${API}/api/predicciones_cuota.csv` },
  csv: `${API}/api/predicciones.csv`,
  csvCola: `${API}/api/cola.csv`,
  csvCuota: `${API}/api/predicciones_cuota.csv`,
  csvContrato: `${API}/api/predicciones_contrato.csv`,
};

const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const DIAS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];

export function fecha(iso: string, conDia = true) {
  const [a, m, d] = iso.split("-").map(Number);
  const f = new Date(a, m - 1, d);
  return `${conDia ? DIAS[f.getDay()] + " " : ""}${d} ${MESES[m - 1]}`;
}

export const pct = (x: number | null | undefined, dec = 0) =>
  x == null ? "sin dato" : `${(x * 100).toFixed(dec)} %`;

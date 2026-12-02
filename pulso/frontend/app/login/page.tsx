"use client";

import Image from "next/image";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import logo from "@/assets/img/millenniummobility.png";

/** Solo rutas internas: evita que ?siguiente= mande al usuario a otro sitio tras el login. */
function destinoSeguro(): string {
  const s = new URLSearchParams(window.location.search).get("siguiente") ?? "/";
  return s.startsWith("/") && !s.startsWith("//") && !s.startsWith("/login") ? s : "/";
}

export default function Login() {
  const [usuario, setUsuario] = useState("");
  const [clave, setClave] = useState("");
  const [verClave, setVerClave] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Si ya hay sesión, no tiene sentido mostrar el formulario.
  useEffect(() => {
    api.sesion().then((s) => s && window.location.replace(destinoSeguro())).catch(() => {});
  }, []);

  async function entrar(e: React.FormEvent) {
    e.preventDefault();
    if (!usuario.trim() || !clave) {
      setError("Ingresa tu usuario y contraseña.");
      return;
    }
    setEnviando(true);
    setError(null);
    try {
      await api.login(usuario, clave);
      window.location.replace(destinoSeguro());
    } catch (err) {
      setError((err as Error).message);
      setClave("");
      setEnviando(false);
    }
  }

  return (
    <div className="min-h-dvh grid lg:grid-cols-[1.05fr_1fr] bg-[#F4F7FB] text-[#13243E]">
      {/* Marca */}
      <aside className="relative overflow-hidden bg-[#13243E] text-white px-8 py-10 lg:px-14 lg:py-14 flex flex-col justify-between gap-10">
        <div
          className="pointer-events-none absolute -right-32 -top-32 size-[28rem] rounded-full border-[3rem] border-sky-300/10"
          aria-hidden
        />
        <div
          className="pointer-events-none absolute -left-24 bottom-[-10rem] size-[22rem] rounded-full bg-[#1D4ED8]/25 blur-3xl"
          aria-hidden
        />
        <div className="relative flex items-center gap-3">
          <Image src={logo} alt="Millennium Mobility" className="h-10 w-auto" priority />
        </div>

        <div className="relative max-w-md space-y-5">
          <p className="text-xs uppercase tracking-[0.2em] text-sky-300 font-semibold">PULSO · Cobranza</p>
          <h1 className="text-3xl lg:text-4xl font-bold leading-tight tracking-tight">
            Dos semanas de ventaja para cada gestión de cobranza.
          </h1>
          <ul className="space-y-2.5 text-sm text-sky-100/90">
            {[
              "Prioriza los contratos con más riesgo de atraso.",
              "Explica el motivo con el uso real del vehículo.",
              "Ningún mensaje sale sin aprobación humana.",
            ].map((t) => (
              <li key={t} className="flex items-start gap-2.5">
                <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-[#FFC400]" aria-hidden />
                {t}
              </li>
            ))}
          </ul>
        </div>

        <p className="relative text-[11px] text-sky-200/60">Acceso restringido al equipo de cobranzas de Millennium.</p>
      </aside>

      {/* Formulario */}
      <main className="flex items-center justify-center px-6 py-12">
        <form onSubmit={entrar} className="w-full max-w-sm space-y-6" noValidate>
          <div>
            <h2 className="text-2xl font-bold tracking-tight">Iniciar sesión</h2>
            <p className="text-sm text-slate-500 mt-1">Ingresa con tu usuario del equipo.</p>
          </div>

          <div className="space-y-4">
            <div className="space-y-1.5">
              <label htmlFor="usuario" className="text-xs font-semibold text-slate-600">Usuario</label>
              <input
                id="usuario"
                name="username"
                autoComplete="username"
                autoCapitalize="none"
                spellCheck={false}
                autoFocus
                value={usuario}
                onChange={(e) => setUsuario(e.target.value)}
                disabled={enviando}
                className="w-full px-3.5 py-2.5 text-sm rounded-xl border border-slate-200 bg-white focus:border-[#1D4ED8] focus:ring-2 focus:ring-blue-500/20 focus:outline-none disabled:opacity-60"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="clave" className="text-xs font-semibold text-slate-600">Contraseña</label>
              <div className="relative">
                <input
                  id="clave"
                  name="password"
                  type={verClave ? "text" : "password"}
                  autoComplete="current-password"
                  value={clave}
                  onChange={(e) => setClave(e.target.value)}
                  disabled={enviando}
                  className="w-full pl-3.5 pr-20 py-2.5 text-sm rounded-xl border border-slate-200 bg-white focus:border-[#1D4ED8] focus:ring-2 focus:ring-blue-500/20 focus:outline-none disabled:opacity-60"
                />
                <button
                  type="button"
                  onClick={() => setVerClave((v) => !v)}
                  aria-pressed={verClave}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-xs font-medium text-slate-500 hover:text-[#13243E] px-2 py-1"
                >
                  {verClave ? "Ocultar" : "Mostrar"}
                </button>
              </div>
            </div>
          </div>

          {error && (
            <p role="alert" className="rounded-xl bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-sm text-rose-700">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={enviando}
            className="w-full py-2.5 rounded-xl bg-[#1D4ED8] text-white text-sm font-semibold hover:bg-[#1E40AF] shadow-xs transition-colors disabled:opacity-60"
          >
            {enviando ? "Verificando…" : "Entrar"}
          </button>

          <p className="text-[11px] text-slate-400 text-center">
            ¿Sin acceso? Pide a un administrador que te cree un usuario.
          </p>
        </form>
      </main>
    </div>
  );
}

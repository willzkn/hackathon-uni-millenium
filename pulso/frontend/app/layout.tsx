import type { Metadata } from "next";
import { Archivo } from "next/font/google";
import "@/assets/css/globals.css";
import favicon from "@/assets/img/favicon.ico";

const archivo = Archivo({ subsets: ["latin"], axes: ["wdth"], variable: "--font-archivo" });

export const metadata: Metadata = {
  title: "Pulso | Millennium Mobility",
  description: "Alerta temprana de cobranza basada en el uso del vehículo",
  icons: { icon: favicon.src },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="es" className={archivo.variable}>
      <body className="antialiased">{children}</body>
    </html>
  );
}

import type { Metadata } from "next";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";
import { SCRIPT_THEME } from "@/lib/theme";

export const metadata: Metadata = {
  title: "Uniwork Immo",
  description: "Prospection foncière sur le SCoT tourangeau : parcelles classées par une note expliquée.",
};

export default function Racine({ children }: Readonly<{ children: React.ReactNode }>) {
  // suppressHydrationWarning : SCRIPT_THEME pose data-theme sur <html> avant que React ne le reprenne.
  return (
    <html lang="fr" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: SCRIPT_THEME }} />
      </head>
      <body>{children}</body>
    </html>
  );
}

import type { Metadata } from "next";
import "maplibre-gl/dist/maplibre-gl.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "Uniwork Immo",
  description: "Prospection foncière sur le SCoT tourangeau : parcelles classées par une note expliquée.",
};

export default function Racine({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="fr">
      <body>{children}</body>
    </html>
  );
}

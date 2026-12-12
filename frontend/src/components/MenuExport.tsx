"use client";

import { useState } from "react";
import { appel } from "@/lib/api";
import { nombre } from "@/lib/format";
import type { Filtres } from "@/lib/types";
import { Chevron, Fenetre } from "./Fenetre";
import Icone from "./Icone";

type Format = "csv" | "xlsx";

/** Télécharge l'export de l'API (mêmes filtres, colonnes, tri et version que la recherche). */
async function telecharger(filtres: Filtres, format: Format, selection: string[] | null): Promise<number> {
  const r = await appel("/exports", { method: "POST", json: { filtres, format, ...(selection ? { selection } : {}) } });
  const nom = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") ?? "")?.[1] ?? `uniwork-parcelles.${format}`;
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = nom;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
  return Number(r.headers.get("X-Uniwork-Total") ?? "0");
}

export default function MenuExport({ filtres, total, selection }: { filtres: Filtres; total: number; selection: string[] }) {
  const [message, setMessage] = useState<string | null>(null);
  const [encours, setEncours] = useState(false);

  async function lancer(format: Format, sel: string[] | null, fermer: () => void) {
    setEncours(true);
    setMessage(`Préparation du fichier ${format.toUpperCase()}…`);
    try {
      const n = await telecharger(filtres, format, sel);
      setMessage(`${nombre(n)} ligne${n > 1 ? "s" : ""} exportée${n > 1 ? "s" : ""} (${format.toUpperCase()}).`);
      fermer();
    } catch (e) {
      setMessage(`Export impossible : ${(e as Error).message}`);
    } finally {
      setEncours(false);
    }
  }

  return (
    <>
      <Fenetre
        etiquette="Exporter"
        classe="menu"
        alignement="gauche"
        bouton={({ ouvert, basculer, ref }) => (
          <button ref={ref} type="button" className="bouton" aria-expanded={ouvert} aria-haspopup="menu" onClick={basculer} disabled={total === 0}>
            <Icone nom="exporter" />
            Exporter <Chevron />
          </button>
        )}
        contenu={(fermer) => (
          <div role="menu">
            <div className="titre-menu">Tout le résultat · {nombre(total)}</div>
            {(["csv", "xlsx"] as Format[]).map((f) => (
              <button key={`tout-${f}`} type="button" role="menuitem" disabled={encours} onClick={() => lancer(f, null, fermer)}>
                {f === "csv" ? "CSV (UTF-8)" : "Excel (XLSX)"} <span className="discret">{nombre(total)} lignes</span>
              </button>
            ))}
            <hr />
            <div className="titre-menu">Sélection · {nombre(selection.length)}</div>
            {(["csv", "xlsx"] as Format[]).map((f) => (
              <button key={`sel-${f}`} type="button" role="menuitem" disabled={encours || selection.length === 0} onClick={() => lancer(f, selection, fermer)}>
                {f === "csv" ? "CSV (UTF-8)" : "Excel (XLSX)"}{" "}
                <span className="discret">{selection.length ? `${nombre(selection.length)} lignes` : "cochez des lignes"}</span>
              </button>
            ))}
          </div>
        )}
      />
      {message && (
        <span className="message-export" role="status">
          {message}
        </span>
      )}
    </>
  );
}

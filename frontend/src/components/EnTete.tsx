"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { appel, lireJson } from "@/lib/api";
import type { Moi } from "@/lib/types";
import { Chevron, Fenetre } from "./Fenetre";
import Icone, { type NomIcone } from "./Icone";

/** Utilisateur connecté ; une session absente ou expirée renvoie vers la connexion (lib/api). */
export function useSession(): Moi | null {
  const [moi, setMoi] = useState<Moi | null>(null);
  useEffect(() => {
    lireJson<Moi>("/auth/moi").then(setMoi, () => undefined);
  }, []);
  return moi;
}

const PAGES: { href: string; libelle: string; icone: NomIcone }[] = [
  { href: "/", libelle: "Carte", icone: "plan" },
  { href: "/autour", libelle: "Autour de moi", icone: "cible" },
  { href: "/couverture", libelle: "Couverture", icone: "couverture" },
];

export default function EnTete({ moi, children }: { moi: Moi | null; children?: React.ReactNode }) {
  const chemin = usePathname();
  const router = useRouter();
  async function deconnecter() {
    try {
      await appel("/auth/deconnexion", { method: "POST" });
    } finally {
      router.replace("/connexion");
    }
  }
  return (
    <header className="barre">
      <Link href="/" className="marque">
        Uniwork <span>Immo</span>
      </Link>
      {children ?? <div className="espace-barre" />}
      <nav className="barre-droite" aria-label="Navigation">
        {/* Liens vers les AUTRES pages seulement : la barre des filtres garde sa place sur la carte. */}
        {/* Sur la carte en ordinateur, « Autour de moi » est un bouton de la carte : la barre garde la place des filtres. */}
        {PAGES.filter((pg) => pg.href !== chemin).map((pg) => (
          <Link key={pg.href} href={pg.href} className={chemin === "/" && pg.href === "/autour" ? "lien-barre lien-telephone" : "lien-barre"}>
            <Icone nom={pg.icone} />
            {pg.href === "/" ? "← Carte" : pg.libelle}
          </Link>
        ))}
        <Fenetre
          etiquette="Compte"
          classe="menu"
          alignement="droite"
          bouton={({ ouvert, basculer, ref }) => (
            <button ref={ref} type="button" className="lien-barre" style={{ border: 0, background: "transparent", cursor: "pointer" }} aria-expanded={ouvert} onClick={basculer} data-testid="utilisateur">
              <Icone nom="compte" />
              {moi?.identifiant ?? "…"} <Chevron />
            </button>
          )}
          contenu={() => (
            <div role="menu">
              <div className="titre-menu">Connecté · {moi?.role === "admin" ? "administrateur" : "utilisateur"}</div>
              <button type="button" role="menuitem" onClick={deconnecter}>
                Se déconnecter
              </button>
            </div>
          )}
        />
      </nav>
    </header>
  );
}

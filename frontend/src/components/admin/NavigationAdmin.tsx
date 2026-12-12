"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { lienAdmin, useEtatAdmin } from "@/lib/admin";

/**
 * Onglets du tableau de bord (cahier des charges, page 2). Un onglet `pret: false` est affiché désactivé : sa page
 * arrive avec la gestion des comptes. Les liens gardent la période et les filtres. « Créer un accès » reste visible
 * sur les trois premières pages.
 */
const ONGLETS = [
  { href: "/admin", libelle: "Vue d’ensemble", pret: true, creerAcces: true },
  { href: "/admin/clients", libelle: "Clients", pret: false, creerAcces: true },
  { href: "/admin/utilisateurs", libelle: "Utilisateurs", pret: false, creerAcces: true },
  { href: "/admin/usages", libelle: "Usages", pret: true, creerAcces: false },
  { href: "/admin/journal", libelle: "Journal", pret: false, creerAcces: false },
];

const BIENTOT = "Bientôt disponible : arrive avec la gestion des comptes";

export default function NavigationAdmin() {
  const chemin = usePathname();
  const { etat } = useEtatAdmin();
  const actif = ONGLETS.find((o) => (o.href === "/admin" ? chemin === "/admin" : chemin.startsWith(o.href)));
  return (
    <div className="barre-admin">
      <nav aria-label="Tableau de bord" className="onglets-admin">
        {ONGLETS.map((o) =>
          o.pret ? (
            <Link key={o.href} href={lienAdmin(o.href, etat)} className="onglet-admin" aria-current={o === actif ? "page" : undefined}>
              {o.libelle}
            </Link>
          ) : (
            <span key={o.href} className="onglet-admin" aria-disabled="true" title={BIENTOT}>
              {o.libelle}
            </span>
          ),
        )}
      </nav>
      {actif?.creerAcces && (
        <button type="button" className="bouton bouton-plein" disabled title={BIENTOT}>
          Créer un accès
        </button>
      )}
    </div>
  );
}

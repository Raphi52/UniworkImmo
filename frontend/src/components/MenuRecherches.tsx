"use client";

import { useCallback, useEffect, useState } from "react";
import { appel, lireJson, nouvelleAction } from "@/lib/api";
import { date, nombre } from "@/lib/format";
import type { Filtres, RechercheEnregistree, Visite } from "@/lib/types";
import { Chevron, Fenetre } from "./Fenetre";
import Icone from "./Icone";

/** Couche republiée → mot du métier, pour dire pourquoi des parcelles sont apparues. */
const COUCHES: Record<string, string> = {
  parcelle: "cadastre",
  commune: "limites communales",
  zone_urba: "zonage du PLU",
  document_urbanisme: "documents d'urbanisme",
  prescription: "prescriptions",
  servitude: "servitudes",
  zone_inondable_tri: "zones inondables",
  zone_inondable_ppri: "zones inondables",
  azi: "atlas des zones inondables",
  batiment_cadastre: "bâti",
  batiment_bdtopo: "bâti",
  mutation: "ventes DVF",
  mutation_parcelle: "ventes DVF",
};

export function causes(r: RechercheEnregistree): string | null {
  if (!r.publications.length) return null;
  const mots = [...new Set(r.publications.map((p) => COUCHES[p.couche] ?? p.couche))];
  return `mis à jour depuis : ${mots.join(", ")}`;
}

export function libelleNouveaux(n: number): string {
  return `${nombre(n)} nouvelle${n > 1 ? "s" : ""}`;
}

/** Recherches enregistrées : badge « nouveau depuis ta dernière visite », ouvrir, enregistrer, supprimer. */
export default function MenuRecherches({
  filtres,
  ouvrir,
  actualiser,
}: {
  /** Filtres et poids de la recherche affichée (ce que « Enregistrer » garde). */
  filtres: Filtres | null;
  /** Une recherche a été ouverte : la visite rend ses filtres et ses parcelles nouvelles. */
  ouvrir: (v: Visite) => void;
  /** Change quand le suivi change (un filtre de suivi peut faire apparaître des parcelles). */
  actualiser: number;
}) {
  const [liste, setListe] = useState<RechercheEnregistree[] | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [nom, setNom] = useState("");
  const [enCours, setEnCours] = useState(false);
  const [essai, setEssai] = useState(0);

  useEffect(() => {
    const ctrl = new AbortController();
    lireJson<RechercheEnregistree[]>("/recherches", { signal: ctrl.signal })
      .then((l) => {
        setListe(l);
        setErreur(null);
      })
      .catch((e) => {
        if ((e as Error).name !== "AbortError") setErreur((e as Error).message);
      });
    return () => ctrl.abort();
  }, [actualiser, essai]);

  const recharger = useCallback(() => setEssai((x) => x + 1), []);
  const total = (liste ?? []).reduce((s, r) => s + r.nouveaux, 0);

  async function enregistrer(fermer: () => void) {
    if (!filtres || !nom.trim()) return;
    setEnCours(true);
    try {
      await lireJson<RechercheEnregistree>("/recherches", { method: "POST", json: { nom: nom.trim(), filtres }, action: nouvelleAction() });
      setNom("");
      recharger();
      fermer();
    } catch (e) {
      setErreur((e as Error).message);
    } finally {
      setEnCours(false);
    }
  }

  async function visiter(r: RechercheEnregistree, fermer: () => void) {
    setEnCours(true);
    try {
      // Seule la réouverture compte (saved_open) : la recherche que ses filtres relancent n'est pas une validation.
      const v = await lireJson<Visite>(`/recherches/${r.id}/visite`, { method: "POST", action: nouvelleAction() });
      ouvrir({ ...v, recherche: { ...v.recherche, publications: r.publications, derniere_visite: r.derniere_visite } });
      recharger();
      fermer();
    } catch (e) {
      setErreur((e as Error).message);
    } finally {
      setEnCours(false);
    }
  }

  async function supprimer(r: RechercheEnregistree) {
    if (!window.confirm(`Supprimer la recherche « ${r.nom} » ?`)) return;
    try {
      await appel(`/recherches/${r.id}`, { method: "DELETE" });
      recharger();
    } catch (e) {
      setErreur((e as Error).message);
    }
  }

  return (
    <Fenetre
      etiquette="Recherches enregistrées"
      classe="menu menu-recherches"
      alignement="gauche"
      bouton={({ ouvert, basculer, ref }) => (
        <button
          ref={ref}
          type="button"
          className="bouton bouton-recherches"
          aria-expanded={ouvert}
          aria-haspopup="dialog"
          onClick={() => {
            if (!ouvert) recharger();
            basculer();
          }}
          data-testid="recherches"
        >
          <Icone nom="recherches" />
          Recherches
          {total > 0 && (
            <span className="badge-nouveaux" title={`${libelleNouveaux(total)} parcelle${total > 1 ? "s" : ""} depuis votre dernière visite`}>
              {nombre(total)}
            </span>
          )}
          <Chevron />
        </button>
      )}
      contenu={(fermer) => (
        <div>
          <div className="titre-menu">Recherches enregistrées</div>
          {liste == null && !erreur && <p className="discret recherche-vide">Chargement…</p>}
          {liste?.length === 0 && <p className="discret recherche-vide">Aucune recherche enregistrée. Réglez les filtres et les poids, puis enregistrez-les ci-dessous.</p>}
          <ul className="liste-recherches">
            {liste?.map((r) => (
              <li key={r.id} className="recherche-item">
                <button type="button" className="recherche-ouvrir" disabled={enCours} onClick={() => visiter(r, fermer)}>
                  <span className="recherche-nom">
                    {r.nom}
                    {r.nouveaux > 0 && (
                      <span className="badge-nouveaux" aria-label={`${libelleNouveaux(r.nouveaux)} depuis votre dernière visite`}>
                        {libelleNouveaux(r.nouveaux)}
                      </span>
                    )}
                  </span>
                  <span className="discret recherche-detail">
                    {nombre(r.total)} parcelle{r.total > 1 ? "s" : ""} · dernière visite le {date(r.derniere_visite, true)}
                    {r.nouveaux > 0 && causes(r) && ` · ${causes(r)}`}
                  </span>
                </button>
                <button type="button" className="bouton bouton-discret bouton-icone" aria-label={`Supprimer ${r.nom}`} onClick={() => supprimer(r)}>
                  ✕
                </button>
              </li>
            ))}
          </ul>
          <hr />
          <form
            className="enregistrer-recherche"
            onSubmit={(ev) => {
              ev.preventDefault();
              enregistrer(fermer);
            }}
          >
            <label className="champ" style={{ marginBottom: 6 }}>
              <span>Enregistrer la recherche affichée (filtres et poids)</span>
              <input className="saisie" maxLength={80} value={nom} onChange={(e) => setNom(e.target.value)} placeholder="Nom, ex. Tours — terrains à bâtir" aria-label="Nom de la recherche" />
            </label>
            <button type="submit" className="bouton bouton-plein" disabled={enCours || !nom.trim() || !filtres}>
              Enregistrer
            </button>
          </form>
          {erreur && (
            <p className="message-export" role="alert">
              {erreur}
            </p>
          )}
          <p className="discret recherche-note">Rien n’est envoyé par mail : les nouveautés se lisent ici, à chaque visite.</p>
        </div>
      )}
    />
  );
}

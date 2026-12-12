"use client";

import { useState } from "react";
import { aujourdHuiParis, bornes, decalerJour, jourFr, PRESETS, type EtatAdmin } from "@/lib/admin";
import { Chevron, Fenetre } from "../Fenetre";

const JOURS_MAX = 366; // backend/app/indicateurs.py

/** Aujourd'hui, 7, 28 (défaut : 28 derniers jours complets) ou 90 jours, ou un intervalle choisi. */
export default function SelecteurPeriode({ etat, changer }: { etat: EtatAdmin; changer: (m: Partial<EtatAdmin>) => void }) {
  return (
    // L'intervalle personnalisé est une pastille hors du .segment : sa fenêtre (champs, « Appliquer ») ne prend pas
    // le style des boutons du segment.
    <div className="periode-admin" role="group" aria-label="Période">
      <div className="segment">
        {PRESETS.filter((p) => p.id !== "perso").map((p) => (
          <button key={p.id} type="button" aria-pressed={etat.periode === p.id} onClick={() => changer({ periode: p.id, du: null, au: null })}>
            {p.libelle}
          </button>
        ))}
      </div>
      <Fenetre
        etiquette="Intervalle personnalisé"
        alignement="droite"
        bouton={({ ouvert, basculer, ref }) => (
          <button
            ref={ref}
            type="button"
            className="pastille"
            data-actif={etat.periode === "perso" ? "true" : "false"}
            aria-pressed={etat.periode === "perso"}
            aria-expanded={ouvert}
            aria-haspopup="dialog"
            onClick={basculer}
          >
            {etat.periode === "perso" && etat.du && etat.au ? `${jourFr(etat.du)} – ${jourFr(etat.au)}` : "Personnalisé"}
            <Chevron />
          </button>
        )}
        contenu={(fermer) => (
          <Intervalle
            etat={etat}
            appliquer={(du, au) => {
              changer({ periode: "perso", du, au });
              fermer();
            }}
          />
        )}
      />
    </div>
  );
}

function Intervalle({ etat, appliquer }: { etat: EtatAdmin; appliquer: (du: string, au: string) => void }) {
  const aujourdHui = aujourdHuiParis();
  const b = bornes(etat) ?? { du: decalerJour(aujourdHui, -28), au: decalerJour(aujourdHui, -1) };
  const [du, setDu] = useState(b.du);
  const [au, setAu] = useState(b.au);
  const duree = du && au ? (Date.parse(au) - Date.parse(du)) / 86_400_000 + 1 : 0;
  const probleme = !du || !au
    ? "Choisissez les deux dates."
    : du > au
      ? "La date de début doit précéder la date de fin."
      : au > aujourdHui
        ? "La date de fin ne peut pas dépasser aujourd’hui."
        : duree > JOURS_MAX
          ? `${JOURS_MAX} jours au plus.`
          : null;
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (!probleme) appliquer(du, au);
      }}
    >
      <h3>Intervalle personnalisé</h3>
      <div className="ligne-champs">
        <label className="champ">
          <span>Du</span>
          <input className="saisie" type="date" value={du} max={aujourdHui} onChange={(e) => setDu(e.target.value)} />
        </label>
        <label className="champ">
          <span>Au (inclus)</span>
          <input className="saisie" type="date" value={au} max={aujourdHui} onChange={(e) => setAu(e.target.value)} />
        </label>
      </div>
      <p className="legende-champ" role={probleme ? "alert" : undefined}>
        {probleme ?? `${duree} jour${duree > 1 ? "s" : ""}, jours civils de Paris.`}
      </p>
      <div className="pied">
        <span />
        <button type="submit" className="bouton bouton-plein" disabled={!!probleme}>
          Appliquer
        </button>
      </div>
    </form>
  );
}

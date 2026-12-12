"use client";

// Briques communes du tableau de bord : chargement, les trois états sans données (jamais confondus), cadre de lecture
// (période, fraîcheur, fuseau, couverture de la collecte) et bloc de graphique avec sa vue en tableau.

import { useId, useState } from "react";
import { heureParis, jourFr, pourcent, type Cadre, type EtatDonnees } from "@/lib/admin";

export function Chargement({ quoi = "Chargement…" }: { quoi?: string }) {
  return (
    <div className="etat chargement-admin" role="status" aria-live="polite">
      {quoi}
    </div>
  );
}

/**
 * « Collecte indisponible » (rien n'a été collecté : on ne conclut rien sur l'usage), « Aucune activité » (collecte
 * en place, aucune action) et « Aucun résultat pour ces filtres » (avec remise à zéro).
 */
export function EtatSansDonnees({ etat, cadre, effacer }: { etat: Exclude<EtatDonnees, "ok">; cadre?: Cadre; effacer?: () => void }) {
  const periode = cadre ? `du ${jourFr(cadre.periode.du)} au ${jourFr(cadre.periode.au)}` : "sur cette période";
  if (etat === "collecte") {
    const debut = cadre?.couverture.debut_collecte;
    return (
      <div className="etat etat-donnees" role="status" data-etat="collecte">
        <h2>Collecte indisponible</h2>
        <p>
          Aucun événement d’usage n’a été collecté {periode}
          {debut ? ` (collecte en place depuis le ${heureParis(debut)})` : " (aucune collecte en place)"}. Ce n’est pas une absence d’usage : rien ne
          peut en être conclu.
        </p>
      </div>
    );
  }
  if (etat === "vide") {
    return (
      <div className="etat etat-donnees" role="status" data-etat="vide">
        <h2>Aucune activité</h2>
        <p>La collecte fonctionne, mais aucune action métier n’a été faite {periode}.</p>
      </div>
    );
  }
  return (
    <div className="etat etat-donnees" role="status" data-etat="filtres">
      <h2>Aucun résultat pour ces filtres</h2>
      <p>Aucune donnée ne correspond aux filtres choisis {periode}.</p>
      {effacer && (
        <button type="button" className="bouton" onClick={effacer}>
          Effacer les filtres
        </button>
      )}
    </div>
  );
}

/** Période lue, période de comparaison, fraîcheur du calcul, fuseau et couverture de la collecte. */
export function CadreDonnees({ cadre }: { cadre: Cadre }) {
  const { periode: p, periode_precedente: q, fraicheur: f, couverture: c } = cadre;
  const jours = `${p.jours} jour${p.jours > 1 ? "s" : ""}`;
  return (
    <div className="cadre-donnees" data-testid="fraicheur">
      <p>
        <strong>
          {p.du === p.au ? `Le ${jourFr(p.du)}` : `Du ${jourFr(p.du)} au ${jourFr(p.au)}`} · {jours}
        </strong>{" "}
        <span className="discret">
          comparés {q.du === q.au ? `au ${jourFr(q.du)}` : `au ${jourFr(q.du)} – ${jourFr(q.au)}`}
        </span>
      </p>
      <p className="discret">
        Calculé le {heureParis(f.calcule_le)} · dernier événement reçu {f.dernier_evenement_le ? `le ${heureParis(f.dernier_evenement_le)}` : ": aucun"} · jours
        et heures de Paris ({cadre.fuseau}) · collecte{" "}
        {c.statut === "complete" ? "complète" : c.statut === "incomplete" ? `incomplète (${pourcent(c.part_couverte)} de la période)` : "indisponible"}
      </p>
    </div>
  );
}

/** Collecte partielle ou événements perdus : dit avant toute lecture, avec la raison des évolutions désactivées. */
export function AlerteCouverture({ cadre }: { cadre: Cadre }) {
  const c = cadre.couverture;
  if (c.statut !== "incomplete" && cadre.comparaison) return null;
  return (
    <div className="alerte-admin" role="note">
      {c.statut === "incomplete" && (
        <p>
          Collecte incomplète sur cette période : {pourcent(c.part_couverte)} de la période couverte
          {c.pertes > 0 ? `, ${c.pertes} événement${c.pertes > 1 ? "s" : ""} perdu${c.pertes > 1 ? "s" : ""}` : ""}. Les nombres sont des minimums.
        </p>
      )}
      {!cadre.comparaison && <p>Évolutions désactivées{cadre.comparaison_motif ? ` : ${cadre.comparaison_motif}` : ""}.</p>}
    </div>
  );
}

/**
 * Bloc d'un graphique : titre, commande « Voir en tableau » / « Voir le graphique », puis l'un ou l'autre. Le tableau
 * porte les mêmes nombres que le graphique (lecture au clavier, lecteur d'écran, copie).
 */
export function BlocGraphique({
  titre,
  note,
  graphique,
  tableau,
  testId,
}: {
  titre: string;
  note?: React.ReactNode;
  graphique: React.ReactNode;
  tableau: React.ReactNode;
  testId?: string;
}) {
  const [enTableau, setEnTableau] = useState(false);
  const id = useId();
  return (
    <section className="bloc-admin" aria-labelledby={id} data-testid={testId}>
      <div className="tete-bloc">
        <h2 id={id}>{titre}</h2>
        <button type="button" className="bouton bouton-discret bouton-petit" aria-pressed={enTableau} onClick={() => setEnTableau((x) => !x)}>
          {enTableau ? "Voir le graphique" : "Voir en tableau"}
        </button>
      </div>
      {note && <p className="note-bloc">{note}</p>}
      {enTableau ? <div className="tableau-defilant">{tableau}</div> : graphique}
    </section>
  );
}

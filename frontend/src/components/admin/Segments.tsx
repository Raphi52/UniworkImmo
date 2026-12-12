"use client";

import { SEGMENTS, jourFr, nombreFr, type EtatAdmin, type ResumeUsage } from "@/lib/admin";

const comptes = (n: number) => `${nombreFr(n)} compte${n > 1 ? "s" : ""}`;

/**
 * Segments de fréquence sur 28 jours (page 3 du cahier des charges) : inactif, occasionnel, régulier, fréquent, chacun
 * cliquable (filtre « Fréquence » de la liste des comptes). Les comptes activés depuis moins de 28 jours sont signalés,
 * les invitations non acceptées comptées à part (filtre « Statut »).
 */
export default function Segments({
  resume,
  etat,
  changer,
}: {
  resume: ResumeUsage;
  etat: EtatAdmin;
  changer: (m: Partial<EtatAdmin>) => void;
}) {
  const s = resume.segments;
  const invitations = etat.statut === "en_attente";
  return (
    <section className="bloc-admin" aria-labelledby="titre-segments" data-testid="segments">
      <div className="tete-bloc">
        <h2 id="titre-segments">Fréquence d’usage</h2>
      </div>
      <p className="note-bloc">
        Jours actifs sur les {s.jours} jours finissant le {jourFr(s.au)} ({jourFr(s.du)} – {jourFr(s.au)}), comptes activés et non suspendus. Un clic filtre
        la liste des comptes.
      </p>
      <div className="segments-admin">
        {SEGMENTS.map((g) => {
          const n = s.comptes[g.id] ?? 0;
          const recents = s.dont_recents[g.id] ?? 0;
          const choisi = etat.frequence === g.id;
          return (
            <button key={g.id} type="button" className="segment-admin" aria-pressed={choisi} data-segment={g.id} onClick={() => changer({ frequence: choisi ? null : g.id })}>
              <span className="titre-segment">{g.libelle}</span>
              <span className="discret">{g.jours}</span>
              <strong>{comptes(n)}</strong>
              {recents > 0 && <span className="puce puce-recent">dont {comptes(recents)} de moins de 28 jours</span>}
            </button>
          );
        })}
        <button
          type="button"
          className="segment-admin segment-invitations"
          aria-pressed={invitations}
          onClick={() => changer({ statut: invitations ? null : "en_attente" })}
        >
          <span className="titre-segment">Invitations non acceptées</span>
          <span className="discret">comptées à part</span>
          <strong>{comptes(resume.invitations_en_attente)}</strong>
        </button>
      </div>
    </section>
  );
}

"use client";

import { dixieme, jourFr, nombreFr, pourcent, sensEvolution, texteEvolution, type Evolution, type ResumeUsage } from "@/lib/admin";

const NOMS_FENETRES: Record<number, string> = { 1: "jour", 7: "semaine", 30: "mois" };

function Variation({ e, unite, precedent }: { e: Evolution; unite?: [string, string]; precedent: string }) {
  const sens = sensEvolution(e);
  const titre = e.disponible ? `Période précédente (${precedent}) : ${dixieme(e.precedent)}` : "Période précédente non comparable";
  return (
    <span className="evolution" data-sens={sens} title={titre}>
      <span aria-hidden="true">{sens === "hausse" ? "↑" : sens === "baisse" ? "↓" : "·"}</span> {texteEvolution(e, unite)}
    </span>
  );
}

/**
 * Les quatre indicateurs de la page 2 du cahier des charges (clients actifs « 8 sur 10 », utilisateurs actifs, jours
 * actifs moyens « par actif », sessions métier), chacun avec son évolution ; puis les actifs sur 1, 7 et 30 jours
 * glissants à la date de fin, fenêtres écrites en clair.
 */
export default function Indicateurs({ resume: r }: { resume: ResumeUsage }) {
  const q = r.cadre.periode_precedente;
  const precedent = q.du === q.au ? jourFr(q.du) : `${jourFr(q.du)} – ${jourFr(q.au)}`;
  const cartes = [
    {
      cle: "clients",
      titre: "Clients actifs",
      valeur: r.clients.eligibles ? `${nombreFr(r.clients.actifs)} sur ${nombreFr(r.clients.eligibles)}` : "—",
      detail: r.clients.taux == null ? "aucun client avec un compte activé" : `${pourcent(r.clients.taux)} des clients avec un compte activé`,
      evolution: <Variation e={r.clients.evolution} unite={["client", "clients"]} precedent={precedent} />,
    },
    {
      cle: "utilisateurs",
      titre: "Utilisateurs actifs",
      valeur: r.utilisateurs.eligibles ? `${nombreFr(r.utilisateurs.actifs)} sur ${nombreFr(r.utilisateurs.eligibles)}` : "—",
      detail: r.utilisateurs.taux == null ? "aucun compte activé" : `${pourcent(r.utilisateurs.taux)} des comptes activés et non suspendus`,
      evolution: <Variation e={r.utilisateurs.evolution} unite={["utilisateur", "utilisateurs"]} precedent={precedent} />,
    },
    {
      cle: "jours",
      titre: "Jours actifs moyens",
      valeur: r.jours_actifs_moyens.valeur == null ? "—" : `${dixieme(r.jours_actifs_moyens.valeur)} par actif`,
      detail: "jours avec au moins une action, par utilisateur actif",
      evolution: <Variation e={r.jours_actifs_moyens.evolution} unite={["jour", "jours"]} precedent={precedent} />,
    },
    {
      cle: "sessions",
      titre: "Sessions métier",
      valeur: nombreFr(r.sessions.valeur),
      detail: `${nombreFr(r.actions.valeur)} actions · ${nombreFr(r.connexions.valeur)} connexions réussies`,
      evolution: <Variation e={r.sessions.evolution} precedent={precedent} />,
    },
  ];
  return (
    <>
      <div className="indicateurs-admin">
        {cartes.map((c) => (
          <section key={c.cle} className="indicateur-admin" aria-label={c.titre} data-testid={`indicateur-${c.cle}`}>
            <h2>{c.titre}</h2>
            <strong className="valeur-indicateur">{c.valeur}</strong>
            {c.evolution}
            <p className="discret">{c.detail}</p>
          </section>
        ))}
      </div>
      <dl className="fenetres-admin" data-testid="fenetres" aria-label="Utilisateurs actifs sur des fenêtres glissantes">
        {r.fenetres.map((f) => (
          <div key={f.jours}>
            <dt>
              Actifs {NOMS_FENETRES[f.jours] ?? ""} · {f.jours === 1 ? "1 jour" : `${f.jours} jours glissants`}{" "}
              <span className="discret">{f.du === f.au ? `(le ${jourFr(f.du)})` : `(${jourFr(f.du)} – ${jourFr(f.au)})`}</span>
            </dt>
            <dd>{nombreFr(f.actifs)}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}

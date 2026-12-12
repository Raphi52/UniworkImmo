"use client";

import { depuis, dominante, heureParis, libelleSegment, libelleStatut, nombreFr, type ClientUsage, type UtilisateurUsage } from "@/lib/admin";

/** Dernier usage : « Hier », « Il y a 9 jours » ; aucun : « Jamais », ou « Historique incomplet » si la collecte ne couvre pas toute la vie du compte. */
function DernierUsage({ quand, incomplet }: { quand: string | null; incomplet: boolean }) {
  if (!quand) return incomplet ? <span className="puce" title="La collecte ne couvre pas toute la vie du compte">Historique incomplet</span> : <>Jamais</>;
  return (
    <>
      <span title={heureParis(quand)}>{depuis(quand)}</span>
      {incomplet && (
        <span className="puce puce-ligne" title="La collecte ne couvre pas toute la vie du compte">
          historique incomplet
        </span>
      )}
    </>
  );
}

/** Tableau des clients (page 2) : actifs sur comptes éligibles, jours de l'organisation, sessions, usage dominant, dernier usage. */
export function TableauClients({ clients }: { clients: ClientUsage[] }) {
  return (
    <>
      <div className="tableau-defilant">
        <table className="tableau tableau-admin" data-testid="tableau-clients">
          <thead>
            <tr>
              <th>Client</th>
              <th className="nombre">Actifs¹</th>
              <th className="nombre">Jours²</th>
              <th className="nombre">Sessions</th>
              <th>Usage dominant</th>
              <th>Dernier usage³</th>
            </tr>
          </thead>
          <tbody>
            {clients.map((c) => (
              <tr key={c.id}>
                <td>
                  <b>{c.libelle}</b>
                  {c.statut === "suspendu" && <span className="puce puce-ligne">suspendu</span>}
                  {c.invitations_en_attente > 0 && (
                    <span className="puce puce-ligne">
                      {c.invitations_en_attente} invitation{c.invitations_en_attente > 1 ? "s" : ""} en attente
                    </span>
                  )}
                </td>
                <td className="nombre">
                  {nombreFr(c.actifs)} / {nombreFr(c.eligibles)}
                </td>
                <td className="nombre">{nombreFr(c.jours_actifs)}</td>
                <td className="nombre">{nombreFr(c.sessions)}</td>
                <td>{dominante(c.fonction_dominante)}</td>
                <td>
                  <DernierUsage quand={c.dernier_usage} incomplet={c.historique_incomplet} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="notes-tableau">
        ¹ Utilisateurs actifs sur comptes éligibles (activés, non suspendus). ² Jours distincts au niveau du client : deux personnes actives le même jour
        comptent pour un jour. ³ « Historique incomplet » quand la collecte ne couvre pas toute la vie d’un compte.
      </p>
    </>
  );
}

/** Liste détaillée des comptes, filtrée par tous les filtres de la page (statut et fréquence compris). */
export function TableauComptes({ comptes }: { comptes: UtilisateurUsage[] }) {
  return (
    <div className="tableau-defilant">
      <table className="tableau tableau-admin" data-testid="liste-comptes">
        <thead>
          <tr>
            <th>Compte</th>
            <th>Client</th>
            <th>Statut</th>
            <th>Fréquence</th>
            <th className="nombre">Jours actifs</th>
            <th className="nombre">Sessions</th>
            <th className="nombre">Actions</th>
            <th>Usage dominant</th>
            <th>Dernier usage</th>
          </tr>
        </thead>
        <tbody>
          {comptes.map((u) => (
            <tr key={u.id} data-compte={u.identifiant}>
              <td>
                <b>{u.identifiant}</b>
                {u.email && <div className="discret">{u.email}</div>}
              </td>
              <td>{u.client}</td>
              <td>
                {libelleStatut(u.statut)}
                {u.a_accompagner && (
                  <span className="puce puce-ligne" title="Activé depuis 7 jours au moins, sans action depuis 7 jours">
                    à accompagner
                  </span>
                )}
              </td>
              <td>
                {libelleSegment(u.segment)}
                {u.recent && (
                  <span className="puce puce-ligne puce-recent" title="Compte activé depuis moins de 28 jours : fréquence sur une durée plus courte">
                    moins de 28 jours
                  </span>
                )}
              </td>
              <td className="nombre">{nombreFr(u.jours_actifs)}</td>
              <td className="nombre">{nombreFr(u.sessions)}</td>
              <td className="nombre">{nombreFr(u.actions)}</td>
              <td>{dominante(u.fonction_dominante)}</td>
              <td>
                <DernierUsage quand={u.dernier_usage} incomplet={u.historique_incomplet} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

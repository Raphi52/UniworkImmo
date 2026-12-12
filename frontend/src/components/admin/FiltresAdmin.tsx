"use client";

import {
  FILTRES,
  SANS_FILTRE,
  FONCTIONS,
  LIBELLES_TYPES,
  SEGMENTS,
  STATUTS,
  filtresActifs,
  libelleFonction,
  libelleSegment,
  libelleStatut,
  type CleFiltre,
  type EtatAdmin,
} from "@/lib/admin";
import Icone from "../Icone";

export interface Option {
  id: number;
  libelle: string;
  client_id?: number | null;
}

const TITRES: Record<CleFiltre, string> = {
  client: "Client",
  utilisateur: "Utilisateur",
  statut: "Statut",
  frequence: "Fréquence",
  action: "Type d’action",
};

/**
 * Filtres client, utilisateur, statut, fréquence et type d'action (ceux de `cles`), puis les filtres actifs en puces
 * (chacune retirable) et « Tout effacer ». Valeurs dans l'URL (useEtatAdmin).
 */
export default function FiltresAdmin({
  etat,
  changer,
  cles = FILTRES,
  clients,
  utilisateurs,
}: {
  etat: EtatAdmin;
  changer: (m: Partial<EtatAdmin>) => void;
  cles?: readonly CleFiltre[];
  clients: Option[];
  utilisateurs: Option[];
}) {
  // Un client choisi restreint la liste des utilisateurs aux siens.
  const comptes = etat.client === null ? utilisateurs : utilisateurs.filter((u) => u.client_id === etat.client);
  const valeur = (c: CleFiltre): string => {
    const v = etat[c];
    if (v === null) return "";
    if (c === "client") return clients.find((x) => x.id === v)?.libelle ?? `n° ${v}`;
    if (c === "utilisateur") return utilisateurs.find((x) => x.id === v)?.libelle ?? `n° ${v}`;
    if (c === "statut") return libelleStatut(etat.statut!);
    if (c === "frequence") return libelleSegment(etat.frequence);
    return libelleFonction(String(v));
  };
  const actifs = filtresActifs(etat, cles);
  return (
    <div className="filtres-admin">
      <div className="champs-filtres" role="group" aria-label="Filtres">
        {cles.includes("client") && (
          <label className="champ">
            <span>{TITRES.client}</span>
            <select
              className="saisie"
              value={etat.client ?? ""}
              onChange={(e) => {
                const client = e.target.value ? Number(e.target.value) : null;
                const garde = client === null || utilisateurs.find((u) => u.id === etat.utilisateur)?.client_id === client;
                changer({ client, utilisateur: garde ? etat.utilisateur : null });
              }}
            >
              <option value="">Tous</option>
              {clients.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.libelle}
                </option>
              ))}
            </select>
          </label>
        )}
        {cles.includes("utilisateur") && (
          <label className="champ">
            <span>{TITRES.utilisateur}</span>
            <select className="saisie" value={etat.utilisateur ?? ""} onChange={(e) => changer({ utilisateur: e.target.value ? Number(e.target.value) : null })}>
              <option value="">Tous</option>
              {comptes.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.libelle}
                </option>
              ))}
            </select>
          </label>
        )}
        {cles.includes("statut") && (
          <label className="champ">
            <span>{TITRES.statut}</span>
            <select className="saisie" value={etat.statut ?? ""} onChange={(e) => changer({ statut: (e.target.value || null) as EtatAdmin["statut"] })}>
              <option value="">Tous</option>
              {STATUTS.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.libelle}
                </option>
              ))}
            </select>
          </label>
        )}
        {cles.includes("frequence") && (
          <label className="champ">
            <span>{TITRES.frequence}</span>
            <select className="saisie" value={etat.frequence ?? ""} onChange={(e) => changer({ frequence: (e.target.value || null) as EtatAdmin["frequence"] })}>
              <option value="">Toutes</option>
              {SEGMENTS.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.libelle} ({s.jours})
                </option>
              ))}
            </select>
          </label>
        )}
        {cles.includes("action") && (
          <label className="champ">
            <span>{TITRES.action}</span>
            <select className="saisie" value={etat.action ?? ""} onChange={(e) => changer({ action: (e.target.value || null) as EtatAdmin["action"] })}>
              <option value="">Toutes</option>
              {FONCTIONS.map((f) =>
                f.types.length > 1 ? (
                  <optgroup key={f.id} label={f.libelle}>
                    <option value={f.id}>{f.libelle} (toutes)</option>
                    {f.types.map((t) => (
                      <option key={t} value={t}>
                        {LIBELLES_TYPES[t]}
                      </option>
                    ))}
                  </optgroup>
                ) : (
                  <option key={f.id} value={f.id}>
                    {f.libelle}
                  </option>
                ),
              )}
            </select>
          </label>
        )}
      </div>
      {actifs.length > 0 && (
        <div className="puces-filtres" aria-label="Filtres actifs" role="group">
          {actifs.map((c) => (
            <span key={c} className="puce-filtre">
              {TITRES[c]} : <b>{valeur(c)}</b>
              <button
                type="button"
                aria-label={`Retirer le filtre ${TITRES[c]}`}
                onClick={() => changer({ [c]: null })}
              >
                <Icone nom="effacer" />
              </button>
            </span>
          ))}
          <button type="button" className="bouton bouton-discret bouton-petit" onClick={() => changer(SANS_FILTRE)}>
            Tout effacer
          </button>
        </div>
      )}
    </div>
  );
}

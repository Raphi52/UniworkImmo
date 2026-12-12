"use client";

import { Fragment } from "react";
import {
  etatDonnees,
  filtresActifs,
  SANS_FILTRE,
  heureParis,
  LIBELLES_TYPES,
  libelleFonction,
  nombreFr,
  pourcent,
  requete,
  sensEvolution,
  texteEvolution,
  useEtatAdmin,
  useLecture,
  type FonctionsUsage,
} from "@/lib/admin";
import { Erreur } from "../Etats";
import { AlerteCouverture, BlocGraphique, CadreDonnees, Chargement, EtatSansDonnees } from "./Blocs";
import FiltresAdmin from "./FiltresAdmin";
import { HistogrammeFonctions, TableauFonctions } from "./HistogrammeFonctions";
import SelecteurPeriode from "./SelecteurPeriode";
import { Lecture, useOptions } from "./VueEnsemble";

// Les lectures par fonction n'admettent que ces filtres : statut et fréquence restent dans l'URL pour le retour.
const CLES = ["client", "utilisateur", "action"] as const;

/**
 * /admin/usages — usage par fonction : volume, part, utilisateurs distincts, dernière utilisation, évolution, avec le
 * détail par événement (fiches PDF et exports de listes séparés) ; taux de recherches vides.
 */
export default function Usages() {
  const { etat, changer } = useEtatAdmin();
  const options = useOptions();
  const filtre = filtresActifs(etat, CLES).length > 0;
  // Histogramme : toutes les fonctions ; tableau : la fonction ou l'événement choisi seulement.
  const tout = useLecture<FonctionsUsage>(`/admin/usage/features${requete(etat, ["periode", "client", "utilisateur"])}`);
  const choisi = useLecture<FonctionsUsage>(etat.action ? `/admin/usage/features${requete(etat, ["periode", "client", "utilisateur", "action"])}` : null);
  const effacer = () => changer(SANS_FILTRE);

  const f = tout.donnees;
  if (!f) return tout.erreur ? <Erreur titre="Usages indisponibles" message={tout.erreur} reessayer={tout.reessayer} /> : <Chargement quoi="Calcul des usages…" />;
  const detail = etat.action ? choisi.donnees : f;
  const etatPeriode = etatDonnees(f.cadre, f.total_actions === 0, filtresActifs(etat, ["client", "utilisateur"]).length > 0);
  return (
    <div className="admin" data-chargement={tout.chargement || choisi.chargement ? "oui" : "non"}>
      <div className="tete-admin">
        <div>
          <h1>Usages par fonction</h1>
          <CadreDonnees cadre={f.cadre} />
        </div>
        <SelecteurPeriode etat={etat} changer={changer} />
      </div>
      <FiltresAdmin etat={etat} changer={changer} cles={CLES} clients={options.clients} utilisateurs={options.utilisateurs} />
      <AlerteCouverture cadre={f.cadre} />
      {etatPeriode !== "ok" ? (
        <EtatSansDonnees etat={etatPeriode} cadre={f.cadre} effacer={effacer} />
      ) : (
        <>
          <dl className="resume-usages" data-testid="resume-usages">
            <div>
              <dt>Actions métier</dt>
              <dd>{nombreFr(f.total_actions)}</dd>
            </div>
            <div>
              <dt>Usage dominant</dt>
              <dd>{f.dominante.map(libelleFonction).join(" et ") || "Aucun"}</dd>
            </div>
            <div>
              <dt>Taux de recherches vides</dt>
              <dd>{pourcent(f.recherches.taux_vides)}</dd>
              <dd className="discret">
                {nombreFr(f.recherches.vides)} sans résultat sur {nombreFr(f.recherches.executees)} recherche{f.recherches.executees > 1 ? "s" : ""}
              </dd>
            </div>
            <div>
              <dt>Connexions réussies</dt>
              <dd>{nombreFr(f.connexions)}</dd>
              <dd className="discret">comptées à part : une connexion n’est pas un usage</dd>
            </div>
          </dl>
          <BlocGraphique
            titre="Actions par fonction"
            testId="bloc-fonctions"
            note="Un clic sur une barre limite le tableau à cette fonction."
            graphique={<HistogrammeFonctions fonctions={f.fonctions} action={etat.action} choisir={(action) => changer({ action })} />}
            tableau={<TableauFonctions fonctions={f.fonctions} />}
          />
          <section className="bloc-admin" aria-labelledby="titre-detail">
            <div className="tete-bloc">
              <h2 id="titre-detail">Détail par fonction et par événement</h2>
            </div>
            {!detail ? (
              <Lecture erreur={choisi.erreur} reessayer={choisi.reessayer} />
            ) : detail.actions_filtrees === 0 ? (
              <EtatSansDonnees etat={filtre ? "filtres" : "vide"} cadre={f.cadre} effacer={effacer} />
            ) : (
              <TableauUsages usage={detail} />
            )}
          </section>
        </>
      )}
    </div>
  );
}

/** Une ligne par fonction, puis une ligne par événement quand la fonction en compte plusieurs (PDF et listes séparés). */
function TableauUsages({ usage }: { usage: FonctionsUsage }) {
  return (
    <div className="tableau-defilant">
      <table className="tableau tableau-admin" data-testid="tableau-usages">
        <thead>
          <tr>
            <th>Fonction</th>
            <th className="nombre">Volume</th>
            <th className="nombre">Part</th>
            <th className="nombre">Utilisateurs distincts</th>
            <th>Dernière utilisation</th>
            <th>Évolution</th>
          </tr>
        </thead>
        <tbody>
          {usage.fonctions.map((f) => (
            <Fragment key={f.fonction}>
              <tr data-fonction={f.fonction}>
                <td>
                  <b>{f.libelle}</b>
                </td>
                <td className="nombre">{nombreFr(f.volume)}</td>
                <td className="nombre">{pourcent(f.part)}</td>
                <td className="nombre">{nombreFr(f.utilisateurs)}</td>
                <td>{heureParis(f.derniere_utilisation)}</td>
                <td>
                  <span className="evolution" data-sens={sensEvolution(f.evolution)}>
                    {texteEvolution(f.evolution)}
                  </span>
                </td>
              </tr>
              {(f.types.length > 1 || f.fonction === "exports") &&
                f.types.map((t) => (
                  <tr key={t.type} className="ligne-type" data-type={t.type}>
                    <td>{LIBELLES_TYPES[t.type]}</td>
                    <td className="nombre">{nombreFr(t.volume)}</td>
                    <td className="nombre">{usage.total_actions ? pourcent(t.volume / usage.total_actions) : "—"}</td>
                    <td className="nombre">{nombreFr(t.utilisateurs)}</td>
                    <td className="discret" colSpan={2}>
                      détail de « {f.libelle} »
                    </td>
                  </tr>
                ))}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}

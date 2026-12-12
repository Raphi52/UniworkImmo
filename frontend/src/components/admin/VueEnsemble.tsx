"use client";

import { useMemo, useState } from "react";
import {
  etatDonnees,
  filtresActifs,
  SANS_FILTRE,
  nombreFr,
  PORTEE_AGREGATS,
  PORTEE_COMPTES,
  requete,
  useEtatAdmin,
  useLecture,
  type ClientUsage,
  type FonctionsUsage,
  type Page,
  type ResumeUsage,
  type SerieUsage,
  type UtilisateurUsage,
} from "@/lib/admin";
import { Erreur } from "../Etats";
import { AlerteCouverture, BlocGraphique, CadreDonnees, Chargement, EtatSansDonnees } from "./Blocs";
import { CourbeActifs, TableauActifs } from "./CourbeActifs";
import FiltresAdmin, { type Option } from "./FiltresAdmin";
import { HistogrammeFonctions, TableauFonctions } from "./HistogrammeFonctions";
import Indicateurs from "./Indicateurs";
import Segments from "./Segments";
import SelecteurPeriode from "./SelecteurPeriode";
import { TableauClients, TableauComptes } from "./Tableaux";

const TAILLE = 50;

/** Listes des filtres client et utilisateur : toutes les organisations et tous les comptes (hors comptes de test). */
export function useOptions(): { clients: Option[]; utilisateurs: Option[] } {
  const c = useLecture<Page<ClientUsage>>("/admin/clients?taille=200");
  const u = useLecture<Page<UtilisateurUsage>>("/admin/users?taille=200");
  return useMemo(
    () => ({
      clients: (c.donnees?.elements ?? []).map((x) => ({ id: x.id, libelle: x.libelle })),
      utilisateurs: (u.donnees?.elements ?? []).map((x) => ({ id: x.id, libelle: x.identifiant, client_id: x.client_id })),
    }),
    [c.donnees, u.donnees],
  );
}

/**
 * /admin — vue d'ensemble des usages (cahier des charges, pages 2 et 3) : période, filtres, quatre indicateurs,
 * fenêtres d'actifs, courbe, histogramme des fonctions, segments, tableau des clients et liste des comptes.
 */
export default function VueEnsemble() {
  const { etat, changer } = useEtatAdmin();
  const options = useOptions();
  const filtre = filtresActifs(etat).length > 0;
  const filtreAgregats = filtresActifs(etat, ["client", "utilisateur", "action"]).length > 0;
  const q = requete(etat, PORTEE_AGREGATS);
  const resume = useLecture<ResumeUsage>(`/admin/usage/summary${q}`);
  const serie = useLecture<SerieUsage>(`/admin/usage/series${q}`);
  // L'histogramme montre toujours toutes les fonctions : la fonction choisie y est enfoncée, pas seule.
  const fonctions = useLecture<FonctionsUsage>(`/admin/usage/features${requete(etat, ["periode", "client", "utilisateur"])}`);
  const clients = useLecture<Page<ClientUsage>>(`/admin/clients${requete(etat, PORTEE_AGREGATS, { taille: 200 })}`);
  const [page, setPage] = useState({ cle: "", numero: 1 });
  const cleComptes = requete(etat, PORTEE_COMPTES);
  const numero = page.cle === cleComptes ? page.numero : 1; // nouveau filtre : retour à la première page
  const comptes = useLecture<Page<UtilisateurUsage>>(`/admin/users${requete(etat, PORTEE_COMPTES, { taille: TAILLE, page: numero })}`);
  const effacer = () => changer(SANS_FILTRE);

  const r = resume.donnees;
  if (!r) {
    return resume.erreur ? <Erreur titre="Tableau de bord indisponible" message={resume.erreur} reessayer={resume.reessayer} /> : <Chargement quoi="Calcul des indicateurs…" />;
  }
  const etatPeriode = etatDonnees(r.cadre, (r.actions.valeur ?? 0) === 0, filtreAgregats);
  const occupe = resume.chargement || serie.chargement || fonctions.chargement || clients.chargement || comptes.chargement;
  return (
    <div className="admin" data-chargement={occupe ? "oui" : "non"}>
      <div className="tete-admin">
        <div>
          <h1>Vue d’ensemble des usages</h1>
          <CadreDonnees cadre={r.cadre} />
        </div>
        <SelecteurPeriode etat={etat} changer={changer} />
      </div>
      <FiltresAdmin etat={etat} changer={changer} clients={options.clients} utilisateurs={options.utilisateurs} />
      {resume.erreur && <Erreur titre="Indicateurs non mis à jour" message={resume.erreur} reessayer={resume.reessayer} />}
      <AlerteCouverture cadre={r.cadre} />
      {etatPeriode === "collecte" ? (
        <EtatSansDonnees etat="collecte" cadre={r.cadre} />
      ) : (
        <>
          <Indicateurs resume={r} />
          <div className="grille-admin">
            <BlocGraphique
              titre="Utilisateurs actifs par jour"
              testId="bloc-courbe"
              graphique={
                etatPeriode !== "ok" ? (
                  <EtatSansDonnees etat={etatPeriode} cadre={r.cadre} effacer={effacer} />
                ) : serie.donnees ? (
                  <CourbeActifs points={serie.donnees.points} />
                ) : (
                  <Lecture erreur={serie.erreur} reessayer={serie.reessayer} />
                )
              }
              tableau={serie.donnees ? <TableauActifs points={serie.donnees.points} /> : <Lecture erreur={serie.erreur} reessayer={serie.reessayer} />}
            />
            <BlocGraphique
              titre="Fonctions utilisées"
              testId="bloc-fonctions"
              note="Actions et utilisateurs distincts par fonction. Un clic sur une barre filtre la page."
              graphique={
                fonctions.donnees ? (
                  fonctions.donnees.total_actions === 0 ? (
                    <EtatSansDonnees etat={filtresActifs(etat, ["client", "utilisateur"]).length ? "filtres" : "vide"} cadre={r.cadre} effacer={effacer} />
                  ) : (
                    <HistogrammeFonctions fonctions={fonctions.donnees.fonctions} action={etat.action} choisir={(action) => changer({ action })} />
                  )
                ) : (
                  <Lecture erreur={fonctions.erreur} reessayer={fonctions.reessayer} />
                )
              }
              tableau={fonctions.donnees ? <TableauFonctions fonctions={fonctions.donnees.fonctions} /> : <Lecture erreur={fonctions.erreur} reessayer={fonctions.reessayer} />}
            />
          </div>
          <Segments resume={r} etat={etat} changer={changer} />
          <section className="bloc-admin" aria-labelledby="titre-clients">
            <div className="tete-bloc">
              <h2 id="titre-clients">Clients</h2>
              {clients.donnees && <span className="discret">{nombreFr(clients.donnees.total)}</span>}
            </div>
            {!clients.donnees ? (
              <Lecture erreur={clients.erreur} reessayer={clients.reessayer} />
            ) : clients.donnees.elements.length === 0 ? (
              filtreAgregats ? (
                <EtatSansDonnees etat="filtres" cadre={r.cadre} effacer={effacer} />
              ) : (
                <div className="etat" role="status">
                  <h2>Aucun client</h2>
                  <p>Aucune organisation cliente n’est encore enregistrée.</p>
                </div>
              )
            ) : (
              <TableauClients clients={clients.donnees.elements} />
            )}
          </section>
          <section className="bloc-admin" aria-labelledby="titre-comptes">
            <div className="tete-bloc">
              <h2 id="titre-comptes">Comptes</h2>
              {comptes.donnees && (
                <span className="discret" data-testid="total-comptes">
                  {nombreFr(comptes.donnees.total)} compte{comptes.donnees.total > 1 ? "s" : ""}
                  {filtre ? " pour ces filtres" : ""}
                </span>
              )}
            </div>
            {!comptes.donnees ? (
              <Lecture erreur={comptes.erreur} reessayer={comptes.reessayer} />
            ) : comptes.donnees.total === 0 ? (
              filtre ? (
                <EtatSansDonnees etat="filtres" cadre={r.cadre} effacer={effacer} />
              ) : (
                <div className="etat" role="status">
                  <h2>Aucun compte</h2>
                  <p>Aucun compte utilisateur client n’est encore créé.</p>
                </div>
              )
            ) : (
              <>
                <TableauComptes comptes={comptes.donnees.elements} />
                {comptes.donnees.total > TAILLE && (
                  <div className="pagination">
                    <button type="button" className="bouton" disabled={numero <= 1} onClick={() => setPage({ cle: cleComptes, numero: numero - 1 })}>
                      Précédents
                    </button>
                    <span className="discret">
                      {(numero - 1) * TAILLE + 1}–{Math.min(numero * TAILLE, comptes.donnees.total)} sur {nombreFr(comptes.donnees.total)}
                    </span>
                    <button type="button" className="bouton" disabled={numero * TAILLE >= comptes.donnees.total} onClick={() => setPage({ cle: cleComptes, numero: numero + 1 })}>
                      Suivants
                    </button>
                  </div>
                )}
              </>
            )}
          </section>
        </>
      )}
    </div>
  );
}

/** Bloc en attente de sa lecture : chargement, ou l'erreur avec « Réessayer ». */
export function Lecture({ erreur, reessayer }: { erreur: string | null; reessayer: () => void }) {
  return erreur ? <Erreur titre="Lecture impossible" message={erreur} reessayer={reessayer} /> : <Chargement />;
}

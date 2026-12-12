"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";
import { lireJson, nouvelleAction, type Geste, type OrigineFiche } from "@/lib/api";
import { depuisApi, filtresVides, nbFiltresActifs, versApi, type EtatFiltres } from "@/lib/filtres";
import { date, nombre } from "@/lib/format";
import { POIDS_DEFAUT, memesPoids } from "@/lib/poids";
import type { Commune, Ligne, Poids, Point, ReponsePoints, ReponseRecherche, Suivi, SuiviCarte, Visite } from "@/lib/types";
import { EchelleNote, useEchelleDuResultat } from "./BadgeNote";
import BarreFiltres from "./BarreFiltres";
import type { Centrage } from "./Carte";
import EnTete, { useSession } from "./EnTete";
import { Erreur, SqueletteListe, Vide } from "./Etats";
import Fiche from "./Fiche";
import Icone from "./Icone";
import ListeResultats from "./ListeResultats";
import MenuExport from "./MenuExport";
import MenuRecherches, { causes, libelleNouveaux } from "./MenuRecherches";

// MapLibre a besoin du navigateur (WebGL) : chargé côté client seulement.
const Carte = dynamic(() => import("./Carte"), { ssr: false });

const TAILLE = 50;
const COMMUNE_DEPART = "37261"; // Tours, commune pilote (dossier, page 2)
const AUCUNE = new Set<string>();

function useDiffere<T>(valeur: T, delai: number): T {
  const [v, setV] = useState(valeur);
  useEffect(() => {
    const t = setTimeout(() => setV(valeur), delai);
    return () => clearTimeout(t);
  }, [valeur, delai]);
  return v;
}

function emprise(communes: Commune[], codes: string[]): [number, number, number, number] | null {
  const choisies = communes.filter((c) => c.emprise && c.parcelles > 0 && (!codes.length || codes.includes(c.code_insee)));
  if (!choisies.length) return null;
  return choisies.reduce<[number, number, number, number]>(
    (b, c) => [Math.min(b[0], c.emprise![0]), Math.min(b[1], c.emprise![1]), Math.max(b[2], c.emprise![2]), Math.max(b[3], c.emprise![3])],
    [180, 90, -180, -90],
  );
}

function poidsDeLaReponse(r: ReponseRecherche): Poids {
  const p = r.poids.ponderations;
  return { surface_utile: p.surface_utile, absence_bati: p.absence_bati, risques: p.risques, forme: p.forme, marche: p.marche, penalite_inconnu: r.poids.penalite_inconnu };
}

/** Recherche enregistrée ouverte : ses parcelles nouvelles depuis la visite précédente restent signalées. */
interface RechercheOuverte {
  nom: string;
  nouveaux: Set<string>;
  precedente: string;
  causes: string | null;
}

function avecSuivi(r: ReponseRecherche, id: string, s: Suivi | null): ReponseRecherche {
  const suivis = { ...r.suivis };
  if (s) suivis[id] = s;
  else delete suivis[id];
  return { ...r, suivis };
}

/** Une réponse porte la clé de la requête qui l'a produite : « en cours » = la clé courante n'a pas encore de réponse. */
interface Issue<T> {
  cle: string;
  valeur?: T;
  erreur?: string;
}

export default function Explorateur() {
  const moi = useSession();
  const [communes, setCommunes] = useState<Commune[] | null>(null);
  const [erreurCommunes, setErreurCommunes] = useState<string | null>(null);
  const [etat, setEtat] = useState<EtatFiltres | null>(null);
  const [poids, setPoids] = useState<Poids>(POIDS_DEFAUT);
  const [poidsDefaut, setPoidsDefaut] = useState<Poids>(POIDS_DEFAUT);
  const [essai, setEssai] = useState(0);
  const [recherche, setRecherche] = useState<Issue<ReponseRecherche> | null>(null);
  const [derniere, setDerniere] = useState<ReponseRecherche | null>(null);
  const [lesPoints, setLesPoints] = useState<Issue<Point[]> | null>(null);
  const [pageDemandee, setPageDemandee] = useState({ cle: "", page: 1 });
  const [cocheesDemandees, setCocheesDemandees] = useState({ cle: "", ids: AUCUNE });
  const [activeId, setActiveId] = useState<string | null>(null);
  const [ligneSurvolee, setLigneSurvolee] = useState<string | null>(null); // mise en évidence sur la carte
  const [parcelleSurvolee, setParcelleSurvolee] = useState<string | null>(null); // souris sur la carte : ligne mise en évidence
  const [fiche, setFiche] = useState<(Geste & { id: string }) | null>(null); // fiche ouverte et geste qui l'a ouverte
  // Dernière validation volontaire de filtres : son identifiant suit la requête qu'elle produit (clé des filtres), page 1.
  // Page suivante, poids déplacés (reclassement), relance et recherche enregistrée rouverte n'en portent pas.
  const [gesteRecherche, setGesteRecherche] = useState<{ cle: string; action: string } | null>(null);
  const [centrage, setCentrage] = useState<Centrage | null>(null);
  const [suivis, setSuivis] = useState<SuiviCarte[]>([]);
  const [versionSuivi, setVersionSuivi] = useState(0);
  const [ouverte, setOuverte] = useState<RechercheOuverte | null>(null);
  const [vue, setVue] = useState<"liste" | "carte">("liste"); // téléphone : un seul panneau à la fois

  // Parcelles suivies (signes sur la carte) ; relues à chaque changement de suivi.
  useEffect(() => {
    const ctrl = new AbortController();
    lireJson<SuiviCarte[]>("/suivi", { signal: ctrl.signal }).then(setSuivis, () => undefined);
    return () => ctrl.abort();
  }, [versionSuivi]);

  // Communes autorisées, puis filtres de départ : Tours si elle est importée, sinon la première importée.
  useEffect(() => {
    lireJson<Commune[]>("/communes")
      .then((cs) => {
        setErreurCommunes(null);
        setCommunes(cs);
        const importees = cs.filter((c) => c.parcelles > 0);
        const depart = importees.find((c) => c.code_insee === COMMUNE_DEPART) ?? importees[0];
        setEtat((e) => e ?? filtresVides(depart ? [depart.code_insee] : []));
      })
      .catch((e) => setErreurCommunes((e as Error).message));
  }, [essai]);

  const poidsActifs = memesPoids(poids, poidsDefaut) ? null : poids;
  const corps = useMemo(() => (etat ? versApi(etat, poidsActifs) : null), [etat, poidsActifs]);
  const cleSaisie = useMemo(() => (corps ? JSON.stringify(corps) : ""), [corps]);
  // Les curseurs de poids bougent en continu : une requête 250 ms après le dernier mouvement.
  const cleCorps = useDiffere(cleSaisie, 250);

  // Page et coches valent pour UNE requête : d'autres filtres ou d'autres poids repartent de la page 1, sans coche.
  const page = pageDemandee.cle === cleCorps ? pageDemandee.page : 1;
  const allerPage = useCallback((p: number) => setPageDemandee({ cle: cleCorps, page: p }), [cleCorps]);
  const cochees = cocheesDemandees.cle === cleCorps ? cocheesDemandees.ids : AUCUNE;

  const cleRecherche = cleCorps ? `${cleCorps}|${page}|${essai}` : "";
  useEffect(() => {
    if (!cleRecherche) return;
    const ctrl = new AbortController();
    const filtres = JSON.parse(cleCorps);
    const action = page === 1 && gesteRecherche?.cle === cleCorps ? gesteRecherche.action : undefined;
    lireJson<ReponseRecherche>("/parcelles/search", { method: "POST", json: { ...filtres, page, taille: TAILLE }, signal: ctrl.signal, action })
      .then((r) => {
        setRecherche({ cle: cleRecherche, valeur: r });
        setDerniere(r);
        if (!filtres.poids) {
          const defaut = poidsDeLaReponse(r);
          setPoidsDefaut((d) => (memesPoids(d, defaut) ? d : defaut));
        }
      })
      .catch((e) => {
        if ((e as Error).name !== "AbortError") setRecherche({ cle: cleRecherche, erreur: (e as Error).message });
      });
    return () => ctrl.abort();
    // cleRecherche contient cleCorps, page et essai
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cleRecherche]);

  const clePoints = cleCorps ? `${cleCorps}|${essai}` : "";
  useEffect(() => {
    if (!clePoints) return;
    const ctrl = new AbortController();
    lireJson<ReponsePoints>("/parcelles/points", { method: "POST", json: JSON.parse(cleCorps), signal: ctrl.signal })
      .then((r) => setLesPoints({ cle: clePoints, valeur: r.points }))
      .catch((e) => {
        if ((e as Error).name !== "AbortError") setLesPoints({ cle: clePoints, erreur: (e as Error).message });
      });
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clePoints]);

  // En cours aussi pendant le délai de saisie : l'écran ne montre jamais un résultat périmé comme à jour.
  const saisieEnAttente = cleSaisie !== cleCorps;
  const chargement = saisieEnAttente || recherche?.cle !== cleRecherche;
  const erreur = !chargement ? (recherche?.erreur ?? null) : null;
  const reponse = !chargement && recherche?.valeur ? recherche.valeur : derniere;
  const points = lesPoints?.valeur ?? null;
  const chargementPoints = saisieEnAttente || lesPoints?.cle !== clePoints;
  const rangs = useMemo(() => new Map((points ?? []).map((p, i) => [p[0], i])), [points]);
  // Une seule échelle de couleur pour la carte (tuiles et points), la liste et la fiche : celle de tout le résultat.
  const { echelle, choisir: choisirEchelle } = useEchelleDuResultat(points);

  // Un geste d'ouverture par parcelle : la fiche déjà ouverte garde le sien (rien de plus n'est compté).
  const ouvrirFiche = useCallback((id: string, origine: OrigineFiche) => {
    setFiche((f) => (f?.id === id ? f : { id, action: nouvelleAction(), origine }));
  }, []);

  const choisirLigne = useCallback(
    (l: Ligne) => {
      setActiveId(l.id);
      ouvrirFiche(l.id, "liste");
      setCentrage({ lon: l.lon, lat: l.lat, cle: Date.now() });
    },
    [ouvrirFiche],
  );

  // Clic sur la carte : la liste va à la page de la parcelle (son rang dans le résultat) et la fiche s'ouvre.
  const cliquerCarte = useCallback(
    (id: string, origine: OrigineFiche) => {
      setActiveId(id);
      ouvrirFiche(id, origine);
      const rang = rangs.get(id);
      if (rang != null) allerPage(Math.floor(rang / TAILLE) + 1);
    },
    [rangs, allerPage, ouvrirFiche],
  );

  const cocher = useCallback(
    (id: string) => {
      const n = new Set(cochees);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      setCocheesDemandees({ cle: cleCorps, ids: n });
    },
    [cochees, cleCorps],
  );

  const fermerFiche = useCallback(() => setFiche(null), []);

  // Filtres changés à la main : la recherche enregistrée ouverte ne décrit plus l'écran. Validation volontaire : un geste.
  const appliquerFiltres = useCallback(
    (e: EtatFiltres) => {
      setEtat(e);
      setOuverte(null);
      setGesteRecherche({ cle: JSON.stringify(versApi(e, poidsActifs)), action: nouvelleAction() });
    },
    [poidsActifs],
  );
  const changerPoids = useCallback((p: Poids) => {
    setPoids(p);
    setOuverte(null);
  }, []);

  const ouvrirRecherche = useCallback(
    (v: Visite) => {
      const { etat: e, poids: p } = depuisApi(v.recherche.filtres);
      setEtat(e);
      setPoids(p ?? poidsDefaut);
      setFiche(null);
      setVue("liste");
      setOuverte({ nom: v.recherche.nom, nouveaux: new Set(v.nouveaux_ids), precedente: v.recherche.derniere_visite, causes: causes(v.recherche) });
    },
    [poidsDefaut],
  );

  const suiviChange = useCallback(
    (id: string, s: Suivi | null) => {
      setRecherche((r) => (r?.valeur ? { ...r, valeur: avecSuivi(r.valeur, id, s) } : r));
      setDerniere((r) => (r ? avecSuivi(r, id, s) : r));
      if (etat?.suivi.length) setEssai((x) => x + 1); // filtre de suivi actif : la parcelle peut entrer ou sortir
      setVersionSuivi((x) => x + 1);
    },
    [etat],
  );
  // Filtre de suivi actif : la carte ne montre que les signes des statuts retenus.
  const suivisCarte = useMemo(() => {
    const statuts = (etat?.suivi ?? []).filter((x) => x !== "aucun");
    if (!etat?.suivi.length) return suivis;
    return suivis.filter((x) => (statuts as string[]).includes(x.statut));
  }, [suivis, etat]);
  const cleCommunes = etat?.communes.join(",") ?? "";
  const empriseCarte = useMemo(() => (communes ? emprise(communes, cleCommunes ? cleCommunes.split(",") : []) : null), [communes, cleCommunes]);
  const horsResultat = activeId != null && points != null && !chargementPoints && !rangs.has(activeId);
  const inconnusSurCommunes = reponse?.couverture.some((c) => Object.values(c.criteres).includes("INCONNU")) ?? false;

  let contenuListe: React.ReactNode;
  if (erreur) contenuListe = <Erreur titre="Recherche impossible" message={erreur} reessayer={() => setEssai((x) => x + 1)} />;
  else if (!reponse) contenuListe = <SqueletteListe />;
  else if (reponse.total === 0 && !chargement)
    contenuListe = (
      <Vide
        titre="Aucune parcelle ne correspond"
        message={
          etat?.mode === "strict" && inconnusSurCommunes
            ? "Des données sont INCONNUES sur ces communes : le mode strict écarte ces parcelles. Élargissez les filtres ou passez en mode exploration."
            : `Aucune parcelle ne remplit ${etat && nbFiltresActifs(etat) > 1 ? `les ${nbFiltresActifs(etat)} filtres actifs` : "ce filtre"}. Élargissez la recherche.`
        }
        action={
          etat && (
            <div style={{ display: "flex", gap: 8, justifyContent: "center" }}>
              {etat.mode === "strict" && inconnusSurCommunes && (
                <button type="button" className="bouton" onClick={() => appliquerFiltres({ ...etat, mode: "exploration" })}>
                  Passer en exploration
                </button>
              )}
              <button type="button" className="bouton" onClick={() => appliquerFiltres(filtresVides(etat.communes))}>
                Effacer les filtres
              </button>
            </div>
          )
        }
      />
    );
  else
    contenuListe = (
      <div style={{ display: "contents", opacity: chargement ? 0.5 : 1 }} aria-busy={chargement}>
        <ListeResultats
          reponse={reponse}
          activeId={activeId}
          cochees={cochees}
          choisir={choisirLigne}
          cocher={cocher}
          page={reponse.page}
          allerPage={allerPage}
          nouveaux={ouverte?.nouveaux}
          survoler={setLigneSurvolee}
          survolee={parcelleSurvolee}
        />
      </div>
    );

  const ecran = (
    <div className="ecran">
      <EnTete moi={moi}>
        {etat && communes ? (
          <BarreFiltres etat={etat} appliquer={appliquerFiltres} communes={communes} poids={poids} poidsDefaut={poidsDefaut} changerPoids={changerPoids} />
        ) : (
          <div style={{ flex: 1 }} />
        )}
      </EnTete>
      <div className="bascule-vue segment" role="group" aria-label="Affichage">
        <button type="button" aria-pressed={vue === "liste"} onClick={() => setVue("liste")}>
          Liste{reponse && !chargement ? ` · ${nombre(reponse.total)}` : ""}
        </button>
        <button type="button" aria-pressed={vue === "carte"} onClick={() => setVue("carte")}>
          Carte
        </button>
      </div>
      <div className="corps" data-vue={vue}>
        <section className="panneau-liste" aria-label="Résultat" data-chargement={chargement ? "oui" : "non"}>
          {erreurCommunes ? (
            <Erreur titre="Communes indisponibles" message={erreurCommunes} reessayer={() => setEssai((x) => x + 1)} />
          ) : (
            <>
              <div className="entete-liste">
                <div className="total">
                  <span data-testid="total">
                    {erreur ? (
                      <span className="discret">Résultat indisponible</span>
                    ) : reponse && !chargement ? (
                      <>
                        <strong>{nombre(reponse.total)}</strong> parcelle{reponse.total > 1 ? "s" : ""}
                      </>
                    ) : (
                      <span className="discret">Recherche en cours…</span>
                    )}
                  </span>
                  <span className="tri" title={reponse?.tri}>
                    classées par note
                    <Icone nom="tri" />
                  </span>
                </div>
                <div className="actions-liste">
                  <MenuRecherches filtres={corps} ouvrir={ouvrirRecherche} actualiser={versionSuivi} />
                  {corps && reponse && !chargement && !erreur && <MenuExport filtres={corps} total={reponse.total} selection={[...cochees]} />}
                  {cochees.size > 0 && (
                    <button type="button" className="bouton bouton-discret" onClick={() => setCocheesDemandees({ cle: cleCorps, ids: AUCUNE })}>
                      Décocher ({cochees.size})
                    </button>
                  )}
                </div>
                {reponse?.avertissements.map((a) => (
                  <p key={a} className="avertissement">
                    {a}
                  </p>
                ))}
                {ouverte && (
                  <p className="avertissement bandeau-recherche" data-testid="recherche-ouverte">
                    <b>« {ouverte.nom} »</b> :{" "}
                    {ouverte.nouveaux.size > 0
                      ? `${libelleNouveaux(ouverte.nouveaux.size)} parcelle${ouverte.nouveaux.size > 1 ? "s" : ""} depuis votre visite du ${date(ouverte.precedente, true)}, signalée${ouverte.nouveaux.size > 1 ? "s" : ""} « nouveau »${ouverte.causes ? ` (${ouverte.causes})` : ""}.`
                      : `rien de nouveau depuis votre visite du ${date(ouverte.precedente, true)}.`}
                  </p>
                )}
                {horsResultat && <p className="avertissement">La parcelle ouverte depuis la carte est hors du résultat filtré.</p>}
                {lesPoints?.erreur && !chargementPoints && <p className="avertissement">Carte du résultat indisponible : {lesPoints.erreur}</p>}
              </div>
              {contenuListe}
            </>
          )}
        </section>
        <div className="zone-carte">
          <Carte
            points={points}
            echelle={echelle}
            choisirEchelle={choisirEchelle}
            selection={activeId}
            emprise={empriseCarte}
            centrage={centrage}
            chargement={chargementPoints && cleCorps !== ""}
            surClic={cliquerCarte}
            survolListe={ligneSurvolee}
            surSurvol={setParcelleSurvolee}
            suivis={suivisCarte}
            communes={communes}
          />
          {fiche && <Fiche id={fiche.id} ouverture={fiche} poids={poidsActifs} fermer={fermerFiche} suiviChange={suiviChange} />}
        </div>
      </div>
    </div>
  );
  return <EchelleNote.Provider value={echelle}>{ecran}</EchelleNote.Provider>;
}

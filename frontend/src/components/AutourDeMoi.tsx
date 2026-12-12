"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";
import { lireJson, nouvelleAction, type Geste, type OrigineFiche } from "@/lib/api";
import { m2, nombre, reference } from "@/lib/format";
import type { Commune, Filtres, LigneProche, Point, RechercheEnregistree, ReponseProches, Suivi, SuiviCarte } from "@/lib/types";
import BadgeNote, { EchelleNote, useEchelleDuResultat } from "./BadgeNote";
import type { Centrage } from "./Carte";
import EnTete, { useSession } from "./EnTete";
import { Erreur, Inconnu, SqueletteListe, Vide } from "./Etats";
import Fiche from "./Fiche";
import { ZonesCourtes } from "./ListeResultats";
import { PuceSuivi } from "./SuiviParcelle";

const Carte = dynamic(() => import("./Carte"), { ssr: false });

// API Adresse (BAN), servie par la Géoplateforme de l'IGN : publique, sans clé. L'ancienne adresse
// api-adresse.data.gouv.fr renvoie ici (en-tête « x-api-new-host », vérifié le 11/12/2026).
const GEOCODAGE = "https://data.geopf.fr/geocodage/search";
const CENTRE_SCOT: [number, number] = [0.69, 47.39]; // biais des suggestions vers l'agglomération tourangelle
const RAYONS = [100, 250, 500, 1000, 2000];

interface Origine {
  lon: number;
  lat: number;
  libelle: string;
  source: "position" | "adresse";
}

interface Suggestion {
  label: string;
  lon: number;
  lat: number;
}

function distance(d: number, source: Origine["source"]): string {
  if (d === 0) return source === "position" ? "vous y êtes" : "à l’adresse";
  return d < 1000 ? `à ${nombre(d)} m` : `à ${(d / 1000).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} km`;
}

function LigneProcheVue({ l, suivi, active, choisir, source }: { l: LigneProche; suivi?: Suivi; active: boolean; choisir: () => void; source: Origine["source"] }) {
  return (
    <li
      className="ligne ligne-proche"
      role="option"
      aria-selected={active}
      data-id={l.id}
      data-distance={l.distance_m}
      tabIndex={0}
      onClick={choisir}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          choisir();
        }
      }}
    >
      <BadgeNote note={l.note} />
      <div>
        <div className="ligne-titre">
          <span>
            {reference(l.section, l.numero, l.id)} · {l.commune}
          </span>
          <span className="distance">{distance(l.distance_m, source)}</span>
        </div>
        <div className="ligne-faits">
          {m2(l.contenance_m2)}
          <ZonesCourtes l={l} avant=" · " />
          {l.bati === "absent" && " · sans bâti"}
          {l.bati === "present" && " · bâti"}
          {l.risque_inondation === "present" && " · inondable"}
        </div>
        {(l.zonage === "inconnu" || l.bati === "inconnu" || l.risque_inondation === "inconnu") && (
          <div className="puces">
            {l.zonage === "inconnu" && <Inconnu quoi="zonage" />}
            {l.bati === "inconnu" && <Inconnu quoi="bâti" />}
            {l.risque_inondation === "inconnu" && <Inconnu quoi="risque" />}
          </div>
        )}
        {suivi && <PuceSuivi suivi={suivi} />}
      </div>
    </li>
  );
}

export default function AutourDeMoi() {
  const moi = useSession();
  const [origine, setOrigine] = useState<Origine | null>(null);
  const [localisation, setLocalisation] = useState<"inactive" | "en_cours" | "refusee">("inactive");
  const [messagePosition, setMessagePosition] = useState<string | null>(null);
  const [adresse, setAdresse] = useState("");
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [erreurAdresse, setErreurAdresse] = useState<string | null>(null);
  const [rayon, setRayon] = useState(500);
  const [recherches, setRecherches] = useState<RechercheEnregistree[]>([]);
  const [rechercheId, setRechercheId] = useState<string>("");
  const [masquerEcartees, setMasquerEcartees] = useState(true);
  const [reponse, setReponse] = useState<{ cle: string; valeur?: ReponseProches; erreur?: string } | null>(null);
  const [essai, setEssai] = useState(0);
  const [fiche, setFiche] = useState<(Geste & { id: string }) | null>(null); // fiche ouverte et geste qui l'a ouverte
  const ficheId = fiche?.id ?? null;
  const [centrage, setCentrage] = useState<Centrage | null>(null);
  const [suivis, setSuivis] = useState<SuiviCarte[]>([]);
  const [versionSuivi, setVersionSuivi] = useState(0);
  const [communes, setCommunes] = useState<Commune[] | null>(null); // nom de la commune dans l'infobulle de la carte

  useEffect(() => {
    lireJson<RechercheEnregistree[]>("/recherches").then(setRecherches, () => undefined);
    lireJson<Commune[]>("/communes").then(setCommunes, () => undefined);
  }, []);
  useEffect(() => {
    lireJson<SuiviCarte[]>("/suivi").then(setSuivis, () => undefined);
  }, [versionSuivi]);

  const localiser = useCallback(() => {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      setLocalisation("refusee");
      setMessagePosition("Ce navigateur ne donne pas sa position : saisissez une adresse.");
      return;
    }
    setLocalisation("en_cours");
    setMessagePosition("Recherche de votre position…");
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setLocalisation("inactive");
        setMessagePosition(null);
        setOrigine({
          lon: p.coords.longitude,
          lat: p.coords.latitude,
          libelle: `Votre position (précision ${nombre(Math.round(p.coords.accuracy))} m)`,
          source: "position",
        });
        setCentrage({ lon: p.coords.longitude, lat: p.coords.latitude, cle: Date.now() });
      },
      (e) => {
        setLocalisation("refusee");
        setMessagePosition(
          e.code === e.PERMISSION_DENIED
            ? "Position refusée par le navigateur (autorisation, ou page non sécurisée) : saisissez une adresse."
            : "Position indisponible pour l’instant : saisissez une adresse ou réessayez.",
        );
      },
      { enableHighAccuracy: true, timeout: 15_000, maximumAge: 30_000 },
    );
  }, []);

  // Suggestions d'adresses : 300 ms après la dernière frappe, 3 caractères au moins, sauf l'adresse déjà choisie.
  const q = adresse.trim();
  const chercherAdresse = q.length >= 3 && !(origine?.source === "adresse" && origine.libelle === q);
  useEffect(() => {
    if (!chercherAdresse) return;
    const ctrl = new AbortController();
    const t = setTimeout(() => {
      const url = `${GEOCODAGE}?q=${encodeURIComponent(q)}&limit=5&lon=${CENTRE_SCOT[0]}&lat=${CENTRE_SCOT[1]}`;
      fetch(url, { signal: ctrl.signal })
        .then((r) => {
          if (!r.ok) throw new Error(`service d’adresses : erreur ${r.status}`);
          return r.json();
        })
        .then((j: { features: { geometry: { coordinates: [number, number] }; properties: { label: string } }[] }) => {
          setErreurAdresse(null);
          setSuggestions(j.features.map((f) => ({ label: f.properties.label, lon: f.geometry.coordinates[0], lat: f.geometry.coordinates[1] })));
        })
        .catch((e) => {
          if ((e as Error).name !== "AbortError") setErreurAdresse("Service d’adresses injoignable (réseau ?). Réessayez plus tard.");
        });
    }, 300);
    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
  }, [q, chercherAdresse]);
  const suggestionsVisibles = chercherAdresse ? suggestions : [];

  const choisirAdresse = useCallback((s: Suggestion) => {
    setOrigine({ lon: s.lon, lat: s.lat, libelle: s.label, source: "adresse" });
    setCentrage({ lon: s.lon, lat: s.lat, cle: Date.now() });
    setAdresse(s.label);
    setSuggestions([]);
    setMessagePosition(null);
  }, []);

  const filtres = useMemo<Filtres | null>(() => {
    const base = recherches.find((r) => String(r.id) === rechercheId)?.filtres ?? null;
    if (!masquerEcartees) return base;
    const suivi = base?.suivi?.length ? base.suivi.filter((x) => x !== "ecartee") : (["a_voir", "visitee", "aucun"] as const);
    return { ...(base ?? { communes: [], contraintes: [], mode: "strict" }), suivi: [...suivi] };
  }, [recherches, rechercheId, masquerEcartees]);

  const cle = origine ? JSON.stringify({ o: [origine.lon, origine.lat], rayon, filtres, essai }) : "";
  useEffect(() => {
    if (!origine) return;
    const ctrl = new AbortController();
    lireJson<ReponseProches>("/parcelles/proches", {
      method: "POST",
      json: { lon: origine.lon, lat: origine.lat, rayon_m: rayon, limite: 50, ...(filtres ? { filtres } : {}) },
      signal: ctrl.signal,
    })
      .then((v) => setReponse({ cle, valeur: v }))
      .catch((e) => {
        if ((e as Error).name !== "AbortError") setReponse({ cle, erreur: (e as Error).message });
      });
    return () => ctrl.abort();
    // cle résume origine, rayon, filtres et essai
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cle]);

  const chargement = origine != null && reponse?.cle !== cle;
  const resultat = reponse?.valeur ?? null;
  const points = useMemo<Point[] | null>(() => resultat?.resultats.map((l) => [l.id, l.note, l.lon, l.lat] as Point) ?? null, [resultat]);
  const position = useMemo<[number, number] | null>(() => (origine ? [origine.lon, origine.lat] : null), [origine]);

  // Un geste d'ouverture par parcelle : la fiche déjà ouverte garde le sien (statistiques d'usage).
  const ouvrirFiche = useCallback((id: string, depuis: OrigineFiche) => {
    setFiche((f) => (f?.id === id ? f : { id, action: nouvelleAction(), origine: depuis }));
  }, []);
  const choisir = useCallback(
    (l: LigneProche) => {
      ouvrirFiche(l.id, "liste");
      setCentrage({ lon: l.lon, lat: l.lat, cle: Date.now() });
    },
    [ouvrirFiche],
  );
  const suiviChange = useCallback(
    (id: string, s: Suivi | null) => {
      setReponse((r) => {
        if (!r?.valeur) return r;
        const suivisPage = { ...r.valeur.suivis };
        if (s) suivisPage[id] = s;
        else delete suivisPage[id];
        return { ...r, valeur: { ...r.valeur, suivis: suivisPage } };
      });
      setVersionSuivi((x) => x + 1);
    },
    [],
  );
  const ligneFiche = resultat?.resultats.find((l) => l.id === ficheId);
  // Même règle d'échelle que la carte principale, sur les parcelles proches affichées.
  const { echelle, choisir: choisirEchelle } = useEchelleDuResultat(points);

  let liste: React.ReactNode;
  if (!origine)
    liste = (
      <Vide
        titre="Où êtes-vous ?"
        message="Utilisez la position du téléphone ou saisissez une adresse : les parcelles proches s’affichent par distance, puis par note."
      />
    );
  else if (reponse?.erreur && !chargement) liste = <Erreur titre="Parcelles proches indisponibles" message={reponse.erreur} reessayer={() => setEssai((x) => x + 1)} />;
  else if (!resultat) liste = <SqueletteListe lignes={5} />;
  else if (resultat.total === 0 && !chargement)
    liste = <Vide titre="Aucune parcelle dans ce rayon" message={`Aucune parcelle importée à moins de ${nombre(rayon)} m${filtres ? " avec ces filtres" : ""}. Élargissez le rayon.`} />;
  else
    liste = (
      <ul className="lignes lignes-proches" role="listbox" aria-label="Parcelles proches" style={{ opacity: chargement ? 0.5 : 1 }} aria-busy={chargement}>
        {resultat.resultats.map((l) => (
          <LigneProcheVue key={l.id} l={l} suivi={resultat.suivis[l.id]} active={l.id === ficheId} choisir={() => choisir(l)} source={origine.source} />
        ))}
      </ul>
    );

  const ecran = (
    <div className="page-autour">
      <EnTete moi={moi}>
        <h1 className="titre-barre">Autour de moi</h1>
      </EnTete>
      <div className="autour">
        <section className="autour-commandes" aria-label="Position et filtres">
          <div className="autour-position">
            <button type="button" className="bouton bouton-plein" onClick={localiser} disabled={localisation === "en_cours"}>
              {origine?.source === "position" ? "Actualiser ma position" : "Utiliser ma position"}
            </button>
            <div className="autour-adresse">
              <input
                className="saisie"
                type="search"
                value={adresse}
                onChange={(e) => setAdresse(e.target.value)}
                placeholder="ou une adresse : 8 rue Nationale, Tours"
                aria-label="Adresse"
                autoComplete="off"
              />
              {suggestionsVisibles.length > 0 && (
                <ul className="suggestions" role="listbox" aria-label="Adresses proposées">
                  {suggestionsVisibles.map((s) => (
                    <li key={`${s.label}-${s.lon}`} role="option" aria-selected={false} tabIndex={0} onClick={() => choisirAdresse(s)} onKeyDown={(e) => e.key === "Enter" && choisirAdresse(s)}>
                      {s.label}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
          {messagePosition && (
            <p className="avertissement" role="status">
              {messagePosition}
            </p>
          )}
          {erreurAdresse && <p className="avertissement">{erreurAdresse}</p>}
          <div className="autour-options">
            <label className="champ">
              <span>Rayon</span>
              <select className="saisie" value={rayon} onChange={(e) => setRayon(Number(e.target.value))} aria-label="Rayon">
                {RAYONS.map((r) => (
                  <option key={r} value={r}>
                    {r < 1000 ? `${r} m` : `${r / 1000} km`}
                  </option>
                ))}
              </select>
            </label>
            <label className="champ">
              <span>Parcelles</span>
              <select className="saisie" value={rechercheId} onChange={(e) => setRechercheId(e.target.value)} aria-label="Filtres">
                <option value="">Toutes</option>
                {recherches.map((r) => (
                  <option key={r.id} value={String(r.id)}>
                    {r.nom}
                  </option>
                ))}
              </select>
            </label>
            <label className="choix autour-ecartees">
              <input type="checkbox" checked={masquerEcartees} onChange={(e) => setMasquerEcartees(e.target.checked)} />
              Masquer les écartées
            </label>
          </div>
          {origine && (
            <p className="autour-origine" data-testid="origine">
              <b>{origine.libelle}</b>
              {resultat && !chargement && (
                <span className="discret">
                  {" "}
                  · {nombre(resultat.total)} parcelle{resultat.total > 1 ? "s" : ""} à moins de {nombre(rayon)} m
                  {resultat.total > resultat.resultats.length ? ` (les ${resultat.resultats.length} plus proches)` : ""}
                </span>
              )}
            </p>
          )}
          {origine?.source === "adresse" && <p className="discret autour-note">Adresse trouvée par l’API Adresse (Géoplateforme IGN, sans clé).</p>}
        </section>
        <div className="autour-carte">
          <Carte
            points={points}
            echelle={echelle}
            choisirEchelle={choisirEchelle}
            selection={ficheId}
            emprise={null}
            centrage={centrage}
            chargement={chargement}
            surClic={ouvrirFiche}
            suivis={suivis}
            communes={communes}
            position={position}
            compacte
          />
        </div>
        <section className="autour-liste" aria-label="Parcelles proches" data-chargement={chargement ? "oui" : "non"}>
          {liste}
          {resultat && <p className="version">Tri : {resultat.tri}.</p>}
        </section>
      </div>
      {fiche && (
        <div className="fiche-flottante">
          <Fiche
            id={fiche.id}
            ouverture={fiche}
            poids={filtres?.poids ?? null}
            fermer={() => setFiche(null)}
            suiviChange={suiviChange}
            avant={
              ligneFiche && origine ? (
                <p className="fiche-distance">
                  {ligneFiche.distance_m === 0 ? (origine.source === "position" ? "Vous êtes sur la parcelle" : "L’adresse est sur la parcelle") : `${distance(ligneFiche.distance_m, origine.source)} ${origine.source === "position" ? "de votre position" : "de l’adresse"}`}
                </p>
              ) : null
            }
          />
        </div>
      )}
    </div>
  );
  return <EchelleNote.Provider value={echelle}>{ecran}</EchelleNote.Provider>;
}

"use client";

import { useMemo, useState } from "react";
import {
  FAMILLES,
  NIVEAUX_INONDATION,
  filtresVides,
  nbFiltresActifs,
  resumeBati,
  resumeCommunes,
  resumeRisques,
  resumeSuivi,
  resumeSurface,
  resumeVentes,
  resumeZonage,
  scenarioReference,
  type EtatFiltres,
  type Famille,
} from "@/lib/filtres";
import { CRITERES, LIBELLES_CRITERES, memesPoids, reglerPoids } from "@/lib/poids";
import { FILTRES_SUIVI } from "@/lib/suivi";
import type { Commune, FiltreSuivi, Poids } from "@/lib/types";
import { Pastille } from "./Fenetre";
import Icone from "./Icone";

type Appliquer = (e: EtatFiltres) => void;

function Pied({ effacer }: { effacer: () => void }) {
  return (
    <div className="pied">
      <button type="button" className="bouton bouton-discret" onClick={effacer}>
        Effacer
      </button>
      <button type="submit" className="bouton bouton-plein">
        Appliquer
      </button>
    </div>
  );
}

const plier = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[-']/g, " ")
    .toLowerCase();

function ContenuCommunes({ etat, appliquer, communes, fermer }: { etat: EtatFiltres; appliquer: Appliquer; communes: Commune[]; fermer: () => void }) {
  const [choix, setChoix] = useState<string[]>(etat.communes);
  const [q, setQ] = useState("");
  const visibles = useMemo(
    () => communes.filter((c) => !q || plier(c.nom).includes(plier(q)) || c.code_insee.startsWith(q.trim())),
    [communes, q],
  );
  const importees = communes.filter((c) => c.parcelles > 0).length;
  return (
    <form
      onSubmit={(ev) => {
        ev.preventDefault();
        appliquer({ ...etat, communes: choix });
        fermer();
      }}
    >
      <h3>Communes</h3>
      <input className="saisie" placeholder="Nom ou code INSEE" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Chercher une commune" />
      <p className="legende-champ" style={{ margin: "8px 0 0" }}>
        {importees} importée{importees > 1 ? "s" : ""} sur {communes.length} · aucune cochée = toutes
      </p>
      <div className="liste-communes">
        {visibles.map((c) => {
          const vide = c.parcelles === 0;
          const coche = choix.includes(c.code_insee);
          return (
            <label key={c.code_insee} className="choix" aria-disabled={vide && !coche}>
              <input
                type="checkbox"
                checked={coche}
                disabled={vide && !coche}
                onChange={() => setChoix(coche ? choix.filter((x) => x !== c.code_insee) : [...choix, c.code_insee])}
              />
              <span>{c.nom}</span>
              <small>{vide ? "pas encore importée" : c.code_insee}</small>
            </label>
          );
        })}
        {!visibles.length && <p className="discret">Aucune commune ne correspond.</p>}
      </div>
      <Pied effacer={() => setChoix([])} />
    </form>
  );
}

function entierOuNull(s: string): number | null {
  const n = Number.parseInt(s.replace(/\s/g, ""), 10);
  return Number.isFinite(n) && n >= 0 ? n : null;
}

function ContenuSurface({ etat, appliquer, fermer }: { etat: EtatFiltres; appliquer: Appliquer; fermer: () => void }) {
  const [min, setMin] = useState(etat.surfaceMin?.toString() ?? "");
  const [max, setMax] = useState(etat.surfaceMax?.toString() ?? "");
  const a = entierOuNull(min);
  const b = entierOuNull(max);
  const invalide = a != null && b != null && a > b;
  return (
    <form
      onSubmit={(ev) => {
        ev.preventDefault();
        if (invalide) return;
        appliquer({ ...etat, surfaceMin: a, surfaceMax: b });
        fermer();
      }}
    >
      <h3>Surface cadastrale</h3>
      <div className="ligne-champs">
        <label className="champ">
          <span>Minimum (m²)</span>
          <input className="saisie" inputMode="numeric" name="surface-min" value={min} onChange={(e) => setMin(e.target.value)} placeholder="500" />
        </label>
        <label className="champ">
          <span>Maximum (m²)</span>
          <input className="saisie" inputMode="numeric" name="surface-max" value={max} onChange={(e) => setMax(e.target.value)} placeholder="5 000" />
        </label>
      </div>
      <p className="legende-champ" style={{ margin: 0 }}>
        {invalide ? "Le minimum dépasse le maximum." : "Contenance fiscale, bornes incluses."}
      </p>
      <Pied
        effacer={() => {
          setMin("");
          setMax("");
        }}
      />
    </form>
  );
}

function ContenuZonage({ etat, appliquer, fermer }: { etat: EtatFiltres; appliquer: Appliquer; fermer: () => void }) {
  const [familles, setFamilles] = useState<Famille[]>(etat.familles);
  const [mode, setMode] = useState(etat.zonageMode);
  const [couverture, setCouverture] = useState(String(etat.couvertureMin));
  const [sousZones, setSousZones] = useState(etat.sousZones);
  const pctValide = (() => {
    const n = Number(couverture.replace(",", "."));
    return Number.isFinite(n) && n > 0 && n <= 100 ? n : null;
  })();
  return (
    <form
      onSubmit={(ev) => {
        ev.preventDefault();
        if (pctValide == null) return;
        appliquer({ ...etat, familles, zonageMode: mode, couvertureMin: pctValide, sousZones });
        fermer();
      }}
    >
      <h3>Zonage du PLU</h3>
      <fieldset className="groupe">
        <legend>Familles de zones acceptées</legend>
        <div className="cases-ligne">
          {FAMILLES.map((f) => (
            <label key={f} className="choix">
              <input
                type="checkbox"
                name={`famille-${f}`}
                checked={familles.includes(f)}
                onChange={() => setFamilles(familles.includes(f) ? familles.filter((x) => x !== f) : [...familles, f])}
              />
              {f}
            </label>
          ))}
        </div>
      </fieldset>
      <label className="champ">
        <span>Sous-zones exactes (facultatif, ex. UCa, 1AU)</span>
        <input className="saisie" value={sousZones} onChange={(e) => setSousZones(e.target.value)} />
      </label>
      <fieldset className="groupe">
        <legend>Mode</legend>
        <label className="choix">
          <input type="radio" name="zonage-mode" checked={mode === "couverture"} onChange={() => setMode("couverture")} />
          Couverture minimale de la parcelle
        </label>
        <label className="choix">
          <input type="radio" name="zonage-mode" checked={mode === "intersection"} onChange={() => setMode("intersection")} />
          Intersection (au moins un recouvrement)
        </label>
      </fieldset>
      {mode === "couverture" && (
        <label className="champ">
          <span>Part minimale en zones acceptées (%) — tolérance 0,5 point</span>
          <input className="saisie" inputMode="decimal" name="couverture-min" value={couverture} onChange={(e) => setCouverture(e.target.value)} />
        </label>
      )}
      <Pied
        effacer={() => {
          setFamilles([]);
          setSousZones("");
        }}
      />
    </form>
  );
}

function ContenuRisques({ etat, appliquer, fermer }: { etat: EtatFiltres; appliquer: Appliquer; fermer: () => void }) {
  const [presence, setPresence] = useState(etat.inondation);
  const [niveaux, setNiveaux] = useState(etat.inondationNiveaux);
  const [seuil, setSeuil] = useState(etat.inondationSeuil);
  const [sup, setSup] = useState(etat.servitudesExclues);
  return (
    <form
      onSubmit={(ev) => {
        ev.preventDefault();
        appliquer({ ...etat, inondation: presence, inondationNiveaux: niveaux, inondationSeuil: seuil, servitudesExclues: sup });
        fermer();
      }}
    >
      <h3>Risques et servitudes</h3>
      <fieldset className="groupe">
        <legend>Zone inondable (Géorisques)</legend>
        {(
          [
            ["indifferent", "Indifférent"],
            ["exclure", "Hors zone inondable identifiée"],
            ["exiger", "En zone inondable seulement"],
          ] as const
        ).map(([v, l]) => (
          <label key={v} className="choix">
            <input type="radio" name="inondation" checked={presence === v} onChange={() => setPresence(v)} />
            {l}
          </label>
        ))}
      </fieldset>
      {presence !== "indifferent" && (
        <>
          <fieldset className="groupe">
            <legend>Niveaux pris en compte (aucun coché = tous)</legend>
            <div className="cases-ligne">
              {NIVEAUX_INONDATION.map((n) => (
                <label key={n.code} className="choix">
                  <input
                    type="checkbox"
                    checked={niveaux.includes(n.code)}
                    onChange={() => setNiveaux(niveaux.includes(n.code) ? niveaux.filter((x) => x !== n.code) : [...niveaux, n.code])}
                  />
                  {n.libelle}
                </label>
              ))}
            </div>
          </fieldset>
          <label className="choix">
            <input type="checkbox" checked={seuil === "contact"} onChange={() => setSeuil(seuil === "contact" ? "recouvrement" : "contact")} />
            Compter aussi un simple contact de bord
          </label>
        </>
      )}
      <label className="champ" style={{ marginTop: 8 }}>
        <span>Servitudes d’utilité publique à exclure (codes, ex. AC1, PM1)</span>
        <input className="saisie" value={sup} onChange={(e) => setSup(e.target.value)} />
      </label>
      <Pied
        effacer={() => {
          setPresence("indifferent");
          setNiveaux([]);
          setSeuil("recouvrement");
          setSup("");
        }}
      />
    </form>
  );
}

function ContenuSuivi({ etat, appliquer, fermer }: { etat: EtatFiltres; appliquer: Appliquer; fermer: () => void }) {
  const [choix, setChoix] = useState<FiltreSuivi[]>(etat.suivi);
  return (
    <form
      onSubmit={(ev) => {
        ev.preventDefault();
        appliquer({ ...etat, suivi: FILTRES_SUIVI.map((f) => f.code).filter((c) => choix.includes(c)) });
        fermer();
      }}
    >
      <h3>Mon suivi</h3>
      {FILTRES_SUIVI.map((f) => (
        <label key={f.code} className="choix">
          <input type="checkbox" checked={choix.includes(f.code)} onChange={() => setChoix(choix.includes(f.code) ? choix.filter((x) => x !== f.code) : [...choix, f.code])} />
          {f.libelle}
        </label>
      ))}
      <p className="legende-champ" style={{ margin: "6px 0 0" }}>
        Aucune case = toutes les parcelles. Le statut se pose dans la fiche.
      </p>
      <Pied effacer={() => setChoix([])} />
    </form>
  );
}

function ContenuRadios<T extends string>({
  titre,
  nom,
  options,
  valeur,
  choisir,
}: {
  titre: string;
  nom: string;
  options: [T, string][];
  valeur: T;
  choisir: (v: T) => void;
}) {
  return (
    <div>
      <h3>{titre}</h3>
      {options.map(([v, l]) => (
        <label key={v} className="choix">
          <input type="radio" name={nom} checked={valeur === v} onChange={() => choisir(v)} />
          {l}
        </label>
      ))}
    </div>
  );
}

export function ContenuPoids({ poids, defaut, changer }: { poids: Poids; defaut: Poids; changer: (p: Poids) => void }) {
  const somme = CRITERES.reduce((s, c) => s + poids[c], 0);
  return (
    <div>
      <h3>Poids de la note</h3>
      <p className="somme-poids">Les cinq poids font toujours {somme} : en monter un baisse les autres. La liste et la carte suivent aussitôt.</p>
      {CRITERES.map((c) => (
        <div key={c} className="curseur">
          <label htmlFor={`poids-${c}`}>{LIBELLES_CRITERES[c]}</label>
          <output htmlFor={`poids-${c}`}>{poids[c]}</output>
          <input id={`poids-${c}`} type="range" min={0} max={100} step={1} value={poids[c]} onChange={(e) => changer(reglerPoids(poids, c, Number(e.target.value)))} />
        </div>
      ))}
      <div className="curseur">
        <label htmlFor="poids-penalite">Pénalité par critère INCONNU</label>
        <output htmlFor="poids-penalite">−{poids.penalite_inconnu}</output>
        <input
          id="poids-penalite"
          type="range"
          min={0}
          max={30}
          step={1}
          value={poids.penalite_inconnu}
          onChange={(e) => changer({ ...poids, penalite_inconnu: Number(e.target.value) })}
        />
      </div>
      <div className="pied">
        <span className="discret" style={{ fontSize: 12, alignSelf: "center" }}>
          {memesPoids(poids, defaut) ? "Jeu par défaut (defaut-v1)" : "Jeu personnalisé"}
        </span>
        <button type="button" className="bouton" disabled={memesPoids(poids, defaut)} onClick={() => changer(defaut)}>
          Rétablir
        </button>
      </div>
    </div>
  );
}

export default function BarreFiltres({
  etat,
  appliquer,
  communes,
  poids,
  poidsDefaut,
  changerPoids,
}: {
  etat: EtatFiltres;
  appliquer: Appliquer;
  communes: Commune[];
  poids: Poids;
  poidsDefaut: Poids;
  changerPoids: (p: Poids) => void;
}) {
  const reference = scenarioReference(etat.communes);
  return (
    <div className="pastilles" role="toolbar" aria-label="Filtres">
      <Pastille
        libelle="Communes"
        icone="commune"
        valeur={resumeCommunes(etat, communes)}
        contenu={(fermer) => <ContenuCommunes etat={etat} appliquer={appliquer} communes={communes} fermer={fermer} />}
      />
      <Pastille libelle="Surface" icone="surface" valeur={resumeSurface(etat)} contenu={(fermer) => <ContenuSurface etat={etat} appliquer={appliquer} fermer={fermer} />} />
      <Pastille libelle="Zonage" icone="zonage" valeur={resumeZonage(etat)} contenu={(fermer) => <ContenuZonage etat={etat} appliquer={appliquer} fermer={fermer} />} />
      <Pastille
        libelle="Bâti"
        icone="bati"
        valeur={resumeBati(etat)}
        contenu={() => (
          <ContenuRadios
            titre="Bâti (cadastre et BD TOPO)"
            nom="bati"
            valeur={etat.bati}
            options={[
              ["tous", "Indifférent"],
              ["sans", "Sans bâtiment identifié"],
              ["avec", "Avec bâtiment identifié"],
            ]}
            choisir={(v) => appliquer({ ...etat, bati: v })}
          />
        )}
      />
      <Pastille libelle="Risques" icone="risques" valeur={resumeRisques(etat)} contenu={(fermer) => <ContenuRisques etat={etat} appliquer={appliquer} fermer={fermer} />} />
      <Pastille
        libelle="Ventes"
        icone="euro"
        valeur={resumeVentes(etat)}
        contenu={() => (
          <ContenuRadios
            titre="Ventes DVF sur la parcelle"
            nom="ventes"
            valeur={etat.ventes}
            options={[
              ["toutes", "Indifférent"],
              ["avec", "Au moins une vente passée"],
              ["sans", "Aucune vente connue"],
            ]}
            choisir={(v) => appliquer({ ...etat, ventes: v })}
          />
        )}
      />
      <Pastille libelle="Suivi" icone="suivi" valeur={resumeSuivi(etat)} contenu={(fermer) => <ContenuSuivi etat={etat} appliquer={appliquer} fermer={fermer} />} />
      <span className="separateur" aria-hidden="true" />
      <div className="segment" role="group" aria-label="Données inconnues">
        <button
          type="button"
          aria-pressed={etat.mode === "strict"}
          title="Une donnée INCONNUE pour un filtre actif exclut la parcelle"
          onClick={() => appliquer({ ...etat, mode: "strict" })}
        >
          <Icone nom="strict" />
          Strict
        </button>
        <button
          type="button"
          aria-pressed={etat.mode === "exploration"}
          title="Les parcelles dont une donnée filtrée est INCONNUE sont gardées et signalées"
          onClick={() => appliquer({ ...etat, mode: "exploration" })}
        >
          <Icone nom="exploration" />
          Exploration
        </button>
      </div>
      <Pastille
        libelle="Poids"
        icone="poids"
        valeur={memesPoids(poids, poidsDefaut) ? null : "personnalisés"}
        classe="popover poids"
        contenu={() => <ContenuPoids poids={poids} defaut={poidsDefaut} changer={changerPoids} />}
      />
      <span className="separateur" aria-hidden="true" />
      {nbFiltresActifs(etat) > 0 ? (
        <button type="button" className="bouton bouton-discret fin-pastilles" title="Effacer les filtres (les communes restent choisies)" onClick={() => appliquer(filtresVides(etat.communes))}>
          <Icone nom="effacer" />
          Effacer
        </button>
      ) : (
        <button
          type="button"
          className="bouton bouton-discret fin-pastilles"
          title="500 à 5 000 m², zone U ou AU à 100 %, sans bâti identifié, hors zone inondable (dossier, page 3)"
          onClick={() => appliquer(reference)}
        >
          <Icone nom="scenario" />
          Scénario de référence
        </button>
      )}
    </div>
  );
}

"use client";

import { useEffect, useRef } from "react";
import { libelleNiveau } from "@/lib/filtres";
import { date, m2, nombre, pct, reference } from "@/lib/format";
import type { Ligne, ReponseRecherche, Suivi } from "@/lib/types";
import BadgeNote from "./BadgeNote";
import { Inconnu } from "./Etats";
import { PuceSuivi } from "./SuiviParcelle";

function zonesCourtes(l: Ligne): string {
  if (l.zonage === "inconnu") return "";
  if (!l.zones.length) return "hors zone du PLU";
  return l.zones
    .slice(0, 2)
    .map((z) => `${z.libelle ?? z.famille} ${nombre(z.part_pct)} %`)
    .join(", ");
}

function LigneResultat({
  l,
  rang,
  active,
  cochee,
  choisir,
  cocher,
  suivi,
  nouvelle,
}: {
  l: Ligne;
  rang: number;
  active: boolean;
  cochee: boolean;
  choisir: () => void;
  cocher: () => void;
  suivi?: Suivi;
  nouvelle: boolean;
}) {
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (active) ref.current?.scrollIntoView({ block: "nearest" });
  }, [active]);
  const zones = zonesCourtes(l);
  const autres = l.avertissements.filter((a) => a.startsWith("gardée malgré"));
  return (
    <li
      ref={ref}
      className="ligne"
      role="option"
      aria-selected={active}
      data-id={l.id}
      data-lon={l.lon}
      data-lat={l.lat}
      tabIndex={0}
      onClick={choisir}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          choisir();
        }
      }}
    >
      <input
        type="checkbox"
        aria-label={`Sélectionner ${l.id} pour l'export`}
        checked={cochee}
        onClick={(e) => e.stopPropagation()}
        onChange={cocher}
      />
      <BadgeNote note={l.note} />
      <div>
        <div className="ligne-titre">
          <span>
            {l.commune} · {reference(l.section, l.numero, l.id)}
          </span>
          {nouvelle && <span className="puce-nouveau">nouveau</span>}
          <span className="rang">n° {rang}</span>
        </div>
        <div className="ligne-faits">
          {m2(l.contenance_m2)}
          {zones && ` · ${zones}`}
          {l.bati === "absent" && " · sans bâti"}
          {l.bati === "present" && ` · bâti ${pct(l.bati_emprise_pct)}`}
          {l.risque_inondation === "present" && ` · inondable (${(l.risque_niveaux ?? "").split(", ").map(libelleNiveau).join(", ")})`}
          {l.ventes != null && l.ventes > 0 && ` · ${l.ventes} vente${l.ventes > 1 ? "s" : ""} DVF`}
        </div>
        {(l.zonage === "inconnu" || l.bati === "inconnu" || l.risque_inondation === "inconnu" || l.ventes == null || autres.length > 0) && (
          <div className="puces">
            {l.zonage === "inconnu" && <Inconnu quoi="zonage" />}
            {l.bati === "inconnu" && <Inconnu quoi="bâti" />}
            {l.risque_inondation === "inconnu" && <Inconnu quoi="risque" />}
            {l.ventes == null && <Inconnu quoi="DVF" />}
            {autres.map((a) => (
              <span key={a} className="puce">
                {a}
              </span>
            ))}
          </div>
        )}
        {suivi && <PuceSuivi suivi={suivi} />}
      </div>
    </li>
  );
}

export default function ListeResultats({
  reponse,
  activeId,
  cochees,
  choisir,
  cocher,
  page,
  allerPage,
  nouveaux,
}: {
  nouveaux?: Set<string>;
  reponse: ReponseRecherche;
  activeId: string | null;
  cochees: Set<string>;
  choisir: (l: Ligne) => void;
  cocher: (id: string) => void;
  page: number;
  allerPage: (p: number) => void;
}) {
  const debut = (reponse.page - 1) * reponse.taille;
  return (
    <>
      <ul className="lignes" role="listbox" aria-label="Parcelles classées">
        {reponse.resultats.map((l, i) => (
          <LigneResultat
            key={l.id}
            l={l}
            rang={debut + i + 1}
            active={l.id === activeId}
            cochee={cochees.has(l.id)}
            choisir={() => choisir(l)}
            cocher={() => cocher(l.id)}
            suivi={reponse.suivis?.[l.id]}
            nouvelle={nouveaux?.has(l.id) ?? false}
          />
        ))}
      </ul>
      <nav className="pagination" aria-label="Pages">
        <button type="button" className="bouton bouton-discret" disabled={page <= 1} onClick={() => allerPage(page - 1)}>
          ‹ Précédente
        </button>
        <span>
          {nombre(debut + 1)}–{nombre(debut + reponse.resultats.length)} sur {nombre(reponse.total)}
        </span>
        <button type="button" className="bouton bouton-discret" disabled={page >= reponse.pages} onClick={() => allerPage(page + 1)}>
          Suivante ›
        </button>
      </nav>
      <div className="version" data-testid="version-donnees">
        Données publiées le {date(reponse.version.dernier_import, true)} · {reponse.version.versions_sources} versions de sources ({reponse.version.donnees}) · poids{" "}
        {reponse.poids.version}
      </div>
    </>
  );
}

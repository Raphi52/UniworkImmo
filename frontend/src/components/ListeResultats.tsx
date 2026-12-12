"use client";

import { Fragment, useEffect, useRef } from "react";
import { libelleNiveau } from "@/lib/filtres";
import { date, m2, nombre, pct, reference } from "@/lib/format";
import type { Ligne, ReponseRecherche, Suivi, ZonePart } from "@/lib/types";
import { NoteLigne } from "./BadgeNote";
import { Inconnu } from "./Etats";
import Icone from "./Icone";
import { PuceSuivi } from "./SuiviParcelle";

/** Code de zone du PLU ; son libellé long (quand la source le donne) en infobulle au survol, lu aussi par les lecteurs d'écran. */
function CodeZone({ z }: { z: ZonePart }) {
  const code = z.libelle ?? z.famille;
  if (!z.libelong) return <>{code}</>;
  return (
    <span className="code-zone">
      {code}
      <span className="libelle-zone" role="tooltip">
        {" "}
        {z.libelong}
      </span>
    </span>
  );
}

/** Deux premières zones de la parcelle et leur part (« UP 100 % »), rien si le zonage est INCONNU. */
export function ZonesCourtes({ l, avant = "" }: { l: Pick<Ligne, "zonage" | "zones">; avant?: string }) {
  if (l.zonage === "inconnu") return null;
  if (!l.zones.length) return <>{avant}hors zone du PLU</>;
  return (
    <>
      {avant}
      {l.zones.slice(0, 2).map((z, i) => (
        <Fragment key={i}>
          {i > 0 && ", "}
          <CodeZone z={z} /> {nombre(z.part_pct)} %
        </Fragment>
      ))}
    </>
  );
}

function LigneResultat({
  l,
  rang,
  active,
  cochee,
  choisir,
  cocher,
  survoler,
  survolee,
  suivi,
  nouvelle,
}: {
  l: Ligne;
  rang: number;
  active: boolean;
  cochee: boolean;
  survolee: boolean;
  choisir: () => void;
  cocher: () => void;
  survoler?: (id: string | null) => void;
  suivi?: Suivi;
  nouvelle: boolean;
}) {
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (active) ref.current?.scrollIntoView({ block: "nearest" });
  }, [active]);
  // Parcelle survolée sur la carte : la liste défile jusqu'à sa ligne si elle est hors de vue (rien si elle l'est déjà).
  useEffect(() => {
    if (survolee) ref.current?.scrollIntoView({ block: "nearest" });
  }, [survolee]);
  // Souris sur la ligne ou focus clavier : sa parcelle est mise en évidence sur la carte. Une ligne qui disparaît
  // (autre page, autre résultat) ne reçoit ni mouseleave ni blur : elle retire elle-même sa mise en évidence.
  const signalee = useRef(false);
  const signaler = (oui: boolean) => {
    signalee.current = oui;
    survoler?.(oui ? l.id : null);
  };
  useEffect(
    () => () => {
      if (signalee.current) survoler?.(null);
    },
    [survoler],
  );
  const autres = l.avertissements.filter((a) => a.startsWith("gardée malgré"));
  return (
    <li
      ref={ref}
      className="ligne"
      role="option"
      aria-selected={active}
      data-survolee={survolee ? "oui" : undefined}
      data-id={l.id}
      data-lon={l.lon}
      data-lat={l.lat}
      tabIndex={0}
      onClick={choisir}
      onMouseEnter={() => signaler(true)}
      onMouseLeave={() => signaler(false)}
      // La case d'export à l'intérieur reçoit aussi le focus : seul celui de la ligne elle-même compte.
      onFocus={(e) => e.target === e.currentTarget && signaler(true)}
      onBlur={(e) => e.target === e.currentTarget && signaler(false)}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          choisir();
        } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          // Ligne suivante ou précédente de la page (le navigateur la fait défiler jusqu'à elle).
          const voisine = e.key === "ArrowDown" ? e.currentTarget.nextElementSibling : e.currentTarget.previousElementSibling;
          if (voisine instanceof HTMLElement) {
            e.preventDefault();
            voisine.focus();
          }
        }
      }}
    >
      <NoteLigne note={l.note} />
      <div>
        <div className="ligne-titre">
          <span>
            {l.commune} · {reference(l.section, l.numero, l.id)}
          </span>
          {nouvelle && <span className="puce-nouveau">nouveau</span>}
          <span className="rang">n° {rang}</span>
        </div>
        <div className="ligne-faits faits-icones">
          <span className="fait">
            <Icone nom="surface" />
            {m2(l.contenance_m2)}
          </span>
          {l.zonage !== "inconnu" && (
            <span className="fait">
              <Icone nom="zonage" />
              <ZonesCourtes l={l} />
            </span>
          )}
          {l.bati === "absent" && (
            <span className="fait">
              <Icone nom="sansBati" />
              sans bâti
            </span>
          )}
          {l.bati === "present" && (
            <span className="fait">
              <Icone nom="bati" />
              bâti {pct(l.bati_emprise_pct)}
            </span>
          )}
          {l.risque_inondation === "present" && (
            <span className="fait">
              <Icone nom="risques" />
              inondable ({(l.risque_niveaux ?? "").split(", ").map(libelleNiveau).join(", ")})
            </span>
          )}
          {l.ventes != null && l.ventes > 0 && (
            <span className="fait">
              <Icone nom="euro" />
              {l.ventes} vente{l.ventes > 1 ? "s" : ""} DVF
            </span>
          )}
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
      <input
        type="checkbox"
        aria-label={`Sélectionner ${l.id} pour l'export`}
        checked={cochee}
        onClick={(e) => e.stopPropagation()}
        onChange={cocher}
      />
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
  survoler,
  survolee = null,
}: {
  nouveaux?: Set<string>;
  reponse: ReponseRecherche;
  activeId: string | null;
  cochees: Set<string>;
  choisir: (l: Ligne) => void;
  cocher: (id: string) => void;
  /** Ligne sous la souris (son identifiant), null quand la souris la quitte : la carte met sa parcelle en évidence. */
  survoler?: (id: string | null) => void;
  /** Parcelle survolée sur la carte : sa ligne, si elle est sur cette page, est mise en évidence. */
  survolee?: string | null;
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
            survolee={l.id === survolee}
            choisir={() => choisir(l)}
            cocher={() => cocher(l.id)}
            survoler={survoler}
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

"use client";

import { useEffect, useMemo, useState } from "react";
import { lireJson } from "@/lib/api";
import { date, millesime } from "@/lib/format";
import type { CouvertureCommune } from "@/lib/types";
import EnTete, { useSession } from "./EnTete";
import { Erreur, SqueletteListe, Vide } from "./Etats";

// Couches dans l'ordre de publication (backend/ingestion/couches.py, ORDRE_PUBLICATION), regroupées par critère.
const COUCHES: { couche: string; libelle: string }[] = [
  { couche: "parcelle", libelle: "Parcelles" },
  { couche: "batiment_cadastre", libelle: "Bâti cadastre" },
  { couche: "batiment_bdtopo", libelle: "Bâti BD TOPO" },
  { couche: "document_urbanisme", libelle: "Documents d’urbanisme" },
  { couche: "zone_urba", libelle: "Zonage PLU" },
  { couche: "prescription", libelle: "Prescriptions" },
  { couche: "servitude", libelle: "Servitudes" },
  { couche: "zone_inondable_tri", libelle: "Inondation TRI" },
  { couche: "zone_inondable_ppri", libelle: "PPRI" },
  { couche: "azi", libelle: "Atlas zones inond." },
  { couche: "mutation", libelle: "Ventes DVF" },
];

const CRITERES: { cle: string; libelle: string }[] = [
  { cle: "zonage", libelle: "Zonage" },
  { cle: "bati", libelle: "Bâti" },
  { cle: "risque_inondation", libelle: "Inondation" },
  { cle: "servitudes", libelle: "Servitudes" },
  { cle: "ventes", libelle: "Ventes" },
];

const LIBELLES_STATUT: Record<string, string> = {
  a_jour: "à jour",
  version_precedente: "version précédente",
  INCONNU: "INCONNU",
  manquante: "manquante",
};

type Filtre = "toutes" | "incompletes" | "inconnues";

export default function Couverture() {
  const moi = useSession();
  const [lignes, setLignes] = useState<CouvertureCommune[] | null>(null);
  const [erreur, setErreur] = useState<{ essai: number; message: string } | null>(null);
  const [essai, setEssai] = useState(0);
  const [filtre, setFiltre] = useState<Filtre>("toutes");

  useEffect(() => {
    lireJson<CouvertureCommune[]>("/couverture").then(
      (l) => {
        setLignes(l);
        setErreur(null);
      },
      (e) => setErreur({ essai, message: (e as Error).message }),
    );
  }, [essai]);

  const compte = useMemo(() => {
    const l = lignes ?? [];
    return {
      total: l.length,
      completes: l.filter((c) => c.complete).length,
      inconnues: l.filter((c) => Object.values(c.criteres).includes("INCONNU")).length,
      importees: l.filter((c) => c.couches.find((x) => x.couche === "parcelle")?.statut !== "manquante").length,
    };
  }, [lignes]);

  const visibles = (lignes ?? []).filter((c) =>
    filtre === "toutes" ? true : filtre === "incompletes" ? !c.complete : Object.values(c.criteres).includes("INCONNU"),
  );

  return (
    <div className="page">
      <EnTete moi={moi} />
      <main className="page-corps">
        <h1>Couverture des données par commune</h1>
        <p>
          Pour chaque commune, l’état de chaque couche importée : à jour (date ou millésime de la source, puis date d’import), version précédente servie après un import en échec, INCONNU (source
          indisponible, aucune version publiée) ou manquante (jamais importée). Un critère INCONNU n’est jamais une absence de contrainte : le mode strict écarte
          ces parcelles, le mode exploration les garde avec un avertissement. Un critère peut être INCONNU alors que ses couches sont à jour : par exemple,
          aucune carte des zones inondables (TRI ou PPRI) ne couvre la commune.
        </p>
        {erreur ? (
          <Erreur titre="Couverture indisponible" message={erreur.message} reessayer={() => setEssai((x) => x + 1)} />
        ) : !lignes ? (
          <SqueletteListe lignes={6} />
        ) : lignes.length === 0 ? (
          <Vide titre="Aucune commune" message="Aucune commune n’est encore référencée : lancez un premier import." />
        ) : (
          <>
            <div className="resume-couverture">
              <div>
                <strong>{compte.total}</strong>
                <span>communes référencées</span>
              </div>
              <div>
                <strong>{compte.importees}</strong>
                <span>avec parcelles importées</span>
              </div>
              <div>
                <strong>{compte.completes}</strong>
                <span>complètes (tout à jour)</span>
              </div>
              <div>
                <strong>{compte.inconnues}</strong>
                <span>avec un critère INCONNU</span>
              </div>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 16, marginBottom: 12, flexWrap: "wrap" }}>
              <div className="segment" role="group" aria-label="Communes affichées">
                {(
                  [
                    ["toutes", "Toutes"],
                    ["incompletes", "Incomplètes"],
                    ["inconnues", "Avec INCONNU"],
                  ] as [Filtre, string][]
                ).map(([v, l]) => (
                  <button key={v} type="button" aria-pressed={filtre === v} onClick={() => setFiltre(v)}>
                    {l}
                  </button>
                ))}
              </div>
              <div className="legende-statuts" style={{ margin: 0 }}>
                {Object.entries(LIBELLES_STATUT).map(([s, l]) => (
                  <span key={s} className="statut" data-statut={s}>
                    {l}
                  </span>
                ))}
                <span className="legende-dates">
                  date de la source <span className="date-import">puis date d’import</span>
                </span>
              </div>
            </div>
            <div style={{ overflowX: "auto" }}>
              <table className="tableau-couverture">
                <thead>
                  <tr>
                    <th>Commune</th>
                    <th>Critères de la note</th>
                    {COUCHES.map((c) => (
                      <th key={c.couche}>{c.libelle}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {visibles.map((c) => (
                    <tr key={c.code_insee} data-insee={c.code_insee}>
                      <td>
                        <div className="commune">{c.nom}</div>
                        <div className="discret mono">{c.code_insee}</div>
                      </td>
                      <td>
                        {CRITERES.map((k) =>
                          c.criteres[k.cle] === "INCONNU" ? (
                            <div key={k.cle}>
                              <span className="inconnu">{k.libelle} INCONNU</span>
                            </div>
                          ) : null,
                        )}
                        {!CRITERES.some((k) => c.criteres[k.cle] === "INCONNU") && <span className="second">tous connus</span>}
                      </td>
                      {COUCHES.map((k) => {
                        const x = c.couches.find((y) => y.couche === k.couche);
                        if (!x) return <td key={k.couche} className="discret">—</td>;
                        return (
                          <td
                            key={k.couche}
                            title={[LIBELLES_STATUT[x.statut], x.source, x.millesime && `source : ${x.millesime}`, x.publie_le && `importée le ${date(x.publie_le, true)}`, x.erreur]
                              .filter(Boolean)
                              .join(" · ")}
                          >
                            {/* À jour : la pastille pleine, la date de la SOURCE, puis celle de l'import (légende au-dessus). */}
                            <span className="statut" data-statut={x.statut}>
                              {x.statut !== "a_jour" ? LIBELLES_STATUT[x.statut] : x.millesime ? millesime(x.millesime) : "non datée"}
                            </span>
                            {x.statut === "version_precedente" && x.millesime && <div className="date-source">source du {millesime(x.millesime)}</div>}
                            {x.statut !== "INCONNU" && x.statut !== "manquante" && x.publie_le && <div className="date-import">{date(x.publie_le)}</div>}
                            {x.statut !== "a_jour" && x.dernier_essai_le && (
                              <div className="discret" style={{ fontSize: 11.5 }}>
                                essai {x.dernier_essai_etat ?? ""} {date(x.dernier_essai_le)}
                              </div>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {visibles.length === 0 && <Vide titre="Aucune commune dans ce filtre" message="Toutes les communes sont dans un autre état." />}
          </>
        )}
      </main>
    </div>
  );
}

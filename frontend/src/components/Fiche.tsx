"use client";

import { useContext, useEffect, useState } from "react";
import { ErreurApi, lireJson, nouvelleAction, signalerSelectionCarte, telecharger, type Geste } from "@/lib/api";
import { libelleNiveau } from "@/lib/filtres";
import { date, dates, eur, m2, m2Dixieme, nombre, note as fNote, pct, points as fPoints, reference } from "@/lib/format";
import { echelleVersParametre } from "@/lib/notes";
import { LIBELLES_CRITERES } from "@/lib/poids";
import type { ContrainteFiche, Fiche as TFiche, LigneNote, Poids, Suivi } from "@/lib/types";
import BadgeNote, { EchelleNote } from "./BadgeNote";
import { Erreur, Inconnu } from "./Etats";
import Icone, { type NomIcone } from "./Icone";
import { BlocSuivi } from "./SuiviParcelle";

const ETATS_OBJET: Record<string, string> = { recouvrement: "recouvre", contact: "contact de bord", traverse: "traverse", ponctuel: "ponctuel" };

/** Les trois lignes du verdict, sans le préfixe déjà porté par leur intitulé. */
function verdict(f: TFiche): [string, string, string] {
  const [a, b, c] = f.verdict;
  return [a.includes(" — ") ? a.slice(a.indexOf(" — ") + 3) : a, b.replace(/^Contraintes : /, ""), c.replace(/^À vérifier : /, "")];
}

function Section({
  titre,
  icone,
  compte,
  children,
  ouverte = false,
}: {
  titre: string;
  icone: NomIcone;
  compte?: string;
  children: React.ReactNode;
  ouverte?: boolean;
}) {
  return (
    <details className="section" open={ouverte}>
      <summary>
        <Icone nom={icone} />
        <span className="titre-section">{titre}</span>
        {compte && <span className="compte">{compte}</span>}
      </summary>
      <div className="section-corps">{children}</div>
    </details>
  );
}

function etatCritere(f: TFiche, critere: string): string | null {
  return f.note?.detail.find((d) => d.critere === critere)?.etat ?? null;
}

function Contraintes({ liste, vide }: { liste: ContrainteFiche[]; vide: string }) {
  if (!liste.length) return <p className="second">{vide}</p>;
  return (
    <div>
      {liste.map((c, i) => (
        <div key={i} className="objet">
          <div>
            <b>{c.type === "zone_risque" ? `Inondation — ${libelleNiveau(c.niveau)}` : c.categorie}</b>
            {c.libelle && <span className="second"> · {c.libelle}</span>}
          </div>
          <div className="src">
            {ETATS_OBJET[c.etat] ?? c.etat}
            {c.part_pct != null && ` · ${pct(c.part_pct)} de la parcelle (${m2Dixieme(c.intersection_m2)})`}
            {c.longueur_m != null && ` · ${nombre(c.longueur_m)} m de linéaire`}
            {c.date_source && ` · source du ${date(c.date_source)}`}
          </div>
        </div>
      ))}
    </div>
  );
}

function DetailNote({ f }: { f: TFiche }) {
  if (!f.note) return <p className="second">Note non calculée pour cette parcelle.</p>;
  const notees = f.note.detail.filter((d) => d.ponderation != null);
  const infos = f.note.detail.filter((d) => d.ponderation == null);
  const somme = notees.reduce((s, d) => s + (d.points ?? 0), 0);
  const ligne = (d: LigneNote) => (
    <li key={d.critere}>
      <div className="tete">
        <span>
          {LIBELLES_CRITERES[d.critere] ?? d.critere.replace(/^info:/, "")}
          {d.etat === "inconnu" && (
            <>
              {" "}
              <Inconnu />
            </>
          )}
        </span>
        {d.points != null && (
          <span className="pts">
            {fPoints(d.points)} <span className="discret">/ {nombre(d.ponderation)}</span>
          </span>
        )}
      </div>
      <div className="second">{d.libelle}</div>
      <div className="src">
        Source : {d.source} · {d.date ? `données du ${dates(d.date)}` : "date inconnue"}
      </div>
    </li>
  );
  return (
    <div className="detail-note">
      <ul>
        {notees.map(ligne)}
        {infos.map(ligne)}
      </ul>
      <div className="somme">
        <span>Total {somme < 0 || somme > 100 ? "(borné à 0-100)" : ""}</span>
        <span>{fPoints(somme)} → {fNote(f.note.valeur)} / 100</span>
      </div>
    </div>
  );
}

export default function Fiche({
  id,
  ouverture,
  poids,
  fermer,
  suiviChange,
  avant,
}: {
  id: string;
  /**
   * Geste qui a ouvert la fiche (identifiant et origine) : l'API compte UNE ouverture par geste, même si la fiche est
   * relue (autres poids, nouvel essai). Un nouveau geste n'est créé que pour une autre parcelle.
   */
  ouverture: Geste;
  poids: Poids | null;
  fermer: () => void;
  /** Le suivi de la parcelle a changé (liste, carte et compteurs à rafraîchir). */
  suiviChange?: (id: string, s: Suivi | null) => void;
  /** Ligne ajoutée sous le titre (ex. distance dans « autour de moi »). */
  avant?: React.ReactNode;
}) {
  const [fiche, setFiche] = useState<TFiche | null>(null);
  const [erreur, setErreur] = useState<string | null>(null);
  const [essai, setEssai] = useState(0);
  const [messagePdf, setMessagePdf] = useState<{ id: string; texte: string } | null>(null);
  const cle = poids ? JSON.stringify(poids) : "";
  const { action, origine } = ouverture;

  useEffect(() => {
    const ctrl = new AbortController();
    const q = new URLSearchParams([...(cle ? [["poids", cle]] : []), ["origine", origine]]).toString();
    lireJson<TFiche>(`/parcelles/${encodeURIComponent(id)}?${q}`, { signal: ctrl.signal, action })
      .then((f) => {
        setFiche(f);
        setErreur(null);
      })
      .catch((e) => {
        if ((e as Error).name === "AbortError") return;
        // Parcelle choisie sur la carte sans fiche ouverte : le geste compte comme sélection, sous le même identifiant.
        if (origine === "carte" || origine === "suivi") signalerSelectionCarte(action);
        setErreur(e instanceof ErreurApi && e.statut === 404 ? `La parcelle ${id} n'est pas dans la base.` : (e as Error).message);
      });
    return () => ctrl.abort();
  }, [id, cle, essai, action, origine]);

  useEffect(() => {
    const echap = (e: KeyboardEvent) => e.key === "Escape" && !document.querySelector("[role=dialog]") && fermer();
    document.addEventListener("keydown", echap);
    return () => document.removeEventListener("keydown", echap);
  }, [fermer]);

  const f = fiche?.id === id ? fiche : null;
  // Le PDF reprend les poids actifs et l'échelle de couleur de l'écran (la parcelle y a la couleur de la carte).
  const echelle = echelleVersParametre(useContext(EchelleNote));
  const parametres = new URLSearchParams([...(cle ? [["poids", cle]] : []), ...(echelle ? [["echelle", echelle]] : [])]).toString();
  const pdf = `/parcelles/${encodeURIComponent(id)}/pdf${parametres ? `?${parametres}` : ""}`;
  // Clic simple : téléchargé par l'interface, avec l'identifiant du geste (un PDF compté même si la requête est
  // rejouée) ; clic avec une touche ou « enregistrer le lien » : le lien lui-même, laissé au navigateur.
  const telechargerPdf = (e: React.MouseEvent<HTMLAnchorElement>) => {
    if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    setMessagePdf({ id, texte: "Préparation du PDF…" });
    telecharger(pdf, `uniwork-fiche-${id}.pdf`, { action: nouvelleAction() }).then(
      () => setMessagePdf(null),
      (err) => setMessagePdf({ id, texte: `PDF impossible : ${(err as Error).message}` }),
    );
  };
  const changerSuivi = (s: Suivi | null) => {
    setFiche((x) => (x && x.id === id ? { ...x, suivi: s } : x));
    suiviChange?.(id, s);
  };
  return (
    <aside className="fiche" aria-label="Fiche parcelle" data-testid="fiche">
      <header className="fiche-entete">
        <span className="surtitre">Fiche parcelle</span>
        <div className="fiche-actions" style={{ gridRow: "span 2" }}>
          <a className="bouton" href={`/api${pdf}`} download onClick={telechargerPdf} title="Fiche en PDF : verdict, carte de situation, détail de la note, sources et dates">
            <Icone nom="exporter" />
            PDF
          </a>
          <button type="button" className="bouton bouton-discret bouton-icone" onClick={fermer} aria-label="Fermer la fiche">
            <Icone nom="effacer" />
          </button>
        </div>
        <h2>{f ? `${f.reference.commune} · ${reference(f.reference.section, f.reference.numero, f.id)}` : id}</h2>
      </header>
      <div className="fiche-corps">
        {avant}
        {messagePdf?.id === id && (
          <p className="discret" role="status">
            {messagePdf.texte}
          </p>
        )}
        {erreur && <Erreur titre="Fiche indisponible" message={erreur} reessayer={() => setEssai((x) => x + 1)} />}
        {!erreur && !f && (
          <div role="status" className="discret">
            Chargement de la fiche…
          </div>
        )}
        {!erreur && f && <ContenuFiche f={f} changerSuivi={changerSuivi} />}
      </div>
    </aside>
  );
}

function ContenuFiche({ f, changerSuivi }: { f: TFiche; changerSuivi: (s: Suivi | null) => void }) {
  const [interet, contraintes, aVerifier] = verdict(f);
  const risque = etatCritere(f, "risques");
  const recouvrements = f.zones.filter((z) => z.etat === "recouvrement");
  const contacts = f.zones.filter((z) => z.etat === "contact");
  const documents = [...new Map(f.zones.filter((z) => z.document).map((z) => [z.document!.id, z.document!])).values()];
  return (
    <>
      <div className="note-fiche">
        {f.note ? <BadgeNote note={f.note.valeur} /> : <Inconnu quoi="note" />}
        <div>
          <div style={{ fontWeight: 600 }}>{f.note ? "Note sur 100" : "Note non calculée"}</div>
          <div className="discret mono">
            {f.id} · poids {f.note?.poids_version ?? "—"}
          </div>
        </div>
      </div>
      <ul className="verdict" aria-label="Verdict">
        <li>
          <Icone nom="interet" />
          <b>Intérêt</b>
          <span>{interet}</span>
        </li>
        <li>
          <Icone nom="contraintes" />
          <b>Contraintes</b>
          <span>{contraintes}</span>
        </li>
        <li>
          <Icone nom="aVerifier" />
          <b>À vérifier</b>
          <span>{aVerifier}</span>
        </li>
      </ul>
      <BlocSuivi key={f.id} id={f.id} suivi={f.suivi} changer={changerSuivi} />
      <dl className="faits">
        <div>
          <dt>
            <Icone nom="surface" />
            Surface cadastrale
          </dt>
          <dd>{f.surfaces.contenance_m2 == null ? <Inconnu /> : m2(f.surfaces.contenance_m2)}</dd>
        </div>
        <div>
          <dt>
            <Icone nom="zonage" />
            En zone U ou AU
          </dt>
          <dd>
            {f.surfaces.surface_u_au_m2 == null ? <Inconnu /> : `${m2Dixieme(f.surfaces.surface_u_au_m2)} (${pct(f.surfaces.part_u_au_pct)})`}
          </dd>
        </div>
        <div>
          <dt>
            <Icone nom="bati" />
            Bâti identifié
          </dt>
          <dd>{f.bati.etat === "inconnu" ? <Inconnu /> : f.bati.etat === "absent" ? "aucun" : `${pct(f.bati.emprise_pct)} d’emprise`}</dd>
        </div>
        <div>
          <dt>
            <Icone nom="risques" />
            Zone inondable
          </dt>
          <dd>
            {risque === "inconnu" ? (
              <Inconnu />
            ) : f.risques.some((r) => r.etat !== "contact") ? (
              [...new Set(f.risques.filter((r) => r.etat !== "contact").map((r) => libelleNiveau(r.niveau)))].join(", ")
            ) : (
              "non identifiée"
            )}
          </dd>
        </div>
      </dl>

      <Section
        titre="Zonage et règlement"
        icone="zonage"
        compte={
          etatCritere(f, "surface_utile") === "inconnu" && !f.zones.length
            ? "INCONNU"
            : recouvrements.map((z) => `${z.libelle ?? z.famille} ${nombre(z.part_pct)} %`).join(" · ") || "aucune zone"
        }
      >
        {f.zones.length === 0 ? (
          etatCritere(f, "surface_utile") === "inconnu" ? (
            <p>
              <Inconnu quoi="zonage" /> Aucun document d’urbanisme importé pour cette commune.
            </p>
          ) : (
            <p className="second">La parcelle ne recoupe aucune zone du PLU.</p>
          )
        ) : (
          <table className="tableau">
            <thead>
              <tr>
                <th>Zone</th>
                <th>Famille</th>
                <th className="nombre">Part</th>
                <th className="nombre">Surface</th>
              </tr>
            </thead>
            <tbody>
              {[...recouvrements, ...contacts].map((z, i) => (
                <tr key={i}>
                  <td>
                    <b>{z.libelle ?? "—"}</b>
                    {z.libelong && <div className="discret">{z.libelong}</div>}
                    {z.etat === "contact" && <div className="discret">simple contact de bord</div>}
                    {z.url_reglement ? (
                      <div>
                        <a href={z.url_reglement} target="_blank" rel="noopener noreferrer">
                          Règlement de la zone ↗
                        </a>
                        {z.date_validation && <span className="discret"> · validé le {date(z.date_validation)}</span>}
                      </div>
                    ) : (
                      z.reglement && <div className="discret">Règlement : {z.reglement}</div>
                    )}
                  </td>
                  <td>{z.famille}</td>
                  <td className="nombre">{pct(z.part_pct)}</td>
                  <td className="nombre">{m2Dixieme(z.intersection_m2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {documents.map((d) => (
          <p key={d.id ?? "doc"} className="second" style={{ marginBottom: 0 }}>
            {d.type_document ?? "Document"} : {d.titre ?? d.id}
            {d.date_version && ` · version du ${date(d.date_version)}`}
            {d.url && (
              <>
                {" · "}
                <a href={d.url} target="_blank" rel="noopener noreferrer">
                  Géoportail de l’urbanisme ↗
                </a>
              </>
            )}
          </p>
        ))}
      </Section>

      <Section titre="Risques" icone="risques" compte={risque === "inconnu" ? "INCONNU" : `${f.risques.length}`}>
        {risque === "inconnu" ? (
          <p>
            <Inconnu quoi="risque inondation" /> Aucune cartographie des zones inondables ne couvre la commune : ce n’est pas une absence de risque.
          </p>
        ) : (
          <Contraintes liste={f.risques} vide="Aucune zone inondable identifiée (TRI, PPRI) sur la parcelle." />
        )}
      </Section>

      <Section titre="Servitudes et prescriptions" icone="servitudes" compte={`${f.servitudes.length + f.prescriptions.length}`}>
        <Contraintes liste={[...f.servitudes, ...f.prescriptions]} vide="Aucune servitude ni prescription identifiée." />
      </Section>

      <Section titre="Bâti" icone="bati" compte={f.bati.etat === "inconnu" ? "INCONNU" : `${f.bati.batiments.length}`}>
        {f.bati.etat === "inconnu" ? (
          <p>
            <Inconnu quoi="bâti" /> Aucune source de bâti disponible pour cette commune.
          </p>
        ) : f.bati.batiments.length === 0 ? (
          <p className="second">Aucun bâtiment identifié (cadastre et BD TOPO).</p>
        ) : (
          f.bati.batiments.map((b, i) => (
            <div key={i} className="objet">
              <b>{b.nature ?? "Bâtiment"}</b> <span className="second">· {b.origine === "bdtopo" ? "BD TOPO" : "cadastre"}</span>
              <div className="src">
                {ETATS_OBJET[b.etat] ?? b.etat} · {m2Dixieme(b.intersection_m2)} ({pct(b.part_pct)}){b.date_source && ` · source du ${date(b.date_source)}`}
              </div>
            </div>
          ))
        )}
      </Section>

      <Section titre="Ventes DVF" icone="euro" compte={f.ventes.etat === "inconnu" ? "INCONNU" : `${f.ventes.mutations.length}`}>
        {f.ventes.etat === "inconnu" ? (
          <p>
            <Inconnu quoi="DVF" /> Transactions non disponibles pour cette commune.
          </p>
        ) : f.ventes.mutations.length === 0 ? (
          <p className="second">Aucune vente connue sur la parcelle dans DVF.</p>
        ) : (
          f.ventes.mutations.map((v) => (
            <div key={v.mutation_id} className="objet">
              <b>{date(v.date)}</b> · {v.nature} · {eur(v.valeur_fonciere)}
              {v.prix_m2_terrain != null && <span className="second"> · {eur(v.prix_m2_terrain)}/m² de terrain</span>}
              <div className="src">
                {v.nb_parcelles} parcelle{v.nb_parcelles > 1 ? "s" : ""}
                {v.types_locaux.length > 0 && ` · ${v.types_locaux.join(", ")}`}
                {v.avertissement && ` · ${v.avertissement}`}
              </div>
            </div>
          ))
        )}
        <p className="discret" style={{ marginBottom: 0 }}>
          Ventes passées seulement : DVF n’indique aucune mise en vente actuelle.
        </p>
      </Section>

      <Section titre="Détail de la note" icone="legende" compte={f.note ? `${f.note.detail.filter((d) => d.ponderation != null).length} critères` : undefined}>
        <DetailNote f={f} />
      </Section>

      <Section titre="Provenance" icone="provenance">
        <p className="second" style={{ margin: 0 }}>
          Version des données {f.version.donnees} ({f.version.versions_sources} versions de sources), dernière publication le{" "}
          {date(f.version.dernier_import, true)}. Note calculée le {date(f.note?.calcule_le, true)} ; poids {f.version.poids_version} (
          <span className="mono">{f.version.poids_empreinte}</span>).
        </p>
      </Section>
    </>
  );
}

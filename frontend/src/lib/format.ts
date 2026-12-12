// Mise en forme française des nombres et des dates.

const entier = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const dixieme = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const euros = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });

export const nombre = (x: number | null | undefined) => (x == null ? "—" : entier.format(x));
export const m2 = (x: number | null | undefined) => (x == null ? "—" : `${entier.format(x)} m²`);
/** m² au dixième, tels que rendus par l'API : un second arrondi à l'unité contredirait le verdict (3 974,5 → 3 975 au lieu de 3 974). */
export const m2Dixieme = (x: number | null | undefined) => (x == null ? "—" : `${dixieme.format(x).replace(/,0$/, "")} m²`);
export const pct = (x: number | null | undefined) => (x == null ? "—" : `${entier.format(x)} %`);
export const note = (x: number | null | undefined) => (x == null ? "—" : dixieme.format(x));
export const eur = (x: number | null | undefined) => (x == null ? "—" : euros.format(x));
export const points = (x: number | null | undefined) =>
  x == null ? "" : `${x > 0 ? "+" : x < 0 ? "−" : ""}${dixieme.format(Math.abs(x))}`;

/** Date ISO (avec ou sans heure) ou AAAAMMJJ (GPU) → « 11/12/2026 » ou « 11/12/2026 20:14 ». Autre format : rendu tel quel. */
export function date(x: string | null | undefined, avecHeure = false): string {
  if (!x) return "—";
  const compacte = /^(\d{4})(\d{2})(\d{2})$/.exec(x);
  const jourSeul = /^(\d{4})-(\d{2})-(\d{2})$/.exec(x); // sans heure : pas de conversion de fuseau
  const j = compacte ?? jourSeul;
  if (j) return `${j[3]}/${j[2]}/${j[1]}`;
  const d = new Date(x);
  if (Number.isNaN(d.getTime()) || !/^\d{4}-\d{2}-\d{2}/.test(x)) return x;
  const jour = d.toLocaleDateString("fr-FR", { day: "2-digit", month: "2-digit", year: "numeric" });
  if (!avecHeure || !x.includes("T")) return jour;
  return `${jour} ${d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}`;
}

/**
 * Millésime d'une source tel que l'import l'a lu (source_version.millesime), en date courte : date ISO → « 01/09/2026 »,
 * mois en fin de libellé (« geo-dvf 2025-12 ») → « 12/2025 », autre forme rendue telle quelle.
 */
export function millesime(x: string | null | undefined): string {
  if (!x) return "—";
  const mois = /(\d{4})-(\d{2})$/.exec(x);
  if (mois && !/\d{4}-\d{2}-\d{2}$/.test(x)) return `${mois[2]}/${mois[1]}`;
  return date(x);
}

/** Section et numéro cadastraux (« AR 703 »), plus lisibles que l'identifiant de 14 caractères. */
export function reference(section: string | null, numero: string | null, id: string): string {
  if (section && numero) return `${section.replace(/^0+(?=.)/, "")} ${numero}`;
  return id;
}

/**
 * Identifiant cadastral de 14 caractères découpé (code INSEE de la commune 5, préfixe 3, section 2, numéro 4 :
 * « idpar » des Fichiers fonciers, https://doc-datafoncier.cerema.fr/doc/export/131 ; l'`id` des parcelles Etalab
 * importées a cette forme, vérifié contre leurs colonnes section et numéro par e2e/survol.spec.ts). Sert là où seuls
 * l'identifiant et la note sont connus (carte). Autre forme : null.
 */
export function decouperId(id: string): { codeInsee: string; reference: string } | null {
  const m = /^(\w{5})\w{3}(\w{2})(\d{4})$/.exec(id);
  if (!m) return null;
  return { codeInsee: m[1], reference: reference(m[2], m[3].replace(/^0+(?=.)/, ""), id) };
}

/** Dates d'une ligne de la note : une par source, séparées par « ; » (scoring/note.py). */
export const dates = (x: string) => x.split(" ; ").map((d) => date(d)).join(" ; ");

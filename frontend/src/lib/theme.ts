// Thèmes de couleur de l'interface : Blanc (défaut), Noir et trois teintes courantes. Le thème choisi est posé sur
// <html data-theme> (variables de globals.css, une règle par thème) et gardé dans ce navigateur (localStorage).
// SCRIPT_THEME le pose avant le premier affichage (layout.tsx) : la page ne s'ouvre pas en blanc pour changer ensuite.

export const THEMES = [
  { id: "blanc", libelle: "Blanc" },
  { id: "noir", libelle: "Noir" },
  { id: "bleu", libelle: "Bleu" },
  { id: "vert", libelle: "Vert" },
  { id: "violet", libelle: "Violet" },
] as const;

export type IdTheme = (typeof THEMES)[number]["id"];

export const THEME_DEFAUT: IdTheme = "blanc";
const CLE = "uniwork-immo.theme";
const IDS: readonly string[] = THEMES.map((t) => t.id);

export function estTheme(v: unknown): v is IdTheme {
  return typeof v === "string" && IDS.includes(v);
}

/** Thème affiché : celui que SCRIPT_THEME ou appliquerTheme a posé sur <html>, sinon le thème par défaut. */
export function lireTheme(): IdTheme {
  const t = document.documentElement.dataset.theme;
  return estTheme(t) ? t : THEME_DEFAUT;
}

/** Change le thème tout de suite et le garde pour les prochaines ouvertures (navigation privée : ce seul onglet). */
export function appliquerTheme(id: IdTheme) {
  document.documentElement.dataset.theme = id;
  try {
    localStorage.setItem(CLE, id);
  } catch {
    // stockage refusé par le navigateur : le thème vaut pour la page ouverte
  }
}

/** Script en ligne du <head> : relit le thème gardé avant que la page ne s'affiche. */
export const SCRIPT_THEME =
  `try{var t=localStorage.getItem(${JSON.stringify(CLE)});` +
  `if(${JSON.stringify(IDS)}.indexOf(t)>=0)document.documentElement.dataset.theme=t}catch(e){}`;

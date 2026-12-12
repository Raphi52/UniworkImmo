// Appels à l'API, toujours par le relais /api de Next (même origine : le cookie de session httpOnly suit).

export class ErreurApi extends Error {
  constructor(
    public statut: number,
    message: string,
  ) {
    super(message);
  }
}

function detail(corps: unknown, statut: number): string {
  const d = (corps as { detail?: unknown } | null)?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d.length) {
    return d
      .map((e) => {
        const x = e as { msg?: string; loc?: unknown[] };
        const champ = Array.isArray(x.loc) ? x.loc.filter((l) => l !== "body").join(".") : "";
        return champ ? `${champ} : ${x.msg}` : (x.msg ?? String(e));
      })
      .join(" ; ");
  }
  if (statut === 502 || statut === 503 || statut === 504) return "API injoignable : le serveur de l'API ne répond pas.";
  return `erreur ${statut}`;
}

/** Redirection déjà lancée : les autres 401 de la même page (appels simultanés) ne la relancent pas. */
let redirectionLancee = false;

/**
 * Une session expirée renvoie vers la connexion, en gardant la page à rouvrir. Rechargement complet voulu : l'état de
 * l'ancienne session est jeté. Une seule fois par page : une seconde navigation annulerait la première (constaté :
 * deux 401 simultanés sur /couverture, deux chargements de /connexion, le second effaçait la saisie du premier).
 */
function versConnexion() {
  if (redirectionLancee || typeof window === "undefined" || window.location.pathname.startsWith("/connexion")) return;
  redirectionLancee = true;
  const suite = encodeURIComponent(window.location.pathname + window.location.search);
  window.location.assign(new URL(`/connexion?suite=${suite}`, window.location.origin));
}

/**
 * Options d'un appel : `json` (corps), `action` (identifiant d'un geste volontaire de l'utilisateur, envoyé en en-tête
 * X-Action-Id : l'API en tire au plus UN événement d'usage, même si la requête est rejouée avec le même identifiant).
 */
export type OptionsAppel = RequestInit & { json?: unknown; action?: string };

export async function appel(chemin: string, init?: OptionsAppel): Promise<Response> {
  const { json, action, ...reste } = init ?? {};
  const entetes = new Headers(reste.headers);
  if (json !== undefined && !entetes.has("Content-Type")) entetes.set("Content-Type", "application/json");
  if (action) entetes.set("X-Action-Id", action);
  let r: Response;
  try {
    r = await fetch(`/api${chemin}`, {
      ...reste,
      credentials: "same-origin",
      headers: entetes,
      body: json === undefined ? reste.body : JSON.stringify(json),
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ErreurApi(0, "API injoignable : vérifiez que le serveur de l'API est lancé.");
  }
  if (r.status === 401 && !chemin.startsWith("/auth/connexion")) versConnexion();
  if (!r.ok) {
    let corps: unknown = null;
    try {
      corps = await r.json();
    } catch {
      /* corps non JSON (relais en panne) : message générique selon le statut */
    }
    throw new ErreurApi(r.status, detail(corps, r.status));
  }
  return r;
}

export async function lireJson<T>(chemin: string, init?: OptionsAppel): Promise<T> {
  return (await appel(chemin, init)).json() as Promise<T>;
}

/** Enregistre le fichier rendu par l'API sous le nom de son Content-Disposition ; rend la réponse (ses en-têtes). */
export async function telecharger(chemin: string, nomParDefaut: string, init?: OptionsAppel): Promise<Response> {
  const r = await appel(chemin, init);
  const nom = /filename="([^"]+)"/.exec(r.headers.get("Content-Disposition") ?? "")?.[1] ?? nomParDefaut;
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = nom;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
  return r;
}

// --- Statistiques d'usage (tableau de bord des administrateurs) --------------------------------------------------
// L'API compte elle-même chaque geste abouti (identité tirée de la session) ; l'interface ne fait que marquer les
// gestes VOLONTAIRES d'un identifiant. Une requête technique (page suivante, poids déplacés, relance, points de la
// carte, tuiles, fiche relue avec d'autres poids) n'en porte pas et ne compte pas.

/** D'où une fiche est ouverte : liste du résultat, carte, signe d'une parcelle suivie, ou ailleurs. */
export type OrigineFiche = "liste" | "carte" | "suivi" | "autre";

/** Un geste volontaire : son identifiant, gardé tel quel si la requête est rejouée. */
export interface Geste {
  action: string;
  origine: OrigineFiche;
}

/** Identifiant d'un geste volontaire (UUID v4). */
export function nouvelleAction(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  // Page servie en http hors du poste (adresse du réseau local) : randomUUID n'existe qu'en contexte sécurisé.
  const o = crypto.getRandomValues(new Uint8Array(16));
  o[6] = (o[6] & 0x0f) | 0x40;
  o[8] = (o[8] & 0x3f) | 0x80;
  const h = Array.from(o, (b) => b.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

/**
 * Sélection explicite sur la carte qui n'a PAS ouvert de fiche (geste visuel : aucune requête métier ne le porte).
 * Même identifiant que le geste : si la fiche s'est ouverte malgré tout, l'API garde le seul fiche_open. Jamais
 * bloquant : une panne de la collecte ne se voit pas à l'écran.
 */
export function signalerSelectionCarte(action: string): void {
  appel("/usage/evenement", { method: "POST", json: { type: "map_select" }, action }).catch(() => undefined);
}

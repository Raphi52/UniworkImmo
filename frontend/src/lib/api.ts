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

export async function appel(chemin: string, init?: RequestInit & { json?: unknown }): Promise<Response> {
  const { json, ...reste } = init ?? {};
  let r: Response;
  try {
    r = await fetch(`/api${chemin}`, {
      ...reste,
      credentials: "same-origin",
      headers: json === undefined ? reste.headers : { "Content-Type": "application/json", ...reste.headers },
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

export async function lireJson<T>(chemin: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  return (await appel(chemin, init)).json() as Promise<T>;
}

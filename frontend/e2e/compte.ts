// Compte local des tests de bout en bout : créé une fois par la commande de l'API (python -m app creer-compte),
// mot de passe aléatoire gardé dans .local\e2e-compte.json (ignoré par git), jamais affiché.
import { spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

export const RACINE = path.resolve(__dirname, "..", "..");
const FICHIER = path.join(RACINE, ".local", "e2e-compte.json");
export const IDENTIFIANT = "recette-e2e";

export interface Compte {
  identifiant: string;
  mot_de_passe: string;
}

export function lireCompte(): Compte {
  return JSON.parse(readFileSync(FICHIER, "utf8")) as Compte;
}

export default async function preparerCompte() {
  if (existsSync(FICHIER)) return;
  const env = path.join(RACINE, ".local", "env");
  const python = path.join(env, process.platform === "win32" ? "python.exe" : "bin/python");
  const motDePasse = randomBytes(18).toString("base64url");
  const sep = process.platform === "win32" ? ";" : ":";
  const r = spawnSync(python, ["-m", "app", "creer-compte", IDENTIFIANT, "--role", "utilisateur", "--mot-de-passe-stdin"], {
    cwd: RACINE,
    input: `${motDePasse}\n`,
    encoding: "utf8",
    env: {
      ...process.env,
      PYTHONPATH: path.join(RACINE, "backend"),
      PYTHONUTF8: "1",
      PATH: [env, path.join(env, "Library", "bin"), process.env.PATH].join(sep),
    },
  });
  if (r.status !== 0) {
    throw new Error(
      `création du compte ${IDENTIFIANT} impossible (code ${r.status}) : ${r.stderr.trim()}. ` +
        `S'il existe déjà sans ${FICHIER}, le supprimer de la table app.compte ou recréer ce fichier.`,
    );
  }
  mkdirSync(path.dirname(FICHIER), { recursive: true });
  writeFileSync(FICHIER, JSON.stringify({ identifiant: IDENTIFIANT, mot_de_passe: motDePasse }), "utf8");
}

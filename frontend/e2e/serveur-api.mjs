// Lance l'API du lot 2 pour les tests Playwright : python de .local\env, PYTHONPATH=backend, base de .env.
// Prérequis : « .\scripts\env.ps1 start » (PostgreSQL démarré, .env écrit). Usage : node e2e/serveur-api.mjs
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const racine = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const env = path.join(racine, ".local", "env");
const python = path.join(env, process.platform === "win32" ? "python.exe" : "bin/python");
if (!existsSync(python)) {
  console.error(`python introuvable (${python}) : lancer d'abord .\\scripts\\env.ps1 install puis start`);
  process.exit(2);
}
const sep = process.platform === "win32" ? ";" : ":";
const enfant = spawn(
  python,
  // --timeout-keep-alive 130 : au-delà des 5 s de l'agent HTTP de Node (relais /api de Next) et des 2 min de Caddy ;
  // à 5 s (défaut d'uvicorn), une connexion réutilisée à l'instant où uvicorn la ferme est coupée (ECONNRESET).
  ["-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", process.env.UNIWORK_API_PORT ?? "8000",
    "--timeout-keep-alive", "130"],
  {
    cwd: racine,
    stdio: "inherit",
    env: {
      ...process.env,
      PYTHONPATH: path.join(racine, "backend"),
      PYTHONUTF8: "1",
      PATH: [env, path.join(env, "Library", "bin"), path.join(env, "Scripts"), process.env.PATH].join(sep),
    },
  },
);
for (const s of ["SIGINT", "SIGTERM"]) process.on(s, () => enfant.kill());
enfant.on("exit", (code) => process.exit(code ?? 0));

// `next build` / `next start` toujours en NODE_ENV=production : un NODE_ENV=development hérité du terminal
// (constaté : posé par le processus hôte qui lance les commandes) fait échouer la compilation de production.
// Usage : node scripts/next-prod.mjs build|start [options de next]
import { spawn } from "node:child_process";
import { createRequire } from "node:module";

const next = createRequire(import.meta.url).resolve("next/dist/bin/next");
const enfant = spawn(process.execPath, [next, ...process.argv.slice(2)], {
  stdio: "inherit",
  env: { ...process.env, NODE_ENV: "production" },
});
for (const s of ["SIGINT", "SIGTERM"]) process.on(s, () => enfant.kill(s));
enfant.on("exit", (code) => process.exit(code ?? 1));

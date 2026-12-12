"""Toute la suite de tests, backend et frontend, puis son compte rendu dans docs/rapports/tests.md.

  python -m recette.rapport_tests [--sans-docker] [--seulement backend,recette,infra,typecheck,lint,e2e]

Suites (dans cet ordre) :
- backend : ``python -m pytest backend`` (ingestion, note, API ; base uniwork_test et Tours en lecture) ;
- recette : ``python -m pytest backend/recette`` (fonctions des scripts de recette) ;
- infra : ``python -m pytest infra/tests`` (sauvegarde et restauration, locale et pile Docker) ;
- typecheck et lint de l'interface : ``npm run typecheck``, ``npm run lint`` ;
- e2e : ``npx playwright test`` (tous les projets : parcours, captures, quotidien, mobile, lot8, final), qui
  régénère aussi les captures de docs/captures/ et docs/captures/final/.
Chaque sortie complète est gardée dans .local/recette/tests-<suite>.log ; le rapport en reprend le bilan, les
tests en échec et les tests sautés (avec leur raison). Code de sortie : 0 si toutes les suites sont vertes.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from recette.commun import RACINE_DEPOT, fr, md

JOURNAUX = RACINE_DEPOT / ".local" / "recette"
FRONTEND = RACINE_DEPOT / "frontend"
DOCKER_BIN = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "DockerDesktop" / "resources" / "bin"


@dataclass
class Suite:
    nom: str
    commande: list[str]
    dossier: Path
    description: str
    code: int | None = None
    duree_s: float = 0.0
    bilan: str = ""
    echecs: list[str] = field(default_factory=list)
    sautes: list[str] = field(default_factory=list)
    compte: dict[str, int] = field(default_factory=dict)


def suites(sans_docker: bool) -> list[Suite]:
    py = [sys.executable, "-m", "pytest"]
    npm = "npm.cmd" if os.name == "nt" else "npm"
    npx = "npx.cmd" if os.name == "nt" else "npx"
    infra = py + ["infra/tests", "-v", "-rs"] + (["-k", "not docker"] if sans_docker else [])
    return [
        Suite("backend", py + ["backend", "-q", "-rs", "-p", "no:cacheprovider"], RACINE_DEPOT,
              "ingestion, croisements, note, DVF, API (comptes, recherche, fiche, tuiles, exports, suivi, PDF)"),
        Suite("recette", py + ["backend/recette", "-q", "-rs", "-p", "no:cacheprovider"], RACINE_DEPOT,
              "fonctions des scripts de recette (seuil de bruit, p95, tirage)"),
        Suite("infra", infra, RACINE_DEPOT, "sauvegarde et restauration (scripts PowerShell), locale"
              + ("" if sans_docker else " et pile Docker")),
        Suite("typecheck", [npm, "run", "typecheck"], FRONTEND, "interface : types TypeScript (tsc --noEmit)"),
        Suite("lint", [npm, "run", "lint"], FRONTEND, "interface : ESLint, 0 avertissement toléré"),
        Suite("e2e", [npx, "playwright", "test"], FRONTEND,
              "parcours de bout en bout sur la vraie base (Chromium), ordinateur et téléphone, captures comprises"),
    ]


def lancer(s: Suite) -> None:
    journal = JOURNAUX / f"tests-{s.nom}.log"
    journal.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PYTHONPATH": str(RACINE_DEPOT / "backend"), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
           "FORCE_COLOR": "0", "NO_COLOR": "1", "CI": ""}
    if DOCKER_BIN.exists():
        env["PATH"] = str(DOCKER_BIN) + os.pathsep + env.get("PATH", "")
    t0 = time.monotonic()
    with journal.open("w", encoding="utf-8", errors="replace") as f:
        p = subprocess.run(s.commande, cwd=s.dossier, env=env, stdout=f, stderr=subprocess.STDOUT, text=True,
                           encoding="utf-8", errors="replace")
    s.duree_s = time.monotonic() - t0
    s.code = p.returncode
    texte = journal.read_text(encoding="utf-8", errors="replace")
    analyser(s, texte)


def analyser(s: Suite, texte: str) -> None:
    texte = re.sub(r"\x1b\[[0-9;]*m", "", texte)
    if s.nom in ("backend", "recette", "infra"):
        m = re.findall(r"^=*\s*((?:\d+ \w+(?:, )?)+) in [\d.]+s", texte, re.M)
        s.bilan = m[-1] if m else "(bilan pytest illisible)"
        for n, mot in re.findall(r"(\d+) (passed|failed|skipped|error|errors|xfailed|deselected)", s.bilan):
            s.compte[mot] = int(n)
        s.echecs = re.findall(r"^(?:FAILED|ERROR) (.+)$", texte, re.M)
        s.sautes = re.findall(r"^SKIPPED \[\d+\] (.+)$", texte, re.M)
    elif s.nom == "e2e":
        for mot in ("passed", "failed", "flaky", "skipped", "did not run"):
            m = re.search(rf"^\s*(\d+) {mot}", texte, re.M)
            if m:
                s.compte[mot] = int(m.group(1))
        s.bilan = ", ".join(f"{n} {k}" for k, n in s.compte.items()) or "(bilan Playwright illisible)"
        s.echecs = re.findall(r"^\s*\d+\) (\[.+?\] › .+)$", texte, re.M)
        s.tests = re.findall(r"^\s*(?:ok|✓)\s+\d+\s+(\[.+?\] › .+?)(?: \(\d.*\))?$", texte, re.M)
    else:
        s.bilan = "aucune erreur" if s.code == 0 else "erreurs (voir le journal)"
        s.echecs = [l for l in texte.splitlines() if re.search(r"error|warning", l, re.I)][:20] if s.code else []


def tests_e2e() -> list[tuple[str, str]]:
    """(projet, titre) de chaque test Playwright, lus par ``playwright test --list`` (pas recopiés à la main)."""
    npx = "npx.cmd" if os.name == "nt" else "npx"
    p = subprocess.run([npx, "playwright", "test", "--list"], cwd=FRONTEND, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return re.findall(r"^\s*\[(\w+)\] › (.+)$", p.stdout, re.M)


def rapport(liste: list[Suite], debut: datetime, e2e: list[tuple[str, str]], args) -> str:
    vert = all(s.code == 0 for s in liste)
    o = [
        "# Tests — toute la suite, backend et frontend",
        "",
        f"Produit par `python -m recette.rapport_tests{' --sans-docker' if args.sans_docker else ''}` le "
        f"{debut:%d/%m/%Y à %H:%M}, sur le poste de développement (base locale `uniwork` : 54 communes ; "
        "base de test `uniwork_test`). Journaux complets : `.local/recette/tests-<suite>.log`.",
        "",
        f"**Résultat : {'toutes les suites sont vertes' if vert else 'AU MOINS UNE SUITE EST ROUGE'}.**",
        "",
        md(["suite", "commande", "ce qu'elle couvre", "code", "bilan", "durée"],
           [[s.nom, "`" + " ".join(_court(c) for c in s.commande) + "`", s.description,
             "✅ 0" if s.code == 0 else f"❌ {s.code}", s.bilan, f"{fr(s.duree_s)} s"] for s in liste]),
        "",
    ]
    for s in liste:
        if s.echecs:
            o += [f"## Échecs — {s.nom}", "", *[f"- {e}" for e in s.echecs[:40]], ""]
    sautes = [(s.nom, x) for s in liste for x in s.sautes]
    o += ["## Tests sautés", ""]
    o += [f"- {n} : {x}" for n, x in sautes] or ["Aucun."]
    if e2e:
        o += ["", "## Parcours de bout en bout (Playwright)", "",
              md(["projet", "test"], [[p, t] for p, t in e2e])]
    fichiers = sorted((RACINE_DEPOT / "backend" / "tests").rglob("test_*.py"))
    o += ["", "## Fichiers de tests backend", "",
          ", ".join(f"`{f.relative_to(RACINE_DEPOT / 'backend').as_posix()}`" for f in fichiers) + ".", ""]
    o += [
        "## Correspondance avec la recette du dossier (page 8)",
        "",
        md(["critère du dossier", "preuve"], [
            ["Couverture : 54 communes, couches couvertes et manquantes, aucune erreur silencieuse",
             "`python -m recette.couverture` → `docs/rapports/couverture.md` ; tests `ingestion/test_resilience.py`, "
             "`ingestion/test_rnu.py`, `api/test_communes_couverture.py`"],
            ["Exactitude : 30 parcelles stratifiées comparées aux sources officielles",
             "`python -m recette.exactitude` → `docs/rapports/exactitude.md`"],
            ["Filtres : bornes 500/5 000, zones multiples, intersections, absence de bâti, inconnus, combinaisons, "
             "aucun doublon", "`api/test_recherche.py`, `api/test_tours.py`, `test_scoring.py`"],
            ["DVF : mutation multi-parcelles, date et valeur, prix non dupliqué",
             "`test_dvf.py` ; comparaison en ligne des mutations dans `exactitude.md`"],
            ["Performance : p95 ≤ 3 s à chaud, ≤ 5 s à froid, 54 communes, 30 requêtes, 5 utilisateurs",
             "`python -m recette.perf` → `docs/rapports/performance.md`"],
            ["Export / résilience : total exporté cohérent, panne source et import invalide sans perte, restauration",
             "`api/test_export.py`, `ingestion/test_resilience.py`, `infra/tests` (sauvegarde et restauration), "
             "`docs/rapports/restauration.md`"],
        ]),
        "",
    ]
    return "\n".join(o)


def _court(c: str) -> str:
    return "python" if c == sys.executable else c


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sans-docker", action="store_true", help="sauter les tests de la pile Docker")
    ap.add_argument("--seulement", default="", help="suites à lancer, séparées par des virgules")
    ap.add_argument("--sortie", default=str(RACINE_DEPOT / "docs" / "rapports" / "tests.md"))
    args = ap.parse_args(argv)
    debut = datetime.now()
    choix = {x.strip() for x in args.seulement.split(",") if x.strip()}
    liste = [s for s in suites(args.sans_docker) if not choix or s.nom in choix]
    if shutil.which("npm") is None and shutil.which("npm.cmd") is None:
        print("[tests] npm introuvable : Node.js 20 requis pour l'interface", file=sys.stderr)
        return 2
    for s in liste:
        print(f"[tests] {s.nom} : {' '.join(_court(c) for c in s.commande)}", flush=True)
        lancer(s)
        print(f"[tests] {s.nom} : code {s.code}, {s.bilan}, {fr(s.duree_s)} s", flush=True)
    e2e = tests_e2e() if any(s.nom == "e2e" for s in liste) else []
    texte = rapport(liste, debut, e2e, args)
    sortie = Path(args.sortie)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(texte, encoding="utf-8", newline="\n")
    print(f"[tests] rapport : {sortie}")
    return 0 if all(s.code == 0 for s in liste) else 1


if __name__ == "__main__":
    raise SystemExit(main())

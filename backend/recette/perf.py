"""Recette de performance (dossier v1.0, page 8) : 30 requêtes représentatives sur les 54 communes,
5 utilisateurs simulés en parallèle, p95 à FROID puis à CHAUD, sur la machine décrite dans le rapport.

  python -m recette.perf [--passes-chaudes 3] [--sans-redemarrage] [--port 8011]

Déroulé :
1. arrête l'API de mesure si elle tourne, REDÉMARRE PostgreSQL (``scripts\\env.ps1 stop`` puis ``start`` :
   cache partagé de PostgreSQL vidé) et lance une API neuve (uvicorn, un processus, comme la pile Docker) ;
2. passe à FROID : les 5 utilisateurs jouent chacun les 30 requêtes, dans leur propre ordre, dès que
   l'API répond (150 mesures) ;
3. passes à CHAUD : la même chose ``--passes-chaudes`` fois (450 mesures par défaut).
Chaque mesure couvre l'envoi et la lecture COMPLÈTE de la réponse. Toute réponse inattendue (statut, corps
vide) est comptée en erreur et fait échouer la recette : aucune erreur silencieuse.

Limite (dite dans le rapport) : le cache disque de Windows n'est pas vidé — il faut les droits
administrateur ; « à froid » = PostgreSQL et API redémarrés, pas le poste.

Codes de sortie : 0 cibles tenues (p95 chaud ≤ 3 s, froid ≤ 5 s, aucune erreur) ; 1 sinon.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import secrets
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import text

from recette.commun import RACINE_DEPOT, fr, machine, md, moteur

CIBLE_CHAUD_S, CIBLE_FROID_S = 3.0, 5.0
UTILISATEURS = 5
COMPTE = RACINE_DEPOT / ".local" / "recette" / "perf-compte.json"
IDENTIFIANT = "recette-perf"

SCENARIO = {  # scénario de référence du dossier (page 3)
    "surface": {"min_m2": 500, "max_m2": 5000},
    "zonage": {"familles": ["U", "AU"], "mode": "couverture", "couverture_min_pct": 100},
    "bati": "sans",
    "contraintes": [{"type": "zone_risque", "categorie": "inondation", "presence": "exclure"}],
}
POIDS_MARCHE = {"surface_utile": 25, "absence_bati": 20, "risques": 15, "forme": 5, "marche": 35,
                "penalite_inconnu": 8}


@dataclass(frozen=True)
class Requete:
    nom: str
    famille: str  # recherche, carte, fiche, tuile, autre
    methode: str
    chemin: str
    corps: dict | None = None
    statut: int = 200


def tuile(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 2**z
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)
    return x, y


def construire_requetes(conn) -> tuple[list[Requete], dict[str, Any]]:
    """Les 30 requêtes, avec des identifiants et positions lus dans la base (déterministes)."""
    def un(sql: str, **p) -> Any:
        return conn.execute(text(sql), p).first()

    top = un("SELECT parcelle_id FROM parcelle_note WHERE poids_version = 'defaut-v1' ORDER BY note DESC, parcelle_id LIMIT 1")[0]
    rnu = un("SELECT id FROM parcelle WHERE code_insee = '37056' ORDER BY md5(id) LIMIT 1")[0]
    grande = un("SELECT id FROM parcelle WHERE contenance_m2 > 50000 ORDER BY md5(id) LIMIT 1")[0]
    autre = un("SELECT id FROM parcelle WHERE code_insee = '37122' ORDER BY md5(id) LIMIT 1")[0]

    def centre(insee: str) -> tuple[float, float]:
        r = un("SELECT ST_X(c), ST_Y(c) FROM (SELECT ST_Transform(ST_PointOnSurface(geom), 4326) c FROM commune "
               "WHERE code_insee = :i) s", i=insee)
        return float(r[0]), float(r[1])

    tours, joue, monts = centre("37261"), centre("37122"), centre("37159")
    plateau = [r[0] for r in conn.execute(text(
        "SELECT DISTINCT p.code_insee FROM parcelle_note n JOIN parcelle p ON p.id = n.parcelle_id "
        "WHERE n.poids_version = 'defaut-v1' AND n.composantes->'risques'->>'etat' = 'inconnu' ORDER BY 1"))]
    toutes = [r[0] for r in conn.execute(text("SELECT code_insee FROM commune ORDER BY 1"))]
    dix = toutes[::5][:10]
    t14, t15, t16 = tuile(*tours, 14), tuile(*joue, 15), tuile(*monts, 16)
    s = "/parcelles/search"
    R = Requete
    liste = [
        R("recherche scénario de référence, 54 communes, page 1", "recherche", "POST", s, {**SCENARIO}),
        R("recherche scénario, page 5", "recherche", "POST", s, {**SCENARIO, "page": 5}),
        R("recherche scénario, 200 lignes", "recherche", "POST", s, {**SCENARIO, "taille": 200}),
        R("recherche sans filtre, 54 communes (307 530 parcelles triées)", "recherche", "POST", s, {}),
        R("recherche sans filtre, page 100", "recherche", "POST", s, {"page": 100}),
        R("recherche scénario, Tours", "recherche", "POST", s, {**SCENARIO, "communes": ["37261"]}),
        R("recherche zone AU (intersection), Joué-lès-Tours", "recherche", "POST", s,
          {"communes": ["37122"], "zonage": {"familles": ["AU"], "mode": "intersection"}}),
        R("recherche 8 communes à risque INCONNU, exploration", "recherche", "POST", s,
          {**SCENARIO, "communes": plateau, "mode": "exploration"}),
        R("recherche 8 communes à risque INCONNU, strict", "recherche", "POST", s, {**SCENARIO, "communes": plateau}),
        R("recherche poids personnalisés (marché 35), 54 communes", "recherche", "POST", s,
          {**SCENARIO, "poids": POIDS_MARCHE}),
        R("recherche avec ventes DVF, 54 communes", "recherche", "POST", s, {"ventes": "avec", "bati": "sans"}),
        R("recherche grandes parcelles A/N 5 000–20 000 m²", "recherche", "POST", s,
          {"surface": {"min_m2": 5000, "max_m2": 20000}, "zonage": {"familles": ["A", "N"]}}),
        R("recherche servitude AC1 exigée", "recherche", "POST", s,
          {"contraintes": [{"type": "servitude", "categorie": "AC1", "presence": "exiger"}]}),
        R("recherche dans une emprise (centre de Tours)", "recherche", "POST", s,
          {**SCENARIO, "emprise": {"ouest": tours[0] - 0.03, "sud": tours[1] - 0.02, "est": tours[0] + 0.03,
                                   "nord": tours[1] + 0.02}}),
        R("recherche sous-zones UB et UC, 10 communes", "recherche", "POST", s,
          {"communes": dix, "zonage": {"sous_zones": ["UB", "UC"]}}),
        R("recherche 500–5 000 m² hors zone inondable (contact compris)", "recherche", "POST", s,
          {"surface": {"min_m2": 500, "max_m2": 5000},
           "contraintes": [{"type": "zone_risque", "categorie": "inondation", "presence": "exclure", "seuil": "contact"}]}),
        R("points du scénario, 54 communes (carte)", "carte", "POST", "/parcelles/points", {**SCENARIO}),
        R("points sans filtre, 54 communes (50 000 premiers)", "carte", "POST", "/parcelles/points", {}),
        R("points sans filtre, Tours", "carte", "POST", "/parcelles/points", {"communes": ["37261"]}),
        R(f"fiche {top} (meilleure note)", "fiche", "GET", f"/parcelles/{top}"),
        R(f"fiche {rnu} (commune au RNU)", "fiche", "GET", f"/parcelles/{rnu}"),
        R(f"fiche {autre} avec poids personnalisés", "fiche", "GET",
          f"/parcelles/{autre}?poids=" + httpx.QueryParams({"x": json.dumps(POIDS_MARCHE)})["x"]),
        R(f"fiche {grande} (plus de 5 ha)", "fiche", "GET", f"/parcelles/{grande}"),
        R(f"tuile z14 {t14[0]}/{t14[1]} (Tours)", "tuile", "GET", f"/map/tiles/14/{t14[0]}/{t14[1]}"),
        R(f"tuile z15 {t15[0]}/{t15[1]} (Joué-lès-Tours)", "tuile", "GET", f"/map/tiles/15/{t15[0]}/{t15[1]}"),
        R(f"tuile z16 {t16[0]}/{t16[1]} (Montbazon)", "tuile", "GET", f"/map/tiles/16/{t16[0]}/{t16[1]}"),
        R("autour de moi, 300 m (Tours)", "autre", "POST", "/parcelles/proches",
          {"lon": tours[0], "lat": tours[1], "rayon_m": 300}),
        R("liste des communes", "autre", "GET", "/communes"),
        R("couverture des 54 communes", "autre", "GET", "/couverture"),
        R("export CSV du scénario, Joué-lès-Tours", "autre", "POST", "/exports",
          {"filtres": {**SCENARIO, "communes": ["37122"]}, "format": "csv"}),
    ]
    assert len(liste) == 30, len(liste)
    return liste, {"plateau": plateau}


# --- compte et API ----------------------------------------------------------------------------------------

def compte() -> dict[str, str]:
    """Compte local dédié à la mesure, créé une fois (mot de passe aléatoire dans .local, jamais affiché)."""
    if COMPTE.exists():
        return json.loads(COMPTE.read_text(encoding="utf-8"))
    mdp = secrets.token_urlsafe(18)
    r = subprocess.run([sys.executable, "-m", "app", "creer-compte", IDENTIFIANT, "--role", "utilisateur",
                        "--mot-de-passe-stdin"], input=mdp + "\n", text=True, capture_output=True, cwd=RACINE_DEPOT,
                       env={**os.environ, "PYTHONPATH": str(RACINE_DEPOT / "backend"), "PYTHONUTF8": "1"})
    if r.returncode != 0:
        raise SystemExit(f"création du compte {IDENTIFIANT} impossible (code {r.returncode}) : {r.stderr.strip()}")
    COMPTE.parent.mkdir(parents=True, exist_ok=True)
    COMPTE.write_text(json.dumps({"identifiant": IDENTIFIANT, "mot_de_passe": mdp}), encoding="utf-8")
    return {"identifiant": IDENTIFIANT, "mot_de_passe": mdp}


def autres_charges() -> str:
    """Ce qui tourne à côté de la mesure et peut la perturber (pile Docker de l'exploitation)."""
    docker = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "DockerDesktop" / "resources" / "bin" / "docker.exe"
    if not docker.exists():
        return "aucune pile Docker installée"
    try:
        r = subprocess.run([str(docker), "ps", "--format", "{{.Names}}"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return "état de Docker illisible"
    noms = [n for n in r.stdout.split() if n]
    if r.returncode != 0 or not noms:
        return "pile Docker arrêtée"
    return (f"pile Docker démarrée à côté, au repos ({len(noms)} conteneurs : {', '.join(noms)}), avec sa propre base : "
            "elle ne sert aucune requête de la mesure")


# Programmes de la mesure elle-même (base, API et client Python, PowerShell d'env.ps1) : pas une charge « à côté ».
PROGRAMMES_DE_LA_MESURE = {"postgres", "python", "powershell", "idle", "system"}


def cpu_par_programme() -> dict[str, float]:
    """Temps processeur cumulé (s) de chaque programme du poste, par nom (Windows : Get-Process). Vide ailleurs."""
    if os.name != "nt":
        return {}
    ps = ("Get-Process | Where-Object { $_.CPU } | Group-Object Name | ForEach-Object { [pscustomobject]@{ "
          "n = $_.Name; s = ($_.Group | Measure-Object CPU -Sum).Sum } } | ConvertTo-Json -Compress")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=60)
        return {d["n"]: float(d["s"]) for d in json.loads(r.stdout or "[]")}
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return {}


def charge_a_cote(avant: dict[str, float], apres: dict[str, float], duree_s: float) -> str:
    """Les autres programmes qui ont occupé le processeur pendant la mesure, en cœurs moyens (lot 9 : un jeu
    occupait 5 à 8 cœurs pendant la recette et doublait les temps de requêtes que rien n'avait changées)."""
    if not avant or not apres or duree_s <= 0:
        return "non mesurée (Get-Process illisible)"
    coeurs = {n: (s - avant.get(n, 0.0)) / duree_s for n, s in apres.items()
              if n.lower() not in PROGRAMMES_DE_LA_MESURE}
    gros = sorted(((c, n) for n, c in coeurs.items() if c >= 0.25), reverse=True)[:4]
    if not gros:
        return "aucun autre programme au-delà d'un quart de cœur pendant la mesure"
    total = sum(c for c in coeurs.values() if c > 0)
    effet = "les temps mesurés en sont allongés" if total >= 2 else "charge faible"
    return (f"{fr(total, 1)} {'cœurs occupés' if total >= 2 else 'cœur occupé'} en moyenne par d'autres programmes "
            "pendant la mesure (" + ", ".join(f"{n} {fr(c, 1)}" for c, n in gros) + f") : {effet}")


def env_ps1(action: str) -> None:
    # PowerShell écrit dans la page de code de la console, pas en UTF-8 : sans errors="replace", un accent de sa
    # sortie faisait planter le fil de lecture (UnicodeDecodeError dans le journal de chaque mesure).
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                        str(RACINE_DEPOT / "scripts" / "env.ps1"), action], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", cwd=RACINE_DEPOT, timeout=300)
    if r.returncode != 0:
        raise SystemExit(f"env.ps1 {action} : code {r.returncode}\n{r.stdout}\n{r.stderr}")


def lancer_api(port: int, journal: Path) -> subprocess.Popen:
    env = {**os.environ, "PYTHONPATH": str(RACINE_DEPOT / "backend"), "PYTHONUTF8": "1"}
    sortie = journal.open("w", encoding="utf-8")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host",
                             "127.0.0.1", "--port", str(port), "--timeout-keep-alive", "130", "--log-level", "warning"],
                            cwd=RACINE_DEPOT, env=env, stdout=sortie, stderr=subprocess.STDOUT)
    debut = time.monotonic()
    while time.monotonic() - debut < 120:
        if proc.poll() is not None:
            raise SystemExit(f"l'API s'est arrêtée au démarrage (code {proc.returncode}), voir {journal}")
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health", timeout=5).status_code == 200:
                return proc
        except httpx.TransportError:
            pass
        time.sleep(0.2)
    proc.kill()
    raise SystemExit(f"l'API ne répond pas sur le port {port} après 120 s")


# --- mesure -------------------------------------------------------------------------------------------------

@dataclass
class Mesure:
    passe: int
    utilisateur: int
    requete: str
    famille: str
    duree_s: float
    statut: int
    octets: int
    erreur: str | None


def jouer(base: str, ident: dict, requetes: list[Requete], passe: int, utilisateur: int,
          depart: threading.Barrier) -> list[Mesure]:
    sortie = []
    with httpx.Client(base_url=base, timeout=120) as c:
        r = c.post("/auth/connexion", json=ident)
        if r.status_code != 200:
            raise SystemExit(f"connexion refusée ({r.status_code}) : {r.text[:200]}")
        ordre = list(requetes)
        random.Random(f"{passe}-{utilisateur}").shuffle(ordre)
        depart.wait()
        for q in ordre:
            t0 = time.perf_counter()
            erreur = None
            try:
                rep = c.request(q.methode, q.chemin, json=q.corps) if q.corps is not None else c.request(q.methode, q.chemin)
                corps = rep.content
                duree = time.perf_counter() - t0
                statut = rep.status_code
                if statut != q.statut:
                    erreur = f"HTTP {statut} (attendu {q.statut}) {rep.text[:150]}"
                elif not corps:
                    erreur = "réponse vide"
            except httpx.HTTPError as exc:
                duree, statut, corps, erreur = time.perf_counter() - t0, 0, b"", repr(exc)
            sortie.append(Mesure(passe, utilisateur, q.nom, q.famille, duree, statut, len(corps), erreur))
    return sortie


def passe(base: str, ident: dict, requetes: list[Requete], numero: int) -> tuple[list[Mesure], float]:
    depart = threading.Barrier(UTILISATEURS)
    t0 = time.perf_counter()
    with ThreadPoolExecutor(UTILISATEURS) as ex:
        futurs = [ex.submit(jouer, base, ident, requetes, numero, u, depart) for u in range(UTILISATEURS)]
        mesures = [m for f in futurs for m in f.result()]
    return mesures, time.perf_counter() - t0


def p95(valeurs: list[float]) -> float:
    """95e centile, méthode du rang le plus proche (une mesure réelle, jamais interpolée)."""
    v = sorted(valeurs)
    return v[max(0, math.ceil(0.95 * len(v)) - 1)]


def stats(valeurs: list[float]) -> dict[str, float]:
    return {"n": len(valeurs), "mediane": statistics.median(valeurs), "p95": p95(valeurs), "max": max(valeurs)}


def ms(s: float) -> str:
    return fr(s * 1000) + " ms"


# --- rapport -------------------------------------------------------------------------------------------------

def rapport(debut: datetime, infos: dict, requetes: list[Requete], froid: list[Mesure], chaud: list[Mesure],
            durees: dict, args: argparse.Namespace) -> tuple[str, bool]:
    erreurs = [m for m in froid + chaud if m.erreur]
    gf, gc = stats([m.duree_s for m in froid]), stats([m.duree_s for m in chaud])
    rf = stats([m.duree_s for m in froid if m.famille == "recherche"])
    rc = stats([m.duree_s for m in chaud if m.famille == "recherche"])
    tenu = gc["p95"] <= CIBLE_CHAUD_S and gf["p95"] <= CIBLE_FROID_S and not erreurs
    mach = infos["machine"]
    o = [
        "# Recette de performance — 54 communes, 30 requêtes, 5 utilisateurs simulés",
        "",
        f"Produit par `python -m recette.perf --passes-chaudes {args.passes_chaudes}"
        + (" --sans-redemarrage" if args.sans_redemarrage else "") + f"` le {debut:%d/%m/%Y à %H:%M}.",
        "",
        "## Résultat",
        "",
        md(["mesure", "cible", "p95 mesuré", "médiane", "max", "n", "verdict"], [
            ["**toutes requêtes, à chaud**", f"≤ {fr(CIBLE_CHAUD_S)} s", f"**{ms(gc['p95'])}**", ms(gc["mediane"]),
             ms(gc["max"]), gc["n"], "✅ tenu" if gc["p95"] <= CIBLE_CHAUD_S else "❌ dépassé"],
            ["**toutes requêtes, à froid**", f"≤ {fr(CIBLE_FROID_S)} s", f"**{ms(gf['p95'])}**", ms(gf["mediane"]),
             ms(gf["max"]), gf["n"], "✅ tenu" if gf["p95"] <= CIBLE_FROID_S else "❌ dépassé"],
            ["page de recherche (`/parcelles/search`), à chaud", f"≤ {fr(CIBLE_CHAUD_S)} s", ms(rc["p95"]),
             ms(rc["mediane"]), ms(rc["max"]), rc["n"], "✅" if rc["p95"] <= CIBLE_CHAUD_S else "❌"],
            ["page de recherche (`/parcelles/search`), à froid", f"≤ {fr(CIBLE_FROID_S)} s", ms(rf["p95"]),
             ms(rf["mediane"]), ms(rf["max"]), rf["n"], "✅" if rf["p95"] <= CIBLE_FROID_S else "❌"],
        ]),
        "",
        f"Erreurs : **{len(erreurs)}** sur {len(froid) + len(chaud)} requêtes (statut inattendu ou réponse vide). "
        + ("Cibles du dossier **tenues**." if tenu else "Cibles du dossier **NON tenues**."),
        "",
        "## Machine et conditions",
        "",
        md(["", ""], [
            ["processeur", f"{mach.get('cpu')} ({mach.get('coeurs')})"], ["mémoire", mach.get("ram")],
            ["système", mach.get("systeme")], ["disque", mach.get("disque")],
            ["base", f"PostgreSQL {infos['pg']} + PostGIS {infos['postgis']}, locale (127.0.0.1:55432), "
                     f"{infos['taille_base']} ; {fr(infos['parcelles'])} parcelles notées sur {infos['communes']} communes"],
            ["API", f"uvicorn, un processus (comme la pile Docker), Python {mach.get('python')}, sur le même poste ; "
                    f"client httpx dans le même poste (pas de réseau)"],
            ["données", f"dernier import terminé le {infos['dernier_import']:%d/%m/%Y à %H:%M} ; {infos['sante']}"],
            ["utilisateurs", f"{UTILISATEURS} en parallèle, une session chacun, les 30 requêtes dans un ordre propre "
                             "à chaque utilisateur et à chaque passe (mélange déterministe)"],
            ["à froid", ("PostgreSQL redémarré (cache partagé vide) et API neuve, puis 1 passe dès la première "
                         "réponse de `/health`" if not args.sans_redemarrage else
                         "SANS redémarrage (option --sans-redemarrage) : la passe « froide » n'est pas froide")
             + f" — redémarrage {fr(durees.get('redemarrage_s', 0), 1)} s"],
            ["à chaud", f"{args.passes_chaudes} passes de plus, sans redémarrage"],
            ["à côté", infos["autres_charges"]],
            ["processeur à côté", infos.get("charge_cpu", "non mesurée")],
            ["limite", "le cache disque de Windows n'est PAS vidé (droits administrateur requis) : après un "
                       "redémarrage du poste, la première minute peut être plus lente que la passe « à froid » ici"],
        ]),
        "",
        "## Par requête (5 utilisateurs ; à froid : 1 mesure par utilisateur, à chaud : "
        f"{args.passes_chaudes} par utilisateur)",
        "",
    ]
    lignes = []
    for i, q in enumerate(requetes, 1):
        f = [m.duree_s for m in froid if m.requete == q.nom]
        c = [m.duree_s for m in chaud if m.requete == q.nom]
        octets = max((m.octets for m in chaud if m.requete == q.nom), default=0)
        lignes.append([i, q.nom, q.famille, ms(max(f)), ms(statistics.median(c)), ms(p95(c)), ms(max(c)),
                       f"{fr(octets / 1024)} Ko", sum(1 for m in froid + chaud if m.requete == q.nom and m.erreur)])
    o.append(md(["#", "requête", "famille", "froid max", "chaud médiane", "chaud p95", "chaud max", "réponse",
                 "erreurs"], lignes))
    o += ["", "## Par famille de requêtes", ""]
    familles = sorted({q.famille for q in requetes})
    o.append(md(["famille", "requêtes", "froid p95", "chaud médiane", "chaud p95"], [
        [fam, sum(1 for q in requetes if q.famille == fam),
         ms(p95([m.duree_s for m in froid if m.famille == fam])),
         ms(statistics.median([m.duree_s for m in chaud if m.famille == fam])),
         ms(p95([m.duree_s for m in chaud if m.famille == fam]))] for fam in familles]))
    if erreurs:
        o += ["", "## Erreurs", "", *[f"- passe {m.passe}, utilisateur {m.utilisateur}, {m.requete} : {m.erreur}"
                                      for m in erreurs[:50]]]
    o += [
        "",
        "## Méthode",
        "",
        "- p95 = 95e centile par la méthode du rang le plus proche (une valeur réellement mesurée), sur toutes les "
        "requêtes de la passe ; une mesure = envoi + lecture complète de la réponse (corps JSON, tuile MVT, CSV).",
        f"- Durée des passes : à froid {fr(durees['froid_s'], 1)} s ; à chaud "
        + ", ".join(f"{fr(d, 1)} s" for d in durees["chaud_s"]) + ".",
        "- Scénario de référence : 500–5 000 m² (contenance, bornes incluses), 100 % en zone U ou AU, sans bâti "
        "identifié, hors zone inondable (recouvrement).",
        f"- Communes à risque INCONNU (requêtes 8 et 9) : {', '.join(infos['plateau'])}.",
        "- Rejouer : `python -m recette.perf` depuis la racine du dépôt, PostgreSQL démarré "
        "(`.\\scripts\\env.ps1 start`) ; le script redémarre lui-même PostgreSQL et lance sa propre API "
        f"(port {args.port}), puis l'arrête. Code 0 = cibles tenues.",
        "",
    ]
    return "\n".join(o), tenu


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--passes-chaudes", type=int, default=3)
    ap.add_argument("--sans-redemarrage", action="store_true", help="ne pas redémarrer PostgreSQL (mesure non froide)")
    ap.add_argument("--port", type=int, default=8011)
    ap.add_argument("--sortie", default=str(RACINE_DEPOT / "docs" / "rapports" / "performance.md"))
    args = ap.parse_args(argv)
    debut = datetime.now()
    ident = compte()
    engine = moteur()
    with engine.connect() as conn:
        requetes, extra = construire_requetes(conn)
        infos = {
            "pg": conn.execute(text("SHOW server_version")).scalar(),
            "postgis": conn.execute(text("SELECT postgis_lib_version()")).scalar(),
            "taille_base": conn.execute(text("SELECT pg_size_pretty(pg_database_size(current_database()))")).scalar(),
            "parcelles": conn.execute(text("SELECT count(*) FROM parcelle_note WHERE poids_version = 'defaut-v1'")).scalar(),
            "communes": conn.execute(text("SELECT count(*) FROM commune")).scalar(),
            "dernier_import": conn.execute(text("SELECT max(fin) FROM import_job WHERE etat IN ('reussi','partiel')")).scalar(),
        }
    engine.dispose()
    infos.update(extra)
    infos["machine"] = machine()
    infos["autres_charges"] = autres_charges()
    journal = RACINE_DEPOT / ".local" / "recette" / "perf-api.log"
    journal.parent.mkdir(parents=True, exist_ok=True)
    durees: dict[str, Any] = {"chaud_s": []}
    if not args.sans_redemarrage:
        t0 = time.monotonic()
        print("[perf] redémarrage de PostgreSQL (cache partagé vidé)…", flush=True)
        env_ps1("stop")
        env_ps1("start")
        durees["redemarrage_s"] = time.monotonic() - t0
    print("[perf] lancement d'une API neuve…", flush=True)
    api = lancer_api(args.port, journal)
    base = f"http://127.0.0.1:{args.port}"
    try:
        sante = httpx.get(f"{base}/health", timeout=30).json()
        if sante.get("statut") != "ok":
            raise SystemExit(f"/health n'est pas « ok » : {sante}")
        infos["sante"] = f"/health « {sante['statut']} », migration {sante.get('migration')}"
        cpu_avant, t_cpu = cpu_par_programme(), time.monotonic()
        print("[perf] passe à froid…", flush=True)
        froid, durees["froid_s"] = passe(base, ident, requetes, 0)
        print(f"[perf] froid : p95 {ms(p95([m.duree_s for m in froid]))}", flush=True)
        chaud: list[Mesure] = []
        for n in range(1, args.passes_chaudes + 1):
            mesures, d = passe(base, ident, requetes, n)
            chaud += mesures
            durees["chaud_s"].append(d)
            print(f"[perf] chaud {n} : p95 {ms(p95([m.duree_s for m in mesures]))}", flush=True)
        infos["charge_cpu"] = charge_a_cote(cpu_avant, cpu_par_programme(), time.monotonic() - t_cpu)
        print(f"[perf] processeur à côté : {infos['charge_cpu']}", flush=True)
    finally:
        api.terminate()
        try:
            api.wait(15)
        except subprocess.TimeoutExpired:
            api.kill()
    texte, tenu = rapport(debut, infos, requetes, froid, chaud, durees, args)
    sortie = Path(args.sortie)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(texte, encoding="utf-8", newline="\n")
    erreurs = sum(1 for m in froid + chaud if m.erreur)
    print(f"[perf] rapport : {sortie} — p95 chaud {ms(p95([m.duree_s for m in chaud]))}, "
          f"froid {ms(p95([m.duree_s for m in froid]))}, erreurs {erreurs}")
    return 0 if tenu else 1


if __name__ == "__main__":
    raise SystemExit(main())

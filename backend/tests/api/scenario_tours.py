"""Rejoue le scénario de référence sur Tours contre une API LANCÉE (uvicorn) et mesure les temps.

    python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000   (autre terminal)
    python -m tests.api.scenario_tours --base http://127.0.0.1:8000 [--repetitions 30] [--sortie rapport.md]

(depuis ``backend\\`` ou avec PYTHONPATH=backend, après ``.\\scripts\\env.ps1 start``)

Un compte temporaire ``recette-xxxxxx`` est créé dans la base (mot de passe aléatoire, jamais
affiché), sert à la connexion par HTTP, puis est supprimé. Code de sortie 0 seulement si :
OpenAPI liste toutes les routes, le scénario rend des parcelles classées avec leur détail, la
tuile MVT de Tours n'est pas vide et l'export CSV a le même total que la recherche.
"""

from __future__ import annotations

import argparse
import csv
import io
import math
import secrets
import statistics
import sys
import time
from datetime import datetime

import httpx
from sqlalchemy import text

TOURS = "37261"
SCENARIO = {
    "communes": [TOURS], "surface": {"min_m2": 500, "max_m2": 5000},
    "zonage": {"familles": ["U", "AU"], "mode": "couverture", "couverture_min_pct": 100},
    "bati": "sans", "contraintes": [{"type": "zone_risque", "categorie": "inondation", "presence": "exclure"}],
    "mode": "strict", "taille": 50,
}
POIDS = {"surface_utile": 20, "absence_bati": 20, "risques": 20, "forme": 10, "marche": 30, "penalite_inconnu": 8}
ROUTES = {"/auth/connexion", "/auth/deconnexion", "/auth/moi", "/communes", "/communes/epci", "/couverture",
          "/parcelles/search", "/parcelles/{parcelle_id}", "/exports", "/map/tiles/{z}/{x}/{y}", "/health",
          "/admin/imports"}


def tuile_xy(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 2 ** z
    return int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)


def chrono(f):
    debut = time.perf_counter()
    r = f()
    return r, 1000 * (time.perf_counter() - debut)


def stats(ms: list[float]) -> str:
    q = statistics.quantiles(ms, n=20, method="inclusive")  # q[9] = médiane, q[18] = p95
    return f"médiane {q[9]:.0f} ms · p95 {q[18]:.0f} ms · max {max(ms):.0f} ms (n = {len(ms)})"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m tests.api.scenario_tours")
    p.add_argument("--base", default="http://127.0.0.1:8000")
    p.add_argument("--repetitions", type=int, default=30)
    p.add_argument("--sortie", help="écrire le compte rendu Markdown dans ce fichier")
    args = p.parse_args(argv)

    from app.comptes import creer_compte
    from db import creer_moteur

    moteur = creer_moteur()
    identifiant = f"recette-{secrets.token_hex(3)}"
    mdp = secrets.token_urlsafe(24)
    creer_compte(moteur, identifiant, mdp, "utilisateur")
    lignes: list[str] = []
    ecrire = lignes.append
    echecs: list[str] = []
    try:
        with httpx.Client(base_url=args.base, timeout=120) as c:
            sante = c.get("/health").json()
            ecrire(f"- Santé : **{sante['statut']}**, migration {sante['migration']}, {sante['communes']} communes, "
                   f"fraîcheur {sante['fraicheur']}")
            chemins = set(c.get("/openapi.json").json()["paths"])
            ecrire(f"- OpenAPI : {len(chemins)} routes ; toutes présentes : **{ROUTES <= chemins}**")
            if not ROUTES <= chemins:
                echecs.append(f"routes absentes de l'OpenAPI : {sorted(ROUTES - chemins)}")
            if c.post("/parcelles/search", json=SCENARIO).status_code != 401:
                echecs.append("recherche acceptée sans session")
            r = c.post("/auth/connexion", json={"identifiant": identifiant, "mot_de_passe": mdp})
            r.raise_for_status()

            r, froid = chrono(lambda: c.post("/parcelles/search", json=SCENARIO))
            r.raise_for_status()
            j = r.json()
            chauds = [chrono(lambda: c.post("/parcelles/search", json=SCENARIO))[1] for _ in range(args.repetitions)]
            perso = [chrono(lambda: c.post("/parcelles/search", json={**SCENARIO, "poids": POIDS}))[1]
                     for _ in range(args.repetitions)]
            page5 = [chrono(lambda: c.post("/parcelles/search", json={**SCENARIO, "page": 5}))[1]
                     for _ in range(args.repetitions)]
            large = {"communes": [TOURS], "taille": 50}
            tout = [chrono(lambda: c.post("/parcelles/search", json=large))[1] for _ in range(args.repetitions)]
            total_tout = c.post("/parcelles/search", json=large).json()["total"]
            inter = c.post("/parcelles/search", json={**SCENARIO, "zonage": {"familles": ["U", "AU"]}}).json()["total"]
            explo = c.post("/parcelles/search", json={**SCENARIO, "mode": "exploration"}).json()["total"]
            ecrire(f"- Scénario de référence (couverture U/AU 100 %, tolérance {j['tolerance_couverture_pct']} pt) : "
                   f"**{j['total']} parcelles**, version des données `{j['version']['donnees']}` ; mode intersection : "
                   f"{inter} ; mode exploration : {explo}")
            cles = [(-l["note"], -(l["surface_u_au_m2"] or 0), l["id"]) for l in j["resultats"]]
            if j["total"] == 0 or cles != sorted(cles):
                echecs.append("scénario vide ou mal trié")
            ecrire("- Cinq premières : " + " ; ".join(
                f"`{l['id']}` {l['note']:.1f} ({l['contenance_m2']} m², {l['surface_u_au_m2']:.0f} m² U/AU)"
                for l in j["resultats"][:5]))
            ecrire(f"- Temps de recherche, page 1 de 50 lignes, premier appel : {froid:.0f} ms")
            ecrire(f"- Même recherche répétée : {stats(chauds)}")
            ecrire(f"- Avec poids personnalisés (recalcul SQL) : {stats(perso)}")
            ecrire(f"- Page 5 : {stats(page5)}")
            ecrire(f"- Tout Tours sans filtre ({total_tout} parcelles triées) : {stats(tout)}")

            premiere = j["resultats"][0]["id"]
            f, ms = chrono(lambda: c.get(f"/parcelles/{premiere}"))
            f.raise_for_status()
            fiche = f.json()
            detail = fiche["note"]["detail"]
            ecrire(f"- Fiche `{premiere}` ({ms:.0f} ms), verdict :")
            lignes.extend(f"  > {v}" for v in fiche["verdict"])
            ecrire(f"  détail de la note : {len(detail)} lignes, toutes avec source et date : "
                   f"**{all(d['source'] and d['date'] for d in detail)}**")
            if len(fiche["verdict"]) != 3 or not all(d["source"] and d["date"] for d in detail):
                echecs.append("fiche sans verdict en trois lignes ou détail sans source/date")

            emprise = c.get("/communes", params={"q": TOURS}).json()[0]["emprise"]
            lon, lat = (emprise[0] + emprise[2]) / 2, (emprise[1] + emprise[3]) / 2
            x, y = tuile_xy(lon, lat, 13)
            if c.get(f"/map/tiles/13/{x}/{y}").status_code != 204:
                echecs.append("tuile z13 non vide : le zoom minimal est 14")
            for z in (14, 15, 16):
                x, y = tuile_xy(lon, lat, z)
                t, ms = chrono(lambda: c.get(f"/map/tiles/{z}/{x}/{y}"))
                ecrire(f"- Tuile MVT z{z}/{x}/{y} : HTTP {t.status_code}, {len(t.content)} octets "
                       f"({t.headers.get('content-encoding') or 'non compressés'} : {t.num_bytes_downloaded} octets "
                       f"transférés), {ms:.0f} ms, {t.headers.get('cache-control')}")
                if t.status_code != 200 or len(t.content) < 1000 or b"parcelles" not in t.content:
                    echecs.append(f"tuile z{z} vide ou en erreur")
            t2 = c.get(f"/map/tiles/{z}/{x}/{y}", headers={"If-None-Match": t.headers["etag"]})
            ecrire(f"- Même tuile redemandée avec son ETag : HTTP {t2.status_code}")

            filtres = {k: v for k, v in SCENARIO.items() if k != "taille"}
            e, ms = chrono(lambda: c.post("/exports", json={"filtres": filtres, "format": "csv"}))
            e.raise_for_status()
            lus = list(csv.DictReader(io.StringIO(e.content.decode("utf-8-sig"))))
            ecrire(f"- Export CSV : {len(lus)} lignes (en-tête X-Uniwork-Total {e.headers['x-uniwork-total']}), "
                   f"{len(e.content) // 1024} Ko, {ms:.0f} ms ; même total que la recherche : "
                   f"**{len(lus) == j['total']}**")
            if len(lus) != j["total"]:
                echecs.append("export CSV : total différent de la recherche")
            x, ms = chrono(lambda: c.post("/exports", json={"filtres": {"communes": [TOURS]}, "format": "xlsx"}))
            ecrire(f"- Export XLSX de tout Tours ({x.headers.get('x-uniwork-total')} lignes) : HTTP {x.status_code}, "
                   f"{len(x.content) // 1024} Ko, {ms:.0f} ms")
            c.post("/auth/deconnexion")
    finally:
        with moteur.begin() as conn:
            conn.execute(text("DELETE FROM app.compte WHERE identifiant = :i"), {"i": identifiant})
        moteur.dispose()

    rapport = "\n".join([f"Mesure du {datetime.now():%d/%m/%Y %H:%M} contre {args.base}", "", *lignes])
    print(rapport)
    if args.sortie:
        with open(args.sortie, "w", encoding="utf-8", newline="\n") as fichier:
            fichier.write(rapport + "\n")
    for e in echecs:
        print(f"ÉCHEC : {e}", file=sys.stderr)
    return 1 if echecs else 0


if __name__ == "__main__":
    raise SystemExit(main())

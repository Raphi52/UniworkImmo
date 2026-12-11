"""Rapport Markdown des volumes réels d'un import : lu en base, jamais recopié à la main.

  python -m ingestion rapport --communes 37261 [--job N]

Sections : job (commande, durée, état), couches (couverture, millésime, contrôles, durée,
fichier brut et empreinte), volumes publiés et croisés, notes (répartition, inconnus).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Engine, text


def _md(entetes: list[str], lignes: list[list[Any]]) -> str:
    def cel(v: Any) -> str:
        if v is None:
            return ""
        if isinstance(v, float):
            return f"{v:,.1f}".replace(",", " ")
        if isinstance(v, int):
            return f"{v:,}".replace(",", " ")
        return str(v).replace("|", "/").replace("\n", " ")

    sortie = ["| " + " | ".join(entetes) + " |", "|" + "|".join("---" for _ in entetes) + "|"]
    sortie += ["| " + " | ".join(cel(v) for v in l) + " |" for l in lignes]
    return "\n".join(sortie)


COUCHES_VOLUME = ["commune", "parcelle", "batiment_cadastre", "batiment_bdtopo", "document_urbanisme", "zone_urba",
                  "prescription", "servitude", "zone_inondable_tri", "zone_inondable_ppri", "azi", "mutation",
                  "mutation_parcelle"]


def generer_import(engine: Engine, job_id: int, noms: dict[str, str] | None = None) -> str:
    """Bilan d'un import de plusieurs communes (palier), lu dans import_job : volumes par couche,
    erreurs, durées d'import et de calcul, taille de la base. Rejouable à tout moment : rien
    n'est relu dans les tables publiées, qui ont pu changer depuis."""
    noms = noms or {}
    with engine.connect() as c:
        job = c.execute(text("SELECT id, commande, communes, debut, fin, etat, journal, compteurs FROM import_job "
                             "WHERE id = :id"), {"id": job_id}).mappings().first()
    if job is None:
        return f"Import n° {job_id} introuvable."
    comp = job["compteurs"] or {}
    bilans: dict[str, dict] = comp.get("bilans") or {}
    journal = job["journal"] or []
    duree = (job["fin"] - job["debut"]).total_seconds() if job["fin"] else None
    taille = comp.get("taille_base_octets")
    sortie = [
        f"Import n° {job['id']} — **{job['etat']}** — `{job['commande']}`",
        "",
        f"- {len(job['communes'])} communes, {comp.get('paralleles', 1)} à la fois ; début "
        f"{job['debut']:%Y-%m-%d %H:%M:%S} ; durée totale **{duree:.0f} s**" if duree else "- en cours",
        f"- Taille de la base à la fin : **{taille / 1e6:,.0f} Mo**".replace(",", " ") if taille else
        "- Taille de la base : non mesurée",
    ]

    # Durées par commune : import (téléchargement + contrôles) et calcul (publication).
    lignes, tot = [], {"import": 0.0, "remplacement": 0.0, "croisements": 0.0, "notes": 0.0}
    for insee, b in bilans.items():
        etapes = [e for e in journal if e.get("commune") == insee]
        imp = sum(e.get("duree_s") or 0 for e in etapes if e.get("etape") != "publication")
        d = (b.get("publication") or {}).get("durees_s") or {}
        notes = (b.get("publication") or {}).get("notes") or {}
        couches = b.get("couches") or {}
        manques = [f"{k} {v['etat']}" for k, v in couches.items() if v.get("etat") not in ("validee", "inchangee")]
        tot["import"] += imp
        for k in ("remplacement", "croisements", "notes"):
            tot[k] += d.get(k) or 0
        lignes.append([insee, noms.get(insee, ""), b.get("etat"), couches.get("parcelle", {}).get("retenus"),
                       notes.get("parcelles_notees"), round(imp, 1), d.get("remplacement"), d.get("croisements"),
                       d.get("notes"), "; ".join(manques)])
    sortie += ["", "Par commune (durées en secondes ; import = téléchargement et contrôles, calcul = croisements "
               "et notes dans la transaction de publication) :", "",
               _md(["INSEE", "commune", "état", "parcelles", "notées", "import", "remplacement", "croisements",
                    "notes", "couches non validées"], lignes),
               "", f"Durées cumulées (toutes communes) : import {tot['import']:.0f} s, remplacement "
               f"{tot['remplacement']:.0f} s, croisements {tot['croisements']:.0f} s, notes {tot['notes']:.0f} s."]

    # Volumes par couche, sommés sur les communes.
    vol: dict[str, dict[str, Any]] = {}
    for b in bilans.values():
        for nom, cch in (b.get("couches") or {}).items():
            v = vol.setdefault(nom, {"lus": 0, "retenus": 0, "reparees": 0, "rejets": 0, "etats": {}})
            v["lus"] += cch.get("lus") or 0
            v["retenus"] += cch.get("retenus") or 0
            v["reparees"] += cch.get("geometries_reparees") or 0
            v["rejets"] += sum((cch.get("rejets") or {}).values())
            v["etats"][cch.get("etat")] = v["etats"].get(cch.get("etat"), 0) + 1
    sortie += ["", "Volumes par couche (somme des communes) :", "",
               _md(["couche", "lus", "retenus", "rejets", "géométries réparées", "communes par état"],
                   [[n, vol[n]["lus"], vol[n]["retenus"], vol[n]["rejets"], vol[n]["reparees"],
                     ", ".join(f"{k} {v}" for k, v in sorted(vol[n]["etats"].items()))]
                    for n in COUCHES_VOLUME if n in vol])]

    # Croisements et notes publiés.
    crois: dict[str, int] = {}
    inconnus: dict[str, int] = {}
    notees = 0
    for b in bilans.values():
        pub = b.get("publication") or {}
        for k, n in (pub.get("croisements") or {}).items():
            crois[k] = crois.get(k, 0) + (n or 0)
        notes = pub.get("notes") or {}
        notees += notes.get("parcelles_notees") or 0
        for k, n in (notes.get("composantes_inconnues") or {}).items():
            inconnus[k] = inconnus.get(k, 0) + n
    sortie += ["", f"Croisements écrits : " + ", ".join(f"{k} {v:,}".replace(",", " ") for k, v in crois.items()),
               "", f"Parcelles notées : **{notees:,}**".replace(",", " ") + " ; critères INCONNUS (parcelles) : "
               + (", ".join(f"{k} {v:,}".replace(",", " ") for k, v in sorted(inconnus.items())) or "aucun")]

    # Erreurs : couches non validées (raison) et traces.
    erreurs = [(insee, nom, cch.get("etat"), (cch.get("raison") or "")[:220])
               for insee, b in bilans.items() for nom, cch in (b.get("couches") or {}).items()
               if cch.get("etat") not in ("validee", "inchangee")]
    traces = sum(len(b.get("erreurs") or []) for b in bilans.values())
    sortie += ["", f"Erreurs : {len(erreurs)} couche(s) non validée(s), {traces} trace(s) d'exception."]
    if erreurs:
        sortie += ["", _md(["INSEE", "couche", "état", "raison"], [list(e) for e in erreurs])]
    return "\n".join(sortie) + "\n"


def generer(engine: Engine, insee: str, job_id: int | None = None) -> str:
    with engine.connect() as c:
        q = lambda sql, **p: c.execute(text(sql), {"insee": insee, **p}).all()  # noqa: E731
        job = c.execute(text(
            "SELECT id, commande, debut, fin, etat, journal, compteurs FROM import_job "
            "WHERE (CAST(:job AS bigint) IS NULL OR id = CAST(:job AS bigint)) AND CAST(:insee AS text) = ANY(communes) "
            "ORDER BY id DESC LIMIT 1"),
            {"job": job_id, "insee": insee}).mappings().first()
        if job is None:
            return f"Aucun import trouvé pour {insee}."
        duree = (job["fin"] - job["debut"]).total_seconds() if job["fin"] else None
        etapes = {e["etape"]: e for e in job["journal"] if e.get("commune") == insee}
        bilan = (job["compteurs"].get("bilans") or {}).get(insee, {})
        pub = bilan.get("publication", {})
        parties = [
            f"### Import n° {job['id']} — {job['etat']}",
            f"- Commande : `{job['commande']}`",
            f"- Début {job['debut']:%Y-%m-%d %H:%M:%S %Z} ; durée totale {duree:.0f} s" if duree else "- en cours",
            f"- Publication (une transaction) : {etapes.get('publication', {}).get('duree_s', '?')} s dont "
            + ", ".join(f"{k} {v} s" for k, v in pub.get("durees_s", {}).items()),
            "",
            "### Couches importées (version du job)",
        ]
        couches = q("""
            SELECT sv.couche, sv.source, sv.etat, sv.millesime, sv.compteurs, sv.erreurs, sv.octets,
                   left(sv.empreinte_sha256, 12) AS sha, cv.statut
            FROM source_version sv LEFT JOIN couverture cv
              ON cv.source = sv.source AND cv.couche = sv.couche AND cv.perimetre = sv.perimetre
            WHERE sv.perimetre = :insee AND sv.import_job_id = :job ORDER BY sv.id""", job=job["id"])
        lignes = []
        for couche, source, etat, millesime, comp, err, octets, sha, statut in couches:
            ctrl = comp.get("controles", {})
            rejets = ", ".join(f"{k} {v}" for k, v in (ctrl.get("rejets") or {}).items()) or "0"
            raison = next((e.get("raison") for e in err if e.get("raison")), "")
            lignes.append([couche, source, etat, statut, millesime, ctrl.get("lus"), ctrl.get("retenus"), rejets,
                           ctrl.get("geometries_reparees"),
                           f"{octets / 1e6:.2f} Mo" if octets else "", sha,
                           etapes.get(couche, {}).get("duree_s"), raison[:120]])
        parties.append(_md(["couche", "source", "état", "couverture", "millésime", "lus", "retenus", "rejets",
                            "réparées", "brut", "sha256", "durée s", "raison"], lignes))

        parties += ["", "### Volumes publiés"]
        volumes = [
            ("parcelle", "SELECT count(*) FROM parcelle WHERE code_insee = :insee"),
            ("parcelle (géométrie réparée)", "SELECT count(*) FROM parcelle WHERE code_insee = :insee AND geom_reparee"),
            ("batiment (cadastre)", "SELECT count(*) FROM batiment WHERE code_insee = :insee AND origine = 'cadastre'"),
            ("batiment (BD TOPO)", "SELECT count(*) FROM batiment WHERE code_insee = :insee AND origine = 'bdtopo'"),
            ("document_urbanisme", "SELECT count(*) FROM document_urbanisme WHERE code_insee = :insee"),
            ("zone_urba", "SELECT count(*) FROM zone_urba WHERE code_insee = :insee"),
            ("prescription", "SELECT count(*) FROM prescription WHERE code_insee = :insee"),
            ("servitude", "SELECT count(*) FROM servitude WHERE code_insee = :insee"),
            ("zone_risque", "SELECT count(*) FROM zone_risque WHERE code_insee = :insee"),
            ("mutation", "SELECT count(*) FROM mutation WHERE code_insee = :insee"),
            ("mutation sans position", "SELECT count(*) FROM mutation WHERE code_insee = :insee AND geom IS NULL"),
            ("mutation avec prix au m² fiable",
             "SELECT count(*) FROM mutation WHERE code_insee = :insee AND prix_m2_terrain IS NOT NULL"),
            ("mutation_parcelle", "SELECT count(*) FROM mutation_parcelle mp JOIN mutation m ON m.id = mp.mutation_id "
                                  "WHERE m.code_insee = :insee"),
        ]
        parties.append(_md(["table", "lignes"], [[n, c.execute(text(s), {"insee": insee}).scalar_one()]
                                                 for n, s in volumes]))
        parties += ["", "Répartitions :", ""]
        repartitions = [
            ("zone_urba par famille", "SELECT famille, count(*) FROM zone_urba WHERE code_insee = :insee GROUP BY 1 ORDER BY 1"),
            ("zone_risque par niveau", "SELECT type_zone || ' ' || niveau, count(*) FROM zone_risque "
                                       "WHERE code_insee = :insee GROUP BY 1 ORDER BY 1"),
            ("prescription par géométrie", "SELECT nature_geom, count(*) FROM prescription WHERE code_insee = :insee "
                                           "GROUP BY 1 ORDER BY 1"),
            ("servitude par catégorie", "SELECT categorie, count(*) FROM servitude WHERE code_insee = :insee "
                                        "GROUP BY 1 ORDER BY 2 DESC, 1"),
            ("mutation par nature", "SELECT nature_mutation, count(*) FROM mutation WHERE code_insee = :insee "
                                    "GROUP BY 1 ORDER BY 2 DESC"),
            ("liens DVF par qualité", "SELECT qualite_lien || CASE WHEN parcelle_connue THEN '' ELSE ' (parcelle absente "
                                      "du cadastre)' END, count(*) FROM mutation_parcelle mp JOIN mutation m "
                                      "ON m.id = mp.mutation_id WHERE m.code_insee = :insee GROUP BY 1 ORDER BY 1"),
        ]
        for titre, sql in repartitions:
            parties.append(f"- {titre} : " + ", ".join(f"{k} {v:,}".replace(",", " ") for k, v in q(sql)))

        parties += ["", "### Croisements précalculés"]
        crois = q("""
            SELECT 'parcelle_zone', etat, count(*) FROM parcelle_zone z JOIN parcelle p ON p.id = z.parcelle_id
             WHERE p.code_insee = :insee GROUP BY 2
            UNION ALL
            SELECT 'parcelle_batiment', etat, count(*) FROM parcelle_batiment b JOIN parcelle p ON p.id = b.parcelle_id
             WHERE p.code_insee = :insee GROUP BY 2
            UNION ALL
            SELECT 'parcelle_contrainte ' || type_objet, etat, count(*) FROM parcelle_contrainte c
              JOIN parcelle p ON p.id = c.parcelle_id WHERE p.code_insee = :insee GROUP BY 1, 2
            ORDER BY 1, 2""")
        parties.append(_md(["table", "état", "lignes"], [list(r) for r in crois]))

        parties += ["", "### Notes"]
        notes = q("""
            SELECT n.poids_version, count(*), round(avg(n.note), 1), min(n.note), max(n.note),
                   count(*) FILTER (WHERE n.note >= 80)
            FROM parcelle_note n JOIN parcelle p ON p.id = n.parcelle_id WHERE p.code_insee = :insee GROUP BY 1""")
        parties.append(_md(["poids", "parcelles notées", "moyenne", "min", "max", "note ≥ 80"], [list(r) for r in notes]))
        etats = q("""
            SELECT c.key, c.value->>'etat', count(*) FROM parcelle_note n JOIN parcelle p ON p.id = n.parcelle_id
              CROSS JOIN LATERAL jsonb_each(n.composantes) c
            WHERE p.code_insee = :insee GROUP BY 1, 2 ORDER BY 1, 2""")
        par_critere: dict[str, dict[str, int]] = {}
        for cle, etat, n in etats:
            par_critere.setdefault(cle, {})[etat] = n
        parties.append("")
        parties.append(_md(["critère", "présent", "absent", "INCONNU"],
                           [[k, v.get("present", 0), v.get("absent", 0), v.get("inconnu", 0)]
                            for k, v in par_critere.items()]))
    return "\n".join(parties) + "\n"

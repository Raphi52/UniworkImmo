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

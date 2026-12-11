"""Note des parcelles d'une commune : lecture des croisements, calcul pur (scoring), écriture.

La disponibilité de chaque critère vient de la couverture (versions publiées ou en cours de
publication) : une couche absente rend le critère INCONNU pour toutes les parcelles, avec sa
pénalité — jamais « pas de contrainte ».
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from psycopg.types.json import Jsonb
from sqlalchemy import Connection, text

from scoring import EntreeParcelle, Intersection, JeuDePoids, RefSource, noter


@dataclass(frozen=True)
class VersionCouche:
    version_id: int
    source: str
    attribution: str
    millesime: str | None
    compteurs: dict[str, Any]


def versions_disponibles(conn: Connection, insee: str, en_cours: dict[str, int]) -> dict[str, VersionCouche]:
    """Version servie pour chaque couche : celle publiée par ce job, sinon la dernière publiée."""
    lignes = conn.execute(text("""
        SELECT DISTINCT ON (couche) couche, id, source, attribution, millesime, compteurs
        FROM source_version
        WHERE perimetre = :insee AND (etat = 'publiee' OR id = ANY(:ids))
        ORDER BY couche, (id = ANY(:ids)) DESC, id DESC
    """), {"insee": insee, "ids": list(en_cours.values()) or [0]}).all()
    return {c: VersionCouche(i, s, a or s, m, comp or {}) for c, i, s, a, m, comp in lignes}


def _ref(v: VersionCouche | None) -> RefSource | None:
    return None if v is None else RefSource(v.attribution, v.millesime, v.version_id)


REQUETE = """
SELECT p.id, p.contenance_m2, p.surface_geom_m2, p.compacite,
  (SELECT coalesce(json_agg(json_build_object('c', z.famille, 'l', coalesce(zu.libelle, '?'), 'm2', z.intersection_m2,
                                              'pct', z.part_pct, 'e', z.etat) ORDER BY z.intersection_m2 DESC), '[]')
     FROM parcelle_zone z JOIN zone_urba zu ON zu.id = z.zone_id WHERE z.parcelle_id = p.id) AS zones,
  (SELECT coalesce(json_agg(json_build_object('c', pb.origine, 'l', coalesce(b.nature, pb.origine),
                                              'm2', pb.intersection_m2, 'pct', pb.part_pct, 'e', pb.etat)), '[]')
     FROM parcelle_batiment pb JOIN batiment b ON b.id = pb.batiment_id WHERE pb.parcelle_id = p.id) AS bati,
  (SELECT coalesce(ST_Area(ST_Intersection(p.geom, ST_Union(b.geom))), 0)
     FROM parcelle_batiment pb JOIN batiment b ON b.id = pb.batiment_id
    WHERE pb.parcelle_id = p.id AND pb.etat = 'recouvrement') AS bati_emprise,
  (SELECT coalesce(json_agg(json_build_object('c', r.niveau, 'l', coalesce(r.libelle, r.type_zone),
                                              'm2', c.intersection_m2, 'pct', c.part_pct, 'e', c.etat)), '[]')
     FROM parcelle_contrainte c JOIN zone_risque r ON r.id = c.objet_id
    WHERE c.parcelle_id = p.id AND c.type_objet = 'zone_risque') AS risques,
  v.n AS ventes, v.mediane AS prix_median
FROM parcelle p
LEFT JOIN LATERAL (
  SELECT count(*) AS n, percentile_cont(0.5) WITHIN GROUP (ORDER BY ve.prix_m2_terrain) AS mediane
  FROM mutation ve
  WHERE ve.prix_m2_terrain IS NOT NULL AND ST_DWithin(ve.geom, ST_PointOnSurface(p.geom), :rayon)
    AND NOT EXISTS (SELECT 1 FROM mutation_parcelle mp WHERE mp.mutation_id = ve.id AND mp.parcelle_id = p.id)
) v ON true
WHERE p.code_insee = :insee
"""


def _intersections(brut: Any) -> list[Intersection]:
    donnees = brut if isinstance(brut, list) else json.loads(brut or "[]")
    return [Intersection(d["c"], d["l"], float(d["m2"]), float(d["pct"]), d["e"]) for d in donnees]


def noter_commune(conn: Connection, insee: str, job_id: int | None, poids: JeuDePoids,
                  en_cours: dict[str, int] | None = None) -> dict[str, Any]:
    versions = versions_disponibles(conn, insee, en_cours or {})
    v = versions.get
    zonage_connu = v("zone_urba") is not None
    rnu = bool(v("zone_urba") and v("zone_urba").compteurs.get("rnu"))
    bati_connu = v("batiment_cadastre") is not None or v("batiment_bdtopo") is not None
    tri = v("zone_inondable_tri")
    ppri = v("zone_inondable_ppri")
    # Le risque est connu si une cartographie couvre la commune : TRI dont le périmètre l'inclut,
    # ou au moins un périmètre de PPRI. Sinon une parcelle « hors zone » ne prouve rien : INCONNU.
    risque_connu = bool((tri and tri.compteurs.get("tri_couvrant")) or (ppri and ppri.compteurs.get("ppri")))
    marche_connu = v("mutation") is not None
    refs = {
        "surface_utile": [_ref(v("zone_urba"))],
        "absence_bati": [_ref(v("batiment_cadastre")), _ref(v("batiment_bdtopo"))],
        "risques": [_ref(tri), _ref(ppri)],
        "forme": [_ref(v("parcelle"))],
        "marche": [_ref(v("mutation"))],
        "surface_cadastrale": [_ref(v("parcelle"))],
    }
    if v("azi") and v("azi").compteurs.get("azi_recenses"):
        azi = "; ".join(f"{a['code']} {a['libelle']}" for a in v("azi").compteurs["azi_recenses"])
    else:
        azi = None

    rayon = float(poids.parametres["marche_rayon_m"])
    lignes = conn.execute(text(REQUETE), {"insee": insee, "rayon": rayon}).mappings().all()
    conn.execute(text("DELETE FROM parcelle_note WHERE poids_version = :pv AND parcelle_id IN "
                      "(SELECT id FROM parcelle WHERE code_insee = :insee)"),
                 {"pv": poids.version, "insee": insee})
    raw = conn.connection.dbapi_connection
    repartition = {"inconnu": {}, "notes": 0}
    with raw.cursor() as cur:
        with cur.copy("COPY parcelle_note (parcelle_id, poids_version, note, composantes, detail, import_job_id) "
                      "FROM STDIN") as copie:
            copie.set_types(["text", "text", "numeric", "jsonb", "jsonb", "int8"])
            for l in lignes:
                e = EntreeParcelle(
                    parcelle_id=l["id"], contenance_m2=l["contenance_m2"], surface_geom_m2=float(l["surface_geom_m2"]),
                    compacite=l["compacite"], zonage_connu=zonage_connu, zones=_intersections(l["zones"]),
                    commune_rnu=rnu, bati_connu=bati_connu, bati=_intersections(l["bati"]),
                    bati_emprise_m2=float(l["bati_emprise"] or 0), risque_connu=risque_connu,
                    risques=_intersections(l["risques"]), marche_connu=marche_connu,
                    ventes_fiables_proches=int(l["ventes"] or 0),
                    prix_m2_median=float(l["prix_median"]) if l["prix_median"] is not None else None,
                )
                r = noter(e, poids, refs)
                detail = list(r.detail)
                if azi:
                    detail.append({"critere": "info:azi", "etat": None, "valeur": None, "unite": None, "score": None,
                                   "ponderation": None, "points": None,
                                   "libelle": f"Atlas des zones inondables recensé(s) sur la commune : {azi} "
                                              "(géométrie non publiée par Géorisques ; la note s'appuie sur TRI et PPRI)",
                                   "source": v("azi").attribution, "date": v("azi").millesime,
                                   "versions": [v("azi").version_id]})
                for cle, comp in r.composantes.items():
                    if comp["etat"] == "inconnu":
                        repartition["inconnu"][cle] = repartition["inconnu"].get(cle, 0) + 1
                repartition["notes"] += 1
                # Jsonb(...) : un objet JSON, pas une chaîne JSON (une str serait encodée une 2e fois).
                copie.write_row([l["id"], poids.version, r.note, Jsonb(r.composantes), Jsonb(detail), job_id])
    return {"parcelles_notees": repartition["notes"], "composantes_inconnues": repartition["inconnu"],
            "poids_version": poids.version, "poids_empreinte": poids.empreinte,
            "criteres_connus": {"zonage": zonage_connu, "bati": bati_connu, "risque": risque_connu,
                                "marche": marche_connu}}

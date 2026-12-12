"""Publication atomique d'une commune.

Une seule transaction : remplacement des objets des couches validées, recalcul des croisements,
recalcul des notes, bascule des versions (nouvelle -> ``publiee``, ancienne -> ``remplacee``).
Au moindre échec tout est annulé : la version précédente reste servie telle quelle, et les
fichiers bruts de chaque version restent sur disque.
"""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy import Connection, Engine, text

from ingestion import croisements, notation
from ingestion.couches import COUCHES, ORDRE_PUBLICATION, Couche
from ingestion.staging import nom_table
from scoring import JeuDePoids

# Colonnes calculées à la publication, en plus des colonnes de transit.
EXTRAS: dict[str, dict[str, str]] = {
    "parcelle": {
        "surface_geom_m2": "ST_Area(geom)",
        "compacite": "CASE WHEN ST_Perimeter(geom) > 0 THEN 4 * pi() * ST_Area(geom) / ST_Perimeter(geom) ^ 2 END",
        "geom_reparee": "_reparee",
        # Point WGS84 au micro-degré servi par la carte, la recherche et la fiche (migration 0004), calculé ici.
        "lon": "round(ST_X(ST_Transform(ST_PointOnSurface(geom), 4326))::numeric, 6)::float8",
        "lat": "round(ST_Y(ST_Transform(ST_PointOnSurface(geom), 4326))::numeric, 6)::float8",
    },
    "mutation_parcelle": {
        "parcelle_connue": "EXISTS (SELECT 1 FROM parcelle p WHERE p.id = s.parcelle_id)",
    },
}
# Lignes de référence partagées entre communes (document d'un PLUi, mutation à cheval) : upsert.
CONFLITS: dict[str, str] = {
    "commune": "ON CONFLICT (code_insee) DO UPDATE SET nom = EXCLUDED.nom, code_epci = EXCLUDED.code_epci, "
               "code_departement = EXCLUDED.code_departement, population = EXCLUDED.population, "
               "geom = EXCLUDED.geom, source_version_id = EXCLUDED.source_version_id",
    "document_urbanisme": "ON CONFLICT (id) DO UPDATE SET partition = EXCLUDED.partition, "
                          "type_document = EXCLUDED.type_document, idurba = EXCLUDED.idurba, "
                          "statut = EXCLUDED.statut, date_version = EXCLUDED.date_version, "
                          "grid_nom = EXCLUDED.grid_nom, grid_titre = EXCLUDED.grid_titre, url = EXCLUDED.url, "
                          "geom = EXCLUDED.geom, source_version_id = EXCLUDED.source_version_id",
    "mutation": "ON CONFLICT (id) DO NOTHING",
    "mutation_parcelle": "ON CONFLICT DO NOTHING",
}
SANS_SUPPRESSION = {"commune", "document_urbanisme", "mutation_parcelle"}
# Lignes partagées entre communes (document d'un PLUi : 10 communes de Touraine-Est Vallées) :
# publiées en fin de transaction. Deux communes publiées en parallèle se disputent la même ligne ;
# la verrouiller en dernier réduit l'attente de l'autre à la fin de la transaction (quelques ms)
# au lieu des croisements et des notes (minutes, au-delà du lock_timeout).
PUBLIEES_EN_DERNIER = ("document_urbanisme",)


def _remplacer(conn: Connection, couche: Couche, insee: str, version_id: int) -> int:
    if couche.table is None:
        return 0
    if couche.nom not in SANS_SUPPRESSION:
        conn.execute(text(f"""
            DELETE FROM {couche.table} WHERE code_insee = :insee AND source_version_id IN (
              SELECT id FROM source_version WHERE source = :source AND couche = :couche AND perimetre = :insee)
        """), {"insee": insee, "source": couche.source, "couche": couche.nom})
    colonnes = list(couche.colonnes)
    cibles = [f'"{c}"' for c in colonnes]
    valeurs = [f's."{c}"' for c in colonnes]
    if couche.geom:
        cibles.append("geom")
        valeurs.append("s.geom")
    for col, expr in EXTRAS.get(couche.nom, {}).items():
        cibles.append(col)
        valeurs.append(expr.replace("geom", "s.geom") if "ST_" in expr else expr)
    filtre = "s._rejet IS NULL"
    if couche.nom == "mutation_parcelle":
        # Seulement les liens des mutations rattachées à cette commune (publiées juste avant).
        filtre += " AND EXISTS (SELECT 1 FROM mutation m WHERE m.id = s.mutation_id AND m.code_insee = :insee)"
    if couche.nom != "mutation_parcelle":
        cibles.append("source_version_id")
        valeurs.append(":version")
    sql = (f"INSERT INTO {couche.table} ({', '.join(cibles)}) "
           f"SELECT {', '.join(valeurs)} FROM staging.\"{nom_table(couche.nom, insee)}\" s "
           f"WHERE {filtre} {CONFLITS.get(couche.nom, '')}")
    return conn.execute(text(sql), {"version": version_id, "insee": insee}).rowcount


def publier_commune(engine: Engine, job_id: int | None, insee: str, validees: dict[str, int],
                    poids: JeuDePoids) -> dict[str, Any]:
    """``validees`` : couche -> id de source_version contrôlée en transit, prête à publier."""
    rapport: dict[str, Any] = {"publiees": {}, "durees_s": {}}
    if "mutation" not in validees:
        validees = {c: v for c, v in validees.items() if c != "mutation_parcelle"}
    with engine.begin() as conn:
        conn.execute(text("SET LOCAL lock_timeout = '60s'"))
        t = time.perf_counter()
        for nom in ORDRE_PUBLICATION:
            if nom in validees and nom not in PUBLIEES_EN_DERNIER:
                rapport["publiees"][nom] = _remplacer(conn, COUCHES[nom], insee, validees[nom])
        rapport["durees_s"]["remplacement"] = round(time.perf_counter() - t, 1)
        t = time.perf_counter()
        rapport["croisements"] = croisements.calculer(conn, insee, job_id)
        rapport["durees_s"]["croisements"] = round(time.perf_counter() - t, 1)
        t = time.perf_counter()
        rapport["notes"] = notation.noter_commune(conn, insee, job_id, poids, validees)
        rapport["durees_s"]["notes"] = round(time.perf_counter() - t, 1)
        for nom in PUBLIEES_EN_DERNIER:
            if nom in validees:
                rapport["publiees"][nom] = _remplacer(conn, COUCHES[nom], insee, validees[nom])
        for nom, version_id in validees.items():
            couche = COUCHES[nom]
            conn.execute(text("""
                UPDATE source_version SET etat = 'remplacee'
                WHERE source = :source AND couche = :couche AND perimetre = :insee AND etat = 'publiee' AND id <> :id
            """), {"source": couche.source, "couche": nom, "insee": insee, "id": version_id})
            conn.execute(text("UPDATE source_version SET etat = 'publiee', publie_le = now() WHERE id = :id"),
                         {"id": version_id})
    return rapport


def renoter_commune(engine: Engine, job_id: int | None, insee: str, poids: JeuDePoids) -> dict[str, Any]:
    """Recalcule les composantes et la note depuis la base, sans réimporter (autres paramètres)."""
    with engine.begin() as conn:
        return notation.noter_commune(conn, insee, job_id, poids, {})

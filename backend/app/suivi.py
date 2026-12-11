"""Suivi des parcelles par utilisateur : statut (à voir, visitée, écartée) et note libre.

Le suivi appartient à un compte : un autre utilisateur ne le voit pas. Une parcelle se désigne
par son identifiant cadastral, sans clé étrangère vers ``parcelle`` (voir ``app/tables.py``) :
le suivi survit à la republication des données, et une parcelle disparue d'un nouvel import
reste listée (sans position) au lieu d'être perdue.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, text

from app.recherche import POIDS_DEFAUT

SUIVI_MAX_CARTE = 5_000

COLONNES = "parcelle_id, statut, note_libre, cree_le, modifie_le"


def _sortie(l: Any) -> dict[str, Any]:
    return {"parcelle_id": l.parcelle_id, "statut": l.statut, "note_libre": l.note_libre, "cree_le": l.cree_le,
            "modifie_le": l.modifie_le}


def lire(conn: Connection, compte_id: int, parcelle_id: str) -> dict[str, Any] | None:
    l = conn.execute(text(f"SELECT {COLONNES} FROM app.suivi WHERE compte_id = :c AND parcelle_id = :p"),
                     {"c": compte_id, "p": parcelle_id}).first()
    return None if l is None else _sortie(l)


def pour_ids(conn: Connection, compte_id: int, ids: list[str]) -> dict[str, dict[str, Any]]:
    """Suivi de l'utilisateur pour une page de résultats, par identifiant de parcelle."""
    if not ids:
        return {}
    lignes = conn.execute(text(f"SELECT {COLONNES} FROM app.suivi WHERE compte_id = :c AND parcelle_id = ANY(:ids)"),
                          {"c": compte_id, "ids": ids})
    return {l.parcelle_id: _sortie(l) for l in lignes}


def poser(conn: Connection, compte_id: int, parcelle_id: str, statut: str, note_libre: str) -> dict[str, Any]:
    l = conn.execute(text(f"""
        INSERT INTO app.suivi (compte_id, parcelle_id, statut, note_libre)
        VALUES (:c, :p, :s, :n)
        ON CONFLICT (compte_id, parcelle_id)
        DO UPDATE SET statut = excluded.statut, note_libre = excluded.note_libre, modifie_le = now()
        RETURNING {COLONNES}"""), {"c": compte_id, "p": parcelle_id, "s": statut, "n": note_libre}).one()
    return _sortie(l)


def retirer(conn: Connection, compte_id: int, parcelle_id: str) -> bool:
    n = conn.execute(text("DELETE FROM app.suivi WHERE compte_id = :c AND parcelle_id = :p"),
                     {"c": compte_id, "p": parcelle_id}).rowcount
    return n > 0


def pour_carte(conn: Connection, compte_id: int, statuts: list[str] | None = None) -> list[dict[str, Any]]:
    """Toutes les parcelles suivies de l'utilisateur, avec un point intérieur (WGS84) pour la carte."""
    params: dict[str, Any] = {"c": compte_id, "pv": POIDS_DEFAUT.version, "max": SUIVI_MAX_CARTE}
    filtre = ""
    if statuts:
        filtre = "AND s.statut = ANY(:statuts)"
        params["statuts"] = statuts
    lignes = conn.execute(text(f"""
        SELECT s.parcelle_id, s.statut, s.note_libre, s.cree_le, s.modifie_le,
               co.nom AS commune, p.section, p.numero, pn.note::float8 AS note,
               ST_X(pt.c) AS lon, ST_Y(pt.c) AS lat
        FROM app.suivi s
        LEFT JOIN parcelle p ON p.id = s.parcelle_id
        LEFT JOIN commune co ON co.code_insee = p.code_insee
        LEFT JOIN parcelle_note pn ON pn.parcelle_id = p.id AND pn.poids_version = :pv
        LEFT JOIN LATERAL (SELECT ST_Transform(ST_PointOnSurface(p.geom), 4326) AS c) pt ON p.id IS NOT NULL
        WHERE s.compte_id = :c {filtre}
        ORDER BY s.modifie_le DESC, s.parcelle_id
        LIMIT :max"""), params)
    return [{**_sortie(l), "commune": l.commune, "section": l.section, "numero": l.numero,
             "note": None if l.note is None else round(l.note, 1),
             "lon": None if l.lon is None else round(l.lon, 6), "lat": None if l.lat is None else round(l.lat, 6)}
            for l in lignes]

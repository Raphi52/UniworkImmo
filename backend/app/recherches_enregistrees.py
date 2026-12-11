"""Recherches enregistrées : nom, filtres et poids, et parcelles « nouvelles depuis ta dernière visite ».

À chaque visite (création, ouverture), le résultat complet de la recherche est photographié
dans ``app.recherche_vue`` (identifiants seuls, calculé en SQL sans passer par Python). Une
parcelle est NOUVELLE si elle est retenue aujourd'hui et absente de cet instantané : elle est
apparue par un nouvel import (nouvelle commune, nouvelle parcelle), un changement de zonage ou
de contrainte, une nouvelle vente DVF, ou un suivi changé (filtre de suivi). Les couches
republiées depuis la visite sur les communes de la recherche sont listées pour en dire la cause
probable. Rien n'est envoyé ailleurs : le compte se lit dans l'interface.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Connection, text

from app.recherche import Contexte, Requete, charger_contexte, construire, poids_effectifs
from app.schemas import Filtres

MAX_PAR_COMPTE = 50
MAX_NOUVEAUX_IDS = 1_000
COLONNES = "id, nom, filtres, cree_le, modifie_le, derniere_visite"


class RechercheIntrouvable(LookupError):
    pass


class NomDejaPris(ValueError):
    pass


class TropDeRecherches(ValueError):
    pass


def _requete(conn: Connection, filtres: Filtres, compte_id: int) -> tuple[Contexte, Requete]:
    ctx = charger_contexte(conn, filtres.communes)
    return ctx, construire(filtres, ctx, poids_effectifs(filtres.poids), compte_id=compte_id)


def _sql_filtre(r: Requete) -> str:
    return f"""SELECT p.id FROM parcelle p
               LEFT JOIN parcelle_note pn ON pn.parcelle_id = p.id AND pn.poids_version = :pv
               WHERE {r.where}"""


def _photographier(conn: Connection, recherche_id: int, r: Requete) -> int:
    """Remplace l'instantané par le résultat d'aujourd'hui ; rend le nombre de parcelles retenues."""
    conn.execute(text("DELETE FROM app.recherche_vue WHERE recherche_id = :rid"), {"rid": recherche_id})
    n = conn.execute(text(f"INSERT INTO app.recherche_vue (recherche_id, parcelle_id) "
                          f"SELECT :rid, f.id FROM ({_sql_filtre(r)}) f"), {**r.params, "rid": recherche_id}).rowcount
    conn.execute(text("UPDATE app.recherche_enregistree SET derniere_visite = now() WHERE id = :rid"),
                 {"rid": recherche_id})
    return n


def _compter(conn: Connection, recherche_id: int, r: Requete) -> tuple[int, int]:
    l = conn.execute(text(f"""
        SELECT count(*) AS total,
               count(*) FILTER (WHERE NOT EXISTS (
                 SELECT 1 FROM app.recherche_vue v WHERE v.recherche_id = :rid AND v.parcelle_id = f.id)) AS nouveaux
        FROM ({_sql_filtre(r)}) f"""), {**r.params, "rid": recherche_id}).one()
    return int(l.total), int(l.nouveaux)


def _publications(conn: Connection, communes: list[str], depuis: datetime) -> list[dict[str, Any]]:
    lignes = conn.execute(text("""
        SELECT couche, source, max(publie_le) AS publie_le, count(DISTINCT perimetre) AS communes
        FROM source_version
        WHERE etat IN ('publiee', 'remplacee') AND perimetre = ANY(:c) AND publie_le > :depuis
        GROUP BY couche, source ORDER BY max(publie_le) DESC, couche"""), {"c": communes, "depuis": depuis})
    return [dict(l._mapping) for l in lignes]


def _decrire(conn: Connection, l: Any, compte_id: int) -> dict[str, Any]:
    filtres = Filtres.model_validate(l.filtres)
    ctx, r = _requete(conn, filtres, compte_id)
    total, nouveaux = _compter(conn, l.id, r)
    return {"id": l.id, "nom": l.nom, "filtres": filtres, "cree_le": l.cree_le, "modifie_le": l.modifie_le,
            "derniere_visite": l.derniere_visite, "total": total, "nouveaux": nouveaux,
            "publications": _publications(conn, ctx.communes, l.derniere_visite)}


def _ligne(conn: Connection, compte_id: int, recherche_id: int) -> Any:
    l = conn.execute(text(f"SELECT {COLONNES} FROM app.recherche_enregistree WHERE id = :rid AND compte_id = :c"),
                     {"rid": recherche_id, "c": compte_id}).first()
    if l is None:
        raise RechercheIntrouvable(f"recherche {recherche_id} introuvable")
    return l


def _filtres_json(filtres: Filtres) -> str:
    return filtres.model_dump_json(exclude_none=True, exclude_defaults=True)


def lister(conn: Connection, compte_id: int) -> list[dict[str, Any]]:
    lignes = conn.execute(text(f"SELECT {COLONNES} FROM app.recherche_enregistree WHERE compte_id = :c "
                               "ORDER BY lower(nom), id"), {"c": compte_id}).all()
    return [_decrire(conn, l, compte_id) for l in lignes]


def creer(conn: Connection, compte_id: int, nom: str, filtres: Filtres) -> dict[str, Any]:
    ctx, r = _requete(conn, filtres, compte_id)  # valide les communes avant d'écrire
    n = conn.execute(text("SELECT count(*) FROM app.recherche_enregistree WHERE compte_id = :c"),
                     {"c": compte_id}).scalar_one()
    if n >= MAX_PAR_COMPTE:
        raise TropDeRecherches(f"{MAX_PAR_COMPTE} recherches enregistrées au plus : supprimer d'abord une ancienne")
    if conn.execute(text("SELECT 1 FROM app.recherche_enregistree WHERE compte_id = :c AND nom = :n"),
                    {"c": compte_id, "n": nom}).first():
        raise NomDejaPris(f"une recherche s'appelle déjà « {nom} »")
    rid = conn.execute(text("INSERT INTO app.recherche_enregistree (compte_id, nom, filtres) "
                            "VALUES (:c, :n, CAST(:f AS jsonb)) RETURNING id"),
                       {"c": compte_id, "n": nom, "f": _filtres_json(filtres)}).scalar_one()
    _photographier(conn, rid, r)
    return _decrire(conn, _ligne(conn, compte_id, rid), compte_id)


def modifier(conn: Connection, compte_id: int, recherche_id: int, nom: str, filtres: Filtres) -> dict[str, Any]:
    """Renomme et remplace les filtres ; d'autres filtres = un autre résultat : l'instantané repart d'aujourd'hui."""
    avant = _ligne(conn, compte_id, recherche_id)
    ctx, r = _requete(conn, filtres, compte_id)
    if conn.execute(text("SELECT 1 FROM app.recherche_enregistree WHERE compte_id = :c AND nom = :n AND id <> :rid"),
                    {"c": compte_id, "n": nom, "rid": recherche_id}).first():
        raise NomDejaPris(f"une recherche s'appelle déjà « {nom} »")
    nouveaux_filtres = _filtres_json(filtres)
    conn.execute(text("UPDATE app.recherche_enregistree SET nom = :n, filtres = CAST(:f AS jsonb), modifie_le = now() "
                      "WHERE id = :rid"), {"n": nom, "f": nouveaux_filtres, "rid": recherche_id})
    if Filtres.model_validate(avant.filtres) != filtres:
        _photographier(conn, recherche_id, r)
    return _decrire(conn, _ligne(conn, compte_id, recherche_id), compte_id)


def supprimer(conn: Connection, compte_id: int, recherche_id: int) -> None:
    n = conn.execute(text("DELETE FROM app.recherche_enregistree WHERE id = :rid AND compte_id = :c"),
                     {"rid": recherche_id, "c": compte_id}).rowcount
    if not n:
        raise RechercheIntrouvable(f"recherche {recherche_id} introuvable")


def visiter(conn: Connection, compte_id: int, recherche_id: int) -> dict[str, Any]:
    """Ouvre la recherche : rend les parcelles nouvelles (ordre de la recherche), puis remet le compteur à zéro."""
    l = _ligne(conn, compte_id, recherche_id)
    filtres = Filtres.model_validate(l.filtres)
    _, r = _requete(conn, filtres, compte_id)
    nouveaux = conn.execute(text(f"""
        SELECT p.id FROM parcelle p
        LEFT JOIN parcelle_note pn ON pn.parcelle_id = p.id AND pn.poids_version = :pv
        WHERE {r.where} AND NOT EXISTS (
          SELECT 1 FROM app.recherche_vue v WHERE v.recherche_id = :rid AND v.parcelle_id = p.id)
        ORDER BY {r.note} DESC, coalesce((pn.composantes->'surface_utile'->>'valeur')::float8, 0) DESC, p.id
        LIMIT :max"""), {**r.params, "rid": recherche_id, "max": MAX_NOUVEAUX_IDS}).scalars().all()
    _photographier(conn, recherche_id, r)
    return {"recherche": _decrire(conn, _ligne(conn, compte_id, recherche_id), compte_id),
            "nouveaux_ids": list(nouveaux)}

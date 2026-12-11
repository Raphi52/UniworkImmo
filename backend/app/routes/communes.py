"""Communes autorisées (celles importées en base), EPCI et couverture des données par commune."""

from __future__ import annotations

import unicodedata
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import text

from app.dependances import REPONSES_AUTH, Conn, Connecte
from app.recherche import CommunesInconnues, charger_contexte, criteres_connus, statut_couche
from app.schemas import CommuneSortie, CouvertureCommune, EpciSortie, Erreur, Insee
from ingestion.couches import COUCHES, ORDRE_PUBLICATION

routeur = APIRouter(tags=["communes"])


def _plier(s: str) -> str:
    """Minuscules sans accents ni tirets : « joue les tours » trouve « Joué-lès-Tours »."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return " ".join(s.replace("-", " ").replace("'", " ").split())


@routeur.get(
    "/communes", response_model=list[CommuneSortie], summary="Communes autorisées",
    description="Communes du référentiel importé (code INSEE en texte), filtrables par nom ou code (q, sans "
                "accents ni casse) et par EPCI. `parcelles` = 0 : commune référencée mais pas encore importée.",
    responses=REPONSES_AUTH,
)
def communes(_: Connecte, conn: Conn,
             q: Annotated[str | None, Query(max_length=80, description="Nom ou début de code INSEE")] = None,
             epci: Annotated[str | None, Query(pattern=r"^[0-9]{9}$", description="Code SIREN de l'EPCI")] = None,
             ) -> list[CommuneSortie]:
    lignes = conn.execute(text("""
        SELECT c.code_insee, c.nom, c.code_epci, c.code_departement, c.population,
               (SELECT count(*) FROM parcelle p WHERE p.code_insee = c.code_insee) AS parcelles,
               ST_XMin(e) AS ouest, ST_YMin(e) AS sud, ST_XMax(e) AS est, ST_YMax(e) AS nord
        FROM commune c CROSS JOIN LATERAL (SELECT ST_Transform(ST_Envelope(c.geom), 4326)::box2d AS e) x
        WHERE (CAST(:epci AS text) IS NULL OR c.code_epci = :epci)
        ORDER BY c.nom, c.code_insee"""), {"epci": epci}).all()
    motif = _plier(q) if q else ""
    sortie = []
    for l in lignes:
        if motif and motif not in _plier(l.nom) and not l.code_insee.startswith(motif):
            continue
        sortie.append(CommuneSortie(
            code_insee=l.code_insee, nom=l.nom, code_epci=l.code_epci, code_departement=l.code_departement,
            population=l.population, parcelles=l.parcelles,
            emprise=[round(v, 6) for v in (l.ouest, l.sud, l.est, l.nord)]))
    return sortie


@routeur.get("/communes/epci", response_model=list[EpciSortie], summary="EPCI présents",
             description="Intercommunalités des communes importées, avec leur nombre de communes.",
             responses=REPONSES_AUTH)
def epcis(_: Connecte, conn: Conn) -> list[EpciSortie]:
    lignes = conn.execute(text("SELECT code_epci, count(*) FROM commune WHERE code_epci IS NOT NULL "
                               "GROUP BY code_epci ORDER BY code_epci")).all()
    return [EpciSortie(code_epci=l[0], communes=l[1]) for l in lignes]


@routeur.get(
    "/couverture", response_model=list[CouvertureCommune], summary="Couverture des données par commune",
    description="Pour chaque commune et chaque couche attendue : `a_jour` (dernière version publiée), "
                "`version_precedente` (le dernier import a échoué, l'ancienne version est servie), `INCONNU` "
                "(source indisponible, aucune version publiée) ou `manquante` (jamais importée). Les critères "
                "INCONNUS ne sont jamais traités comme une absence de contrainte.",
    responses={**REPONSES_AUTH, 422: {"model": Erreur, "description": "Commune inconnue ou paramètre invalide"}},
)
def couverture(_: Connecte, conn: Conn,
               communes: Annotated[list[Insee] | None, Query(max_length=100, description="Vide = toutes")] = None,
               ) -> list[CouvertureCommune]:
    try:
        ctx = charger_contexte(conn, communes or [])
    except CommunesInconnues as exc:
        raise HTTPException(422, str(exc)) from exc
    sortie = []
    for insee in ctx.communes:
        couches = ctx.couches.get(insee, {})
        lignes = []
        for nom in ORDRE_PUBLICATION:
            l = couches.get(nom)
            erreurs = (l or {}).get("dernier_essai_erreurs") or []
            premiere = erreurs[0] if erreurs else None
            lignes.append({
                "couche": nom, "source": (l or {}).get("source") or COUCHES[nom].source,
                "statut": statut_couche(l), "millesime": (l or {}).get("millesime"),
                "publie_le": (l or {}).get("publie_le"), "dernier_essai_etat": (l or {}).get("dernier_essai_etat"),
                "dernier_essai_le": (l or {}).get("dernier_essai_le"),
                "erreur": None if premiere is None else (premiere if isinstance(premiere, str)
                                                         else str(premiere.get("message") or premiere))[:500],
            })
        sortie.append(CouvertureCommune(
            code_insee=insee, nom=ctx.noms[insee], complete=all(x["statut"] == "a_jour" for x in lignes),
            criteres={k: ("connu" if v else "INCONNU") for k, v in criteres_connus(couches).items()},
            couches=lignes))
    return sortie

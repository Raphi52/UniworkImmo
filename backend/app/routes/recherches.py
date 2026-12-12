"""Recherches enregistrées de l'utilisateur connecté et compte des parcelles nouvelles."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response

from app import recherches_enregistrees as re_
from app import usage
from app.dependances import REPONSES_AUTH, Conn, Connecte
from app.recherche import CommunesInconnues
from app.routes.usage import ActionId
from app.schemas import Erreur, RechercheEnregistree, RechercheEnregistreeEntree, Visite

routeur = APIRouter(tags=["recherches enregistrées"])

ID = Annotated[int, Path(ge=1, description="Identifiant de la recherche enregistrée")]
R404 = {404: {"model": Erreur, "description": "Recherche introuvable (ou d'un autre utilisateur)"}}
R409 = {409: {"model": Erreur, "description": "Nom déjà pris, ou trop de recherches enregistrées"}}
R422 = {422: {"model": Erreur, "description": "Filtre invalide ou commune non importée"}}
DESCRIPTION_NOUVEAUX = (
    "`nouveaux` = parcelles retenues aujourd'hui et absentes du résultat à la dernière visite (nouvel import, "
    "changement de zonage, nouvelle vente…) ; `publications` = couches republiées depuis la visite sur les "
    "communes de la recherche, cause probable. Rien n'est envoyé par mail ni ailleurs.")


def _erreurs(exc: Exception) -> HTTPException:
    if isinstance(exc, re_.RechercheIntrouvable):
        return HTTPException(404, str(exc))
    if isinstance(exc, (re_.NomDejaPris, re_.TropDeRecherches)):
        return HTTPException(409, str(exc))
    if isinstance(exc, CommunesInconnues):
        return HTTPException(422, str(exc))
    raise exc


@routeur.get("/recherches", response_model=list[RechercheEnregistree], summary="Recherches enregistrées",
             description="Les recherches de l'utilisateur connecté, par nom, avec leur compte de parcelles "
                         "nouvelles. " + DESCRIPTION_NOUVEAUX, responses=REPONSES_AUTH)
def lister(u: Connecte, conn: Conn) -> list[RechercheEnregistree]:
    return [RechercheEnregistree(**r) for r in re_.lister(conn, u.id)]


@routeur.post("/recherches", status_code=201, response_model=RechercheEnregistree,
              summary="Enregistrer une recherche (nom, filtres, poids)",
              description=f"La création compte comme une visite : le résultat du jour est photographié. Au plus "
                          f"{re_.MAX_PAR_COMPTE} recherches par utilisateur, noms uniques.",
              responses={**REPONSES_AUTH, **R409, **R422})
def creer(corps: RechercheEnregistreeEntree, u: Connecte, conn: Conn, action_id: ActionId = None,
          ) -> RechercheEnregistree:
    try:
        sortie = re_.creer(conn, u.id, corps.nom, corps.filtres)
    except (re_.NomDejaPris, re_.TropDeRecherches, CommunesInconnues) as exc:
        raise _erreurs(exc) from exc
    if action_id is not None:  # validé avec la création, jamais sans elle
        usage.enregistrer(conn, u, "saved_create", action_id)
    conn.commit()
    return RechercheEnregistree(**sortie)


@routeur.put("/recherches/{recherche_id}", response_model=RechercheEnregistree,
             summary="Renommer ou changer les filtres d'une recherche",
             description="D'autres filtres donnent un autre résultat : le compte des nouveautés repart d'aujourd'hui. "
                         "Un simple renommage le garde.",
             responses={**REPONSES_AUTH, **R404, **R409, **R422})
def modifier(recherche_id: ID, corps: RechercheEnregistreeEntree, u: Connecte, conn: Conn) -> RechercheEnregistree:
    try:
        sortie = re_.modifier(conn, u.id, recherche_id, corps.nom, corps.filtres)
    except (re_.RechercheIntrouvable, re_.NomDejaPris, CommunesInconnues) as exc:
        raise _erreurs(exc) from exc
    conn.commit()
    return RechercheEnregistree(**sortie)


@routeur.delete("/recherches/{recherche_id}", status_code=204, summary="Supprimer une recherche enregistrée",
                responses={**REPONSES_AUTH, **R404})
def supprimer(recherche_id: ID, u: Connecte, conn: Conn) -> Response:
    try:
        re_.supprimer(conn, u.id, recherche_id)
    except re_.RechercheIntrouvable as exc:
        raise _erreurs(exc) from exc
    conn.commit()
    return Response(status_code=204)


@routeur.post("/recherches/{recherche_id}/visite", response_model=Visite, summary="Ouvrir une recherche enregistrée",
              description="Rend les parcelles nouvelles depuis la visite précédente (pour les signaler dans la "
                          f"liste, {re_.MAX_NOUVEAUX_IDS} au plus), puis photographie le résultat du jour : le "
                          "compte repart de zéro. " + DESCRIPTION_NOUVEAUX,
              responses={**REPONSES_AUTH, **R404})
def visiter(recherche_id: ID, u: Connecte, conn: Conn, action_id: ActionId = None) -> Visite:
    try:
        sortie = re_.visiter(conn, u.id, recherche_id)
    except re_.RechercheIntrouvable as exc:
        raise _erreurs(exc) from exc
    # Seul saved_open compte : la recherche que l'interface relance ensuite n'est pas une validation de filtres.
    if action_id is not None:
        usage.enregistrer(conn, u, "saved_open", action_id)
    conn.commit()
    return Visite(**sortie)

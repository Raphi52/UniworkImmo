"""Dépendances FastAPI : base de données, utilisateur connecté, administrateur."""

from __future__ import annotations

from typing import Annotated, Iterator

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyCookie
from sqlalchemy import Connection, Engine

from app.comptes import Utilisateur, lire_session
from app.reglages import COOKIE_SESSION
from app.schemas import Erreur

# Déclare le cookie de session dans l'OpenAPI (securitySchemes) ; la vérification est faite ci-dessous.
cookie_session = APIKeyCookie(name=COOKIE_SESSION, auto_error=False,
                              description="Cookie httpOnly posé par POST /auth/connexion")

REPONSES_AUTH = {
    401: {"model": Erreur, "description": "Session absente, expirée ou invalide"},
}
REPONSES_ADMIN = {**REPONSES_AUTH, 403: {"model": Erreur, "description": "Réservé aux administrateurs"}}


def moteur(request: Request) -> Engine:
    return request.app.state.moteur


def connexion(request: Request) -> Iterator[Connection]:
    with request.app.state.moteur.connect() as conn:
        yield conn


def utilisateur_courant(request: Request, jeton: Annotated[str | None, Depends(cookie_session)]) -> Utilisateur:
    if jeton and len(jeton) <= 128:
        with request.app.state.moteur.connect() as conn:
            utilisateur = lire_session(conn, jeton)
        if utilisateur is not None:
            return utilisateur
    raise HTTPException(status_code=401, detail="authentification requise")


def administrateur(utilisateur: Annotated[Utilisateur, Depends(utilisateur_courant)]) -> Utilisateur:
    if not utilisateur.admin:
        raise HTTPException(status_code=403, detail="réservé aux administrateurs")
    return utilisateur


Conn = Annotated[Connection, Depends(connexion)]
Connecte = Annotated[Utilisateur, Depends(utilisateur_courant)]
Admin = Annotated[Utilisateur, Depends(administrateur)]

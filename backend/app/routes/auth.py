"""Connexion, déconnexion, utilisateur courant."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import Engine

from app.comptes import connecter, fermer_session
from app.dependances import REPONSES_AUTH, Conn, Connecte, cookie_session, moteur
from app.reglages import BLOCAGE_MINUTES, COOKIE_SESSION, ECHECS_AVANT_BLOCAGE, reglages
from app.routes.usage import emettre
from app.schemas import Erreur, Identifiants, Moi

routeur = APIRouter(prefix="/auth", tags=["authentification"])


@routeur.post(
    "/connexion", response_model=Moi, summary="Ouvrir une session",
    description=("Vérifie l'identifiant et le mot de passe (argon2id) et pose le cookie de session httpOnly "
                 f"« {COOKIE_SESSION} » (SameSite=Lax). Après {ECHECS_AVANT_BLOCAGE} échecs consécutifs, "
                 f"le compte est bloqué {BLOCAGE_MINUTES} minutes (429)."),
    responses={200: {"headers": {"Set-Cookie": {"schema": {"type": "string"}, "description":
                                                f"{COOKIE_SESSION}=…; HttpOnly; SameSite=Lax; Path=/"}}},
               401: {"model": Erreur, "description": "Identifiant ou mot de passe incorrect"},
               429: {"model": Erreur, "description": "Compte temporairement bloqué"}},
)
def connexion(identifiants: Identifiants, response: Response, m: Annotated[Engine, Depends(moteur)],
              conn: Conn) -> Moi:
    r = reglages()
    issue = connecter(m, identifiants.identifiant, identifiants.mot_de_passe, r.session_heures)
    if issue.refus == "bloque":
        attente = max(1, int((issue.bloque_jusqua - datetime.now(timezone.utc)).total_seconds()))
        raise HTTPException(429, "compte temporairement bloqué après trop d'échecs",
                            headers={"Retry-After": str(attente)})
    if issue.utilisateur is None:
        raise HTTPException(401, "identifiant ou mot de passe incorrect")
    response.set_cookie(COOKIE_SESSION, issue.jeton, max_age=r.session_heures * 3600, httponly=True,
                        secure=r.cookie_secure, samesite="lax", path="/")
    emettre(conn, issue.utilisateur, "login_ok")  # compteur des accès, à part des actions métier
    return Moi(identifiant=issue.utilisateur.identifiant, role=issue.utilisateur.role)


@routeur.post("/deconnexion", status_code=204, summary="Fermer la session",
              description="Supprime la session côté serveur et efface le cookie. Sans session : sans effet.")
def deconnexion(request: Request, response: Response, m: Annotated[Engine, Depends(moteur)],
                jeton: Annotated[str | None, Depends(cookie_session)]) -> Response:
    if jeton and len(jeton) <= 128:
        fermer_session(m, jeton)
    reponse = Response(status_code=204)
    reponse.delete_cookie(COOKIE_SESSION, path="/", httponly=True, secure=reglages().cookie_secure, samesite="lax")
    return reponse


@routeur.get("/moi", response_model=Moi, summary="Utilisateur connecté", responses=REPONSES_AUTH)
def moi(utilisateur: Connecte) -> Moi:
    return Moi(identifiant=utilisateur.identifiant, role=utilisateur.role)

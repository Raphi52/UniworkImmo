"""Collecte des gestes d'usage côté API : en-tête X-Action-Id, émission après succès, geste visuel map_select.

Contrat avec l'interface (cahier des charges, sections 04, 06 et 07) :

- chaque geste volontaire porte l'en-tête ``X-Action-Id`` (UUID), le même si la requête est rejouée : l'événement
  est dédupliqué sur cet identifiant (``app.usage.enregistrer``). Une action = un événement, quel que soit son type ;
- sans cet en-tête, rien n'est compté : un appel technique (page suivante, poids déplacés, relance, points, tuiles,
  fiche préchargée ou relue avec d'autres poids) ou un script n'est pas un geste. Seule la connexion réussie est
  comptée par l'API seule (login_ok, compteur à part des actions métier) ;
- l'identité vient de la session ; rien de la requête (filtres, note libre, identifiant de parcelle, adresse IP) n'entre
  dans l'événement, seulement ``resultat_vide`` et ``origine`` ;
- une panne de la collecte ne fait jamais échouer la requête : la perte est comptée (``app.usage_perte``).
"""

from __future__ import annotations

import logging
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection

from app import usage
from app.dependances import REPONSES_AUTH, Conn, Connecte
from app.schemas import Erreur

journal = logging.getLogger("uniwork.usage")

ActionId = Annotated[str | None, Header(alias="X-Action-Id", description=(
    "UUID du geste volontaire de l'utilisateur, le même si la requête est rejouée (un seul événement d'usage)"))]
# Catégorie d'origine d'une ouverture de fiche : mêmes valeurs que app.usage.ORIGINES.
OrigineFiche = Literal["liste", "carte", "suivi", "autre"]


def emettre(conn: Connection, compte, type_: str, action_id: str | uuid.UUID | None = None, **attributs) -> str:
    """Enregistre l'événement d'un geste abouti, puis valide la transaction de la requête (route de lecture).

    Ne lève jamais : un événement refusé par la base est compté perdu par ``enregistrer`` ; une validation impossible
    (connexion coupée) l'est ici, et la réponse métier part quand même. Une route qui écrit appelle ``enregistrer``
    avant SA validation : l'événement naît avec l'action et disparaît avec elle.
    """
    issue = usage.enregistrer(conn, compte, type_, action_id, attributs or None)
    try:
        conn.commit()
    except Exception as exc:  # noqa: BLE001 — la collecte ne fait jamais échouer l'action métier
        motif = f"erreur_validation:{exc.__class__.__name__}"
        journal.warning("événement d'usage perdu (%s) : type=%s", motif, type_)
        usage._compter_perte(conn, motif)  # base injoignable : gardée en mémoire, écrite avec l'événement suivant
        return "perdu"
    return issue


routeur = APIRouter(tags=["usage"])


class GesteVisuel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["map_select"] = Field(description=(
        "map_select : sélection explicite d'une parcelle sur la carte qui n'ouvre pas de fiche (si elle en ouvre une, "
        "seul fiche_open origine carte compte, sous le même X-Action-Id)"))


@routeur.post(
    "/usage/evenement", status_code=204, summary="Signaler un geste visuel (sélection sur la carte)",
    description=("Pour les seuls gestes sans requête métier : `map_select`. Jamais un zoom, un survol ni un chargement "
                 "de tuiles. L'identité vient de la session ; `X-Action-Id` (UUID, obligatoire) déduplique le geste : "
                 "s'il a déjà ouvert une fiche (fiche_open origine carte), rien n'est ajouté."),
    responses={**REPONSES_AUTH, 422: {"model": Erreur, "description": "Type de geste ou X-Action-Id invalide"}},
)
def evenement(geste: GesteVisuel, u: Connecte, conn: Conn,
              action_id: Annotated[uuid.UUID, Header(alias="X-Action-Id", description="UUID du geste")]) -> Response:
    emettre(conn, u, geste.type, action_id)
    return Response(status_code=204)

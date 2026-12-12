"""Suivi des parcelles par l'utilisateur connecté : statut et note libre."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Response
from sqlalchemy import text

from app import suivi, usage
from app.dependances import REPONSES_AUTH, Conn, Connecte
from app.routes.usage import ActionId
from app.schemas import Erreur, IdParcelle, StatutSuivi, SuiviCarte, SuiviEntree, SuiviSortie

routeur = APIRouter(tags=["suivi"])

ID = Annotated[IdParcelle, Path(description="Identifiant cadastral, 14 caractères")]


@routeur.get(
    "/suivi", response_model=list[SuiviCarte], summary="Parcelles suivies (carte et liste)",
    description=f"Toutes les parcelles suivies par l'utilisateur connecté, les plus récemment modifiées d'abord "
                f"({suivi.SUIVI_MAX_CARTE} au plus), avec un point intérieur (WGS84) pour la carte. Une parcelle "
                "absente des données publiées reste listée, sans position.",
    responses=REPONSES_AUTH,
)
def lister(u: Connecte, conn: Conn,
           statut: Annotated[list[StatutSuivi] | None, Query(description="Statuts retenus ; absent = tous")] = None,
           ) -> list[SuiviCarte]:
    return [SuiviCarte(**s) for s in suivi.pour_carte(conn, u.id, statut)]


@routeur.put(
    "/suivi/{parcelle_id}", response_model=SuiviSortie, summary="Suivre une parcelle (statut, note libre)",
    description="Crée ou remplace le suivi de la parcelle pour l'utilisateur connecté : statut `a_voir`, "
                "`visitee` ou `ecartee`, et note libre (4 000 caractères au plus). Visible de lui seul.",
    responses={**REPONSES_AUTH, 404: {"model": Erreur, "description": "Parcelle absente de la base"},
               422: {"model": Erreur, "description": "Statut ou note invalide"}},
)
def poser(parcelle_id: ID, corps: SuiviEntree, u: Connecte, conn: Conn, action_id: ActionId = None) -> SuiviSortie:
    if conn.execute(text("SELECT 1 FROM parcelle WHERE id = :p"), {"p": parcelle_id}).first() is None:
        raise HTTPException(404, f"parcelle {parcelle_id} absente de la base")
    avant = suivi.lire(conn, u.id, parcelle_id)
    note = corps.note_libre.strip()
    sortie = suivi.poser(conn, u.id, parcelle_id, corps.statut, note)
    # Modification effective seulement (statut ou note) ; l'événement ne garde ni la note ni la parcelle.
    if action_id is not None and (avant is None or (avant["statut"], avant["note_libre"]) != (corps.statut, note)):
        usage.enregistrer(conn, u, "follow_change", action_id)
    conn.commit()
    return SuiviSortie(**sortie)


@routeur.delete(
    "/suivi/{parcelle_id}", status_code=204, summary="Ne plus suivre une parcelle",
    description="Efface le statut et la note libre de la parcelle pour l'utilisateur connecté.",
    responses={**REPONSES_AUTH, 404: {"model": Erreur, "description": "Parcelle non suivie"}},
)
def retirer(parcelle_id: ID, u: Connecte, conn: Conn, action_id: ActionId = None) -> Response:
    if not suivi.retirer(conn, u.id, parcelle_id):
        raise HTTPException(404, f"parcelle {parcelle_id} non suivie")
    if action_id is not None:  # statut retiré : modification effective
        usage.enregistrer(conn, u, "follow_change", action_id)
    conn.commit()
    return Response(status_code=204)

"""Recherche de parcelles, fiche parcelle et export du résultat."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response

from app.dependances import REPONSES_AUTH, Conn, Connecte
from app.exports import TYPES, ecrire_csv, ecrire_xlsx
from app.fiche import lire_fiche
from app.recherche import (
    COLONNES, TOLERANCE_COUVERTURE_PCT, TRI, CommunesInconnues, Contexte, charger_contexte, compter, construire,
    couverture_resumee, executer, pages, poids_effectifs, poids_sortie, version_donnees,
)
from app.reglages import reglages
from app.schemas import Erreur, ExportDemande, Fiche, Filtres, IdParcelle, Recherche, ReponseRecherche

routeur = APIRouter(tags=["parcelles"])

REPONSE_422 = {422: {"model": Erreur, "description": "Filtre invalide ou commune non importée"}}


def _contexte(conn, filtres: Filtres) -> Contexte:
    try:
        return charger_contexte(conn, filtres.communes)
    except CommunesInconnues as exc:
        raise HTTPException(422, str(exc)) from exc


def _avertissements(f: Filtres, ctx: Contexte) -> list[str]:
    sortie = []
    for resume in couverture_resumee(ctx):
        inconnus = [k for k, v in resume["criteres"].items() if v == "INCONNU"]
        if inconnus:
            sortie.append(f"{resume['nom']} ({resume['code_insee']}) : données INCONNUES pour "
                          + ", ".join(inconnus))
    if f.mode == "exploration":
        sortie.append("mode exploration : les parcelles dont une donnée filtrée est INCONNUE sont gardées et "
                      "signalées ligne par ligne")
    return sortie


@routeur.post(
    "/parcelles/search", response_model=ReponseRecherche, summary="Rechercher et classer des parcelles",
    description=(
        "Filtres typés sur les croisements précalculés (aucun calcul géométrique à la volée hors emprise). "
        f"Tri stable : {TRI}. `total` = nombre exact de parcelles retenues. Poids personnalisés : la note est "
        "recalculée en SQL (fonction `uniwork_note`) depuis les composantes stockées. La réponse porte la "
        "version des données et l'état de couverture des communes interrogées."),
    responses={**REPONSES_AUTH, **REPONSE_422},
)
def rechercher(demande: Recherche, _: Connecte, conn: Conn) -> ReponseRecherche:
    ctx = _contexte(conn, demande)
    poids = poids_effectifs(demande.poids)
    requete = construire(demande, ctx, poids)
    total, resultats = executer(conn, requete, demande.taille, (demande.page - 1) * demande.taille)
    return ReponseRecherche(
        total=total, page=demande.page, taille=demande.taille, pages=pages(total, demande.taille), tri=TRI,
        mode=demande.mode, tolerance_couverture_pct=TOLERANCE_COUVERTURE_PCT, colonnes=COLONNES,
        resultats=resultats, version=version_donnees(conn, ctx.communes, poids), poids=poids_sortie(poids),
        couverture=couverture_resumee(ctx), avertissements=_avertissements(demande, ctx))


@routeur.get(
    "/parcelles/{parcelle_id}", response_model=Fiche, summary="Fiche parcelle",
    description="Verdict en trois lignes, référence, surfaces fiscale et géométrique, zones et part en %, "
                "règlement et liens, risques, servitudes, prescriptions, bâti, ventes DVF, détail de la note "
                "ligne par ligne avec source et date, géométrie GeoJSON (WGS84).",
    responses={**REPONSES_AUTH, 404: {"model": Erreur, "description": "Parcelle absente de la base"}},
)
def fiche(parcelle_id: Annotated[IdParcelle, Path(description="Identifiant cadastral, 14 caractères")],
          _: Connecte, conn: Conn) -> Fiche:
    donnees = lire_fiche(conn, parcelle_id)
    if donnees is None:
        raise HTTPException(404, f"parcelle {parcelle_id} absente de la base")
    return Fiche(**donnees)


@routeur.post(
    "/exports", summary="Exporter le résultat (CSV UTF-8 ou XLSX)",
    description=(
        "Mêmes filtres, mêmes colonnes (`colonnes` de la recherche, plus `version_donnees`) et même tri que "
        "`POST /parcelles/search`. `selection` restreint aux lignes choisies ; sans elle, tout le résultat "
        "filtré. Au-delà de la limite (`UNIWORK_EXPORT_MAX_LIGNES`, 50 000 par défaut) : 413, à affiner. "
        "CSV : RFC 4180, séparateur virgule, UTF-8 avec BOM. Cellules texte commençant par = + - @ "
        "tabulation ou retour chariot préfixées d'une apostrophe (formules neutralisées). En-têtes : "
        "`X-Uniwork-Total`, `X-Uniwork-Version-Donnees`, `X-Uniwork-Poids`."),
    response_class=Response,
    responses={
        200: {"description": "Fichier exporté",
              "content": {TYPES["csv"]: {"schema": {"type": "string"}},
                          TYPES["xlsx"]: {"schema": {"type": "string", "format": "binary"}}},
              "headers": {
                  "Content-Disposition": {"schema": {"type": "string"}, "description": "attachment; filename=…"},
                  "X-Uniwork-Total": {"schema": {"type": "integer"}, "description": "Lignes exportées"},
                  "X-Uniwork-Version-Donnees": {"schema": {"type": "string"},
                                                "description": "Même valeur que version.donnees de la recherche"},
                  "X-Uniwork-Poids": {"schema": {"type": "string"}, "description": "Jeu de poids de la note"}}},
        **REPONSES_AUTH, **REPONSE_422,
        413: {"model": Erreur, "description": "Trop de lignes : affiner les filtres"},
    },
)
def exporter(demande: ExportDemande, _: Connecte, conn: Conn) -> Response:
    f = demande.filtres
    ctx = _contexte(conn, f)
    poids = poids_effectifs(f.poids)
    requete = construire(f, ctx, poids, selection=demande.selection)
    maximum = reglages().export_max_lignes
    total = compter(conn, requete)
    if total > maximum:
        raise HTTPException(413, f"{total} lignes : l'export est limité à {maximum}, affiner les filtres")
    total, resultats = executer(conn, requete, None)
    version = version_donnees(conn, ctx.communes, poids)
    if demande.format == "csv":
        contenu = ecrire_csv(resultats, version["donnees"])
    else:
        contenu = ecrire_xlsx(resultats, version["donnees"], f.model_dump(mode="json", exclude_none=True), total,
                              demande.selection is not None)
    nom = f"uniwork-parcelles-{datetime.now():%Y%m%d-%H%M%S}.{demande.format}"
    return Response(content=contenu, media_type=TYPES[demande.format], headers={
        "Content-Disposition": f'attachment; filename="{nom}"',
        "X-Uniwork-Total": str(total), "X-Uniwork-Version-Donnees": version["donnees"],
        "X-Uniwork-Poids": poids.version,
    })

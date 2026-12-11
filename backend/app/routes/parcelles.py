"""Recherche de parcelles, fiche parcelle et export du résultat."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Response
from pydantic import ValidationError

from app.dependances import REPONSES_AUTH, Conn, Connecte
from app.exports import TYPES, ecrire_csv, ecrire_xlsx
from app.fiche import lire_fiche
from app.recherche import (
    COLONNES, TOLERANCE_COUVERTURE_PCT, TRI, CommunesInconnues, Contexte, charger_contexte, compter, construire,
    couverture_resumee, executer, pages, points, poids_effectifs, poids_sortie, version_donnees,
)
from app.reglages import reglages
from app.schemas import (
    Erreur, ExportDemande, Fiche, Filtres, IdParcelle, Poids, Recherche, ReponsePoints, ReponseRecherche,
)

routeur = APIRouter(tags=["parcelles"])

REPONSE_422 = {422: {"model": Erreur, "description": "Filtre invalide ou commune non importée"}}
POINTS_MAX = 50_000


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


@routeur.post(
    "/parcelles/points", response_model=ReponsePoints, summary="Points de tout le résultat (carte)",
    description=(
        "Mêmes filtres et même tri que `POST /parcelles/search`, sans pagination : chaque parcelle retenue "
        f"réduite à `[id, note, lon, lat]`, au plus {POINTS_MAX} (les premières dans l'ordre). Sert à colorer "
        "la carte selon la note des poids actifs, à afficher le résultat sous le zoom des tuiles et à retrouver "
        "le rang (donc la page) d'une parcelle cliquée sur la carte."),
    responses={**REPONSES_AUTH, **REPONSE_422},
)
def points_resultat(filtres: Filtres, _: Connecte, conn: Conn) -> ReponsePoints:
    ctx = _contexte(conn, filtres)
    poids = poids_effectifs(filtres.poids)
    total, lignes = points(conn, construire(filtres, ctx, poids), POINTS_MAX)
    return ReponsePoints(total=total, limite=POINTS_MAX, tri=TRI, poids=poids_sortie(poids), points=lignes)


@routeur.get(
    "/parcelles/{parcelle_id}", response_model=Fiche, summary="Fiche parcelle",
    description="Verdict en trois lignes, référence, surfaces fiscale et géométrique, zones et part en %, "
                "règlement et liens, risques, servitudes, prescriptions, bâti, ventes DVF, détail de la note "
                "ligne par ligne avec source et date, géométrie GeoJSON (WGS84). `poids` (facultatif) : le jeu "
                "de poids actif de la recherche, en JSON ; la note, ses points et le verdict le suivent.",
    responses={**REPONSES_AUTH, 404: {"model": Erreur, "description": "Parcelle absente de la base"},
               422: {"model": Erreur, "description": "Identifiant ou poids invalide"}},
)
def fiche(parcelle_id: Annotated[IdParcelle, Path(description="Identifiant cadastral, 14 caractères")],
          _: Connecte, conn: Conn,
          poids: Annotated[str | None, Query(max_length=400, description=(
              'Jeu de poids en JSON, mêmes champs que `poids` de la recherche, ex. {"surface_utile": 30, '
              '"absence_bati": 25, "risques": 20, "forme": 10, "marche": 15, "penalite_inconnu": 8} ; '
              "absent = defaut-v1"))] = None) -> Fiche:
    try:
        jeu = poids_effectifs(Poids.model_validate_json(poids) if poids else None)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False, include_context=False)) from exc
    donnees = lire_fiche(conn, parcelle_id, jeu)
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

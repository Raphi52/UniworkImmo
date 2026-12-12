"""Recherche de parcelles, fiche parcelle et export du résultat."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Response
from pydantic import ValidationError

from app import fiche_pdf, suivi
from app.dependances import REPONSES_AUTH, Conn, Connecte
from app.exports import TYPES, ecrire_csv, ecrire_xlsx
from app.fiche import lire_fiche
from app.recherche import (
    COLONNES, TOLERANCE_COUVERTURE_PCT, TRI, TRI_DISTANCE, CommunesInconnues, Contexte, charger_contexte, compter,
    construire, couverture_resumee, executer, pages, points, poids_effectifs, poids_sortie, version_donnees,
)
from app.reglages import reglages
from app.routes import usage as route_usage
from app.routes.usage import ActionId, OrigineFiche, emettre
from app.schemas import (
    DemandeProches, Erreur, ExportDemande, Fiche, Filtres, IdParcelle, Poids, Recherche, ReponsePoints,
    ReponseProches, ReponseRecherche,
)

routeur = APIRouter(tags=["parcelles"])
# POST /usage/evenement (geste visuel de la carte) : monté ici, main.py ne listant que les routeurs de domaine.
routeur.include_router(route_usage.routeur)

REPONSE_422 = {422: {"model": Erreur, "description": "Filtre invalide ou commune non importée"}}
POINTS_MAX = 50_000
PoidsRequete = Annotated[str | None, Query(max_length=400, description=(
    'Jeu de poids en JSON, mêmes champs que `poids` de la recherche, ex. {"surface_utile": 30, '
    '"absence_bati": 25, "risques": 20, "forme": 10, "marche": 15, "penalite_inconnu": 8} ; absent = defaut-v1'))]

OrigineRequete = Annotated[OrigineFiche | None, Query(description=(
    "D'où la fiche est ouverte (statistiques d'usage, avec l'en-tête X-Action-Id) : liste, carte, suivi (signe d'une "
    "parcelle suivie sur la carte) ou autre ; absent = autre"))]

EchelleRequete = Annotated[str | None, Query(max_length=120, description=(
    "Échelle de couleur relative au résultat : une classe « min-max » par « ; », de la plus basse à la plus haute, "
    "ex. 93.4-97.8;97.9-99.5;99.6-99.8;99.9-99.9;100-100 (2 à 5 classes, bornes de 0 à 100)"))]


def _fiche(conn, parcelle_id: str, poids: str | None) -> dict:
    try:
        jeu = poids_effectifs(Poids.model_validate_json(poids) if poids else None)
    except ValidationError as exc:
        raise HTTPException(422, exc.errors(include_url=False, include_context=False)) from exc
    donnees = lire_fiche(conn, parcelle_id, jeu)
    if donnees is None:
        raise HTTPException(404, f"parcelle {parcelle_id} absente de la base")
    return donnees


def _contexte(conn, filtres: Filtres) -> Contexte:
    try:
        return charger_contexte(conn, filtres.communes)
    except CommunesInconnues as exc:
        raise HTTPException(422, str(exc)) from exc


LIBELLES_CRITERES = {"surface": "surface", "zonage": "zonage", "bati": "bâti", "risque_inondation": "risque inondation",
                     "servitudes": "servitudes", "prescriptions": "prescriptions", "ventes": "ventes DVF"}
COMMUNES_NOMMEES = 6


def avertissements_inconnus(resumes: list[dict]) -> list[str]:
    """Un avertissement par ENSEMBLE de critères INCONNUS, avec ses communes, jamais un par commune : sur les
    54 communes, dix lignes remplissaient l'en-tête de la liste et cachaient les résultats (recette du lot 7)."""
    groupes: dict[tuple[str, ...], list[str]] = {}
    for resume in resumes:
        inconnus = tuple(k for k, v in resume["criteres"].items() if v == "INCONNU")
        if inconnus:
            groupes.setdefault(inconnus, []).append(f"{resume['nom']} ({resume['code_insee']})")
    sortie = []
    for criteres, communes in groupes.items():
        n, reste = len(communes), len(communes) - COMMUNES_NOMMEES
        noms = ", ".join(communes[:COMMUNES_NOMMEES])
        if reste > 0:
            noms += f" et {reste} autre{'s' if reste > 1 else ''} (voir Couverture)"
        sortie.append(f"Données INCONNUES ({', '.join(LIBELLES_CRITERES.get(c, c) for c in criteres)}) — "
                      f"{n} commune{'s' if n > 1 else ''} : {noms}")
    return sortie


def _avertissements(f: Filtres, ctx: Contexte) -> list[str]:
    sortie = avertissements_inconnus(couverture_resumee(ctx))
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
def rechercher(demande: Recherche, u: Connecte, conn: Conn, action_id: ActionId = None) -> ReponseRecherche:
    ctx = _contexte(conn, demande)
    poids = poids_effectifs(demande.poids)
    requete = construire(demande, ctx, poids, compte_id=u.id)
    total, resultats = executer(conn, requete, demande.taille, (demande.page - 1) * demande.taille)
    reponse = ReponseRecherche(
        total=total, page=demande.page, taille=demande.taille, pages=pages(total, demande.taille), tri=TRI,
        mode=demande.mode, tolerance_couverture_pct=TOLERANCE_COUVERTURE_PCT, colonnes=COLONNES,
        resultats=resultats, version=version_donnees(conn, ctx.communes, poids), poids=poids_sortie(poids),
        couverture=couverture_resumee(ctx), avertissements=_avertissements(demande, ctx),
        suivis=suivi.pour_ids(conn, u.id, [l["id"] for l in resultats]))
    # Validation volontaire de filtres (en-tête X-Action-Id) : jamais une page suivante, des poids déplacés ni une relance.
    if action_id is not None and demande.page == 1:
        emettre(conn, u, "search_run", action_id, resultat_vide=total == 0)
    return reponse


@routeur.post(
    "/parcelles/points", response_model=ReponsePoints, summary="Points de tout le résultat (carte)",
    description=(
        "Mêmes filtres et même tri que `POST /parcelles/search`, sans pagination : chaque parcelle retenue "
        f"réduite à `[id, note, lon, lat]`, au plus {POINTS_MAX} (les premières dans l'ordre). Sert à colorer "
        "la carte selon la note des poids actifs, à afficher le résultat sous le zoom des tuiles et à retrouver "
        "le rang (donc la page) d'une parcelle cliquée sur la carte."),
    responses={**REPONSES_AUTH, **REPONSE_422},
)
def points_resultat(filtres: Filtres, u: Connecte, conn: Conn) -> Response:
    ctx = _contexte(conn, filtres)
    poids = poids_effectifs(filtres.poids)
    total, tableau = points(conn, construire(filtres, ctx, poids, compte_id=u.id), POINTS_MAX)
    # Le tableau des points arrive en JSON de PostgreSQL (jusqu'à 50 000 lignes) : il est posé tel quel dans la
    # réponse, l'en-tête seul passe par le modèle. Même forme que ReponsePoints (tests/api/test_poids.py).
    entete = ReponsePoints(total=total, limite=POINTS_MAX, tri=TRI, poids=poids_sortie(poids), points=[])
    corps = entete.model_dump_json(exclude={"points"})
    return Response(corps[:-1] + ',"points":' + tableau + "}", media_type="application/json")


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
          u: Connecte, conn: Conn, poids: PoidsRequete = None, origine: OrigineRequete = None,
          action_id: ActionId = None) -> Fiche:
    sortie = Fiche(**_fiche(conn, parcelle_id, poids), suivi=suivi.lire(conn, u.id, parcelle_id))
    # Ouverture voulue (en-tête X-Action-Id) : jamais un préchargement ni la même fiche relue avec d'autres poids.
    if action_id is not None:
        emettre(conn, u, "fiche_open", action_id, origine=origine or "autre")
    return sortie


@routeur.get(
    "/parcelles/{parcelle_id}/pdf", summary="Fiche parcelle en PDF",
    description="La fiche imprimable : verdict, carte de situation (cadastre, bâti et zones du PLU importés, "
                "dessinés en vectoriel, échelle et nord), faits clés, détail de la note ligne par ligne avec source "
                "et date, zonage et règlement, risques, servitudes, prescriptions, bâti, ventes DVF, suivi de "
                "l'utilisateur, puis les versions de sources publiées (millésime, date, licence, empreinte). "
                "Produite en Python pur (fpdf2), sans réseau ni logiciel système. `poids` : comme la fiche. "
                "`echelle` : l'échelle de couleur de la carte quand elle est relative au résultat ; la parcelle et la "
                "légende du PDF la reprennent (absente : échelle absolue 0-100).",
    response_class=Response,
    responses={200: {"description": "Fichier PDF", "content": {"application/pdf": {"schema": {
                   "type": "string", "format": "binary"}}},
                     "headers": {"Content-Disposition": {"schema": {"type": "string"},
                                                         "description": "attachment; filename=…"}}},
               **REPONSES_AUTH, 404: {"model": Erreur, "description": "Parcelle absente de la base"},
               422: {"model": Erreur, "description": "Identifiant, poids ou échelle invalide"}},
)
def fiche_en_pdf(parcelle_id: Annotated[IdParcelle, Path(description="Identifiant cadastral, 14 caractères")],
                 u: Connecte, conn: Conn, poids: PoidsRequete = None, echelle: EchelleRequete = None,
                 action_id: ActionId = None) -> Response:
    try:
        classes = fiche_pdf.lire_echelle(echelle)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    donnees = _fiche(conn, parcelle_id, poids)
    edition = datetime.now().astimezone()
    contenu = fiche_pdf.produire(conn, donnees, suivi.lire(conn, u.id, parcelle_id), edition, classes)
    reponse = Response(content=contenu, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{fiche_pdf.nom_fichier(donnees, edition)}"'})
    if action_id is not None:
        emettre(conn, u, "pdf_created", action_id)
    return reponse


@routeur.post(
    "/parcelles/proches", response_model=ReponseProches, summary="Parcelles autour d'un point (visite sur place)",
    description=("Parcelles dont le bord est à moins de `rayon_m` du point (position du téléphone ou adresse "
                 f"géocodée), triées par {TRI_DISTANCE}. Sans `filtres` : toutes les parcelles importées ; avec : "
                 "ceux d'une recherche (enregistrée ou non). Le suivi de l'utilisateur est rendu à part (`suivis`)."),
    responses={**REPONSES_AUTH, **REPONSE_422},
)
def proches(demande: DemandeProches, u: Connecte, conn: Conn) -> ReponseProches:
    filtres = demande.filtres or Filtres()
    ctx = _contexte(conn, filtres)
    poids = poids_effectifs(filtres.poids)
    requete = construire(filtres, ctx, poids, compte_id=u.id, autour=(demande.lon, demande.lat, demande.rayon_m))
    total, resultats = executer(conn, requete, demande.limite, distance=True)
    avertissements = [a for a in _avertissements(filtres, ctx) if filtres.communes or "INCONNUES" not in a]
    return ReponseProches(
        origine=[demande.lon, demande.lat], rayon_m=demande.rayon_m, total=total, limite=demande.limite,
        tri=TRI_DISTANCE, resultats=resultats, suivis=suivi.pour_ids(conn, u.id, [l["id"] for l in resultats]),
        poids=poids_sortie(poids), avertissements=avertissements)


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
def exporter(demande: ExportDemande, u: Connecte, conn: Conn, action_id: ActionId = None) -> Response:
    f = demande.filtres
    ctx = _contexte(conn, f)
    poids = poids_effectifs(f.poids)
    requete = construire(f, ctx, poids, selection=demande.selection, compte_id=u.id)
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
    reponse = Response(content=contenu, media_type=TYPES[demande.format], headers={
        "Content-Disposition": f'attachment; filename="{nom}"',
        "X-Uniwork-Total": str(total), "X-Uniwork-Version-Donnees": version["donnees"],
        "X-Uniwork-Poids": poids.version,
    })
    if action_id is not None:
        emettre(conn, u, "list_export", action_id)
    return reponse

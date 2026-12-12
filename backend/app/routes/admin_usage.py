"""Tableau de bord des usages : lecture des indicateurs (administrateurs seulement).

Chaque réponse rend son cadre : bornes de la période (et de la précédente, pour les évolutions), fuseau
Europe/Paris, fraîcheur (instant du calcul, dernier événement reçu) et couverture de la collecte, pour ne
jamais présenter une absence de collecte comme une absence d'usage. Période par défaut : les 28 derniers
jours complets. Un utilisateur client reçoit 403 ; sans session, 401.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy import text

from app import indicateurs as ind
from app.dependances import REPONSES_ADMIN, Admin, Conn
from app.schemas import (
    Erreur,
    FicheClientUsage,
    FicheUtilisateurUsage,
    Fonction,
    FonctionsUsage,
    PageAudit,
    PageClients,
    PageUtilisateurs,
    ResumeUsage,
    Segment,
    SerieUsage,
    StatutCompte,
    TypeMetier,
)

routeur = APIRouter(prefix="/admin", tags=["tableau de bord"])

REPONSES = {**REPONSES_ADMIN, 422: {"model": Erreur, "description": "Période ou filtre invalide"}}
REPONSES_FICHE = {**REPONSES, 404: {"model": Erreur, "description": "Organisation ou compte inconnu"}}


@dataclass(frozen=True)
class Filtres:
    periode: ind.Periode
    portee: ind.Portee


def filtres(
    du: Annotated[date | None, Query(alias="from", description="Premier jour (Europe/Paris), inclus ; défaut : "
                                                               "28 jours avant « to »")] = None,
    au: Annotated[date | None, Query(alias="to", description="Dernier jour (Europe/Paris), inclus ; défaut : "
                                                            "hier (28 derniers jours complets)")] = None,
    client_id: Annotated[int | None, Query(ge=1, description="Organisation cliente")] = None,
    user_id: Annotated[int | None, Query(ge=1, description="Compte utilisateur")] = None,
    feature: Annotated[Fonction | TypeMetier | None, Query(description="Fonction ou type d'événement")] = None,
) -> Filtres:
    try:
        per = ind.periode(du, au)
    except ind.PeriodeInvalide as exc:
        raise HTTPException(422, str(exc)) from None
    return Filtres(per, ind.Portee(client_id=client_id, compte_id=user_id, fonction=feature))


@dataclass(frozen=True)
class Pagination:
    page: int
    taille: int

    def decouper(self, elements: list) -> list:
        return elements[(self.page - 1) * self.taille:self.page * self.taille]


def pagination(page: Annotated[int, Query(ge=1, le=100_000)] = 1,
               taille: Annotated[int, Query(ge=1, le=200, description="Éléments par page")] = 50) -> Pagination:
    return Pagination(page, taille)


F = Annotated[Filtres, Depends(filtres)]
P = Annotated[Pagination, Depends(pagination)]


def _recent_d_abord(cle: str):
    """Tri décroissant sur une date, les absents en dernier."""
    return lambda e: (e[cle] is None, -(e[cle].timestamp() if isinstance(e[cle], datetime) else 0))


@routeur.get(
    "/usage/summary", response_model=ResumeUsage, summary="Vue d'ensemble des usages",
    description="Clients et utilisateurs actifs sur comptes éligibles (deux nombres et taux), jours actifs moyens "
                "par actif, sessions métier, actions et connexions avec leur évolution ; actifs sur 1, 7 et 30 jours "
                "glissants à la date de fin ; segments sur 28 jours ; invitations en attente, comptes sans première "
                "action ou à accompagner ; taux de recherches vides. Administrateurs et comptes de test exclus.",
    responses=REPONSES,
)
def resume(_: Admin, conn: Conn, f: F) -> ResumeUsage:
    return ResumeUsage(**ind.resume(conn, f.periode, f.portee))


@routeur.get(
    "/usage/series", response_model=SerieUsage, summary="Courbe des utilisateurs actifs",
    description="Utilisateurs actifs, actions et sessions métier par jour, ou par semaine civile (lundi au "
                "dimanche, bornée à la période ; `jours` dit si la semaine est partielle).",
    responses=REPONSES,
)
def series(_: Admin, conn: Conn, f: F,
           pas: Annotated[Literal["jour", "semaine"], Query(description="Maille des points")] = "jour") -> SerieUsage:
    return SerieUsage(cadre=ind.cadre(conn, f.periode), pas=pas, points=ind.serie(conn, f.periode, f.portee, pas))


@routeur.get(
    "/usage/features", response_model=FonctionsUsage, summary="Usage par fonction",
    description="Par fonction : volume, part des actions métier, utilisateurs distincts, dernière utilisation et "
                "évolution, avec le détail par événement (PDF et exports de listes séparés) ; fonction dominante "
                "(ex æquo compris) et taux de recherches vides. Le filtre `feature` restreint la liste, pas le total "
                "qui sert aux parts.",
    responses=REPONSES,
)
def features(_: Admin, conn: Conn, f: F) -> FonctionsUsage:
    return FonctionsUsage(**ind.fonctions(conn, f.periode, f.portee))


@routeur.get(
    "/clients", response_model=PageClients, summary="Organisations clientes et leur usage",
    description="Par organisation : comptes actifs sur comptes éligibles, jours actifs de l'organisation (union de "
                "ses comptes), sessions, usage dominant, dernier usage, invitations en attente et « historique "
                "incomplet » si la collecte ne couvre pas toute la vie d'un compte.",
    responses=REPONSES,
)
def lister_clients(_: Admin, conn: Conn, f: F, p: P,
                   tri: Annotated[Literal["libelle", "jours", "sessions", "dernier_usage"], Query()] = "libelle",
                   ) -> PageClients:
    elements = ind.clients(conn, f.periode, f.portee)
    if tri == "dernier_usage":
        elements.sort(key=_recent_d_abord("dernier_usage"))
    elif tri in ("jours", "sessions"):
        elements.sort(key=lambda e: (-e["jours_actifs" if tri == "jours" else "sessions"], e["libelle"]))
    return PageClients(cadre=ind.cadre(conn, f.periode), total=len(elements), page=p.page, taille=p.taille,
                       elements=p.decouper(elements))


@routeur.get(
    "/clients/{id}/usage", response_model=FicheClientUsage, summary="Usage d'une organisation",
    description="Indicateurs de l'organisation, courbe hebdomadaire, comptes et fonctions adoptées.",
    responses=REPONSES_FICHE,
)
def fiche_client(_: Admin, conn: Conn, f: F,
                 id: Annotated[int, Path(ge=1, description="Organisation")]) -> FicheClientUsage:  # noqa: A002
    if conn.execute(text("SELECT 1 FROM app.client WHERE id = :c"), {"c": id}).first() is None:
        raise HTTPException(404, f"organisation {id} inconnue")
    portee = ind.Portee(client_id=id, compte_id=f.portee.compte_id, fonction=f.portee.fonction)
    vue = ind.resume(conn, f.periode, portee)
    usage = ind.fonctions(conn, f.periode, portee, meta=vue["cadre"])
    ligne = ind.clients(conn, f.periode, portee)[0]
    return FicheClientUsage(
        cadre=vue["cadre"], client=ligne, resume=vue, semaines=ind.serie(conn, f.periode, portee, "semaine"),
        utilisateurs=ind.utilisateurs(conn, f.periode, portee), fonctions=usage["fonctions"],
        dominante=usage["dominante"], recherches=usage["recherches"])


@routeur.get(
    "/users", response_model=PageUtilisateurs, summary="Comptes utilisateur et leur usage",
    description="Par compte : actions, jours actifs, sessions, régularité (blocs de 7 jours sur 28) et jours par "
                "semaine, segment, fonction dominante, dernier usage, dernière connexion, délai activation → "
                "première action, « à accompagner ». Avec `feature`, seuls les comptes qui l'ont utilisée.",
    responses=REPONSES,
)
def lister_utilisateurs(
    _: Admin, conn: Conn, f: F, p: P,
    statut: Annotated[StatutCompte | None, Query(description="Statut actuel du compte")] = None,
    segment: Annotated[Segment | None, Query(description="Fréquence sur les 28 jours finissant à « to »")] = None,
    a_accompagner: Annotated[bool | None, Query()] = None,
    inclure_tests: Annotated[bool, Query(description="Comptes de recette compris")] = False,
    tri: Annotated[Literal["identifiant", "client", "jours", "dernier_usage"], Query()] = "identifiant",
) -> PageUtilisateurs:
    portee = ind.Portee(client_id=f.portee.client_id, compte_id=f.portee.compte_id, fonction=f.portee.fonction,
                        inclure_tests=inclure_tests)
    elements = [
        e for e in ind.utilisateurs(conn, f.periode, portee)
        if (statut is None or e["statut"] == statut) and (segment is None or e["segment"] == segment)
        and (a_accompagner is None or e["a_accompagner"] == a_accompagner)
        and (portee.fonction is None or e["actions"] > 0)
    ]
    if tri == "client":
        elements.sort(key=lambda e: (e["client"], e["identifiant"]))
    elif tri == "jours":
        elements.sort(key=lambda e: (-e["jours_actifs"], e["identifiant"]))
    elif tri == "dernier_usage":
        elements.sort(key=_recent_d_abord("dernier_usage"))
    else:
        elements.sort(key=lambda e: e["identifiant"])
    return PageUtilisateurs(cadre=ind.cadre(conn, f.periode), total=len(elements), page=p.page, taille=p.taille,
                            elements=p.decouper(elements))


@routeur.get(
    "/users/{id}/usage", response_model=FicheUtilisateurUsage, summary="Usage d'un compte utilisateur",
    description="Calendrier des jours actifs (actions et sessions par jour), volumes par fonction, dernière "
                "connexion et indicateurs du compte. Les administrateurs n'ont pas de fiche d'usage (404).",
    responses=REPONSES_FICHE,
)
def fiche_utilisateur(_: Admin, conn: Conn, f: F,
                      id: Annotated[int, Path(ge=1, description="Compte utilisateur")]) -> FicheUtilisateurUsage:  # noqa: A002
    if conn.execute(text("SELECT 1 FROM app.compte WHERE id = :c AND role = 'utilisateur'"),
                    {"c": id}).first() is None:
        raise HTTPException(404, f"compte utilisateur {id} inconnu")
    portee = ind.Portee(compte_id=id, fonction=f.portee.fonction, inclure_tests=True)
    usage = ind.fonctions(conn, f.periode, portee)
    return FicheUtilisateurUsage(
        cadre=usage["cadre"], utilisateur=ind.utilisateurs(conn, f.periode, portee)[0],
        calendrier=ind.calendrier(conn, f.periode, portee), fonctions=usage["fonctions"],
        dominante=usage["dominante"], recherches=usage["recherches"], connexions=usage["connexions"])


@routeur.get(
    "/audit", response_model=PageAudit, summary="Journal des administrateurs",
    description="Opérations des administrateurs de la période, de la plus récente à la plus ancienne : auteur, "
                "action, cible, résultat et référence de corrélation. `user_id` : auteur.",
    responses=REPONSES,
)
def audit(_: Admin, conn: Conn, f: F, p: P,
          action: Annotated[str | None, Query(min_length=1, max_length=64)] = None) -> PageAudit:
    total, elements = ind.journal(conn, f.periode, admin_id=f.portee.compte_id, action=action,
                                  page=p.page, taille=p.taille)
    return PageAudit(cadre=ind.cadre(conn, f.periode), total=total, page=p.page, taille=p.taille, elements=elements)

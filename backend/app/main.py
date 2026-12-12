"""Application FastAPI Uniwork Immo.

Lancement local (après ``.\\scripts\\env.ps1 start``, depuis la racine du dépôt) :

    python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

Documentation : http://127.0.0.1:8000/docs (Swagger UI) et /openapi.json. Premier compte :
``python -m app creer-compte <identifiant>`` (voir ``app/__main__.py``).
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy import Engine

from app.intergiciels import Garde
from app.reglages import reglages
from app.routes import admin_comptes, admin_usage, auth, carte, communes, exploitation, parcelles, recherches, suivi

VERSION = "0.5.0"
DESCRIPTION = """
API locale de prospection foncière : recherche et classement des parcelles (note 0-100 expliquée ligne
par ligne, poids réglables), fiche parcelle avec provenance, tuiles vectorielles, exports CSV/XLSX,
couverture des données et suivi des imports. Travail au quotidien : suivi des parcelles par utilisateur
(à voir, visitée, écartée, note libre), recherches enregistrées avec le compte des parcelles nouvelles depuis
la dernière visite, parcelles autour d'un point (visite sur place) et fiche parcelle en PDF.

**Authentification** : `POST /auth/connexion` pose un cookie de session httpOnly ; toutes les routes
métier l'exigent (401 sans session). `GET /health` est public.

**Incertitude** : chaque critère vaut `present`, `absent` ou `inconnu`. Une donnée absente n'est jamais
une absence de contrainte : mode `strict` (inconnu exclu) ou `exploration` (inconnu gardé, signalé).

**Coordonnées** : Lambert-93 (EPSG:2154) en base, WGS84 (EPSG:4326) en sortie.

Les résultats servent à présélectionner : une zone U ou AU ne prouve pas la constructibilité.
"""

TAGS = [
    {"name": "authentification", "description": "Session locale par cookie httpOnly"},
    {"name": "communes", "description": "Territoire importé et couverture des données"},
    {"name": "parcelles", "description": "Recherche, fiche (et PDF), parcelles proches et export"},
    {"name": "suivi", "description": "Statut et note libre de l'utilisateur par parcelle"},
    {"name": "recherches enregistrées", "description": "Filtres et poids nommés, parcelles nouvelles depuis la visite"},
    {"name": "carte", "description": "Tuiles vectorielles MVT"},
    {"name": "exploitation", "description": "Santé et imports"},
    {"name": "tableau de bord", "description": "Usages des clients (administrateurs) : indicateurs, organisations, "
                                               "comptes et journal des administrateurs"},
    {"name": "comptes clients", "description": "Organisations, invitations et statut des comptes (administrateurs)"},
]


def creer_app(moteur: Engine | None = None) -> FastAPI:
    """``moteur`` : base imposée (tests) ; sinon UNIWORK_DATABASE_URL, ouverte au démarrage."""

    @asynccontextmanager
    async def cycle(app: FastAPI):
        possede = moteur is None
        if possede:
            from db import creer_moteur

            app.state.moteur = creer_moteur()
        else:
            app.state.moteur = moteur
        yield
        if possede:
            app.state.moteur.dispose()

    r = reglages()
    app = FastAPI(title="Uniwork Immo — API", version=VERSION, description=DESCRIPTION, openapi_tags=TAGS,
                  lifespan=cycle)
    if moteur is not None:
        app.state.moteur = moteur  # disponible aussi sans démarrage du cycle de vie
    for module in (auth, communes, parcelles, suivi, recherches, carte, exploitation, admin_usage, admin_comptes):
        app.include_router(module.routeur)
    # Compression gzip des réponses de plus de 1 Ko si le client l'accepte (tuiles MVT : ÷ 2 à 3).
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(Garde, max_octets=r.requete_max_octets)  # ajouté en dernier = appelé en premier
    if r.cors_origines:
        app.add_middleware(CORSMiddleware, allow_origins=list(r.cors_origines), allow_credentials=True,
                           allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type", "If-None-Match"],
                           expose_headers=["X-Uniwork-Total", "X-Uniwork-Version-Donnees", "X-Uniwork-Poids",
                                           "Content-Disposition", "ETag"])
    logging.getLogger("uniwork.api").setLevel(logging.INFO)
    return app


app = creer_app()

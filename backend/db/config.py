"""Configuration partagée : URL de base, dossier de données, variables GDAL/PROJ.

Ordre de lecture : variable d'environnement, puis fichier .env à la racine du dépôt
(généré par ``scripts\\env.ps1 init``). Aucun secret n'est codé ici.
"""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

RACINE_DEPOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=1)
def lire_dotenv() -> dict[str, str]:
    """Lit .env (clé=valeur, lignes # ignorées) sans dépendance externe."""
    chemin = RACINE_DEPOT / ".env"
    valeurs: dict[str, str] = {}
    if not chemin.exists():
        return valeurs
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#") or "=" not in ligne:
            continue
        cle, _, valeur = ligne.partition("=")
        valeurs[cle.strip()] = valeur.strip().strip('"').strip("'")
    return valeurs


def parametre(nom: str, defaut: str | None = None) -> str | None:
    return os.environ.get(nom) or lire_dotenv().get(nom) or defaut


def database_url(test: bool = False) -> str:
    nom = "UNIWORK_TEST_DATABASE_URL" if test else "UNIWORK_DATABASE_URL"
    url = parametre(nom)
    if not url:
        raise RuntimeError(
            f"{nom} absent : lancer '.\\scripts\\env.ps1 start' (qui génère .env) "
            "ou définir la variable d'environnement."
        )
    return url


def dossier_donnees() -> Path:
    brut = parametre("UNIWORK_DATA_DIR", ".local/data") or ".local/data"
    chemin = Path(brut)
    if not chemin.is_absolute():
        chemin = RACINE_DEPOT / chemin
    chemin.mkdir(parents=True, exist_ok=True)
    return chemin


def configurer_gdal() -> None:
    """Renseigne GDAL_DATA et PROJ_DATA depuis l'environnement conda si la session ne l'a pas fait.

    ``scripts\\env.ps1`` les pose déjà ; ce repli couvre un lancement direct de
    ``.local\\env\\python.exe`` (tests, IDE).
    """
    base = Path(sys.prefix) / "Library" / "share"
    if not base.exists():  # Linux / macOS : share directement sous le préfixe
        base = Path(sys.prefix) / "share"
    gdal = base / "gdal"
    proj = base / "proj"
    if gdal.exists():
        os.environ.setdefault("GDAL_DATA", str(gdal))
    if proj.exists():
        os.environ.setdefault("PROJ_DATA", str(proj))
        os.environ.setdefault("PROJ_LIB", str(proj))

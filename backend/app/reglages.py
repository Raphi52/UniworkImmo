"""Réglages de l'API, lus comme ceux du moteur (variable d'environnement, puis .env).

| Variable                     | Défaut | Rôle |
|------------------------------|--------|------|
| UNIWORK_COOKIE_SECURE        | 0      | 1 derrière HTTPS (cookie « Secure ») ; 0 en local http://127.0.0.1 |
| UNIWORK_SESSION_HEURES       | 12     | durée de vie d'une session (absolue, pas glissante) |
| UNIWORK_EXPORT_MAX_LIGNES    | 50000  | au-delà, l'export est refusé (413) : affiner les filtres |
| UNIWORK_REQUETE_MAX_OCTETS   | 262144 | taille maximale d'un corps de requête (413 au-delà) |
| UNIWORK_CORS_ORIGINS         | (vide) | origines autorisées séparées par des virgules ; vide = pas de CORS |
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from db.config import parametre

COOKIE_SESSION = "uniwork_session"
ECHECS_AVANT_BLOCAGE = 5
BLOCAGE_MINUTES = 15
MDP_LONGUEUR_MIN = 12


def _entier(nom: str, defaut: int, mini: int) -> int:
    brut = parametre(nom)
    if brut is None or brut == "":
        return defaut
    valeur = int(brut)
    if valeur < mini:
        raise ValueError(f"{nom} doit valoir au moins {mini} (reçu {valeur})")
    return valeur


@dataclass(frozen=True)
class Reglages:
    cookie_secure: bool
    session_heures: int
    export_max_lignes: int
    requete_max_octets: int
    cors_origines: tuple[str, ...]


@lru_cache(maxsize=1)
def reglages() -> Reglages:
    origines = tuple(o.strip() for o in (parametre("UNIWORK_CORS_ORIGINS") or "").split(",") if o.strip())
    return Reglages(
        cookie_secure=(parametre("UNIWORK_COOKIE_SECURE") or "0").strip() in {"1", "true", "oui"},
        session_heures=_entier("UNIWORK_SESSION_HEURES", 12, 1),
        export_max_lignes=_entier("UNIWORK_EXPORT_MAX_LIGNES", 50_000, 1),
        requete_max_octets=_entier("UNIWORK_REQUETE_MAX_OCTETS", 256 * 1024, 1024),
        cors_origines=origines,
    )

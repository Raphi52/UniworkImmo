"""Jeux de poids versionnés (fichiers JSON sous scoring/poids/)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

DOSSIER_POIDS = Path(__file__).resolve().parent / "poids"
FICHIER_DEFAUT = DOSSIER_POIDS / "defaut-v1.json"
COMPOSANTES = ("surface_utile", "absence_bati", "risques", "forme", "marche")


class PoidsInvalides(ValueError):
    pass


@dataclass(frozen=True)
class JeuDePoids:
    version: str
    ponderations: dict[str, Decimal]
    penalite_inconnu: Decimal
    parametres: dict[str, Any]
    empreinte: str

    def pour_sql(self) -> dict[str, Any]:
        """Forme attendue par la fonction SQL uniwork_note(composantes, poids)."""
        return {
            "ponderations": {k: str(v) for k, v in self.ponderations.items()},
            "penalite_inconnu": str(self.penalite_inconnu),
        }


def depuis_dict(donnees: dict[str, Any]) -> JeuDePoids:
    pond = donnees.get("ponderations") or {}
    if set(pond) != set(COMPOSANTES):
        raise PoidsInvalides(f"pondérations attendues pour {COMPOSANTES}, reçu {sorted(pond)}")
    ponderations = {k: Decimal(str(pond[k])) for k in COMPOSANTES}
    if any(v < 0 for v in ponderations.values()):
        raise PoidsInvalides("pondération négative")
    if sum(ponderations.values()) != Decimal(100):
        raise PoidsInvalides(f"les pondérations doivent faire 100 (somme {sum(ponderations.values())})")
    penalite = Decimal(str(donnees.get("penalite_inconnu", 0)))
    if penalite < 0:
        raise PoidsInvalides("penalite_inconnu négative")
    brut = json.dumps(donnees, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return JeuDePoids(
        version=str(donnees["version"]),
        ponderations=ponderations,
        penalite_inconnu=penalite,
        parametres=dict(donnees.get("parametres") or {}),
        empreinte=hashlib.sha256(brut).hexdigest()[:12],
    )


def charger_poids(chemin: str | Path | None = None) -> JeuDePoids:
    fichier = Path(chemin) if chemin else FICHIER_DEFAUT
    return depuis_dict(json.loads(fichier.read_text(encoding="utf-8")))

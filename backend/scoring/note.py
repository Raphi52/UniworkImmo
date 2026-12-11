"""Assemblage de la note 0-100 et de son détail ligne par ligne (source et date par ligne).

La formule est celle de la fonction SQL ``uniwork_note`` (migration 0001) :
  note = borne[0, 100]( somme des pondération x score des composantes connues
                        - penalite_inconnu x nombre de composantes inconnues )
arrondie au dixième, demi vers le haut. ``calculer_note`` est testée contre la fonction SQL.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from scoring.composantes import INCONNU, TOUTES, Composante, EntreeParcelle
from scoring.nombres import fr, m2
from scoring.poids import JeuDePoids


@dataclass(frozen=True)
class RefSource:
    """Provenance d'un critère : nom lisible, date de la donnée, version importée."""

    libelle: str
    date: str | None
    version_id: int | None


@dataclass(frozen=True)
class ResultatNote:
    note: Decimal
    composantes: dict[str, dict[str, Any]]
    detail: list[dict[str, Any]]


def calculer_note(composantes: dict[str, dict[str, Any]], poids: JeuDePoids) -> Decimal:
    total = Decimal(0)
    for cle, comp in composantes.items():
        if cle not in poids.ponderations:
            continue
        if comp["etat"] == INCONNU:
            total -= poids.penalite_inconnu
        else:
            total += poids.ponderations[cle] * Decimal(str(comp["score"]))
    total = max(Decimal(0), min(Decimal(100), total))
    return total.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def _points(c: Composante, poids: JeuDePoids) -> Decimal:
    if c.etat == INCONNU:
        return -poids.penalite_inconnu
    return (poids.ponderations[c.cle] * Decimal(str(c.score))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _ligne_source(refs: list[RefSource | None]) -> tuple[str, str | None, list[int]]:
    presentes = [r for r in refs if r is not None]
    if not presentes:
        return "aucune source disponible", None, []
    libelle = " + ".join(dict.fromkeys(r.libelle for r in presentes))
    # Une date par source, dans l'ordre des sources (deux sources = deux dates, jamais la seule plus récente).
    dates = list(dict.fromkeys(r.date for r in presentes if r.date))
    return libelle, (" ; ".join(dates) if dates else None), [r.version_id for r in presentes if r.version_id]


def noter(e: EntreeParcelle, poids: JeuDePoids, refs: dict[str, list[RefSource | None]]) -> ResultatNote:
    """``refs`` : pour chaque composante (et "surface_cadastrale"), les sources qui l'alimentent."""
    composantes: dict[str, dict[str, Any]] = {}
    detail: list[dict[str, Any]] = []
    for fonction in TOUTES:
        c = fonction(e, poids.parametres)
        composantes[c.cle] = c.stockee()
        source, date, versions = _ligne_source(refs.get(c.cle, []))
        points = _points(c, poids)
        libelle = c.explication
        if c.etat == INCONNU:
            libelle = (f"INCONNU — {c.explication} : pénalité de {fr(poids.penalite_inconnu, 2)} points "
                       "(une donnée absente n'est pas une absence de contrainte)")
        detail.append({
            "critere": c.cle,
            "etat": c.etat,
            "valeur": c.valeur,
            "unite": c.unite,
            "score": c.score,
            "ponderation": float(poids.ponderations[c.cle]),
            "points": float(points),
            "libelle": libelle,
            "source": source,
            "date": date,
            "versions": versions,
        })
    # Lignes d'information (sans points) : surfaces fiscale et géométrique distinctes.
    source, date, versions = _ligne_source(refs.get("surface_cadastrale", []))
    mini, maxi = poids.parametres["surface_min_m2"], poids.parametres["surface_max_m2"]
    if e.contenance_m2 is None:
        texte = f"surface cadastrale non renseignée ; surface géométrique {m2(e.surface_geom_m2)}"
    else:
        dedans = "dans" if mini <= e.contenance_m2 <= maxi else "hors de"
        texte = (f"surface cadastrale {m2(e.contenance_m2)} ({dedans} la fourchette de {fr(mini, 0)} à {m2(maxi)}, "
                 f"bornes incluses) ; surface géométrique {m2(e.surface_geom_m2)}")
    detail.append({"critere": "info:surfaces", "etat": None, "valeur": e.contenance_m2, "unite": "m²",
                   "score": None, "ponderation": None, "points": None, "libelle": texte,
                   "source": source, "date": date, "versions": versions})
    return ResultatNote(calculer_note(composantes, poids), composantes, detail)

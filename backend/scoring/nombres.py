"""Nombres écrits en français dans les libellés lus par l'utilisateur (détail de la note, verdict, exports).

Virgule décimale, espace fine insécable entre les milliers (comme ``Intl.NumberFormat("fr-FR")`` de
l'interface, frontend/src/lib/format.ts), espace simple avant l'unité, aucun zéro inutile après la
virgule : ``100.0`` -> « 100 », ``56.25`` -> « 56,3 », ``3974.5`` -> « 3 974,5 ». Arrondi demi vers
le haut, comme la note (``scoring.note``).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

ESPACE_MILLIERS = " "


def fr(x: float | int | Decimal, decimales: int = 1) -> str:
    """``x`` arrondi à ``decimales`` chiffres après la virgule au plus, écrit à la française."""
    d = Decimal(str(x)).quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)
    entier, _, fraction = f"{abs(d):f}".partition(".")
    fraction = fraction.rstrip("0")
    signe = "-" if d < 0 and (int(entier) or fraction) else ""
    return signe + f"{int(entier):,}".replace(",", ESPACE_MILLIERS) + ("," + fraction if fraction else "")


def pct(x: float | int | Decimal, decimales: int = 1) -> str:
    """Pourcentage : « 100 % », « 56,3 % »."""
    return f"{fr(x, decimales)} %"


def m2(x: float | int | Decimal, decimales: int = 0) -> str:
    """Surface : « 3 974 m² »."""
    return f"{fr(x, decimales)} m²"

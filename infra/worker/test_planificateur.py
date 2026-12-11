"""Tests du planificateur d'import hebdomadaire (service worker).

    .\\scripts\\env.ps1 start
    python -m pytest infra\\worker -q
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from planificateur import heure_minute, jour_semaine, prochain_creneau

PARIS = ZoneInfo("Europe/Paris")


@pytest.mark.parametrize(
    ("maintenant", "jour", "heure", "attendu"),
    [
        (datetime(2026, 12, 11, 20, 0, tzinfo=PARIS), "dimanche", "03:00", datetime(2026, 12, 13, 3, 0, tzinfo=PARIS)),
        (datetime(2026, 12, 13, 2, 59, tzinfo=PARIS), "dimanche", "03:00", datetime(2026, 12, 13, 3, 0, tzinfo=PARIS)),
        # Pile a l'heure : le creneau vient d'etre servi, le suivant est la semaine d'apres.
        (datetime(2026, 12, 13, 3, 0, tzinfo=PARIS), "dimanche", "03:00", datetime(2026, 12, 20, 3, 0, tzinfo=PARIS)),
        (datetime(2026, 12, 13, 3, 0, tzinfo=PARIS), "0", "03:00", datetime(2026, 12, 14, 3, 0, tzinfo=PARIS)),
        (datetime(2026, 12, 13, 3, 0, tzinfo=PARIS), "Sunday", "23:30", datetime(2026, 12, 13, 23, 30, tzinfo=PARIS)),
        # Passage a l'heure d'ete (29/03/2026) : 03:00 reste 03:00 heure locale, en UTC+2.
        (datetime(2026, 3, 27, 12, 0, tzinfo=PARIS), "dimanche", "03:00", datetime(2026, 3, 29, 3, 0, tzinfo=PARIS)),
    ],
)
def test_prochain_creneau(maintenant, jour, heure, attendu):
    cible = prochain_creneau(maintenant, jour_semaine(jour), *heure_minute(heure))
    assert cible == attendu
    assert cible.weekday() == attendu.weekday()
    assert (cible.hour, cible.minute) == (attendu.hour, attendu.minute)
    assert cible > maintenant or cible == attendu


def test_heure_ete_decalage_utc():
    cible = prochain_creneau(datetime(2026, 3, 27, 12, 0, tzinfo=PARIS), 6, 3, 0)
    assert cible.utcoffset().total_seconds() == 2 * 3600


@pytest.mark.parametrize("valeur", ["funday", "7", "-1", ""])
def test_jour_invalide(valeur):
    with pytest.raises(ValueError):
        jour_semaine(valeur)


@pytest.mark.parametrize("valeur", ["24:00", "3h", "03:60", "", "03"])
def test_heure_invalide(valeur):
    with pytest.raises(ValueError):
        heure_minute(valeur)

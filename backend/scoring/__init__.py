"""Note 0-100 des parcelles : module pur (aucun accès base ni réseau).

- ``scoring.poids`` : jeux de poids versionnés (``scoring/poids/*.json``) ;
- ``scoring.composantes`` : une fonction par critère, état présent / absent / inconnu ;
- ``scoring.note`` : note, composantes stockées et détail ligne par ligne.
"""

from scoring.composantes import ABSENT, INCONNU, PRESENT, EntreeParcelle, Intersection, dans_bornes
from scoring.note import RefSource, ResultatNote, calculer_note, noter
from scoring.poids import JeuDePoids, charger_poids

__all__ = [
    "ABSENT", "INCONNU", "PRESENT", "EntreeParcelle", "Intersection", "JeuDePoids", "RefSource",
    "ResultatNote", "calculer_note", "charger_poids", "dans_bornes", "noter",
]

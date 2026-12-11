"""Import planifié hebdomadaire : processus du service ``worker`` de infra/docker-compose.yml.

Attend le prochain créneau ``UNIWORK_IMPORT_JOUR`` à ``UNIWORK_IMPORT_HEURE`` (fuseau ``TZ``,
défaut Europe/Paris), lance ``python -m ingestion refresh --paralleles UNIWORK_IMPORT_PARALLELES``,
journalise son code de sortie sur la sortie standard (``docker compose logs worker``), puis recommence.

Codes de l'import (voir backend/ingestion/__main__.py) : 0 publié ou inchangé, 1 une commune non
publiée (sa version précédente reste servie), 3 un autre import était déjà en cours. Le suivi
détaillé est en base : ``GET /api/health`` et ``GET /api/admin/imports``.

``UNIWORK_IMPORT_IMMEDIAT=1`` lance aussi un rafraîchissement dès le démarrage du service.
Un import ponctuel se lance à part : ``docker compose run --rm worker python -m ingestion run ...``.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

JOURS = {
    "lundi": 0, "mardi": 1, "mercredi": 2, "jeudi": 3, "vendredi": 4, "samedi": 5, "dimanche": 6,
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
}

_enfant: subprocess.Popen | None = None


def jour_semaine(valeur: str) -> int:
    v = valeur.strip().lower()
    if v in JOURS:
        return JOURS[v]
    if v.isdigit() and 0 <= int(v) <= 6:
        return int(v)  # 0 = lundi, comme datetime.weekday()
    raise ValueError(f"UNIWORK_IMPORT_JOUR invalide : {valeur!r} (lundi..dimanche ou 0..6, 0 = lundi)")


def heure_minute(valeur: str) -> tuple[int, int]:
    h, _, m = valeur.strip().partition(":")
    if not (h.isdigit() and m.isdigit() and 0 <= int(h) <= 23 and 0 <= int(m) <= 59):
        raise ValueError(f"UNIWORK_IMPORT_HEURE invalide : {valeur!r} (HH:MM)")
    return int(h), int(m)


def prochain_creneau(maintenant: datetime, jour: int, heure: int, minute: int) -> datetime:
    """Premier instant >= maintenant qui tombe le jour ``jour`` (0 = lundi) à heure:minute."""
    candidat = maintenant.replace(hour=heure, minute=minute, second=0, microsecond=0)
    candidat += timedelta(days=(jour - maintenant.weekday()) % 7)
    if candidat <= maintenant:
        candidat += timedelta(days=7)
    return candidat


def journal(texte: str) -> None:
    print(f"[planificateur {datetime.now().astimezone().isoformat(timespec='seconds')}] {texte}", flush=True)


def rafraichir(paralleles: int) -> int:
    global _enfant
    commande = [sys.executable, "-m", "ingestion", "refresh", "--paralleles", str(paralleles)]
    journal("lancement : " + " ".join(commande[1:]))
    debut = time.monotonic()
    _enfant = subprocess.Popen(commande, cwd="/app/backend")
    code = _enfant.wait()
    _enfant = None
    journal(f"termine : code {code} en {time.monotonic() - debut:.0f} s "
            "(0 publie ou inchange ; 1 une commune non publiee ; 3 import deja en cours)")
    return code


def arreter(signum, _frame) -> None:
    # PID 1 d'un conteneur : sans gestionnaire, SIGTERM serait ignore et docker attendrait 10 s.
    if _enfant is not None and _enfant.poll() is None:
        _enfant.terminate()  # chaque commune est publiee dans sa transaction : la version precedente reste
    journal(f"signal {signum} : arret")
    raise SystemExit(0)


def main() -> int:
    signal.signal(signal.SIGTERM, arreter)
    signal.signal(signal.SIGINT, arreter)
    fuseau = ZoneInfo(os.environ.get("TZ") or "Europe/Paris")
    jour = jour_semaine(os.environ.get("UNIWORK_IMPORT_JOUR", "dimanche"))
    heure, minute = heure_minute(os.environ.get("UNIWORK_IMPORT_HEURE", "03:00"))
    paralleles = int(os.environ.get("UNIWORK_IMPORT_PARALLELES", "2"))
    if os.environ.get("UNIWORK_IMPORT_IMMEDIAT", "0").strip() in {"1", "true", "oui"}:
        rafraichir(paralleles)
    while True:
        maintenant = datetime.now(fuseau)
        cible = prochain_creneau(maintenant, jour, heure, minute)
        journal(f"prochain rafraichissement : {cible.isoformat(timespec='minutes')}")
        # Attente par tranches d'une heure au plus : une mise en veille de l'hote ne decale pas le creneau.
        while (reste := (cible - datetime.now(fuseau)).total_seconds()) > 0:
            time.sleep(min(reste, 3600))
        rafraichir(paralleles)


if __name__ == "__main__":
    raise SystemExit(main())

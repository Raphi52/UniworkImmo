"""Sauvegarde et restauration journalisées : sortie d'erreur capturée, code 0 exigé.

Défaut du 11/12/2026 : sous $ErrorActionPreference = 'Stop', Windows PowerShell 5.1 changeait chaque ligne
écrite sur stderr par un outil natif (progression de « docker compose cp », NOTICE de psql) en erreur
fatale dès que la sortie d'erreur du script était capturée : sauvegarder.ps1 -Docker échouait dans un
journal. Chaque cas lance scripts\\sauvegarder.ps1 puis scripts\\restaurer.ps1 sous deux captures :

  processus  powershell -File <script> avec stderr redirigé sur stdout (tâche planifiée, cmd > log 2>&1) ;
  journal    & <script> 2>&1 dans PowerShell (journal par Tee-Object ou Out-File) : le cas qui cassait.

Le test vérifie aussi que de la sortie d'erreur a bien été produite (sinon il ne prouverait rien), et que
la base restaurée a disparu après le contrôle, sauf avec -Garder.

Cibles (chacune sautée, raison affichée, si elle ne tourne pas) :
  docker  pile infra\\docker-compose.yml démarrée : vraie base « uniwork » (≈ 1 min par cas) ;
  local   PostgreSQL de scripts\\env.ps1 : petite base jetable, PGOPTIONS client_min_messages=debug5
          pour que psql et pg_restore écrivent sur stderr à chaque commande.

    .\\scripts\\env.ps1 start
    python -m pytest infra\\tests -q
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
SCRIPTS = RACINE / "scripts"
COMPOSE = RACINE / "infra" / "docker-compose.yml"
PG_BIN = RACINE / ".local" / "pgsql" / "bin"
PGPASS = RACINE / ".local" / "pgpass.conf"
POWERSHELL = shutil.which("powershell") or r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
PETITE_BASE = "uniwork_essai_sauvegarde"
BASE_CIBLE = "uniwork_essai_restauration"
DOSSIERS_DOCKER = (
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "DockerDesktop" / "resources" / "bin",
    Path(os.environ.get("ProgramFiles", "")) / "Docker" / "Docker" / "resources" / "bin",
)

pytestmark = pytest.mark.skipif(os.name != "nt", reason="scripts Windows PowerShell 5.1")


def _docker() -> str | None:
    trouve = shutil.which("docker")
    if trouve:
        return trouve
    for dossier in DOSSIERS_DOCKER:
        if (dossier / "docker.exe").exists():
            return str(dossier / "docker.exe")
    return None


class Cible:
    """Accès SQL superutilisateur à la cible, pour préparer et contrôler (jamais pour la preuve)."""

    def __init__(self, nom: str, docker: str | None = None) -> None:
        self.nom = nom
        self.docker = docker
        self.option = ["-Docker"] if nom == "docker" else []
        self.env = dict(os.environ)
        if nom == "local":
            self.env["PGPASSFILE"] = str(PGPASS)
            # Chaque commande SQL émet des lignes DEBUG sur stderr : la capture est réellement éprouvée.
            self.env["PGOPTIONS"] = "-c client_min_messages=debug5"

    def psql(self, sql: str, base: str = "postgres", role: str = "postgres") -> str:
        if self.docker:
            cmd = [self.docker, "compose", "-f", str(COMPOSE), "exec", "-T", "db", "psql"]
        else:
            cmd = [str(PG_BIN / "psql.exe"), "-h", "127.0.0.1", "-p", "55432"]
        cmd += ["-X", "-A", "-t", "-q", "-v", "ON_ERROR_STOP=1", "-U", role, "-d", base, "-c", sql]
        env = {k: v for k, v in self.env.items() if k != "PGOPTIONS"}
        r = subprocess.run(cmd, capture_output=True, env=env, timeout=120)
        assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
        return r.stdout.decode("utf-8", "replace").strip()

    def base_existe(self, base: str) -> bool:
        return self.psql(f"SELECT count(*) FROM pg_database WHERE datname = '{base}'") == "1"

    def supprimer_base(self, base: str) -> None:
        self.psql(f"DROP DATABASE IF EXISTS {base} WITH (FORCE)")

    def creer_petite_base(self) -> None:
        """Base jetable : PostGIS, deux schémas, 2 000 lignes ; tables du rôle uniwork comme la vraie."""
        self.supprimer_base(PETITE_BASE)
        self.psql(f"CREATE DATABASE {PETITE_BASE} OWNER uniwork TEMPLATE template0")
        self.psql("CREATE EXTENSION postgis", base=PETITE_BASE)
        self.psql(
            "CREATE SCHEMA app; CREATE TABLE app.compte (id int PRIMARY KEY, nom text);"
            " INSERT INTO app.compte SELECT g, 'c' || g FROM generate_series(1, 500) g;"
            " CREATE TABLE lieu (id int PRIMARY KEY, geom geometry(Point, 2154));"
            " INSERT INTO lieu SELECT g, ST_SetSRID(ST_MakePoint(525000 + g, 6700000 + g), 2154)"
            "   FROM generate_series(1, 1500) g;",
            base=PETITE_BASE,
            role="uniwork",
        )


@pytest.fixture(scope="module", params=["docker", "local"])
def cible(request: pytest.FixtureRequest) -> Cible:
    if request.param == "docker":
        docker = _docker()
        if not docker:
            pytest.skip("docker introuvable")
        r = subprocess.run(
            [docker, "compose", "-f", str(COMPOSE), "exec", "-T", "db", "pg_isready", "-q"],
            capture_output=True,
            timeout=60,
        )
        if r.returncode != 0:
            pytest.skip("pile Docker arrêtée (docker compose up -d db dans infra\\)")
        c = Cible("docker", docker)
    else:
        if not (PG_BIN / "pg_isready.exe").exists() or not PGPASS.exists():
            pytest.skip("PostgreSQL local absent (.\\scripts\\env.ps1 install)")
        r = subprocess.run([str(PG_BIN / "pg_isready.exe"), "-q", "-h", "127.0.0.1", "-p", "55432"], timeout=60)
        if r.returncode != 0:
            pytest.skip("PostgreSQL local arrêté (.\\scripts\\env.ps1 start)")
        c = Cible("local")
    c.creer_petite_base()
    c.supprimer_base(BASE_CIBLE)
    yield c
    c.supprimer_base(BASE_CIBLE)
    c.supprimer_base(PETITE_BASE)


def _litteral(valeur: str) -> str:
    return valeur if valeur.startswith("-") else "'" + valeur.replace("'", "''") + "'"


def lancer(cible: Cible, script: str, arguments: list[str], capture: str, dossier: Path) -> tuple[int, str]:
    """Lance un script sous la capture demandée ; rend (code de sortie, sortie fusionnée)."""
    chemin = SCRIPTS / script
    entete = [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File"]
    if capture == "processus":
        cmd = entete + [str(chemin), *arguments]
    else:
        enveloppe = dossier / f"journal-{script}"
        appel = " ".join(_litteral(a) for a in [str(chemin), *arguments])
        enveloppe.write_text(f'& {appel} 2>&1 | ForEach-Object {{ "$_" }}\nexit $LASTEXITCODE\n', encoding="utf-8-sig")
        cmd = entete + [str(enveloppe)]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=cible.env, timeout=1800)
    return r.returncode, r.stdout.decode("oem", "replace")


@pytest.mark.parametrize("capture", ["processus", "journal"])
def test_sauvegarde_et_restauration_capturees_code_0(cible: Cible, capture: str, tmp_path: Path) -> None:
    base = "uniwork" if cible.nom == "docker" else PETITE_BASE
    commun = ["-Base", base, "-Dossier", str(tmp_path), *cible.option]

    code, sortie = lancer(cible, "sauvegarder.ps1", commun, capture, tmp_path)
    assert code == 0, sortie[-3000:]
    assert "sauvegarde ecrite" in sortie, sortie[-3000:]
    # La preuve n'en est une que si un outil a vraiment écrit sur stderr pendant la capture.
    temoin = "Copying" if cible.nom == "docker" else "DEBUG"
    assert temoin in sortie, f"aucune sortie d'erreur produite ({temoin} absent) : le cas n'est pas éprouvé"

    code, sortie = lancer(cible, "restaurer.ps1", [*commun, "-BaseCible", BASE_CIBLE, "-Remplacer"], capture, tmp_path)
    assert code == 0, sortie[-3000:]
    assert "0 ecart(s)" in sortie, sortie[-3000:]
    assert f"base {BASE_CIBLE} supprimee" in sortie, sortie[-3000:]
    assert not cible.base_existe(BASE_CIBLE), "base de vérification restée après le contrôle"


def test_restauration_garder_conserve_la_base(cible: Cible, tmp_path: Path) -> None:
    commun = ["-Base", PETITE_BASE, "-Dossier", str(tmp_path), *cible.option]
    code, sortie = lancer(cible, "sauvegarder.ps1", commun, "journal", tmp_path)
    assert code == 0, sortie[-3000:]
    try:
        code, sortie = lancer(cible, "restaurer.ps1", [*commun, "-BaseCible", BASE_CIBLE, "-Garder"], "journal", tmp_path)
        assert code == 0, sortie[-3000:]
        assert cible.base_existe(BASE_CIBLE), "-Garder : la base restaurée devait rester"
        assert cible.psql("SELECT count(*) FROM lieu", base=BASE_CIBLE) == "1500"
    finally:
        cible.supprimer_base(BASE_CIBLE)


def test_restauration_refuse_la_base_source_comme_cible(cible: Cible, tmp_path: Path) -> None:
    commun = ["-Base", PETITE_BASE, "-Dossier", str(tmp_path), *cible.option]
    code, sortie = lancer(cible, "sauvegarder.ps1", commun, "processus", tmp_path)
    assert code == 0, sortie[-3000:]
    code, sortie = lancer(cible, "restaurer.ps1", [*commun, "-BaseCible", PETITE_BASE, "-Remplacer"], "processus", tmp_path)
    assert code != 0
    assert "base sauvegardee" in sortie, sortie[-3000:]
    assert cible.psql("SELECT count(*) FROM lieu", base=PETITE_BASE) == "1500", "la base source a été touchée"

"""Outils partagés de la recette : base, HTTP avec reprises et cache disque, tableaux Markdown, machine."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import Engine, create_engine

from db.config import RACINE_DEPOT, database_url

RAPPORTS = RACINE_DEPOT / "docs" / "rapports"
CACHE = RACINE_DEPOT / ".local" / "recette" / "cache"
USER_AGENT = "uniwork-immo-recette/1.0 (outil local de prospection fonciere ; recette d'exactitude)"


class SourceEnLigneIndisponible(RuntimeError):
    """Une source officielle n'a pas répondu après reprises : la comparaison est « non vérifiable »."""


def moteur() -> Engine:
    return create_engine(database_url(), pool_pre_ping=True)


class Http:
    """GET avec reprises (réseau, 429, 5xx) et pause entre appels ; cache disque optionnel du jour."""

    def __init__(self, pause_s: float = 0.15, delai_s: float = 60.0):
        self.client = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=delai_s, follow_redirects=True)
        self.pause_s = pause_s
        self.appels = 0

    def get(self, url: str, params: dict[str, Any] | None = None, essais: int = 5) -> httpx.Response:
        derniere: Exception | None = None
        for essai in range(essais):
            try:
                time.sleep(self.pause_s)
                self.appels += 1
                rep = self.client.get(url, params=params)
                if rep.status_code == 429 or rep.status_code >= 500:
                    raise httpx.HTTPStatusError(f"HTTP {rep.status_code}", request=rep.request, response=rep)
                if rep.status_code >= 400:
                    raise SourceEnLigneIndisponible(f"{url} : HTTP {rep.status_code} {rep.text[:200]!r}")
                return rep
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                derniere = exc
                time.sleep(min(30, 2 * 2**essai))
        raise SourceEnLigneIndisponible(f"{url} : {derniere}")

    def json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        rep = self.get(url, params)
        try:
            return rep.json()
        except ValueError as exc:
            raise SourceEnLigneIndisponible(f"{url} : réponse non JSON {rep.text[:150]!r}") from exc

    def fichier_du_jour(self, url: str, nom: str) -> Path:
        """Télécharge une fois par jour (cache .local/recette/cache/AAAA-MM-JJ/) : rejouer le même jour
        ne retélécharge pas les gros fichiers ; un autre jour relit la source en ligne."""
        dossier = CACHE / datetime.now().strftime("%Y-%m-%d")
        dossier.mkdir(parents=True, exist_ok=True)
        cible = dossier / nom
        if cible.exists() and cible.stat().st_size > 0:
            return cible
        partiel = cible.with_suffix(cible.suffix + ".partiel")
        derniere: Exception | None = None
        for essai in range(4):
            try:
                with self.client.stream("GET", url) as rep:
                    if rep.status_code >= 400:
                        raise SourceEnLigneIndisponible(f"{url} : HTTP {rep.status_code}")
                    with partiel.open("wb") as f:
                        for bloc in rep.iter_bytes(1 << 20):
                            f.write(bloc)
                partiel.replace(cible)
                return cible
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                derniere = exc
                time.sleep(min(30, 2 * 2**essai))
        raise SourceEnLigneIndisponible(f"{url} : {derniere}")


def md(entetes: list[str], lignes: list[list[Any]]) -> str:
    def cel(v: Any) -> str:
        if v is None:
            return ""
        return str(v).replace("|", "/").replace("\n", " ")

    sortie = ["| " + " | ".join(entetes) + " |", "|" + "|".join("---" for _ in entetes) + "|"]
    sortie += ["| " + " | ".join(cel(v) for v in l) + " |" for l in lignes]
    return "\n".join(sortie)


def fr(x: float | int | None, decimales: int = 0) -> str:
    """Nombre à la française (espace fine des milliers, virgule décimale)."""
    if x is None:
        return "—"
    texte = f"{x:,.{decimales}f}".replace(",", " ").replace(".", ",")
    return texte


def machine() -> dict[str, str]:
    """Description de la machine de mesure, lue sur le poste (pas recopiée à la main)."""
    infos = {"systeme": f"{platform.system()} {platform.release()} ({platform.version()})",
             "python": platform.python_version()}
    if os.name == "nt":
        # Disque : celui qui porte le dépôt (donc .local\pg, la base), pas le premier disque du poste.
        lettre = RACINE_DEPOT.drive.rstrip(":") or "C"
        ps = ("$c=Get-CimInstance Win32_Processor | Select-Object -First 1; $s=Get-CimInstance Win32_ComputerSystem; "
              "$o=Get-CimInstance Win32_OperatingSystem; "
              f"$n=(Get-Partition -DriveLetter {lettre} | Get-Disk).Number; "
              "$d=Get-PhysicalDisk | Where-Object { $_.DeviceId -eq \"$n\" } | Select-Object -First 1; "
              "[pscustomobject]@{cpu=$c.Name.Trim(); coeurs=$c.NumberOfCores; fils=$c.NumberOfLogicalProcessors; "
              "ram_go=[math]::Round($s.TotalPhysicalMemory/1GB,1); os=$o.Caption + ' ' + $o.Version; "
              f"disque=('{lettre}: sur ' + $d.FriendlyName + ' (' + $d.MediaType + ', ' + $d.BusType + ')')}} "
              "| ConvertTo-Json -Compress")
        try:
            sortie = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                                    timeout=60).stdout
            d = json.loads(sortie)
            infos.update({"cpu": d["cpu"], "coeurs": f"{d['coeurs']} cœurs / {d['fils']} fils",
                          "ram": f"{fr(d['ram_go'], 1)} Go", "systeme": d["os"], "disque": d.get("disque") or ""})
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            infos["cpu"] = f"non lu ({exc})"
    return infos


def empreinte(objet: Any) -> str:
    return hashlib.sha256(json.dumps(objet, sort_keys=True, default=str).encode()).hexdigest()[:12]


def ecrire_rapport(nom: str, texte: str) -> Path:
    RAPPORTS.mkdir(parents=True, exist_ok=True)
    chemin = RAPPORTS / nom
    chemin.write_text(texte, encoding="utf-8", newline="\n")
    return chemin

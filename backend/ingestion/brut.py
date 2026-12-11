"""Fichiers bruts : téléchargement, empreinte SHA-256, date, métadonnées, cache.

Chaque fichier est rangé sous ``<data>/brut/<source>/<horodatage>/<nom>`` avec un compagnon
``<nom>.meta.json`` (URL, empreinte, taille, date, en-têtes HTTP utiles, licence). Les fichiers
précédents ne sont jamais écrasés : la version antérieure reste rejouable.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import httpx

from ingestion.parametres import USER_AGENT


class SourceIndisponible(Exception):
    """La source ne répond pas, refuse, ou a changé de format : la couche sera INCONNUE."""


@dataclass
class FichierBrut:
    chemin: Path
    url: str
    sha256: str
    octets: int
    telecharge_le: datetime
    meta: dict[str, Any] = field(default_factory=dict)
    depuis_cache: bool = False

    def relatif(self, racine: Path) -> str:
        try:
            return self.chemin.relative_to(racine).as_posix()
        except ValueError:
            return self.chemin.as_posix()

    def lire_octets(self) -> bytes:
        donnees = self.chemin.read_bytes()
        if self.chemin.suffix == ".gz":
            donnees = gzip.decompress(donnees)
        return donnees

    def lire_json(self) -> Any:
        return json.loads(self.lire_octets())


def _sha256(chemin: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    taille = 0
    with chemin.open("rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
            taille += len(bloc)
    return h.hexdigest(), taille


class Entrepot:
    """Rangement des fichiers bruts et client HTTP avec reprises.

    Partagé par les communes d'un job, y compris quand elles sont importées en parallèle
    (fils d'exécution) : ``memoiser`` sert une ressource commune (fichiers DVF départementaux,
    zones d'un PLUi) une seule fois par job, sous verrou.
    """

    def __init__(self, racine: Path, cache_heures: float = 0.0, client: httpx.Client | None = None,
                 attente: Callable[[float], None] = time.sleep):
        self.racine = racine
        self.dossier = racine / "brut"
        self.dossier.mkdir(parents=True, exist_ok=True)
        self.cache_heures = cache_heures
        self.client = client or httpx.Client(
            follow_redirects=True,
            timeout=httpx.Timeout(180.0, connect=30.0),
            headers={"User-Agent": USER_AGENT},
        )
        self.attente = attente  # pause entre deux reprises (remplaçable dans les tests)
        self._horodatage = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        # Résultats partagés pendant un job (ex. fichiers DVF départementaux lus une seule fois).
        self.memo: dict[str, Any] = {}
        self._verrous: dict[str, threading.Lock] = {}
        self._verrou = threading.Lock()

    def memoiser(self, cle: str, fabrique: Callable[[], Any]) -> Any:
        """Valeur partagée du job, calculée une seule fois même en parallèle.

        Une source indisponible est mémorisée aussi : les communes suivantes du job reçoivent
        la même erreur sans refaire les reprises (une panne coûte une fois, pas une fois par commune).
        """
        with self._verrou:
            verrou = self._verrous.setdefault(cle, threading.Lock())
        with verrou:
            if cle not in self.memo:
                try:
                    self.memo[cle] = fabrique()
                except SourceIndisponible as exc:
                    self.memo[cle] = exc
            valeur = self.memo[cle]
        if isinstance(valeur, SourceIndisponible):
            raise SourceIndisponible(str(valeur))
        return valeur

    # -- cache -------------------------------------------------------------------------------
    def _cache(self, source: str, nom: str) -> FichierBrut | None:
        if self.cache_heures <= 0:
            return None
        candidats = sorted((self.dossier / source).glob(f"*/{nom}.meta.json"), reverse=True)
        limite = datetime.now(timezone.utc) - timedelta(hours=self.cache_heures)
        for meta_chemin in candidats:
            meta = json.loads(meta_chemin.read_text(encoding="utf-8"))
            date = datetime.fromisoformat(meta["telecharge_le"])
            chemin = meta_chemin.with_name(nom)
            if date >= limite and chemin.exists():
                return FichierBrut(chemin, meta["url"], meta["sha256"], meta["octets"], date, meta, True)
        return None

    def _cible(self, source: str, nom: str) -> Path:
        dossier = self.dossier / source / self._horodatage
        dossier.mkdir(parents=True, exist_ok=True)
        return dossier / nom

    def _finaliser(self, chemin: Path, url: str, meta: dict[str, Any]) -> FichierBrut:
        sha, taille = _sha256(chemin)
        date = datetime.now(timezone.utc)
        meta = {**meta, "url": url, "sha256": sha, "octets": taille, "telecharge_le": date.isoformat()}
        chemin.with_name(chemin.name + ".meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return FichierBrut(chemin, url, sha, taille, date, meta)

    # -- HTTP --------------------------------------------------------------------------------
    def requete(self, url: str, params: dict[str, Any] | None = None, essais: int = 4) -> httpx.Response:
        """GET avec reprises (erreurs réseau, 429, 5xx) ; lève SourceIndisponible au-delà."""
        derniere: Exception | None = None
        for essai in range(essais):
            try:
                rep = self.client.get(url, params=params)
                if rep.status_code == 429 or rep.status_code >= 500:
                    raise httpx.HTTPStatusError(f"HTTP {rep.status_code}", request=rep.request, response=rep)
                if rep.status_code >= 400:
                    raise SourceIndisponible(f"{url} : HTTP {rep.status_code} {rep.text[:200]!r}")
                return rep
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                derniere = exc
                self.attente(min(30, 2 * (2**essai)))
        raise SourceIndisponible(f"{url} : {derniere}")

    def resoudre(self, url: str, essais: int = 4) -> str:
        """URL finale après redirections (requête HEAD, rien n'est téléchargé), avec reprises.

        Sert au rafraîchissement : « latest » du cadastre redirige vers le dossier daté du millésime.
        """
        derniere: Exception | None = None
        for essai in range(essais):
            try:
                rep = self.client.head(url)
                if rep.status_code == 429 or rep.status_code >= 500:
                    raise httpx.HTTPStatusError(f"HTTP {rep.status_code}", request=rep.request, response=rep)
                if rep.status_code >= 400:
                    raise SourceIndisponible(f"{url} : HTTP {rep.status_code}")
                return str(rep.url)
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                derniere = exc
                self.attente(min(30, 2 * (2**essai)))
        raise SourceIndisponible(f"{url} : {derniere}")

    def telecharger(self, source: str, url: str, nom: str, meta: dict[str, Any] | None = None) -> FichierBrut:
        """Télécharge un fichier tel quel (flux disque), avec reprises."""
        cache = self._cache(source, nom)
        if cache:
            return cache
        cible = self._cible(source, nom)
        partiel = cible.with_name(cible.name + ".part")
        derniere: Exception | None = None
        for essai in range(4):
            try:
                with self.client.stream("GET", url) as rep:
                    if rep.status_code >= 400:
                        if rep.status_code == 429 or rep.status_code >= 500:
                            raise httpx.HTTPStatusError(
                                f"HTTP {rep.status_code}", request=rep.request, response=rep
                            )
                        raise SourceIndisponible(f"{url} : HTTP {rep.status_code}")
                    with partiel.open("wb") as f:
                        for bloc in rep.iter_bytes(1 << 20):
                            f.write(bloc)
                    entetes = {
                        k: rep.headers[k] for k in ("last-modified", "etag", "content-type") if k in rep.headers
                    }
                    url_finale = str(rep.url)
                partiel.replace(cible)
                return self._finaliser(cible, url, {**(meta or {}), "url_finale": url_finale, "entetes": entetes})
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                derniere = exc
                self.attente(min(30, 2 * (2**essai)))
        raise SourceIndisponible(f"{url} : {derniere}")

    def enregistrer_json(self, source: str, nom: str, contenu: Any, url: str, meta: dict[str, Any] | None = None) -> FichierBrut:
        """Range une réponse assemblée (pages d'API) en JSON compressé.

        Compression déterministe (date d'en-tête gzip à 0) : un contenu identique donne la même
        empreinte d'un import à l'autre, ce qui permet au rafraîchissement de reconnaître une
        couche inchangée.
        """
        cible = self._cible(source, nom)
        with cible.open("wb") as brut, gzip.GzipFile(filename="", mode="wb", fileobj=brut, mtime=0) as f:
            f.write(json.dumps(contenu, ensure_ascii=False).encode("utf-8"))
        return self._finaliser(cible, url, meta or {})

    def obtenir_json(self, source: str, nom: str, url: str, params: dict[str, Any] | None = None,
                     meta: dict[str, Any] | None = None) -> FichierBrut:
        """GET JSON unique, rangé en brut (avec cache)."""
        cache = self._cache(source, nom)
        if cache:
            return cache
        rep = self.requete(url, params)
        try:
            contenu = rep.json()
        except ValueError as exc:
            raise SourceIndisponible(f"{url} : réponse non JSON ({rep.text[:200]!r})") from exc
        return self.enregistrer_json(source, nom, contenu, str(rep.url), meta)

    def cache_ou_none(self, source: str, nom: str) -> FichierBrut | None:
        return self._cache(source, nom)

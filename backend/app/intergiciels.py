"""Intergiciels ASGI : taille des requêtes, type de contenu, en-têtes de sécurité, journal.

- Corps limité à ``UNIWORK_REQUETE_MAX_OCTETS`` (413), qu'il annonce sa taille ou arrive par morceaux.
- Une écriture (POST, PUT, PATCH, DELETE) avec un corps exige ``Content-Type: application/json``
  (415) : un formulaire HTML d'un autre site ne peut pas déclencher d'action avec le cookie de
  session (complément du cookie SameSite=Lax).
- Journal d'accès : méthode, chemin sans paramètres, statut, durée ; ni corps, ni cookie, ni
  identifiant (pas de données personnelles inutiles).
"""

from __future__ import annotations

import json
import logging
import time

journal = logging.getLogger("uniwork.api")

ECRITURES = {"POST", "PUT", "PATCH", "DELETE"}
EN_TETES_SECURITE = [
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
]


class CorpsTropGros(Exception):
    pass


async def _repondre(send, statut: int, detail: str) -> None:
    corps = json.dumps({"detail": detail}, ensure_ascii=False).encode("utf-8")
    await send({"type": "http.response.start", "status": statut,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(corps)).encode()),
                            *EN_TETES_SECURITE]})
    await send({"type": "http.response.body", "body": corps})


class Garde:
    def __init__(self, app, max_octets: int):
        self.app = app
        self.max_octets = max_octets

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        debut = time.perf_counter()
        en_tetes = dict(scope.get("headers") or [])
        statut = {"code": 0}

        async def envoyer(message):
            if message["type"] == "http.response.start":
                statut["code"] = message["status"]
                noms = {k.lower() for k, _ in message.get("headers", [])}
                message["headers"] = list(message.get("headers", [])) + [
                    h for h in EN_TETES_SECURITE if h[0] not in noms]
                if b"cache-control" not in noms:
                    message["headers"].append((b"cache-control", b"no-store"))
            await send(message)

        try:
            longueur = en_tetes.get(b"content-length")
            if longueur is not None:
                try:
                    annonce = int(longueur)
                except ValueError:
                    annonce = self.max_octets + 1
                if annonce > self.max_octets:
                    await _repondre(envoyer, 413, f"requête trop volumineuse (maximum {self.max_octets} octets)")
                    return
            if scope["method"] in ECRITURES and (longueur not in (None, b"0") or b"transfer-encoding" in en_tetes):
                type_contenu = en_tetes.get(b"content-type", b"").split(b";")[0].strip().lower()
                if type_contenu != b"application/json":
                    await _repondre(envoyer, 415, "corps attendu en application/json")
                    return
            recu = 0

            async def recevoir():
                nonlocal recu
                message = await receive()
                if message["type"] == "http.request":
                    recu += len(message.get("body", b""))
                    if recu > self.max_octets:
                        raise CorpsTropGros
                return message

            try:
                await self.app(scope, recevoir, envoyer)
            except CorpsTropGros:
                if statut["code"] == 0:
                    await _repondre(envoyer, 413, f"requête trop volumineuse (maximum {self.max_octets} octets)")
        finally:
            journal.info("%s %s %s %.0f ms", scope["method"], scope["path"], statut["code"] or "-",
                         1000 * (time.perf_counter() - debut))

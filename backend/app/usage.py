"""Collecte des événements d'usage (statistiques produit du tableau de bord des administrateurs).

Chaque action volontaire aboutie est enregistrée UNE fois, côté serveur, après succès : ``enregistrer``
écrit dans ``app.usage_event`` l'identifiant d'action (UUID), l'horodatage UTC, le compte, son
organisation au moment de l'action, le type normalisé et les seuls attributs autorisés
(``resultat_vide``, ``origine``). Rejouer le même ``action_id`` n'ajoute rien (``ON CONFLICT DO NOTHING``).

La collecte ne fait jamais échouer la requête métier : l'écriture se fait dans un point de sauvegarde
(SAVEPOINT) qu'une erreur annule seul. L'événement perdu est compté dans ``app.usage_perte`` ; les
indicateurs signalent alors la plage incomplète. Si la perte elle-même ne peut pas être écrite, elle
est gardée en mémoire et écrite avec l'événement suivant.

L'appelant valide la transaction (``conn.commit()``), y compris sur une route de lecture : l'événement
naît avec l'action qu'il décrit et disparaît avec elle si elle est annulée.
"""

from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import Connection, insert, text

from app.tables import TYPES_EVENEMENT, usage_perte

journal = logging.getLogger("uniwork.usage")

# Fonctions du tableau de bord (cahier des charges, section 04) et leurs événements. login_ok n'y est
# pas : une connexion indique un accès, pas un usage (compteur séparé, hors sessions métier).
FONCTIONS: dict[str, tuple[str, ...]] = {
    "recherche": ("search_run",),
    "carte": ("map_select",),
    "fiches": ("fiche_open",),
    "recherches_enregistrees": ("saved_create", "saved_open"),
    "suivi": ("follow_change",),
    "exports": ("pdf_created", "list_export"),
}
LIBELLES_FONCTIONS = {
    "recherche": "Recherche", "carte": "Carte", "fiches": "Fiches",
    "recherches_enregistrees": "Recherches enregistrées", "suivi": "Suivi", "exports": "Exports",
}
FONCTION_DU_TYPE = {t: f for f, types in FONCTIONS.items() for t in types}
TYPES_METIER = tuple(t for t in TYPES_EVENEMENT if t != "login_ok")
# Catégorie d'origine d'une ouverture de fiche (« autre » : lien direct, parcelles proches…).
ORIGINES = ("liste", "carte", "suivi", "autre")

Issue = Literal["enregistre", "doublon", "perdu"]

_INSERER = text("""
    INSERT INTO app.usage_event (action_id, horodatage, compte_id, client_id, type, attributs)
    SELECT :action_id, coalesce(CAST(:horodatage AS timestamptz), clock_timestamp()), c.id, c.client_id, :type,
           CAST(:attributs AS jsonb)
    FROM app.compte c WHERE c.id = :compte
    ON CONFLICT (action_id) DO NOTHING
    RETURNING 1""")

_verrou = threading.Lock()
_pertes_en_attente: dict[str, list] = {}  # motif -> [nombre, premier horodatage]


class EvenementRefuse(ValueError):
    """Type, attribut ou identifiant d'action hors du contrat de collecte."""

    def __init__(self, motif: str):
        super().__init__(motif)
        self.motif = motif


def _valider(type_: str, action_id, attributs: dict | None) -> tuple[uuid.UUID, dict]:
    if type_ not in TYPES_EVENEMENT:
        raise EvenementRefuse("type_inconnu")
    try:
        ident = action_id if isinstance(action_id, uuid.UUID) else uuid.UUID(str(action_id))
    except (ValueError, TypeError, AttributeError):
        raise EvenementRefuse("action_id_invalide") from None
    attributs = dict(attributs or {})
    if set(attributs) - {"resultat_vide", "origine"}:
        raise EvenementRefuse("attribut_non_autorise")
    if "resultat_vide" in attributs and not isinstance(attributs["resultat_vide"], bool):
        raise EvenementRefuse("resultat_vide_non_booleen")
    if "origine" in attributs and attributs["origine"] not in ORIGINES:
        raise EvenementRefuse("origine_inconnue")
    return ident, attributs


def enregistrer(conn: Connection, compte, type: str, action_id: uuid.UUID | str | None = None,  # noqa: A002
                attributs: dict | None = None, *, horodatage: datetime | None = None) -> Issue:
    """Enregistre un événement d'usage ; ne lève jamais d'exception.

    ``compte`` : identifiant du compte ou objet porteur d'un ``id`` (``Utilisateur``). ``action_id`` :
    UUID de l'action, fourni par l'interface pour un geste qu'elle peut rejouer, sinon tiré ici.
    ``horodatage`` : imposé par les tests et la démonstration seulement (défaut : l'instant présent).
    Rend ``enregistre``, ``doublon`` (action déjà reçue) ou ``perdu`` (erreur comptée comme perte).
    """
    compte_id = getattr(compte, "id", compte)
    try:
        ident, attributs = _valider(type, uuid.uuid4() if action_id is None else action_id, attributs)
    except EvenementRefuse as exc:
        journal.warning("événement d'usage refusé (%s) : type=%s", exc.motif, type)
        _compter_perte(conn, exc.motif)
        return "perdu"
    try:
        with conn.begin_nested():
            ligne = conn.execute(_INSERER, {
                "action_id": ident, "horodatage": horodatage, "compte": compte_id, "type": type,
                "attributs": json.dumps(attributs)}).first()
            if ligne is None and conn.execute(text("SELECT 1 FROM app.usage_event WHERE action_id = :a"),
                                              {"a": ident}).first() is None:
                raise EvenementRefuse("compte_inconnu")
    except Exception as exc:  # noqa: BLE001 — la collecte ne fait jamais échouer l'action métier
        motif = exc.motif if isinstance(exc, EvenementRefuse) else f"erreur_base:{exc.__class__.__name__}"
        journal.warning("événement d'usage perdu (%s) : type=%s", motif, type)
        _compter_perte(conn, motif)
        return "perdu"
    _ecrire_pertes_en_attente(conn)
    return "enregistre" if ligne is not None else "doublon"


def _compter_perte(conn: Connection, motif: str) -> None:
    motif = motif[:80]
    try:
        with conn.begin_nested():
            conn.execute(insert(usage_perte).values(motif=motif, nombre=1))
    except Exception:  # noqa: BLE001 — base indisponible : la perte attend l'écriture suivante
        with _verrou:
            compte = _pertes_en_attente.setdefault(motif, [0, datetime.now(timezone.utc)])
            compte[0] += 1


def _ecrire_pertes_en_attente(conn: Connection) -> None:
    with _verrou:
        if not _pertes_en_attente:
            return
        lot = dict(_pertes_en_attente)
        _pertes_en_attente.clear()
    try:
        with conn.begin_nested():
            conn.execute(insert(usage_perte), [
                {"motif": motif, "nombre": nombre, "horodatage": depuis} for motif, (nombre, depuis) in lot.items()])
    except Exception:  # noqa: BLE001 — encore indisponible : on les garde pour la fois suivante
        with _verrou:
            for motif, (nombre, depuis) in lot.items():
                compte = _pertes_en_attente.setdefault(motif, [0, depuis])
                compte[0] += nombre
                compte[1] = min(compte[1], depuis)

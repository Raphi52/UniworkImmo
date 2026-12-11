"""Comptes locaux : hachage argon2id, création, connexion avec blocage, sessions en base.

- Mot de passe haché par argon2id (``argon2-cffi``, paramètres par défaut de la bibliothèque,
  profil RFC 9106) ; jamais stocké ni journalisé en clair.
- Session : jeton aléatoire de 256 bits remis en cookie httpOnly ; la base ne garde que son
  empreinte SHA-256 et sa date d'expiration (absolue).
- Après ``ECHECS_AVANT_BLOCAGE`` échecs consécutifs, le compte est bloqué ``BLOCAGE_MINUTES``.
- Un identifiant inconnu coûte le même calcul argon2 qu'un mot de passe faux : le temps de
  réponse ne révèle pas quels comptes existent.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import Connection, Engine, delete, func, insert, select, update

from app.reglages import BLOCAGE_MINUTES, ECHECS_AVANT_BLOCAGE, MDP_LONGUEUR_MIN
from app.tables import compte, session

MOTIF_IDENTIFIANT = re.compile(r"^[a-z0-9._-]{3,64}$")
_hacheur = PasswordHasher()


class CompteInvalide(ValueError):
    pass


@dataclass(frozen=True)
class Utilisateur:
    id: int
    identifiant: str
    role: str

    @property
    def admin(self) -> bool:
        return self.role == "admin"


def hacher(mot_de_passe: str) -> str:
    return _hacheur.hash(mot_de_passe)


def verifier(empreinte: str, mot_de_passe: str) -> bool:
    try:
        return _hacheur.verify(empreinte, mot_de_passe)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


@lru_cache(maxsize=1)
def _empreinte_factice() -> str:
    return _hacheur.hash(secrets.token_urlsafe(16))


def empreinte_jeton(jeton: str) -> str:
    return hashlib.sha256(jeton.encode("ascii", "replace")).hexdigest()


def maintenant() -> datetime:
    return datetime.now(timezone.utc)


# --- création -----------------------------------------------------------------------------------

def creer_compte(moteur: Engine, identifiant: str, mot_de_passe: str, role: str | None = None) -> Utilisateur:
    """Crée un compte. Sans rôle imposé, le PREMIER compte de la base est administrateur."""
    identifiant = identifiant.strip().lower()
    if not MOTIF_IDENTIFIANT.match(identifiant):
        raise CompteInvalide("identifiant : 3 à 64 caractères parmi a-z 0-9 . _ -")
    if len(mot_de_passe) < MDP_LONGUEUR_MIN:
        raise CompteInvalide(f"mot de passe : {MDP_LONGUEUR_MIN} caractères au moins")
    if len(mot_de_passe) > 256:
        raise CompteInvalide("mot de passe : 256 caractères au plus")
    if role not in (None, "admin", "utilisateur"):
        raise CompteInvalide("rôle : admin ou utilisateur")
    with moteur.begin() as conn:
        if conn.execute(select(compte.c.id).where(compte.c.identifiant == identifiant)).first():
            raise CompteInvalide(f"le compte « {identifiant} » existe déjà")
        if role is None:
            role = "admin" if conn.execute(select(func.count()).select_from(compte)).scalar_one() == 0 else "utilisateur"
        nouvel_id = conn.execute(
            insert(compte).values(identifiant=identifiant, hash_mdp=hacher(mot_de_passe), role=role)
            .returning(compte.c.id)
        ).scalar_one()
    return Utilisateur(nouvel_id, identifiant, role)


# --- connexion ----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Connexion:
    """Issue d'une tentative : ``utilisateur`` et ``jeton`` si réussie, sinon ``refus``."""

    utilisateur: Utilisateur | None = None
    jeton: str | None = None
    refus: str | None = None  # "identifiants" | "bloque"
    bloque_jusqua: datetime | None = None


def connecter(moteur: Engine, identifiant: str, mot_de_passe: str, duree_heures: int) -> Connexion:
    identifiant = identifiant.strip().lower()
    instant = maintenant()
    with moteur.begin() as conn:
        ligne = conn.execute(
            select(compte).where(compte.c.identifiant == identifiant).with_for_update()
        ).mappings().first()
        if ligne is None or not ligne["actif"]:
            verifier(_empreinte_factice(), mot_de_passe)  # même coût qu'un vrai essai
            return Connexion(refus="identifiants")
        if ligne["bloque_jusqua"] is not None and ligne["bloque_jusqua"] > instant:
            return Connexion(refus="bloque", bloque_jusqua=ligne["bloque_jusqua"])
        if not verifier(ligne["hash_mdp"], mot_de_passe):
            echecs = ligne["echecs"] + 1
            valeurs: dict = {"echecs": echecs}
            if echecs >= ECHECS_AVANT_BLOCAGE:
                valeurs = {"echecs": 0, "bloque_jusqua": instant + timedelta(minutes=BLOCAGE_MINUTES)}
            conn.execute(update(compte).where(compte.c.id == ligne["id"]).values(**valeurs))
            # Le compteur d'échecs est validé (commit) avant de répondre « refusé ».
            if "bloque_jusqua" in valeurs:
                return Connexion(refus="bloque", bloque_jusqua=valeurs["bloque_jusqua"])
            return Connexion(refus="identifiants")
        valeurs = {"echecs": 0, "bloque_jusqua": None, "derniere_connexion": instant}
        if _hacheur.check_needs_rehash(ligne["hash_mdp"]):
            valeurs["hash_mdp"] = hacher(mot_de_passe)
        conn.execute(update(compte).where(compte.c.id == ligne["id"]).values(**valeurs))
        conn.execute(delete(session).where(session.c.expire_le <= instant))
        jeton = secrets.token_urlsafe(32)
        conn.execute(insert(session).values(
            jeton_sha256=empreinte_jeton(jeton), compte_id=ligne["id"],
            expire_le=instant + timedelta(hours=duree_heures)))
    return Connexion(utilisateur=Utilisateur(ligne["id"], ligne["identifiant"], ligne["role"]), jeton=jeton)


def lire_session(conn: Connection, jeton: str) -> Utilisateur | None:
    ligne = conn.execute(
        select(compte.c.id, compte.c.identifiant, compte.c.role)
        .select_from(session.join(compte, compte.c.id == session.c.compte_id))
        .where(session.c.jeton_sha256 == empreinte_jeton(jeton), session.c.expire_le > func.now(),
               compte.c.actif.is_(True))
    ).first()
    return Utilisateur(*ligne) if ligne else None


def fermer_session(moteur: Engine, jeton: str) -> None:
    with moteur.begin() as conn:
        conn.execute(delete(session).where(session.c.jeton_sha256 == empreinte_jeton(jeton)))

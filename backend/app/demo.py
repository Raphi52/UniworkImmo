"""Démonstration du tableau de bord : organisations, comptes et 90 jours d'usage FICTIFS.

    python -m app demo [--mot-de-passe-stdin]      crée (ou recrée) la démonstration
    python -m app demo --retirer                   la retire entièrement

Contenu, daté par rapport à aujourd'hui (Europe/Paris) et identique d'une fois sur l'autre (tirage à graine
fixe) : deux administrateurs nominatifs fictifs ; organisations Atlas, Rive et Orme ; sept comptes
utilisateur dont une invitation en attente ; événements sur 90 jours proches de la maquette de la page 2
du cahier des charges (sur les 28 derniers jours complets : Atlas 3 comptes actifs sur 4, 15 jours,
34 sessions, usage dominant Recherche, dernier usage hier ; Rive 1 sur 2, 2 jours, 3 sessions, Fiches,
il y a 9 jours ; Orme 0 sur 1, jamais) ; quelques lignes du journal des administrateurs.

Tout compte de démonstration a un identifiant en ``.demo`` : le retrait efface ces comptes (avec leurs
événements, statuts, invitations et sessions), les opérations de leurs administrateurs, les trois
organisations si plus aucun compte n'y est rattaché, et la plage de collecte « demo ». Rien d'autre.
Les mots de passe des deux administrateurs sont saisis par l'appelant ; ceux des utilisateurs fictifs
sont aléatoires et jamais affichés.
"""

from __future__ import annotations

import hashlib
import random
import secrets
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import Engine, insert, text

from app.comptes import hacher
from app.tables import usage_event

SUFFIXE = ".demo"
ORGANISATIONS = ("Atlas", "Rive", "Orme")
ADMINS = (("claire.martin.demo", "claire.martin@uniwork.example"),
          ("hugo.bernard.demo", "hugo.bernard@uniwork.example"))
_TZ = ZoneInfo("Europe/Paris")
_GRAINE = 20261212

# Enchaînements d'actions par profil (parcourus en boucle depuis un point tiré au hasard).
RECHERCHE = ("search_run", "fiche_open", "search_run", "map_select", "search_run", "fiche_open", "saved_open",
             "search_run", "follow_change", "fiche_open", "pdf_created", "search_run", "list_export", "saved_create")
FICHES = ("fiche_open", "fiche_open", "search_run", "fiche_open", "follow_change", "fiche_open", "pdf_created")


@dataclass(frozen=True)
class Profil:
    identifiant: str
    organisation: str
    active_il_y_a: int | None  # jours ; None = invitation en attente
    recents: dict[int, int]  # jour (1 = hier) -> sessions, sur les 28 derniers jours complets
    anciens: tuple[int, int, float]  # jours (de, à) et probabilité d'activité, au-delà de 28 jours, après l'activation
    enchainement: tuple[str, ...] = RECHERCHE

    @property
    def email(self) -> str:
        prenom_nom = self.identifiant.removesuffix(SUFFIXE)
        return f"{prenom_nom}@{self.organisation.lower()}.example"


PROFILS = (
    Profil("a.durand.demo", "Atlas", 88, {1: 2, 2: 2, 3: 1, 5: 2, 8: 2, 9: 1, 10: 2, 12: 2, 15: 1, 16: 2, 19: 2, 22: 1},
           (29, 87, 0.45)),
    Profil("b.lefevre.demo", "Atlas", 70, {1: 2, 3: 2, 8: 1, 15: 2, 23: 1}, (40, 69, 0.15)),
    Profil("c.moreau.demo", "Atlas", 60, {2: 2, 26: 2, 27: 2}, (0, 0, 0.0)),
    Profil("d.petit.demo", "Atlas", 85, {}, (29, 84, 0.30)),
    Profil("e.roux.demo", "Rive", 50, {9: 2, 20: 1}, (35, 49, 0.20), FICHES),
    Profil("f.fournier.demo", "Rive", 80, {}, (40, 79, 0.25), FICHES),
    Profil("g.girard.demo", "Orme", 45, {}, (0, 0, 0.0)),
    Profil("h.mercier.demo", "Orme", None, {}, (0, 0, 0.0)),
)


class DemoImpossible(RuntimeError):
    pass


def _instant(jour: date, heure: float) -> datetime:
    h = int(heure)
    return datetime.combine(jour, time(h, int((heure - h) * 60)), tzinfo=_TZ).astimezone(timezone.utc)


def _uuid(rng: random.Random) -> uuid.UUID:
    return uuid.UUID(int=rng.getrandbits(128), version=4)


def _evenements(profil: Profil, compte_id: int, client_id: int, aujourd_hui: date,
                rng: random.Random) -> tuple[list[dict], datetime | None]:
    """Événements d'un compte : une connexion par jour actif, puis des sessions de 2 à 6 actions espacées
    de moins de 30 minutes ; deux sessions d'un même jour sont séparées par la pause de midi."""
    jours = dict(profil.recents)
    debut, fin, probabilite = profil.anciens
    for j in range(max(debut, 29), fin + 1):
        if rng.random() < probabilite:
            jours[j] = rng.choice((1, 1, 2))
    lignes, derniere_connexion = [], None
    curseur = rng.randrange(len(profil.enchainement))
    for j in sorted(jours, reverse=True):
        jour = aujourd_hui - timedelta(days=j)
        for s in range(jours[j]):
            instant = _instant(jour, rng.uniform(8.5, 11.0) if s == 0 else rng.uniform(14.0, 17.0))
            if s == 0:
                lignes.append({"action_id": _uuid(rng), "horodatage": instant - timedelta(minutes=1),
                               "compte_id": compte_id, "client_id": client_id, "type": "login_ok", "attributs": {}})
                derniere_connexion = instant - timedelta(minutes=1)
            for _ in range(rng.randint(2, 6)):
                type_ = profil.enchainement[curseur % len(profil.enchainement)]
                curseur += 1
                attributs: dict = {}
                if type_ == "search_run":
                    attributs["resultat_vide"] = rng.random() < 0.15
                elif type_ == "fiche_open":
                    attributs["origine"] = rng.choices(("liste", "carte", "suivi"), (6, 3, 1))[0]
                lignes.append({"action_id": _uuid(rng), "horodatage": instant, "compte_id": compte_id,
                               "client_id": client_id, "type": type_, "attributs": attributs})
                instant += timedelta(minutes=rng.randint(1, 8))
    return lignes, derniere_connexion


def retirer(moteur: Engine) -> dict[str, int]:
    """Retire la démonstration ; rend le nombre de comptes, d'organisations et de plages retirés."""
    with moteur.begin() as conn:
        ids = list(conn.execute(text("SELECT id FROM app.compte WHERE identifiant LIKE :m"),
                                {"m": f"%{SUFFIXE}"}).scalars())
        conn.execute(text("DELETE FROM app.admin_audit WHERE admin_id = ANY(:ids)"), {"ids": ids})
        conn.execute(text("DELETE FROM app.compte WHERE id = ANY(:ids)"), {"ids": ids})
        organisations = conn.execute(text("""
            DELETE FROM app.client cl WHERE cl.libelle = ANY(:noms)
              AND NOT EXISTS (SELECT 1 FROM app.compte c WHERE c.client_id = cl.id)
              AND NOT EXISTS (SELECT 1 FROM app.usage_event e WHERE e.client_id = cl.id)"""),
            {"noms": list(ORGANISATIONS)}).rowcount
        plages = conn.execute(text("DELETE FROM app.usage_collecte WHERE origine = 'demo'")).rowcount
    return {"comptes": len(ids), "organisations": organisations, "plages": plages}


def creer(moteur: Engine, mot_de_passe_admins: str, aujourd_hui: date | None = None) -> dict[str, int]:
    """(Re)crée la démonstration. Refuse si une organisation Atlas, Rive ou Orme porte de vrais comptes."""
    aujourd_hui = aujourd_hui or datetime.now(_TZ).date()
    with moteur.connect() as conn:
        reels = conn.execute(text("""
            SELECT cl.libelle FROM app.client cl JOIN app.compte c ON c.client_id = cl.id
            WHERE cl.libelle = ANY(:noms) AND c.identifiant NOT LIKE :m GROUP BY cl.libelle"""),
            {"noms": list(ORGANISATIONS), "m": f"%{SUFFIXE}"}).scalars().all()
    if reels:
        raise DemoImpossible(f"organisation(s) réelle(s) du même nom : {', '.join(reels)} — démonstration refusée")
    retirer(moteur)
    rng = random.Random(_GRAINE)
    maintenant = datetime.now(timezone.utc)
    debut_demo = datetime.combine(aujourd_hui - timedelta(days=91), time(0), tzinfo=_TZ).astimezone(timezone.utc)
    evenements: list[dict] = []
    with moteur.begin() as conn:
        clients = {}
        for i, nom in enumerate(ORGANISATIONS):
            clients[nom] = conn.execute(text(
                "INSERT INTO app.client (libelle, cree_le) VALUES (:n, :c) RETURNING id"),
                {"n": nom, "c": debut_demo + timedelta(days=i)}).scalar_one()
        admins = []
        for identifiant, email in ADMINS:
            admins.append(conn.execute(text("""
                INSERT INTO app.compte (identifiant, email, hash_mdp, role, cree_le, active_le)
                VALUES (:i, :e, :h, 'admin', :d, :d) RETURNING id"""),
                {"i": identifiant, "e": email, "h": hacher(mot_de_passe_admins), "d": debut_demo}).scalar_one())
        for p in PROFILS:
            client_id = clients[p.organisation]
            if p.active_il_y_a is None:  # invitation envoyée il y a 3 heures, valable 24 heures
                cree = maintenant - timedelta(hours=3)
                compte_id = conn.execute(text("""
                    INSERT INTO app.compte (identifiant, email, statut, client_id, cree_le)
                    VALUES (:i, :e, 'en_attente', :c, :d) RETURNING id"""),
                    {"i": p.identifiant, "e": p.email, "c": client_id, "d": cree}).scalar_one()
                conn.execute(text("""
                    INSERT INTO app.invitation (compte_id, jeton_sha256, cree_le, cree_par, expire_le, envoi, envoi_le)
                    VALUES (:c, :j, :d, :a, :x, 'envoye', :d)"""),
                    {"c": compte_id, "j": hashlib.sha256(secrets.token_bytes(32)).hexdigest(), "d": cree,
                     "a": admins[1], "x": cree + timedelta(hours=24)})
                conn.execute(text("UPDATE app.compte_statut SET depuis = :d WHERE compte_id = :c"),
                             {"d": cree, "c": compte_id})
                continue
            active = datetime.combine(aujourd_hui - timedelta(days=p.active_il_y_a), time(9, 0),
                                      tzinfo=_TZ).astimezone(timezone.utc)
            compte_id = conn.execute(text("""
                INSERT INTO app.compte (identifiant, email, hash_mdp, client_id, cree_le, active_le)
                VALUES (:i, :e, :h, :c, :d, :d) RETURNING id"""),
                {"i": p.identifiant, "e": p.email, "h": hacher(secrets.token_urlsafe(24)), "c": client_id,
                 "d": active}).scalar_one()
            conn.execute(text("UPDATE app.compte_statut SET depuis = :d WHERE compte_id = :c"),
                         {"d": active, "c": compte_id})
            lignes, connexion = _evenements(p, compte_id, client_id, aujourd_hui, rng)
            evenements.extend(lignes)
            if connexion is not None:
                conn.execute(text("UPDATE app.compte SET derniere_connexion = :d WHERE id = :c"),
                             {"d": connexion, "c": compte_id})
        if evenements:
            conn.execute(insert(usage_event), evenements)
        conn.execute(text("INSERT INTO app.usage_collecte (debut, origine) VALUES (:d, 'demo')"), {"d": debut_demo})
        # Journal cohérent avec la démonstration : organisations, puis une invitation par compte la veille de
        # son activation ; deux doublons refusés dans les 28 derniers jours (un par administrateur).
        journal = [(admins[i % 2], 91 - i, "client.creer", f"client:{nom}", "succes", None)
                   for i, nom in enumerate(ORGANISATIONS)]
        journal += [(admins[i % 2], p.active_il_y_a + 1, "compte.inviter", f"compte:{p.identifiant}", "succes", None)
                    for i, p in enumerate(PROFILS) if p.active_il_y_a is not None]
        journal += [(admins[1], 12, "compte.inviter", "compte:e.roux.demo", "refus", "identifiant déjà utilisé"),
                    (admins[0], 5, "client.creer", "client:Rive", "refus", "organisation déjà existante")]
        conn.execute(text("""
            INSERT INTO app.admin_audit (horodatage, admin_id, action, cible, resultat, correlation, detail)
            VALUES (:h, :a, :action, :cible, :r, :k, :detail)"""), [
            {"h": _instant(aujourd_hui - timedelta(days=j), 10.0), "a": a, "action": action, "cible": cible,
             "r": r, "k": str(_uuid(rng)), "detail": detail} for a, j, action, cible, r, detail in journal] + [
            {"h": maintenant - timedelta(hours=3), "a": admins[1], "action": "compte.inviter",
             "cible": "compte:h.mercier.demo", "r": "succes", "k": str(_uuid(rng)), "detail": None}])
    return {"organisations": len(clients), "administrateurs": len(admins), "comptes": len(PROFILS),
            "evenements": len(evenements)}

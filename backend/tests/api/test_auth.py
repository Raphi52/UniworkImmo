"""Authentification : toute route métier refuse sans session ; cookie httpOnly ; argon2id ; blocage ; admin."""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.api.conftest import MDP

pytestmark = pytest.mark.db

ROUTES_METIER = [
    ("GET", "/auth/moi", None),
    ("GET", "/communes", None),
    ("GET", "/communes/epci", None),
    ("GET", "/couverture", None),
    ("POST", "/parcelles/search", {}),
    ("POST", "/parcelles/points", {}),
    ("GET", "/parcelles/99001000AA0001", None),
    ("GET", "/map/tiles/16/32000/22000", None),
    ("POST", "/exports", {"filtres": {}}),
    ("GET", "/admin/imports", None),
]


@pytest.mark.parametrize("methode,chemin,corps", ROUTES_METIER)
def test_route_metier_refusee_sans_session(client, methode, chemin, corps):
    r = client.request(methode, chemin, json=corps)
    assert r.status_code == 401, (chemin, r.status_code, r.text)
    assert r.json() == {"detail": "authentification requise"}


@pytest.mark.parametrize("methode,chemin,corps", ROUTES_METIER)
def test_jeton_invente_refuse(client, methode, chemin, corps):
    client.cookies.set("uniwork_session", "jeton-invente-" + "x" * 30)
    assert client.request(methode, chemin, json=corps).status_code == 401


def test_sante_publique_sans_session(client):
    r = client.get("/health")
    assert r.status_code == 200
    corps = r.json()
    assert corps["base"] is True and corps["migration"] == corps["migration_attendue"]
    assert corps["communes"] == 2 and corps["statut"] in ("ok", "degrade")


def test_connexion_cookie_httponly_puis_deconnexion(client, comptes_vides):
    from app.comptes import creer_compte

    creer_compte(comptes_vides, "marchand", MDP)
    r = client.post("/auth/connexion", json={"identifiant": "Marchand", "mot_de_passe": MDP})
    assert r.status_code == 200 and r.json() == {"identifiant": "marchand", "role": "admin"}
    cookie = r.headers["set-cookie"].lower()
    assert "uniwork_session=" in cookie and "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie
    jeton = client.cookies.get("uniwork_session")
    assert client.get("/auth/moi").json()["identifiant"] == "marchand"
    assert client.get("/communes").status_code == 200
    # Le serveur ne garde que l'empreinte du jeton.
    with comptes_vides.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM app.session WHERE jeton_sha256 = :j"),
                            {"j": jeton}).scalar_one() == 0
    assert client.post("/auth/deconnexion").status_code == 204
    # Session supprimée côté serveur : le même jeton rejoué est refusé.
    client.cookies.set("uniwork_session", jeton)
    assert client.get("/auth/moi").status_code == 401


def test_mot_de_passe_hache_argon2id(comptes_vides):
    from app.comptes import creer_compte

    creer_compte(comptes_vides, "marchand", MDP)
    with comptes_vides.connect() as conn:
        empreinte = conn.execute(text("SELECT hash_mdp FROM app.compte")).scalar_one()
    assert empreinte.startswith("$argon2id$") and MDP not in empreinte


def test_mauvais_mot_de_passe_puis_blocage(client, comptes_vides):
    from app.comptes import creer_compte

    creer_compte(comptes_vides, "marchand", MDP)
    for _ in range(4):
        r = client.post("/auth/connexion", json={"identifiant": "marchand", "mot_de_passe": "faux-mot-de-passe"})
        assert r.status_code == 401 and "set-cookie" not in r.headers
    r = client.post("/auth/connexion", json={"identifiant": "marchand", "mot_de_passe": "faux-mot-de-passe"})
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0
    # Bloqué : même le bon mot de passe est refusé tant que le délai court.
    assert client.post("/auth/connexion", json={"identifiant": "marchand", "mot_de_passe": MDP}).status_code == 429
    r = client.post("/auth/connexion", json={"identifiant": "inconnu", "mot_de_passe": MDP})
    assert r.status_code == 401 and r.json()["detail"] == "identifiant ou mot de passe incorrect"


def test_admin_imports_reserve_aux_administrateurs(application, comptes_vides):
    from app.comptes import creer_compte

    assert creer_compte(comptes_vides, "chef", MDP).role == "admin"  # premier compte
    assert creer_compte(comptes_vides, "assistant", MDP).role == "utilisateur"
    with TestClient(application) as c:
        c.post("/auth/connexion", json={"identifiant": "assistant", "mot_de_passe": MDP})
        assert c.get("/admin/imports").status_code == 403
    with TestClient(application) as c:
        c.post("/auth/connexion", json={"identifiant": "chef", "mot_de_passe": MDP})
        r = c.get("/admin/imports", params={"limite": 5})
        assert r.status_code == 200
        assert {i["communes"][0] for i in r.json()} == {"99001", "99002"}
        assert all(i["etat"] in ("reussi", "partiel", "echec", "en_cours") for i in r.json())


def test_commande_creation_du_premier_compte(comptes_vides, url_test, monkeypatch, capsys):
    from app.__main__ import main

    monkeypatch.setenv("UNIWORK_DATABASE_URL", url_test)
    monkeypatch.setattr("sys.stdin", io.StringIO(MDP + "\n"))
    assert main(["creer-compte", "premier", "--mot-de-passe-stdin"]) == 0
    assert "rôle admin" in capsys.readouterr().out
    monkeypatch.setattr("sys.stdin", io.StringIO("court\n"))
    assert main(["creer-compte", "second", "--mot-de-passe-stdin"]) == 2  # mot de passe trop court
    monkeypatch.setattr("sys.stdin", io.StringIO(MDP + "\n"))
    assert main(["creer-compte", "premier", "--mot-de-passe-stdin"]) == 2  # doublon


def test_entrees_validees_et_bornees(connecte):
    c = connecte
    assert c.post("/parcelles/search", json={"filtre_inconnu": 1}).status_code == 422
    assert c.post("/parcelles/search", json={"communes": ["3726"]}).status_code == 422
    assert c.post("/parcelles/search", json={"taille": 1000}).status_code == 422
    assert c.post("/parcelles/search", json={"surface": {"min_m2": 900, "max_m2": 100}}).status_code == 422
    r = c.post("/parcelles/search", json={"communes": ["99999"]})
    assert r.status_code == 422 and "99999" in r.json()["detail"]
    assert c.get("/parcelles/pas-un-identifiant").status_code == 422
    assert c.get("/parcelles/99001000ZZ9999").status_code == 404
    # Type de contenu imposé sur les écritures, taille du corps bornée.
    r = c.post("/parcelles/search", content=b"{}", headers={"content-type": "text/plain"})
    assert r.status_code == 415
    r = c.post("/parcelles/search", content=b"{" + b" " * 300_000 + b"}", headers={"content-type": "application/json"})
    assert r.status_code == 413
    # Injection SQL dans un champ texte : refusée par le motif, jamais concaténée.
    r = c.post("/parcelles/search", json={"zonage": {"sous_zones": ["U'; DROP TABLE parcelle; --"]}})
    assert r.status_code == 422

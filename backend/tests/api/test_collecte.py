"""Collecte des événements d'usage par l'API (cahier des charges, sections 04, 06 et 07) : un événement par geste
volontaire abouti, émis côté serveur, dédupliqué par X-Action-Id ; rien pour les appels techniques ; la recherche
répond même si la collecte est en panne, et la perte est comptée."""

from __future__ import annotations

import json
import uuid
from typing import get_args

import pytest
from sqlalchemy import text

from tests.api.conftest import MDP

pytestmark = pytest.mark.db

P = "99001000AA000"  # préfixe des parcelles de la commune 99001
COMMUNE = {"communes": ["99001"]}
VIDE = {"communes": ["99001"], "surface": {"min_m2": 1_000_000}}  # aucune parcelle
POIDS = {"surface_utile": 60, "absence_bati": 10, "risques": 10, "forme": 10, "marche": 10, "penalite_inconnu": 8}


def action() -> dict[str, str]:
    return {"X-Action-Id": str(uuid.uuid4())}


def evenements(moteur) -> list[tuple[str, dict]]:
    """Événements du compte « chef » (celui du client ``connecte``), dans l'ordre d'arrivée."""
    with moteur.connect() as conn:
        return [(t, a) for t, a in conn.execute(text(
            "SELECT e.type, e.attributs FROM app.usage_event e JOIN app.compte c ON c.id = e.compte_id "
            "WHERE c.identifiant = 'chef' ORDER BY e.horodatage, e.action_id"))]


def metier(moteur) -> list[tuple[str, dict]]:
    return [e for e in evenements(moteur) if e[0] != "login_ok"]


def pertes(moteur) -> int:
    with moteur.connect() as conn:
        return conn.execute(text("SELECT coalesce(sum(nombre), 0) FROM app.usage_perte")).scalar_one()


def test_connexion_reussie_seulement(connecte, territoire):
    assert evenements(territoire) == [("login_ok", {})]
    assert connecte.post("/auth/connexion", json={"identifiant": "chef", "mot_de_passe": "faux-mot-de-passe-123"}
                         ).status_code == 401
    assert evenements(territoire) == [("login_ok", {})]


def test_recherche_validee_une_fois_rejeu_page_suivante_et_tri_ignores(connecte, territoire):
    c = connecte
    geste = action()
    premiere = c.post("/parcelles/search", json={**COMMUNE, "taille": 2}, headers=geste)
    assert premiere.status_code == 200 and premiere.json()["total"] > 2
    assert c.post("/parcelles/search", json={**COMMUNE, "taille": 2}, headers=geste).status_code == 200  # rejeu
    assert metier(territoire) == [("search_run", {"resultat_vide": False})]

    # Page suivante (même avec un en-tête), tri par d'autres poids, relance et points de la carte : sans en-tête.
    assert c.post("/parcelles/search", json={**COMMUNE, "taille": 2, "page": 2}, headers=action()).status_code == 200
    assert c.post("/parcelles/search", json={**COMMUNE, "taille": 2, "poids": POIDS}).status_code == 200
    assert c.post("/parcelles/search", json={**COMMUNE, "taille": 2}).status_code == 200
    assert c.post("/parcelles/points", json=COMMUNE, headers=action()).status_code == 200
    assert metier(territoire) == [("search_run", {"resultat_vide": False})]

    # Validation sans résultat : comptée, avec le booléen « résultat vide ».
    vide = c.post("/parcelles/search", json=VIDE, headers=action())
    assert vide.status_code == 200 and vide.json()["total"] == 0
    assert metier(territoire)[-1] == ("search_run", {"resultat_vide": True})
    # Requête refusée : rien.
    assert c.post("/parcelles/search", json={"communes": ["37999"]}, headers=action()).status_code == 422
    assert len(metier(territoire)) == 2


def test_fiche_ouverte_avec_son_origine_jamais_prechargee(connecte, territoire):
    c = connecte
    geste = action()
    assert c.get(f"/parcelles/{P}5", params={"origine": "liste"}, headers=geste).status_code == 200
    # Même fiche relue avec d'autres poids (même geste) puis préchargement (sans en-tête) : rien de plus.
    assert c.get(f"/parcelles/{P}5", params={"origine": "liste", "poids": json.dumps(POIDS)},
                 headers=geste).status_code == 200
    assert c.get(f"/parcelles/{P}4").status_code == 200
    assert c.get(f"/parcelles/{P}3", params={"origine": "suivi"}, headers=action()).status_code == 200
    assert c.get(f"/parcelles/{P}2", headers=action()).status_code == 200  # origine absente : autre
    assert c.get(f"/parcelles/{P}2", params={"origine": "ailleurs"}, headers=action()).status_code == 422
    assert c.get("/parcelles/99001000AA9999", params={"origine": "liste"}, headers=action()).status_code == 404
    assert metier(territoire) == [("fiche_open", {"origine": "liste"}), ("fiche_open", {"origine": "suivi"}),
                                  ("fiche_open", {"origine": "autre"})]


def test_fiche_ouverte_depuis_la_carte_une_seule_action(connecte, territoire, client):
    c = connecte
    geste = action()
    assert c.get(f"/parcelles/{P}5", params={"origine": "carte"}, headers=geste).status_code == 200
    # La sélection qui a ouvert la fiche n'ajoute rien, même signalée sous le même identifiant.
    assert c.post("/usage/evenement", json={"type": "map_select"}, headers=geste).status_code == 204
    assert metier(territoire) == [("fiche_open", {"origine": "carte"})]
    # Sélection sur la carte qui n'ouvre pas de fiche : map_select, une fois même rejouée.
    seule = action()
    assert c.post("/usage/evenement", json={"type": "map_select"}, headers=seule).status_code == 204
    assert c.post("/usage/evenement", json={"type": "map_select"}, headers=seule).status_code == 204
    assert metier(territoire) == [("fiche_open", {"origine": "carte"}), ("map_select", {})]

    # Route réservée au seul geste visuel, avec un identifiant valide et une session.
    assert c.post("/usage/evenement", json={"type": "fiche_open"}, headers=action()).status_code == 422
    assert c.post("/usage/evenement", json={"type": "map_select", "zoom": 14}, headers=action()).status_code == 422
    assert c.post("/usage/evenement", json={"type": "map_select"}).status_code == 422
    assert c.post("/usage/evenement", json={"type": "map_select"}, headers={"X-Action-Id": "x"}).status_code == 422
    assert client.post("/usage/evenement", json={"type": "map_select"}, headers=action()).status_code == 401
    assert len(metier(territoire)) == 2


def test_recherches_enregistrees_creation_et_reouverture(connecte, territoire):
    c = connecte
    geste = action()
    r = c.post("/recherches", json={"nom": "Zone U", "filtres": {**COMMUNE, "zonage": {"familles": ["U"]}}},
               headers=geste)
    assert r.status_code == 201, r.text
    assert c.post("/recherches", json={"nom": "Zone U", "filtres": COMMUNE}, headers=action()).status_code == 409
    ouverture = action()
    assert c.post(f"/recherches/{r.json()['id']}/visite", headers=ouverture).status_code == 200
    assert c.post(f"/recherches/{r.json()['id']}/visite", headers=ouverture).status_code == 200  # rejeu
    # L'interface relance alors la recherche enregistrée, sans en-tête : seul saved_open compte.
    assert c.post("/parcelles/search", json=r.json()["filtres"]).status_code == 200
    # Appels sans geste (script, test) : rien.
    assert c.post("/recherches", json={"nom": "Script", "filtres": COMMUNE}).status_code == 201
    assert c.post(f"/recherches/{r.json()['id']}/visite").status_code == 200
    assert metier(territoire) == [("saved_create", {}), ("saved_open", {})]


def test_suivi_modification_effective_sans_texte_ni_parcelle(connecte, territoire):
    c = connecte
    note = "Propriétaire rencontré, rappeler en janvier"
    assert c.put(f"/suivi/{P}5", json={"statut": "a_voir"}, headers=action()).status_code == 200
    # Même statut, même note : aucune modification effective.
    assert c.put(f"/suivi/{P}5", json={"statut": "a_voir", "note_libre": "  "}, headers=action()).status_code == 200
    assert c.put(f"/suivi/{P}5", json={"statut": "a_voir", "note_libre": note}, headers=action()).status_code == 200
    assert c.put(f"/suivi/{P}5", json={"statut": "visitee", "note_libre": note}, headers=action()).status_code == 200
    assert c.delete(f"/suivi/{P}5", headers=action()).status_code == 204
    assert c.delete(f"/suivi/{P}5", headers=action()).status_code == 404
    # Appels sans geste (nettoyage d'un test, script) : rien.
    assert c.put(f"/suivi/{P}4", json={"statut": "ecartee"}).status_code == 200
    assert c.delete(f"/suivi/{P}4").status_code == 204
    assert metier(territoire) == [("follow_change", {})] * 4


def test_exports_pdf_et_liste_comptes_a_part(connecte, territoire):
    c = connecte
    geste = action()
    for _ in range(2):  # téléchargement rejoué : un seul événement
        assert c.get(f"/parcelles/{P}5/pdf", headers=geste).status_code == 200
    r = c.post("/exports", json={"filtres": COMMUNE, "format": "csv"}, headers=action())
    assert r.status_code == 200 and r.headers["X-Uniwork-Total"] != "0"
    assert c.post("/exports", json={"filtres": COMMUNE, "format": "xlsx", "selection": [P + "5"]},
                  headers=action()).status_code == 200
    assert c.post("/exports", json={"filtres": COMMUNE, "format": "csv"}).status_code == 200  # sans geste : rien
    assert c.get(f"/parcelles/{P}4/pdf").status_code == 200  # lien ouvert hors de l'interface : rien
    assert metier(territoire) == [("pdf_created", {}), ("list_export", {}), ("list_export", {})]


def test_minimisation_identite_de_la_session_et_attributs_autorises(connecte, territoire):
    from app.routes.usage import OrigineFiche
    from app.usage import ORIGINES

    assert get_args(OrigineFiche) == ORIGINES
    c = connecte
    geste = action()
    c.post("/parcelles/search", json={**COMMUNE, "references": [P + "5"]}, headers=geste)
    c.get(f"/parcelles/{P}5", params={"origine": "liste"}, headers=action())
    c.put(f"/suivi/{P}5", json={"statut": "visitee", "note_libre": "Note confidentielle"}, headers=action())
    with territoire.connect() as conn:
        colonnes = {r[0] for r in conn.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = 'app' "
            "AND table_name = 'usage_event'"))}
        lignes = conn.execute(text("SELECT action_id, compte_id, attributs::text FROM app.usage_event")).all()
        chef = conn.execute(text("SELECT id FROM app.compte WHERE identifiant = 'chef'")).scalar_one()
    # Ni adresse IP, ni agent du navigateur, ni contenu : l'identité vient de la session, le reste est catégoriel.
    assert colonnes == {"action_id", "horodatage", "compte_id", "client_id", "type", "attributs"}
    assert len(lignes) == 4 and {l.compte_id for l in lignes} == {chef}
    assert str(uuid.UUID(geste["X-Action-Id"])) in {str(l.action_id) for l in lignes}
    for l in lignes:
        assert P not in l.attributs and "Note" not in l.attributs and "99001" not in l.attributs


def test_collecte_en_panne_la_recherche_repond_et_la_perte_est_comptee(connecte, territoire, monkeypatch):
    import app.usage as usage

    c = connecte
    avant = pertes(territoire)
    # Identifiant illisible : la recherche répond, l'événement est compté perdu.
    r = c.post("/parcelles/search", json=COMMUNE, headers={"X-Action-Id": "pas-un-uuid"})
    assert r.status_code == 200 and r.json()["total"] > 0
    assert pertes(territoire) == avant + 1
    # Insertion en panne (table introuvable) : la recherche répond, la perte est comptée, rien n'est enregistré.
    monkeypatch.setattr(usage, "_INSERER", text(usage._INSERER.text.replace("app.usage_event", "app.usage_event_hs")))
    r = c.post("/parcelles/search", json=COMMUNE, headers=action())
    assert r.status_code == 200 and r.json()["total"] > 0
    assert c.put(f"/suivi/{P}5", json={"statut": "a_voir"}, headers=action()).status_code == 200  # l'action aboutit
    assert pertes(territoire) == avant + 3
    assert metier(territoire) == []
    with territoire.connect() as conn:
        assert conn.execute(text("SELECT statut FROM app.suivi WHERE parcelle_id = :p"),
                            {"p": P + "5"}).scalar_one() == "a_voir"


def test_un_compte_ne_voit_que_sa_session(application, comptes_vides, territoire):
    """Deux comptes, deux sessions : chaque événement va au compte de la session qui l'a produit."""
    from fastapi.testclient import TestClient

    from app.comptes import creer_compte

    creer_compte(comptes_vides, "chef", MDP)
    creer_compte(comptes_vides, "voisin", MDP, "utilisateur")
    with TestClient(application) as a, TestClient(application) as b:
        for c, nom in ((a, "chef"), (b, "voisin")):
            assert c.post("/auth/connexion", json={"identifiant": nom, "mot_de_passe": MDP}).status_code == 200
        b.post("/parcelles/search", json=COMMUNE, headers=action())
    with territoire.connect() as conn:
        assert conn.execute(text(
            "SELECT c.identifiant, e.type FROM app.usage_event e JOIN app.compte c ON c.id = e.compte_id "
            "ORDER BY c.identifiant, e.type")).all() == [("chef", "login_ok"), ("voisin", "login_ok"),
                                                         ("voisin", "search_run")]

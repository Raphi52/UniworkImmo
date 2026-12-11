"""Lot 5 : suivi par parcelle et par utilisateur, recherches enregistrées et parcelles nouvelles depuis la visite."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.api.conftest import MDP, chercher, ids

pytestmark = pytest.mark.db

P = "99001000AA000"


@pytest.fixture
def autre(application, comptes_vides, connecte):
    """Second utilisateur, connecté dans son propre client."""
    from app.comptes import creer_compte

    creer_compte(comptes_vides, "voisin", MDP, "utilisateur")
    with TestClient(application) as c:
        assert c.post("/auth/connexion", json={"identifiant": "voisin", "mot_de_passe": MDP}).status_code == 200
        yield c


# --- suivi ---------------------------------------------------------------------------------------

def test_suivi_pose_lu_dans_liste_fiche_et_carte(connecte):
    c = connecte
    r = c.put(f"/suivi/{P}5", json={"statut": "visitee", "note_libre": "  Vu le 11/12 : terrain en friche, accès rue  "})
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["statut"] == "visitee" and s["note_libre"] == "Vu le 11/12 : terrain en friche, accès rue"
    assert c.put(f"/suivi/{P}3", json={"statut": "ecartee"}).json()["note_libre"] == ""

    # Liste : suivi rendu à côté des lignes (les colonnes de la liste et de l'export ne changent pas).
    page = chercher(c, communes=["99001"])
    assert set(page["colonnes"]) == set(page["resultats"][0])
    assert page["suivis"][P + "5"]["statut"] == "visitee" and page["suivis"][P + "3"]["statut"] == "ecartee"
    assert set(page["suivis"]) == {P + "3", P + "5"}

    # Fiche : son suivi ; une parcelle non suivie : null.
    assert c.get(f"/parcelles/{P}5").json()["suivi"]["note_libre"].startswith("Vu le 11/12")
    assert c.get(f"/parcelles/{P}1").json()["suivi"] is None

    # Carte : toutes les parcelles suivies, avec un point, filtrables par statut.
    carte = c.get("/suivi").json()
    assert {x["parcelle_id"] for x in carte} == {P + "3", P + "5"}
    assert all(x["lon"] is not None and x["lat"] is not None and x["commune"] == "Synthèse" for x in carte)
    assert [x["parcelle_id"] for x in c.get("/suivi", params={"statut": "visitee"}).json()] == [P + "5"]

    # Modifier le statut garde la date de création, avance la date de modification.
    avant = c.get(f"/parcelles/{P}5").json()["suivi"]
    apres = c.put(f"/suivi/{P}5", json={"statut": "a_voir", "note_libre": "à revoir"}).json()
    assert apres["cree_le"] == avant["cree_le"] and apres["modifie_le"] >= avant["modifie_le"]

    assert c.delete(f"/suivi/{P}5").status_code == 204
    assert c.delete(f"/suivi/{P}5").status_code == 404
    assert c.get(f"/parcelles/{P}5").json()["suivi"] is None


def test_suivi_filtre_la_recherche_les_points_et_l_export(connecte):
    c = connecte
    c.put(f"/suivi/{P}5", json={"statut": "visitee"})
    c.put(f"/suivi/{P}3", json={"statut": "a_voir"})
    assert ids(chercher(c, suivi=["visitee"])) == [P + "5"]
    assert set(ids(chercher(c, suivi=["visitee", "a_voir"]))) == {P + "3", P + "5"}
    tous = set(ids(chercher(c)))
    assert set(ids(chercher(c, suivi=["aucun"]))) == tous - {P + "3", P + "5"}
    assert set(ids(chercher(c, suivi=["aucun", "visitee"]))) == tous - {P + "3"}
    # Combiné aux autres filtres : 0003 (5 000 m²) est « à voir » mais hors de la borne max.
    assert ids(chercher(c, suivi=["a_voir"], surface={"max_m2": 4999})) == []
    points = c.post("/parcelles/points", json={"suivi": ["visitee"]}).json()
    assert [p[0] for p in points["points"]] == [P + "5"]
    export = c.post("/exports", json={"filtres": {"suivi": ["a_voir"]}, "format": "csv"})
    assert export.status_code == 200 and export.headers["x-uniwork-total"] == "1"
    assert c.post("/parcelles/search", json={"suivi": ["vue"]}).status_code == 422


def test_suivi_propre_a_chaque_utilisateur(connecte, autre):
    connecte.put(f"/suivi/{P}5", json={"statut": "ecartee", "note_libre": "trop cher"})
    assert autre.get(f"/parcelles/{P}5").json()["suivi"] is None
    assert autre.get("/suivi").json() == []
    assert ids(chercher(autre, suivi=["ecartee"])) == []
    assert autre.delete(f"/suivi/{P}5").status_code == 404
    assert connecte.get(f"/parcelles/{P}5").json()["suivi"]["statut"] == "ecartee"


def test_suivi_refus(connecte, client):
    c = connecte
    assert c.put("/suivi/99001000AA9999", json={"statut": "a_voir"}).status_code == 404  # absente de la base
    assert c.put(f"/suivi/{P}5", json={"statut": "vendue"}).status_code == 422
    assert c.put(f"/suivi/{P}5", json={"statut": "a_voir", "note_libre": "x" * 4001}).status_code == 422
    assert c.put(f"/suivi/{P}5", json={"statut": "a_voir", "inconnu": 1}).status_code == 422
    assert c.put("/suivi/pas-un-id", json={"statut": "a_voir"}).status_code == 422
    assert client.put(f"/suivi/{P}5", json={"statut": "a_voir"}).status_code == 401
    assert client.get("/suivi").status_code == 401


def test_suivi_survit_a_la_republication(connecte, territoire):
    """Pas de clé étrangère vers parcelle : une parcelle remplacée par un import garde son suivi."""
    c = connecte
    c.put(f"/suivi/{P}7", json={"statut": "visitee", "note_libre": "maison occupée"})
    with territoire.begin() as conn:
        assert conn.execute(text("SELECT count(*) FROM information_schema.table_constraints tc "
                                 "JOIN information_schema.constraint_column_usage u USING (constraint_name) "
                                 "WHERE tc.table_schema = 'app' AND tc.table_name = 'suivi' "
                                 "AND tc.constraint_type = 'FOREIGN KEY' AND u.table_name = 'parcelle'")
                            ).scalar_one() == 0
    assert c.get(f"/parcelles/{P}7").json()["suivi"]["note_libre"] == "maison occupée"


# --- recherches enregistrées ---------------------------------------------------------------------

ZONE_U = {"communes": ["99001"], "zonage": {"familles": ["U"]}, "mode": "strict"}
POIDS = {"surface_utile": 40, "absence_bati": 20, "risques": 20, "forme": 10, "marche": 10, "penalite_inconnu": 8}


def test_recherche_enregistree_nom_filtres_et_poids(connecte):
    c = connecte
    r = c.post("/recherches", json={"nom": "  Zone   U  ", "filtres": {**ZONE_U, "poids": POIDS}})
    assert r.status_code == 201, r.text
    rec = r.json()
    attendu = chercher(c, **ZONE_U)["total"]
    assert rec["nom"] == "Zone U" and rec["total"] == attendu and rec["nouveaux"] == 0
    assert rec["filtres"]["zonage"]["familles"] == ["U"] and rec["filtres"]["poids"]["surface_utile"] == 40
    assert rec["publications"] == []
    # Rejouer les filtres enregistrés donne la même recherche (mêmes poids, même résultat).
    rejeu = chercher(c, **rec["filtres"])
    assert rejeu["poids"]["ponderations"]["surface_utile"] == 40 and rejeu["total"] == attendu

    assert c.post("/recherches", json={"nom": "Zone U", "filtres": ZONE_U}).status_code == 409
    assert c.post("/recherches", json={"nom": "Ailleurs", "filtres": {"communes": ["37999"]}}).status_code == 422
    assert c.post("/recherches", json={"nom": "", "filtres": ZONE_U}).status_code == 422
    assert c.post("/recherches", json={"nom": "   ", "filtres": ZONE_U}).status_code == 422

    autre = c.post("/recherches", json={"nom": "Tout", "filtres": {}}).json()
    assert [x["nom"] for x in c.get("/recherches").json()] == ["Tout", "Zone U"]
    renomme = c.put(f"/recherches/{autre['id']}", json={"nom": "Tout le territoire", "filtres": {}})
    assert renomme.status_code == 200 and renomme.json()["nom"] == "Tout le territoire"
    assert c.put(f"/recherches/{autre['id']}", json={"nom": "Zone U", "filtres": {}}).status_code == 409
    assert c.delete(f"/recherches/{autre['id']}").status_code == 204
    assert c.delete(f"/recherches/{autre['id']}").status_code == 404
    assert c.post(f"/recherches/{autre['id']}/visite").status_code == 404
    assert [x["nom"] for x in c.get("/recherches").json()] == ["Zone U"]


def test_recherches_propres_a_chaque_utilisateur(connecte, autre):
    rec = connecte.post("/recherches", json={"nom": "Mienne", "filtres": ZONE_U}).json()
    assert autre.get("/recherches").json() == []
    assert autre.post(f"/recherches/{rec['id']}/visite").status_code == 404
    assert autre.put(f"/recherches/{rec['id']}", json={"nom": "volée", "filtres": {}}).status_code == 404
    assert autre.delete(f"/recherches/{rec['id']}").status_code == 404
    assert autre.post("/recherches", json={"nom": "Mienne", "filtres": {}}).status_code == 201  # noms par compte


def test_badge_nouveau_changement_de_zonage(connecte, territoire):
    """0006 (N, simple contact d'AU) passe en zone U : il apparaît dans « zone U », compté nouveau une fois."""
    c = connecte
    rec = c.post("/recherches", json={"nom": "U", "filtres": ZONE_U}).json()
    assert P + "6" not in ids(chercher(c, **ZONE_U))
    with territoire.begin() as conn:
        conn.execute(text("UPDATE parcelle_zone SET famille = 'U' WHERE parcelle_id = :p AND famille = 'N'"),
                     {"p": P + "6"})
    try:
        liste = {x["id"]: x for x in c.get("/recherches").json()}
        assert liste[rec["id"]]["nouveaux"] == 1 and liste[rec["id"]]["total"] == rec["total"] + 1
        visite = c.post(f"/recherches/{rec['id']}/visite").json()
        assert visite["nouveaux_ids"] == [P + "6"]
        assert visite["recherche"]["nouveaux"] == 0  # la visite remet le compteur à zéro
        assert c.get("/recherches").json()[0]["nouveaux"] == 0
        assert c.post(f"/recherches/{rec['id']}/visite").json()["nouveaux_ids"] == []
    finally:
        with territoire.begin() as conn:
            conn.execute(text("UPDATE parcelle_zone pz SET famille = zu.famille FROM zone_urba zu "
                              "WHERE zu.id = pz.zone_id AND pz.parcelle_id = :p"), {"p": P + "6"})


def test_badge_nouveau_nouvelle_vente_et_publication(connecte, territoire):
    """Une nouvelle vente DVF fait apparaître la parcelle dans « avec ventes » ; la publication est citée."""
    c = connecte
    filtres = {"communes": ["99001"], "ventes": "avec"}
    rec = c.post("/recherches", json={"nom": "Ventes", "filtres": filtres}).json()
    assert P + "5" not in ids(chercher(c, **filtres))
    with territoire.begin() as conn:
        sv = conn.execute(text("""
            INSERT INTO source_version (source, couche, perimetre, etat, publie_le, millesime)
            VALUES ('dvf-test', 'mutation', '99001', 'publiee', now(), '2026') RETURNING id""")).scalar_one()
        conn.execute(text("""
            INSERT INTO mutation (id, code_insee, date_mutation, nature_mutation, valeur_fonciere, nb_parcelles,
                                  nb_lignes, nb_locaux, types_locaux, terrain_nu, source_version_id)
            VALUES ('M-LOT5', '99001', DATE '2026-11-02', 'Vente', 250000, 1, 1, 0, ARRAY[]::text[], true, :sv)"""),
                     {"sv": sv})
        conn.execute(text("INSERT INTO mutation_parcelle (mutation_id, parcelle_id, qualite_lien, parcelle_connue) "
                          "VALUES ('M-LOT5', :p, 'fiable', true)"), {"p": P + "5"})
    try:
        r = next(x for x in c.get("/recherches").json() if x["id"] == rec["id"])
        assert r["nouveaux"] == 1
        assert [(p["couche"], p["source"], p["communes"]) for p in r["publications"]] == [("mutation", "dvf-test", 1)]
        assert c.post(f"/recherches/{rec['id']}/visite").json()["nouveaux_ids"] == [P + "5"]
    finally:
        with territoire.begin() as conn:
            conn.execute(text("DELETE FROM mutation WHERE id = 'M-LOT5'"))
            conn.execute(text("DELETE FROM source_version WHERE id = :sv"), {"sv": sv})


def test_badge_suit_aussi_le_filtre_de_suivi(connecte):
    """Une recherche « à voir » : marquer une parcelle à voir la fait apparaître comme nouvelle."""
    c = connecte
    rec = c.post("/recherches", json={"nom": "À voir", "filtres": {"suivi": ["a_voir"]}}).json()
    assert rec["total"] == 0
    c.put(f"/suivi/{P}1", json={"statut": "a_voir"})
    assert c.get("/recherches").json()[0]["nouveaux"] == 1


def test_modifier_les_filtres_repart_d_aujourd_hui(connecte):
    c = connecte
    rec = c.post("/recherches", json={"nom": "Évolutive", "filtres": ZONE_U}).json()
    # Élargir les filtres change le résultat : le compte repart d'aujourd'hui au lieu de tout marquer nouveau.
    elargie = c.put(f"/recherches/{rec['id']}", json={"nom": "Évolutive", "filtres": {"communes": ["99001"]}}).json()
    assert elargie["total"] > rec["total"] and elargie["nouveaux"] == 0


def test_recherches_exigent_une_session(client):
    assert client.get("/recherches").status_code == 401
    assert client.post("/recherches", json={"nom": "x", "filtres": {}}).status_code == 401
    assert client.post("/recherches/1/visite").status_code == 401

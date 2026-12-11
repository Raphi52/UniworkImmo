"""Lot 5 : parcelles autour d'un point (visite sur place) et fiche parcelle en PDF."""

from __future__ import annotations

import io
import json

import pytest
from pypdf import PdfReader

from tests.api.conftest import chercher

pytestmark = pytest.mark.db

P = "99001000AA000"


def centre(c, pid: str) -> tuple[float, float]:
    l = chercher(c, references=[pid])["resultats"][0]
    return l["lon"], l["lat"]


# --- autour de moi -------------------------------------------------------------------------------

def test_proches_tries_par_distance_puis_note(connecte):
    c = connecte
    lon, lat = centre(c, P + "5")
    r = c.post("/parcelles/proches", json={"lon": lon, "lat": lat, "rayon_m": 3000})
    assert r.status_code == 200, r.text
    p = r.json()
    lignes = p["resultats"]
    assert lignes[0]["id"] == P + "5" and lignes[0]["distance_m"] == 0  # le point est dans la parcelle
    cles = [(l["distance_m"], -l["note"]) for l in lignes]
    assert cles == sorted(cles)  # distance croissante, puis note décroissante
    assert all(l["distance_m"] == round(l["distance_m"]) for l in lignes)
    assert p["total"] == len(lignes) and p["tri"].startswith("distance au bord")
    assert p["origine"] == [lon, lat] and p["rayon_m"] == 3000

    # Rayon : seules les parcelles dont le bord est à moins de 10 m du point.
    pres = c.post("/parcelles/proches", json={"lon": lon, "lat": lat, "rayon_m": 10}).json()
    assert pres["total"] < p["total"] and all(l["distance_m"] <= 10 for l in pres["resultats"])
    # Limite : les premières seulement, total inchangé.
    deux = c.post("/parcelles/proches", json={"lon": lon, "lat": lat, "rayon_m": 3000, "limite": 2}).json()
    assert [l["id"] for l in deux["resultats"]] == [l["id"] for l in lignes[:2]] and deux["total"] == p["total"]


def test_proches_avec_filtres_et_suivi(connecte):
    c = connecte
    lon, lat = centre(c, P + "5")
    c.put(f"/suivi/{P}3", json={"statut": "a_voir", "note_libre": "à visiter"})
    f = {"communes": ["99001"], "zonage": {"familles": ["U"]}}
    r = c.post("/parcelles/proches", json={"lon": lon, "lat": lat, "rayon_m": 3000, "filtres": f}).json()
    attendus = {l["id"] for l in chercher(c, **f)["resultats"]}
    assert {l["id"] for l in r["resultats"]} <= attendus and r["resultats"]
    assert r["suivis"][P + "3"]["note_libre"] == "à visiter"
    seuls = c.post("/parcelles/proches", json={"lon": lon, "lat": lat, "rayon_m": 3000,
                                                "filtres": {"suivi": ["a_voir"]}}).json()
    assert [l["id"] for l in seuls["resultats"]] == [P + "3"]


def test_proches_refus(connecte, client):
    c = connecte
    assert c.post("/parcelles/proches", json={"lon": 200, "lat": 47}).status_code == 422
    assert c.post("/parcelles/proches", json={"lon": 0.7, "lat": 47.4, "rayon_m": 5}).status_code == 422
    assert c.post("/parcelles/proches", json={"lon": 0.7, "lat": 47.4, "rayon_m": 3001}).status_code == 422
    assert c.post("/parcelles/proches", json={"lon": 0.7, "lat": 47.4, "limite": 201}).status_code == 422
    loin = c.post("/parcelles/proches", json={"lon": 5.0, "lat": 45.0}).json()
    assert loin["total"] == 0 and loin["resultats"] == []
    assert client.post("/parcelles/proches", json={"lon": 0.7, "lat": 47.4}).status_code == 401


# --- fiche PDF -----------------------------------------------------------------------------------

def lire_pdf(contenu: bytes) -> tuple[PdfReader, str]:
    assert contenu.startswith(b"%PDF-")
    lecteur = PdfReader(io.BytesIO(contenu))
    return lecteur, "\n".join(page.extract_text() or "" for page in lecteur.pages)


def test_pdf_fiche_complete(connecte):
    c = connecte
    c.put(f"/suivi/{P}5", json={"statut": "visitee", "note_libre": "Propriétaire rencontré, à recontacter"})
    r = c.get(f"/parcelles/{P}5/pdf")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith(f'attachment; filename="uniwork-fiche-{P}5-')
    lecteur, texte = lire_pdf(r.content)
    assert len(lecteur.pages) >= 2 and lecteur.metadata.title == f"Fiche parcelle {P}5"
    fiche = c.get(f"/parcelles/{P}5").json()
    # Verdict, carte de situation, détail de la note, sources et dates : tout y est, avec les valeurs de la fiche.
    for attendu in ("Synthèse · AA 0005", "INTÉRÊT", "CONTRAINTES", "À VÉRIFIER", "Carte de situation",
                    "Détail de la note", "Sources et dates", "Zonage et règlement", "Ventes DVF",
                    "Suivi : Visitée", "Propriétaire rencontré, à recontacter", fiche["version"]["donnees"],
                    "constructibilité"):
        assert attendu in texte, attendu
    assert f"{fiche['note']['valeur']:.1f}".replace(".", ",") in texte
    for ligne in fiche["note"]["detail"]:
        assert ligne["source"] in texte  # chaque ligne de la note avec sa source
    # Libellés des zones posés sur la carte et légende.
    assert "1AU" in texte and "limite de zone du PLU" in texte


def test_pdf_suit_les_poids_et_dit_l_inconnu(connecte):
    c = connecte
    poids = {"surface_utile": 10, "absence_bati": 10, "risques": 10, "forme": 60, "marche": 10, "penalite_inconnu": 8}
    defaut = c.get(f"/parcelles/{P}5").json()["note"]["valeur"]
    perso = c.get(f"/parcelles/{P}5", params={"poids": json.dumps(poids)}).json()
    assert perso["note"]["valeur"] != defaut
    _, texte = lire_pdf(c.get(f"/parcelles/{P}5/pdf", params={"poids": json.dumps(poids)}).content)
    assert f"{perso['note']['valeur']:.1f}".replace(".", ",") in texte and perso["note"]["poids_version"] in texte
    _, lacunaire = lire_pdf(c.get("/parcelles/99002000AB0001/pdf").content)
    assert "Bâti INCONNU" in lacunaire and "Risque inondation INCONNU" in lacunaire and "INCONNUES" in lacunaire
    assert "Suivi :" not in lacunaire  # pas de suivi sur cette parcelle


def test_pdf_refus(connecte, client):
    c = connecte
    assert c.get("/parcelles/99001000AA9999/pdf").status_code == 404
    assert c.get(f"/parcelles/{P}5/pdf", params={"poids": '{"forme": 100}'}).status_code == 422
    assert client.get(f"/parcelles/{P}5/pdf").status_code == 401

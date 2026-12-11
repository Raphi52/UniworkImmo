"""Défauts révélés par la montée à 6, 22 et 54 communes, reproduits sans réseau.

- Géorisques (WFS MapServer) : sans objet dans l'emprise, HTTP 200 et corps VIDE (constaté le
  11/12/2026 à Chambray-lès-Tours) ; ce n'est une absence d'objet que si le comptage la confirme.
- Communes au RNU (La Chapelle-aux-Naux, Rivarennes) : zonage INCONNU, jamais « hors zone U ».
- Ressources partagées d'un job (DVF départemental, zones d'un PLUi) : une seule fois, même en
  parallèle ; une panne n'est subie qu'une fois.
"""

from __future__ import annotations

import gzip
import json
import threading
import time

import geopandas as gpd
import httpx
import pytest

from ingestion.brut import Entrepot, SourceIndisponible
from ingestion.sources import ContexteCommune, Indisponible, Lot, gpu, georisques
from tests.synthetique import rect

FC_VIDE = {"type": "FeatureCollection", "features": []}


def contexte(tmp_path, repondre) -> ContexteCommune:
    client = httpx.Client(transport=httpx.MockTransport(repondre))
    ctx = ContexteCommune("99001", Entrepot(tmp_path, client=client, attente=lambda _: None))
    ctx.geom_l93 = rect(0, 0, 1000, 1000)
    ctx.geom_wgs84 = gpd.GeoSeries([ctx.geom_l93], crs=2154).to_crs(4326).iloc[0]
    return ctx


def hits(n) -> httpx.Response:
    return httpx.Response(200, text=f'<wfs:FeatureCollection numberMatched="{n}" numberReturned="0"/>')


def test_wfs_corps_vide_confirme_par_le_comptage_donne_une_couche_vide(tmp_path):
    vus = []

    def repondre(req: httpx.Request) -> httpx.Response:
        vus.append(dict(req.url.params))
        if req.url.params.get("resultType") == "hits":
            return hits(0)
        return httpx.Response(200, content=b"", headers={"content-type": "application/json; subtype=geojson"})

    lot = georisques._ppri(contexte(tmp_path, repondre))
    assert isinstance(lot, Lot) and len(lot.donnees) == 0
    assert lot.compteurs["ppri"] == []
    assert any(p.get("resultType") == "hits" for p in vus)
    meta = json.loads((lot.brut[0].chemin.with_name(lot.brut[0].chemin.name + ".meta.json")).read_text("utf-8"))
    assert meta["reponse_vide_comptage_hits"] == 0  # la preuve de l'absence est rangée avec le brut


def test_wfs_corps_vide_avec_objets_annonces_reste_indisponible(tmp_path):
    def repondre(req: httpx.Request) -> httpx.Response:
        if req.url.params.get("resultType") == "hits":
            return hits(3)
        return httpx.Response(200, content=b"")

    (el,) = [e for e in georisques.extraire(contexte(tmp_path, repondre)) if e.couche == "zone_inondable_ppri"]
    assert isinstance(el, Indisponible)
    assert "réponse vide alors que le comptage du service annonce 3" in el.raison


def test_commune_au_rnu_zonage_et_prescriptions_inconnus(tmp_path):
    def repondre(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/municipality"):
            return httpx.Response(200, json={"features": [{"properties": {"insee": "99001", "is_rnu": True}}]})
        return httpx.Response(200, json=FC_VIDE)  # aucun document, aucune servitude

    par_couche = {e.couche: e for e in gpu.extraire(contexte(tmp_path, repondre))}
    assert isinstance(par_couche["document_urbanisme"], Lot)
    assert par_couche["document_urbanisme"].compteurs["rnu"] is True
    for couche in ("zone_urba", "prescription"):
        assert isinstance(par_couche[couche], Indisponible)
        assert "RNU" in par_couche[couche].raison and "INCONNU" in par_couche[couche].raison
    assert isinstance(par_couche["servitude"], Lot)


def test_zones_d_un_plui_telechargees_une_fois_par_job(tmp_path):
    """Deux communes du même PLUi : la partition n'est demandée qu'une fois (10 communes réelles)."""
    zone = {"type": "Feature", "id": "z1", "geometry": {"type": "Polygon", "coordinates": [
        [[0.0, 0.0], [0.1, 0.0], [0.1, 0.1], [0.0, 0.1], [0.0, 0.0]]]}, "properties": {"gid": 1, "typezone": "U"}}
    demandes = []

    def repondre(req: httpx.Request) -> httpx.Response:
        demandes.append(req.url.path)
        return httpx.Response(200, json={"type": "FeatureCollection", "features": [zone], "numberMatched": 1})

    ctx = contexte(tmp_path, repondre)
    for _ in range(2):
        brut, features = gpu._recuperer(ctx, "zone-urba", {"partition": "DU_200000000"},
                                        "zone-urba-DU_200000000.json.gz", partage=True)
        assert len(features) == 1
    assert demandes == ["/api/gpu/zone-urba"]


def test_memoiser_une_seule_fois_en_parallele_et_panne_memorisee(tmp_path):
    e = Entrepot(tmp_path, client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))),
                 attente=lambda _: None)
    appels = []

    def lent():
        appels.append(threading.get_ident())
        time.sleep(0.05)
        return "dvf départemental"

    resultats = []
    fils = [threading.Thread(target=lambda: resultats.append(e.memoiser("dvf:99", lent))) for _ in range(8)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    assert resultats == ["dvf départemental"] * 8 and len(appels) == 1

    pannes = []

    def source_en_panne():
        pannes.append(1)
        return e.requete("https://exemple.invalid/dvf")  # 500 x 4 essais -> SourceIndisponible

    for _ in range(3):
        with pytest.raises(SourceIndisponible, match="HTTP 500"):
            e.memoiser("dvf:panne", source_en_panne)
    assert len(pannes) == 1  # la panne coûte une fois par job, pas une fois par commune


def test_brut_json_deterministe(tmp_path):
    """Même contenu -> même empreinte : condition du rafraîchissement incrémental."""
    e1 = Entrepot(tmp_path / "a")
    a = e1.enregistrer_json("test", "x.json.gz", {"k": [1, 2]}, "u")
    time.sleep(1.1)  # l'en-tête gzip porterait sinon une date différente
    e2 = Entrepot(tmp_path / "b")
    b = e2.enregistrer_json("test", "x.json.gz", {"k": [1, 2]}, "u")
    assert a.sha256 == b.sha256
    assert json.loads(gzip.decompress(a.chemin.read_bytes())) == {"k": [1, 2]}

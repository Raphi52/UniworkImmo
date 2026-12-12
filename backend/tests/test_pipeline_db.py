"""Pipeline complet sur données synthétiques, base PostGIS de test.

Transit et contrôles (doublons, hors emprise, réparation tracée), publication atomique,
croisements (zones mixtes, contact / recouvrement, bâti), DVF multi-parcelles, note et
équivalence avec la fonction SQL de recalcul.
"""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from sqlalchemy import text

from ingestion import notation
from ingestion.sources import dvf
from ingestion.brut import Entrepot
from ingestion.pipeline import Journal, importer_commune, ouvrir_job
from scoring import calculer_note
from scoring.poids import FICHIER_DEFAUT, depuis_dict
from tests.synthetique import rect, sources_99001, sources_99002_lacunaires

pytestmark = pytest.mark.db


def importer(engine, insee, sources, poids, tmp_path):
    job = ouvrir_job(engine, "pytest", [insee])
    return importer_commune(engine, job, insee, Entrepot(tmp_path), poids, Journal(lambda _: None), sources)


def un(engine, sql, **p):
    with engine.connect() as conn:
        return conn.execute(text(sql), p).scalar_one()


def lignes(engine, sql, **p):
    with engine.connect() as conn:
        return conn.execute(text(sql), p).mappings().all()


def note_de(engine, pid):
    return lignes(engine, "SELECT note, composantes, detail FROM parcelle_note WHERE parcelle_id = :p", p=pid)[0]


@pytest.fixture
def importee(base, poids, tmp_path):
    bilan = importer(base, "99001", sources_99001(), poids, tmp_path)
    assert bilan["etat"] == "reussi", bilan
    return base


# --- contrôles de transit ---------------------------------------------------------------------

def test_controles_doublon_hors_emprise_et_reparation_tracee(importee):
    e = importee
    assert un(e, "SELECT count(*) FROM parcelle") == 8
    ctrl = un(e, "SELECT compteurs->'controles' FROM source_version WHERE couche = 'parcelle'")
    assert ctrl["lus"] == 10 and ctrl["retenus"] == 8
    assert ctrl["rejets"] == {"doublon": 1, "hors_emprise": 1}
    assert ctrl["geometries_reparees"] == 1
    papillon = lignes(e, "SELECT geom_reparee, surface_geom_m2, contenance_m2, ST_IsValid(geom) v FROM parcelle "
                         "WHERE id = '99001000AA0008'")[0]
    assert papillon["geom_reparee"] and papillon["v"]
    assert papillon["surface_geom_m2"] == pytest.approx(200.0)
    assert papillon["contenance_m2"] == 150  # surface fiscale et géométrique distinctes
    traces = un(e, "SELECT erreurs FROM source_version WHERE couche = 'parcelle'")
    assert any((t["repare_ou_rejete"]["reparation"] or "").startswith("Self-intersection") for t in traces)


# --- aucun doublon ------------------------------------------------------------------------------

def test_aucun_doublon_dans_les_tables_publiees(importee):
    e = importee
    assert un(e, "SELECT count(*) - count(DISTINCT id) FROM parcelle") == 0
    assert un(e, "SELECT count(*) FROM parcelle_note") == un(e, "SELECT count(*) FROM parcelle")
    assert un(e, "SELECT count(*) - count(DISTINCT (parcelle_id, zone_id)) FROM parcelle_zone") == 0
    assert un(e, "SELECT count(*) - count(DISTINCT (mutation_id, parcelle_id)) FROM mutation_parcelle") == 0


def test_republication_remplace_sans_dupliquer(importee, poids, tmp_path):
    e = importee
    avant = {t: un(e, f"SELECT count(*) FROM {t}") for t in
             ("parcelle", "zone_urba", "batiment", "zone_risque", "mutation", "mutation_parcelle", "parcelle_zone",
              "parcelle_batiment", "parcelle_contrainte", "parcelle_note")}
    assert importer(e, "99001", sources_99001(), poids, tmp_path)["etat"] == "reussi"
    apres = {t: un(e, f"SELECT count(*) FROM {t}") for t in avant}
    assert apres == avant
    etats = {r["etat"]: r["n"] for r in lignes(e, "SELECT etat, count(*) n FROM source_version "
                                                  "WHERE couche = 'parcelle' GROUP BY etat")}
    assert etats == {"publiee": 1, "remplacee": 1}


def test_publication_atomique_conserve_la_version_precedente(importee, poids, tmp_path, monkeypatch):
    e = importee
    notes_avant = un(e, "SELECT sum(note) FROM parcelle_note")
    version_avant = un(e, "SELECT id FROM source_version WHERE couche = 'parcelle' AND etat = 'publiee'")

    def panne(*args, **kwargs):
        raise RuntimeError("panne simulée pendant la notation")

    monkeypatch.setattr(notation, "noter_commune", panne)
    plus = [{"id": "99001000AA0010", "code_insee": "99001", "prefixe": "000", "section": "AA", "numero": "0010",
             "contenance_m2": 300, "geometry": rect(900, 900, 915, 920)}]
    bilan = importer(e, "99001", sources_99001(plus), poids, tmp_path)
    assert bilan["etat"] == "echec"
    assert un(e, "SELECT count(*) FROM parcelle") == 8  # la nouvelle parcelle n'est pas publiée
    assert un(e, "SELECT sum(note) FROM parcelle_note") == notes_avant
    assert un(e, "SELECT id FROM source_version WHERE couche = 'parcelle' AND etat = 'publiee'") == version_avant
    echec = un(e, "SELECT erreurs FROM source_version WHERE couche = 'parcelle' ORDER BY id DESC LIMIT 1")
    assert "version précédente conservée" in json.dumps(echec, ensure_ascii=False)


# --- croisements ----------------------------------------------------------------------------------

def test_zones_mixtes_parts_en_m2_et_pourcent(importee):
    rows = lignes(importee, "SELECT famille, intersection_m2, part_pct, etat FROM parcelle_zone "
                            "WHERE parcelle_id = '99001000AA0005' ORDER BY famille")
    assert [(r["famille"], round(float(r["intersection_m2"]))) for r in rows] == [("AU", 4000), ("N", 1000), ("U", 1000)]
    assert sum(float(r["part_pct"]) for r in rows) == pytest.approx(100.0, abs=0.01)
    assert {r["etat"] for r in rows} == {"recouvrement"}


def test_lame_de_bord_classee_contact(importee):
    rows = {r["famille"]: r for r in lignes(importee, "SELECT famille, intersection_m2, etat FROM parcelle_zone "
                                                      "WHERE parcelle_id = '99001000AA0006'")}
    assert rows["AU"]["etat"] == "contact" and float(rows["AU"]["intersection_m2"]) == pytest.approx(0.8, abs=0.01)
    assert rows["N"]["etat"] == "recouvrement"
    n = note_de(importee, "99001000AA0006")
    assert n["composantes"]["surface_utile"]["etat"] == "absent"


def test_risques_contact_et_recouvrement(importee):
    rows = lignes(importee, "SELECT parcelle_id, niveau, etat, part_pct FROM parcelle_contrainte "
                            "WHERE type_objet = 'zone_risque' ORDER BY parcelle_id")
    par = {(r["parcelle_id"], r["niveau"]): r for r in rows}
    assert par[("99001000AA0001", "frequent")]["etat"] == "contact"
    assert par[("99001000AA0003", "moyen")]["etat"] == "recouvrement"
    assert float(par[("99001000AA0003", "moyen")]["part_pct"]) == pytest.approx(20.0, abs=0.01)
    assert note_de(importee, "99001000AA0001")["composantes"]["risques"]["etat"] == "absent"
    assert note_de(importee, "99001000AA0003")["composantes"]["risques"]["score"] == 0.2


def test_bati_union_des_sources_sans_double_compte(importee):
    n = note_de(importee, "99001000AA0007")
    assert n["composantes"]["absence_bati"] == {"etat": "present", "score": 0.5, "valeur": 12.5, "unite": "% emprise"}
    assert un(importee, "SELECT count(*) FROM parcelle_batiment WHERE parcelle_id = '99001000AA0007'") == 2
    contact = note_de(importee, "99001000AA0001")
    assert contact["composantes"]["absence_bati"]["etat"] == "absent"
    assert "simple contact" in next(l for l in contact["detail"] if l["critere"] == "absence_bati")["libelle"]


# --- bornes 500 / 5 000 incluses, de bout en bout ---------------------------------------------------

def test_bornes_500_et_5000_incluses_en_base(importee):
    s = {pid: note_de(importee, pid)["composantes"]["surface_utile"] for pid in
         ("99001000AA0001", "99001000AA0002", "99001000AA0003", "99001000AA0004")}
    assert s["99001000AA0001"]["valeur"] == 500.0 and s["99001000AA0001"]["score"] == 1.0
    assert s["99001000AA0003"]["valeur"] == 5000.0 and s["99001000AA0003"]["score"] == 1.0
    assert s["99001000AA0002"]["score"] < 1.0
    assert s["99001000AA0004"]["score"] < 1.0
    # Filtre sur la surface cadastrale : bornes incluses, 499 et 5 001 exclues.
    ids = [r["id"] for r in lignes(importee, "SELECT id FROM parcelle WHERE contenance_m2 BETWEEN 500 AND 5000 "
                                             "AND id IN ('99001000AA0001','99001000AA0002','99001000AA0003',"
                                             "'99001000AA0004') ORDER BY id")]
    assert ids == ["99001000AA0001", "99001000AA0003"]


# --- DVF multi-parcelles ------------------------------------------------------------------------

def test_dvf_multi_parcelles_prix_jamais_duplique(importee):
    e = importee
    m1 = lignes(e, "SELECT valeur_fonciere, nb_parcelles, prix_m2_terrain FROM mutation WHERE id = 'M1'")[0]
    assert m1["valeur_fonciere"] == Decimal("100000.00") and m1["nb_parcelles"] == 2 and m1["prix_m2_terrain"] is None
    liens = lignes(e, "SELECT parcelle_id, qualite_lien, parcelle_connue FROM mutation_parcelle "
                      "WHERE mutation_id = 'M1' ORDER BY parcelle_id")
    assert [(l["parcelle_id"], l["qualite_lien"], l["parcelle_connue"]) for l in liens] == [
        ("99001000AA0001", "multi_parcelles", True), ("99001000AA0002", "multi_parcelles", True)]
    # Agrégat par parcelles liées : chaque mutation comptée une fois.
    total = un(e, "SELECT sum(valeur_fonciere) FROM mutation WHERE id IN (SELECT DISTINCT mutation_id "
                  "FROM mutation_parcelle)")
    assert total == Decimal("900000.00")  # 100 000 + 500 000 + 300 000
    assert un(e, "SELECT prix_m2_terrain FROM mutation WHERE id = 'M2'") == Decimal("100.00")
    assert un(e, "SELECT qualite_lien FROM mutation_parcelle WHERE mutation_id = 'M3'") == "avec_bati"


def test_marche_seulement_ventes_fiables_et_hors_parcelle(importee):
    voisine = note_de(importee, "99001000AA0004")  # à ~100 m de la vente fiable M2
    assert voisine["composantes"]["marche"]["valeur"] == 1.0
    ligne = next(l for l in voisine["detail"] if l["critere"] == "marche")
    assert "100 €/m²" in ligne["libelle"]
    elle_meme = note_de(importee, "99001000AA0003")  # sa propre vente ne compte pas
    assert elle_meme["composantes"]["marche"]["etat"] == "absent"


# --- inconnus -----------------------------------------------------------------------------------

def test_sources_indisponibles_donnent_inconnu_et_penalite(base, poids, tmp_path):
    bilan = importer(base, "99002", sources_99002_lacunaires(), poids, tmp_path)
    assert bilan["etat"] == "partiel"
    n = note_de(base, "99002000AB0001")
    for critere in ("absence_bati", "risques", "marche"):
        assert n["composantes"][critere]["etat"] == "inconnu"
        ligne = next(l for l in n["detail"] if l["critere"] == critere)
        assert ligne["points"] == -float(poids.penalite_inconnu) and ligne["libelle"].startswith("INCONNU")
    assert n["composantes"]["surface_utile"]["etat"] == "present"
    couverture = {r["couche"]: r["statut"] for r in lignes(base, "SELECT couche, statut FROM couverture "
                                                                  "WHERE perimetre = '99002'")}
    assert couverture["zone_inondable_tri"] == "INCONNU" and couverture["mutation"] == "INCONNU"
    assert couverture["parcelle"] == "disponible"


# --- note : détail, et recalcul SQL avec un autre jeu de poids -----------------------------------

def test_detail_ligne_par_ligne_avec_source_et_date(importee):
    for r in lignes(importee, "SELECT detail FROM parcelle_note"):
        notees = [l for l in r["detail"] if l["points"] is not None]
        assert [l["critere"] for l in notees] == ["surface_utile", "absence_bati", "risques", "forme", "marche"]
        for l in r["detail"]:
            attendu = dvf.ATTRIBUTION if l["critere"] == "marche" else "données synthétiques"
            assert l["source"] == attendu and l["date"] == "2026-12-01" and l["versions"]


def test_fonction_sql_identique_au_calcul_python(importee, poids):
    e = importee
    assert un(e, "SELECT count(*) FROM parcelle_note WHERE uniwork_note(composantes, CAST(:p AS jsonb)) <> note",
              p=json.dumps(poids.pour_sql())) == 0
    autres = json.loads(FICHIER_DEFAUT.read_text(encoding="utf-8"))
    autres.update(version="test-forme", ponderations={"surface_utile": 10, "absence_bati": 10, "risques": 10,
                                                      "forme": 60, "marche": 10}, penalite_inconnu=3)
    autres_poids = depuis_dict(autres)
    for r in lignes(e, "SELECT composantes, uniwork_note(composantes, CAST(:p AS jsonb)) AS sql FROM parcelle_note",
                    p=json.dumps(autres_poids.pour_sql())):
        assert r["sql"] == calculer_note(r["composantes"], autres_poids)


# --- point WGS84 précalculé (lot 9) -----------------------------------------------------------

POINT_RECALCULE = """SELECT count(*) FROM parcelle WHERE lon IS NULL OR lat IS NULL
  OR lon <> round(ST_X(ST_Transform(ST_PointOnSurface(geom), 4326))::numeric, 6)::float8
  OR lat <> round(ST_Y(ST_Transform(ST_PointOnSurface(geom), 4326))::numeric, 6)::float8"""


def test_point_wgs84_calcule_a_la_publication_puis_rempli_par_la_migration(importee, url_test):
    """Le point servi par la carte, la recherche et la fiche est celui de ST_PointOnSurface, au micro-degré :
    écrit par la publication, et rempli par la migration 0004 pour une base déjà importée."""
    from alembic import command
    from alembic.config import Config

    from db import DOSSIER_BACKEND, migrer

    e = importee
    assert un(e, "SELECT count(*) FROM parcelle") == 8
    assert un(e, POINT_RECALCULE) == 0
    cfg = Config(str(DOSSIER_BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(DOSSIER_BACKEND / "alembic"))
    cfg.attributes["url"] = url_test
    command.downgrade(cfg, "0003")  # base importée AVANT le lot 9 : pas de colonnes lon / lat
    assert un(e, "SELECT count(*) FROM information_schema.columns WHERE table_name = 'parcelle' "
                 "AND column_name IN ('lon', 'lat')") == 0
    migrer(url_test)
    assert un(e, POINT_RECALCULE) == 0
    assert un(e, "SELECT count(*) FROM parcelle WHERE lon BETWEEN -180 AND 180 AND lat BETWEEN -90 AND 90") == 8


def test_cle_de_tri_des_notes_lisible_dans_l_index_seul(importee):
    """Note et surface utile (clé de tri de toute recherche) dans l'index ix_parcelle_note_tri (migration 0005) :
    la surface est la colonne générée depuis les composantes, jamais en désaccord avec elles."""
    e = importee
    assert un(e, "SELECT count(*) FROM parcelle_note WHERE surface_utile_m2 IS NOT NULL") > 0
    assert un(e, "SELECT count(*) FROM parcelle_note WHERE surface_utile_m2 IS DISTINCT FROM "
                 "(composantes->'surface_utile'->>'valeur')::float8") == 0
    definition = un(e, "SELECT indexdef FROM pg_indexes WHERE indexname = 'ix_parcelle_note_tri'")
    assert "(parcelle_id, poids_version) INCLUDE (note, surface_utile_m2)" in definition

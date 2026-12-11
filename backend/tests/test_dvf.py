"""DVF : agrégation des lignes en mutations et qualité du lien (fonction pure, aucune base)."""

from __future__ import annotations

import math

import pandas as pd

from ingestion.sources.dvf import agreger


def ligne(mut, parcelle, valeur, disposition="000001", nature="Vente", type_local=None, surface_bati=None,
          culture="S", surface_terrain=None, commune="99001", lot=None):
    return {"id_mutation": mut, "date_mutation": "2024-03-01", "numero_disposition": disposition,
            "nature_mutation": nature, "valeur_fonciere": valeur, "code_commune": commune, "id_parcelle": parcelle,
            "lot1_numero": lot, "code_type_local": None if type_local is None else {"Maison": "1"}.get(type_local, "4"),
            "type_local": type_local, "surface_reelle_bati": surface_bati, "code_nature_culture": culture,
            "code_nature_culture_speciale": None, "surface_terrain": surface_terrain,
            "longitude": 0.68, "latitude": 47.39}


def test_mutation_multi_parcelles_prix_jamais_duplique():
    # 2 parcelles, 2 cultures chacune : 4 lignes portant toutes la même valeur foncière.
    lignes = pd.DataFrame([
        ligne("M1", "99001000AA0001", 100000, culture="S", surface_terrain=300),
        ligne("M1", "99001000AA0001", 100000, culture="J", surface_terrain=200),
        ligne("M1", "99001000AA0002", 100000, culture="S", surface_terrain=499),
        ligne("M1", "99001000AA0002", 100000, culture="T", surface_terrain=1),
    ])
    mutations, liens = agreger(lignes, "99001")
    assert len(mutations) == 1
    m = mutations.iloc[0]
    assert m["valeur_fonciere"] == 100000  # pas 400 000
    assert m["nb_parcelles"] == 2 and m["nb_lignes"] == 4
    assert m["surface_terrain_m2"] == 1000
    assert m["qualite"] == "multi_parcelles"
    assert math.isnan(m["prix_m2_terrain"])  # prix global : pas de prix au m² attribuable
    assert sorted(liens["parcelle_id"]) == ["99001000AA0001", "99001000AA0002"]
    assert set(liens["qualite_lien"]) == {"multi_parcelles"}
    assert "valeur_fonciere" not in liens.columns  # le prix ne descend jamais au lien
    assert dict(zip(liens["parcelle_id"], liens["surface_terrain_m2"])) == {
        "99001000AA0001": 500, "99001000AA0002": 500}
    # Agrégat par parcelle liée : sommer les valeurs des mutations DISTINCTES ne compte M1 qu'une fois.
    jointure = liens.merge(mutations, left_on="mutation_id", right_on="id")
    assert jointure.drop_duplicates("mutation_id")["valeur_fonciere"].sum() == 100000


def test_mono_parcelle_terrain_nu_fiable_avec_prix_m2():
    mutations, liens = agreger(pd.DataFrame([ligne("M2", "99001000AA0003", 250000, nature="Vente terrain à bâtir",
                                                   surface_terrain=1000)]), "99001")
    m = mutations.iloc[0]
    assert m["qualite"] == "fiable" and m["terrain_nu"]
    assert m["prix_m2_terrain"] == 250.0
    assert list(liens["qualite_lien"]) == ["fiable"]


def test_vente_avec_bati_pas_de_prix_terrain():
    lignes = pd.DataFrame([
        ligne("M3", "99001000AA0004", 300000, type_local="Maison", surface_bati=120, surface_terrain=600),
        ligne("M3", "99001000AA0004", 300000, type_local="Dépendance", surface_bati=None, surface_terrain=600, lot="2"),
    ])
    mutations, _ = agreger(lignes, "99001")
    m = mutations.iloc[0]
    assert m["qualite"] == "avec_bati" and m["nb_locaux"] == 2
    assert m["surface_terrain_m2"] == 600  # la même culture répétée par local n'est comptée qu'une fois
    assert math.isnan(m["prix_m2_terrain"])


def test_dispositions_distinctes_additionnees():
    lignes = pd.DataFrame([
        ligne("M4", "99001000AA0005", 50000, disposition="000001", surface_terrain=400),
        ligne("M4", "99001000AA0006", 70000, disposition="000002", surface_terrain=600),
    ])
    mutations, _ = agreger(lignes, "99001")
    assert mutations.iloc[0]["valeur_fonciere"] == 120000


def test_surface_inconnue_et_rattachement_commune():
    lignes = pd.DataFrame([
        ligne("M5", "99001000AA0007", 10000, surface_terrain=None),
        ligne("M6", "99002000AA0001", 10000, surface_terrain=100, commune="99002"),
    ])
    mutations, liens = agreger(lignes, "99001")
    assert list(mutations["id"]) == ["M5"]  # M6 appartient à une autre commune
    assert mutations.iloc[0]["qualite"] == "surface_inconnue"
    assert list(liens["mutation_id"]) == ["M5"]


def test_mutation_sans_position_sans_point_fabrique():
    from ingestion.sources.dvf import construire_lots

    sans = {**ligne("M7", "99001000AA0008", 5000, surface_terrain=50), "longitude": None, "latitude": None}
    lots = construire_lots(pd.DataFrame([sans]), "99001", [], "test://", None, {})
    mutation = lots[0]
    assert mutation.donnees.geometry.iloc[0] is None
    assert mutation.compteurs["sans_position"] == 1


def test_position_sur_les_parcelles_de_la_commune_de_rattachement():
    # Régression (Tours, 2024-459065) : 4 parcelles sur deux communes -> point moyen hors des deux.
    a = {**ligne("M8", "99001000AA0001", 1000, surface_terrain=10), "longitude": 0.70, "latitude": 47.40}
    b = {**ligne("M8", "99001000AA0002", 1000, surface_terrain=10), "longitude": 0.70, "latitude": 47.40}
    c = {**ligne("M8", "99003000AA0001", 1000, surface_terrain=10, commune="99003"),
         "longitude": 0.50, "latitude": 47.30}
    mutations, _ = agreger(pd.DataFrame([a, b, c]), "99001")
    assert mutations.iloc[0]["longitude"] == 0.70 and mutations.iloc[0]["latitude"] == 47.40

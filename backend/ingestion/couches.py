"""Catalogue des couches importées : colonnes de transit, table cible, clé de doublon.

Une couche = un lot homogène extrait d'une source pour une commune. Chaque couche produit une
ligne ``source_version`` (provenance, empreinte, licence, état) et, si elle a une table cible,
des lignes publiées dans cette table.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Couche:
    nom: str
    source: str
    table: str | None  # None : couche d'information sans objets (ex. liste AZI)
    colonnes: dict[str, str] = field(default_factory=dict)  # nom -> type SQL
    geom: str | None = None  # MULTIPOLYGON, GEOMETRY, POINT ou None
    geom_obligatoire: bool = True
    cle: tuple[str, ...] = ()  # doublons ; ("_geom",) = géométrie identique
    obligatoires: tuple[str, ...] = ()
    non_vide: bool = False  # une couche vide = format changé ou source muette -> échec


C = Couche

COUCHES: dict[str, Couche] = {
    c.nom: c
    for c in [
        C("commune", "decoupage_administratif", "commune",
          {"code_insee": "text", "nom": "text", "code_epci": "text", "code_departement": "text",
           "population": "integer"},
          "MULTIPOLYGON", cle=("code_insee",), obligatoires=("code_insee", "nom"), non_vide=True),
        C("parcelle", "cadastre_etalab", "parcelle",
          {"id": "text", "code_insee": "text", "prefixe": "text", "section": "text", "numero": "text",
           "contenance_m2": "integer"},
          "MULTIPOLYGON", cle=("id",), obligatoires=("id", "code_insee"), non_vide=True),
        C("batiment_cadastre", "cadastre_etalab", "batiment",
          {"id_source": "text", "code_insee": "text", "origine": "text", "nature": "text",
           "construction_legere": "boolean", "date_source": "text"},
          "MULTIPOLYGON", cle=("_geom",), obligatoires=("code_insee", "origine"), non_vide=True),
        C("batiment_bdtopo", "ign_bdtopo", "batiment",
          {"id_source": "text", "code_insee": "text", "origine": "text", "nature": "text",
           "construction_legere": "boolean", "date_source": "text"},
          "MULTIPOLYGON", cle=("id_source",), obligatoires=("id_source", "code_insee", "origine"),
          non_vide=True),
        C("document_urbanisme", "gpu", "document_urbanisme",
          {"id": "text", "partition": "text", "type_document": "text", "idurba": "text", "statut": "text",
           "date_version": "timestamptz", "grid_nom": "text", "grid_titre": "text", "url": "text",
           "code_insee": "text"},
          "MULTIPOLYGON", geom_obligatoire=False, cle=("id",), obligatoires=("id",)),
        C("zone_urba", "gpu", "zone_urba",
          {"id_source": "text", "code_insee": "text", "document_id": "text", "partition": "text",
           "libelle": "text", "libelong": "text", "typezone": "text", "famille": "text",
           "reglement": "text", "url_reglement": "text", "date_validation": "text"},
          "MULTIPOLYGON", cle=("id_source",), obligatoires=("code_insee", "famille")),
        C("prescription", "gpu", "prescription",
          {"id_source": "text", "code_insee": "text", "document_id": "text", "partition": "text",
           "nature_geom": "text", "typepsc": "text", "stypepsc": "text", "libelle": "text", "txt": "text",
           "fichier": "text", "date_validation": "text"},
          "GEOMETRY", cle=("nature_geom", "id_source"), obligatoires=("code_insee", "nature_geom")),
        C("servitude", "gpu_sup", "servitude",
          {"id_source": "text", "code_insee": "text", "categorie": "text", "partition": "text",
           "nature_geom": "text", "idass": "text", "nomass": "text", "typeass": "text", "fichier": "text",
           "date_source": "text"},
          "GEOMETRY", cle=("nature_geom", "id_source"), obligatoires=("code_insee", "categorie")),
        C("zone_inondable_tri", "georisques", "zone_risque",
          {"id_source": "text", "code_insee": "text", "categorie": "text", "type_zone": "text",
           "niveau": "text", "libelle": "text", "code_source": "text", "date_source": "text"},
          "MULTIPOLYGON", cle=("niveau", "id_source"), obligatoires=("code_insee", "type_zone", "niveau")),
        C("zone_inondable_ppri", "georisques", "zone_risque",
          {"id_source": "text", "code_insee": "text", "categorie": "text", "type_zone": "text",
           "niveau": "text", "libelle": "text", "code_source": "text", "date_source": "text"},
          "MULTIPOLYGON", cle=("id_source", "_geom"), obligatoires=("code_insee", "type_zone", "niveau")),
        C("azi", "georisques", None),
        C("mutation", "dvf_geolocalise", "mutation",
          {"id": "text", "code_insee": "text", "date_mutation": "date", "nature_mutation": "text",
           "valeur_fonciere": "numeric", "nb_parcelles": "integer", "nb_lignes": "integer",
           "nb_locaux": "integer", "types_locaux": "text[]", "surface_terrain_m2": "double precision",
           "surface_bati_m2": "double precision", "terrain_nu": "boolean", "prix_m2_terrain": "numeric"},
          "POINT", geom_obligatoire=False, cle=("id",),
          obligatoires=("id", "code_insee", "date_mutation", "nature_mutation"), non_vide=True),
        C("mutation_parcelle", "dvf_geolocalise", "mutation_parcelle",
          {"mutation_id": "text", "parcelle_id": "text", "surface_terrain_m2": "double precision",
           "qualite_lien": "text"},
          None, cle=("mutation_id", "parcelle_id"), obligatoires=("mutation_id", "parcelle_id", "qualite_lien")),
    ]
}

# Ordre de publication (clés étrangères) et couches qui alimentent chaque critère de la note.
ORDRE_PUBLICATION = [
    "commune", "parcelle", "batiment_cadastre", "batiment_bdtopo", "document_urbanisme", "zone_urba",
    "prescription", "servitude", "zone_inondable_tri", "zone_inondable_ppri", "azi", "mutation",
    "mutation_parcelle",
]

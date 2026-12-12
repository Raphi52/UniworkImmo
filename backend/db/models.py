"""Modèle de données Uniwork Immo (dossier de transmission v1.0, page 6).

Règles :
- géométries stockées en Lambert-93 (EPSG:2154), surfaces en m² calculées dans ce système ;
- surface fiscale (``contenance_m2``, cadastre) et surface géométrique (``surface_geom_m2``) distinctes ;
- chaque objet importé porte la version de source qui l'a produit (``source_version_id``) et la
  commune de son périmètre d'import (``code_insee``) ;
- les croisements (``parcelle_*``) portent le job qui les a calculés (``import_job_id``).

La migration ``alembic/versions/0001_schema_initial.py`` crée exactement ces tables ;
``tests/test_schema.py`` vérifie l'accord colonne par colonne.
"""

from __future__ import annotations

from datetime import date, datetime

from geoalchemy2 import Geometry
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

SRID = 2154


def geom(type_: str) -> Geometry:
    # Index GiST déclarés explicitement (Index(..., postgresql_using="gist")) : pas d'index implicite.
    return Geometry(type_, srid=SRID, spatial_index=False)


class Base(DeclarativeBase):
    pass


class ImportJob(Base):
    __tablename__ = "import_job"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    commande: Mapped[str] = mapped_column(Text)
    communes: Mapped[list[str]] = mapped_column(ARRAY(Text))
    debut: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    etat: Mapped[str] = mapped_column(Text, server_default="en_cours")
    journal: Mapped[list] = mapped_column(JSONB, server_default="[]")
    erreurs: Mapped[list] = mapped_column(JSONB, server_default="[]")
    compteurs: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    __table_args__ = (
        CheckConstraint("etat IN ('en_cours','reussi','partiel','echec')", name="ck_import_job_etat"),
    )


class SourceVersion(Base):
    __tablename__ = "source_version"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source: Mapped[str] = mapped_column(Text)
    couche: Mapped[str] = mapped_column(Text)
    perimetre: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    licence: Mapped[str | None] = mapped_column(Text)
    attribution: Mapped[str | None] = mapped_column(Text)
    fichier_brut: Mapped[str | None] = mapped_column(Text)
    empreinte_sha256: Mapped[str | None] = mapped_column(Text)
    octets: Mapped[int | None] = mapped_column(BigInteger)
    millesime: Mapped[str | None] = mapped_column(Text)
    telecharge_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    publie_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    etat: Mapped[str] = mapped_column(Text, server_default="en_cours")
    crs_source: Mapped[str | None] = mapped_column(Text)
    compteurs: Mapped[dict] = mapped_column(JSONB, server_default="{}")
    erreurs: Mapped[list] = mapped_column(JSONB, server_default="[]")
    import_job_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("import_job.id"))
    __table_args__ = (
        CheckConstraint(
            "etat IN ('en_cours','validee','publiee','remplacee','echec','indisponible')",
            name="ck_source_version_etat",
        ),
        Index("ix_source_version_cle", "source", "couche", "perimetre", "etat"),
    )


class Commune(Base):
    __tablename__ = "commune"
    code_insee: Mapped[str] = mapped_column(Text, primary_key=True)
    nom: Mapped[str] = mapped_column(Text)
    code_epci: Mapped[str | None] = mapped_column(Text)
    code_departement: Mapped[str | None] = mapped_column(Text)
    population: Mapped[int | None] = mapped_column(Integer)
    geom = mapped_column(geom("MULTIPOLYGON"), nullable=False)
    source_version_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("source_version.id"))
    __table_args__ = (
        CheckConstraint("code_insee ~ '^[0-9][0-9AB][0-9]{3}$'", name="ck_commune_code_insee"),
        Index("ix_commune_geom", "geom", postgresql_using="gist"),
        Index("ix_commune_epci", "code_epci"),
    )


class Parcelle(Base):
    __tablename__ = "parcelle"
    id: Mapped[str] = mapped_column(Text, primary_key=True)  # identifiant cadastral (14 caractères)
    code_insee: Mapped[str] = mapped_column(Text, ForeignKey("commune.code_insee"))
    prefixe: Mapped[str | None] = mapped_column(Text)
    section: Mapped[str | None] = mapped_column(Text)
    numero: Mapped[str | None] = mapped_column(Text)
    contenance_m2: Mapped[int | None] = mapped_column(Integer)  # surface cadastrale (fiscale)
    surface_geom_m2: Mapped[float | None] = mapped_column(Double)  # surface calculée en Lambert-93
    compacite: Mapped[float | None] = mapped_column(Double)  # 4πA/P², 1 = disque
    geom_reparee: Mapped[bool] = mapped_column(Boolean, server_default="false")
    geom = mapped_column(geom("MULTIPOLYGON"), nullable=False)
    # Point WGS84 dans la parcelle (ST_PointOnSurface, au micro-degré), calculé à la publication (migration
    # 0004) : servi tel quel par la carte, la recherche, la fiche et le suivi au lieu d'être recalculé.
    lon: Mapped[float | None] = mapped_column(Double)
    lat: Mapped[float | None] = mapped_column(Double)
    source_version_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("source_version.id"))
    __table_args__ = (
        Index("ix_parcelle_geom", "geom", postgresql_using="gist"),
        Index("ix_parcelle_commune", "code_insee"),
        Index("ix_parcelle_contenance", "contenance_m2"),
        Index("ix_parcelle_section", "code_insee", "section"),
        Index("ix_parcelle_version", "source_version_id"),
    )


class DocumentUrbanisme(Base):
    __tablename__ = "document_urbanisme"
    id: Mapped[str] = mapped_column(Text, primary_key=True)  # gpu_doc_id
    partition: Mapped[str | None] = mapped_column(Text)
    type_document: Mapped[str | None] = mapped_column(Text)  # PLU, PLUi, PSMV, CC...
    idurba: Mapped[str | None] = mapped_column(Text)
    statut: Mapped[str | None] = mapped_column(Text)
    date_version: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    grid_nom: Mapped[str | None] = mapped_column(Text)
    grid_titre: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(Text)
    code_insee: Mapped[str | None] = mapped_column(Text)
    geom = mapped_column(geom("MULTIPOLYGON"))
    source_version_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("source_version.id"))
    __table_args__ = (
        Index("ix_document_urbanisme_geom", "geom", postgresql_using="gist"),
        Index("ix_document_urbanisme_partition", "partition"),
    )


class ZoneUrba(Base):
    __tablename__ = "zone_urba"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    id_source: Mapped[str | None] = mapped_column(Text)
    code_insee: Mapped[str] = mapped_column(Text)
    document_id: Mapped[str | None] = mapped_column(Text)
    partition: Mapped[str | None] = mapped_column(Text)
    libelle: Mapped[str | None] = mapped_column(Text)
    libelong: Mapped[str | None] = mapped_column(Text)
    typezone: Mapped[str | None] = mapped_column(Text)  # valeur GPU : U, AUc, AUs, A, N...
    famille: Mapped[str] = mapped_column(Text)  # U, AU, A, N ou inconnu (normalisée)
    reglement: Mapped[str | None] = mapped_column(Text)  # nom du fichier de règlement
    url_reglement: Mapped[str | None] = mapped_column(Text)
    date_validation: Mapped[str | None] = mapped_column(Text)
    geom = mapped_column(geom("MULTIPOLYGON"), nullable=False)
    source_version_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("source_version.id"))
    __table_args__ = (
        CheckConstraint("famille IN ('U','AU','A','N','inconnu')", name="ck_zone_urba_famille"),
        Index("ix_zone_urba_geom", "geom", postgresql_using="gist"),
        Index("ix_zone_urba_commune", "code_insee", "famille"),
        Index("ix_zone_urba_version", "source_version_id"),
    )


class Prescription(Base):
    __tablename__ = "prescription"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    id_source: Mapped[str | None] = mapped_column(Text)
    code_insee: Mapped[str] = mapped_column(Text)
    document_id: Mapped[str | None] = mapped_column(Text)
    partition: Mapped[str | None] = mapped_column(Text)
    nature_geom: Mapped[str] = mapped_column(Text)  # surf, lin, pct
    typepsc: Mapped[str | None] = mapped_column(Text)
    stypepsc: Mapped[str | None] = mapped_column(Text)
    libelle: Mapped[str | None] = mapped_column(Text)
    txt: Mapped[str | None] = mapped_column(Text)
    fichier: Mapped[str | None] = mapped_column(Text)
    date_validation: Mapped[str | None] = mapped_column(Text)
    geom = mapped_column(geom("GEOMETRY"), nullable=False)
    source_version_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("source_version.id"))
    __table_args__ = (
        Index("ix_prescription_geom", "geom", postgresql_using="gist"),
        Index("ix_prescription_commune", "code_insee", "typepsc"),
        Index("ix_prescription_version", "source_version_id"),
    )


class Servitude(Base):
    __tablename__ = "servitude"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    id_source: Mapped[str | None] = mapped_column(Text)
    code_insee: Mapped[str] = mapped_column(Text)
    categorie: Mapped[str] = mapped_column(Text)  # code SUP : AC1, PM1, I4...
    partition: Mapped[str | None] = mapped_column(Text)
    nature_geom: Mapped[str] = mapped_column(Text)  # surf, lin, pct
    idass: Mapped[str | None] = mapped_column(Text)
    nomass: Mapped[str | None] = mapped_column(Text)
    typeass: Mapped[str | None] = mapped_column(Text)
    fichier: Mapped[str | None] = mapped_column(Text)
    date_source: Mapped[str | None] = mapped_column(Text)
    geom = mapped_column(geom("GEOMETRY"), nullable=False)
    source_version_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("source_version.id"))
    __table_args__ = (
        Index("ix_servitude_geom", "geom", postgresql_using="gist"),
        Index("ix_servitude_commune", "code_insee", "categorie"),
        Index("ix_servitude_version", "source_version_id"),
    )


class ZoneRisque(Base):
    __tablename__ = "zone_risque"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    id_source: Mapped[str | None] = mapped_column(Text)
    code_insee: Mapped[str] = mapped_column(Text)
    categorie: Mapped[str] = mapped_column(Text)  # inondation
    type_zone: Mapped[str] = mapped_column(Text)  # tri_alea, ppri_perimetre, azi
    niveau: Mapped[str] = mapped_column(Text)  # fort, moyen, faible, perimetre
    libelle: Mapped[str | None] = mapped_column(Text)
    code_source: Mapped[str | None] = mapped_column(Text)  # id TRI, id GASPAR
    date_source: Mapped[str | None] = mapped_column(Text)
    geom = mapped_column(geom("MULTIPOLYGON"), nullable=False)
    source_version_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("source_version.id"))
    __table_args__ = (
        Index("ix_zone_risque_geom", "geom", postgresql_using="gist"),
        Index("ix_zone_risque_commune", "code_insee", "categorie", "niveau"),
        Index("ix_zone_risque_version", "source_version_id"),
    )


class Batiment(Base):
    __tablename__ = "batiment"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    id_source: Mapped[str | None] = mapped_column(Text)
    code_insee: Mapped[str] = mapped_column(Text)
    origine: Mapped[str] = mapped_column(Text)  # cadastre, bdtopo
    nature: Mapped[str | None] = mapped_column(Text)
    construction_legere: Mapped[bool | None] = mapped_column(Boolean)
    date_source: Mapped[str | None] = mapped_column(Text)
    geom = mapped_column(geom("MULTIPOLYGON"), nullable=False)
    source_version_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("source_version.id"))
    __table_args__ = (
        Index("ix_batiment_geom", "geom", postgresql_using="gist"),
        Index("ix_batiment_commune", "code_insee", "origine"),
        Index("ix_batiment_version", "source_version_id"),
    )


class ParcelleZone(Base):
    __tablename__ = "parcelle_zone"
    parcelle_id: Mapped[str] = mapped_column(Text, ForeignKey("parcelle.id", ondelete="CASCADE"), primary_key=True)
    zone_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("zone_urba.id", ondelete="CASCADE"), primary_key=True)
    famille: Mapped[str] = mapped_column(Text)
    intersection_m2: Mapped[float] = mapped_column(Double)
    part_pct: Mapped[float] = mapped_column(Double)
    etat: Mapped[str] = mapped_column(Text)  # recouvrement | contact (sous le seuil de bruit)
    import_job_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("import_job.id"))
    __table_args__ = (
        CheckConstraint("etat IN ('recouvrement','contact')", name="ck_parcelle_zone_etat"),
        Index("ix_parcelle_zone_zone", "zone_id"),
        Index("ix_parcelle_zone_famille", "famille", "etat"),
    )


class ParcelleContrainte(Base):
    __tablename__ = "parcelle_contrainte"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    parcelle_id: Mapped[str] = mapped_column(Text, ForeignKey("parcelle.id", ondelete="CASCADE"))
    type_objet: Mapped[str] = mapped_column(Text)  # zone_risque, servitude, prescription
    objet_id: Mapped[int] = mapped_column(BigInteger)
    categorie: Mapped[str] = mapped_column(Text)
    niveau: Mapped[str | None] = mapped_column(Text)
    intersection_m2: Mapped[float | None] = mapped_column(Double)
    part_pct: Mapped[float | None] = mapped_column(Double)
    longueur_m: Mapped[float | None] = mapped_column(Double)
    etat: Mapped[str] = mapped_column(Text)  # recouvrement | contact | traverse | ponctuel
    import_job_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("import_job.id"))
    __table_args__ = (
        CheckConstraint(
            "type_objet IN ('zone_risque','servitude','prescription')", name="ck_parcelle_contrainte_type"
        ),
        CheckConstraint(
            "etat IN ('recouvrement','contact','traverse','ponctuel')", name="ck_parcelle_contrainte_etat"
        ),
        UniqueConstraint("parcelle_id", "type_objet", "objet_id", name="uq_parcelle_contrainte"),
        Index("ix_parcelle_contrainte_categorie", "type_objet", "categorie", "etat"),
    )


class ParcelleBatiment(Base):
    __tablename__ = "parcelle_batiment"
    parcelle_id: Mapped[str] = mapped_column(Text, ForeignKey("parcelle.id", ondelete="CASCADE"), primary_key=True)
    batiment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("batiment.id", ondelete="CASCADE"), primary_key=True
    )
    origine: Mapped[str] = mapped_column(Text)
    intersection_m2: Mapped[float] = mapped_column(Double)
    part_pct: Mapped[float] = mapped_column(Double)
    etat: Mapped[str] = mapped_column(Text)
    import_job_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("import_job.id"))
    __table_args__ = (
        CheckConstraint("etat IN ('recouvrement','contact')", name="ck_parcelle_batiment_etat"),
        Index("ix_parcelle_batiment_batiment", "batiment_id"),
    )


class Mutation(Base):
    __tablename__ = "mutation"
    id: Mapped[str] = mapped_column(Text, primary_key=True)  # id_mutation DVF géolocalisé
    code_insee: Mapped[str] = mapped_column(Text)
    date_mutation: Mapped[date] = mapped_column(Date)
    nature_mutation: Mapped[str] = mapped_column(Text)
    valeur_fonciere: Mapped[float | None] = mapped_column(Numeric(14, 2))  # prix global, compté une fois
    nb_parcelles: Mapped[int] = mapped_column(Integer)
    nb_lignes: Mapped[int] = mapped_column(Integer)
    nb_locaux: Mapped[int] = mapped_column(Integer)
    types_locaux: Mapped[list[str]] = mapped_column(ARRAY(Text))
    surface_terrain_m2: Mapped[float | None] = mapped_column(Double)
    surface_bati_m2: Mapped[float | None] = mapped_column(Double)
    terrain_nu: Mapped[bool] = mapped_column(Boolean)
    prix_m2_terrain: Mapped[float | None] = mapped_column(Numeric(12, 2))  # seulement si lien fiable
    geom = mapped_column(geom("POINT"))
    source_version_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("source_version.id"))
    __table_args__ = (
        Index("ix_mutation_geom", "geom", postgresql_using="gist"),
        Index("ix_mutation_commune_date", "code_insee", "date_mutation"),
        Index("ix_mutation_version", "source_version_id"),
    )


class MutationParcelle(Base):
    __tablename__ = "mutation_parcelle"
    mutation_id: Mapped[str] = mapped_column(Text, ForeignKey("mutation.id", ondelete="CASCADE"), primary_key=True)
    # Pas de clé étrangère : une parcelle vendue peut avoir disparu du cadastre (division, fusion).
    parcelle_id: Mapped[str] = mapped_column(Text, primary_key=True)
    surface_terrain_m2: Mapped[float | None] = mapped_column(Double)
    # Qualité du lien prix -> parcelle : seul « fiable » autorise un prix au m² (mono-parcelle,
    # terrain nu, surface connue). Le prix reste dans mutation, jamais recopié par parcelle.
    qualite_lien: Mapped[str] = mapped_column(Text)
    parcelle_connue: Mapped[bool] = mapped_column(Boolean)  # présente au cadastre publié
    __table_args__ = (
        CheckConstraint(
            "qualite_lien IN ('fiable','multi_parcelles','avec_bati','surface_inconnue')",
            name="ck_mutation_parcelle_qualite",
        ),
        Index("ix_mutation_parcelle_parcelle", "parcelle_id"),
    )


class ParcelleNote(Base):
    __tablename__ = "parcelle_note"
    parcelle_id: Mapped[str] = mapped_column(Text, ForeignKey("parcelle.id", ondelete="CASCADE"), primary_key=True)
    poids_version: Mapped[str] = mapped_column(Text, primary_key=True)
    note: Mapped[float] = mapped_column(Numeric(5, 1))
    composantes: Mapped[dict] = mapped_column(JSONB)
    detail: Mapped[list] = mapped_column(JSONB)
    # Surface en zone U ou AU (clé de tri après la note), tirée des composantes par PostgreSQL (migration 0005).
    surface_utile_m2: Mapped[float | None] = mapped_column(
        Double, Computed("((composantes -> 'surface_utile'::text) ->> 'valeur'::text)::double precision",
                         persisted=True))
    calcule_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    import_job_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("import_job.id"))
    __table_args__ = (
        CheckConstraint("note >= 0 AND note <= 100", name="ck_parcelle_note_bornes"),
        Index("ix_parcelle_note_classement", "poids_version", "note"),
        # Clé de tri lue dans l'index seul pour toute la recherche (migration 0005).
        Index("ix_parcelle_note_tri", "parcelle_id", "poids_version", postgresql_include=["note", "surface_utile_m2"]),
    )


TABLES_METIER = [t.__tablename__ for t in Base.__subclasses__()]

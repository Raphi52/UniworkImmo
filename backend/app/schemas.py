"""Contrats d'entrée et de sortie de l'API (Pydantic v2) — ce sont eux que publie l'OpenAPI.

Toutes les entrées sont fermées (``extra="forbid"``) : un champ inconnu ou mal orthographié
est refusé (422) au lieu d'être ignoré en silence. Listes et chaînes sont bornées.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Insee = Annotated[str, StringConstraints(pattern=r"^[0-9][0-9AB][0-9]{3}$")]
IdParcelle = Annotated[str, StringConstraints(pattern=r"^[0-9]{2}[0-9AB][0-9]{2}[0-9]{3}[0-9A-Z]{2}[0-9]{4}$")]
Code = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_]{1,40}$")]
SousZone = Annotated[str, StringConstraints(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_.+\-/ ]+$")]
Etat3 = Literal["present", "absent", "inconnu"]
StatutSuivi = Literal["a_voir", "visitee", "ecartee"]

MAX_SELECTION = 5_000


class Entree(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Erreur(BaseModel):
    detail: str | list = Field(description="Message d'erreur (liste d'erreurs de validation pour un 422)")


# --- authentification ----------------------------------------------------------------------------

class Identifiants(Entree):
    identifiant: str = Field(min_length=1, max_length=64, examples=["marchand"])
    mot_de_passe: str = Field(min_length=1, max_length=256)


class Moi(BaseModel):
    identifiant: str
    role: Literal["admin", "utilisateur"]


# --- communes ------------------------------------------------------------------------------------

class CommuneSortie(BaseModel):
    code_insee: str
    nom: str
    code_epci: str | None
    code_departement: str | None
    population: int | None
    parcelles: int = Field(description="Parcelles publiées pour la commune (0 = pas encore importée)")
    emprise: list[float] | None = Field(description="[ouest, sud, est, nord] en WGS84 (EPSG:4326)")


class EpciSortie(BaseModel):
    code_epci: str
    communes: int


# --- recherche -----------------------------------------------------------------------------------

class FiltreSurface(Entree):
    """Surface CADASTRALE (contenance fiscale, m²), bornes INCLUSES."""

    min_m2: int | None = Field(None, ge=0, le=100_000_000, examples=[500])
    max_m2: int | None = Field(None, ge=0, le=100_000_000, examples=[5000])

    @model_validator(mode="after")
    def _bornes(self):
        if self.min_m2 is None and self.max_m2 is None:
            raise ValueError("donner min_m2, max_m2 ou les deux")
        if self.min_m2 is not None and self.max_m2 is not None and self.min_m2 > self.max_m2:
            raise ValueError("min_m2 doit être inférieur ou égal à max_m2")
        return self


class FiltreZonage(Entree):
    """Zones acceptées = familles ∪ sous-zones (libellé exact du PLU, ex. « UCa », « 1AU »).

    ``intersection`` : au moins un recouvrement avec une zone acceptée (un simple contact sous
    le seuil de bruit ne compte pas). ``couverture`` : la somme des parts de la parcelle en
    zones acceptées atteint ``couverture_min_pct``, avec la tolérance technique documentée
    (``tolerance_couverture_pct`` de la réponse : 0,5 point, le seuil de bruit de l'ingestion).
    """

    familles: list[Literal["U", "AU", "A", "N"]] = Field(default_factory=list, max_length=4)
    sous_zones: list[SousZone] = Field(default_factory=list, max_length=50)
    mode: Literal["intersection", "couverture"] = "intersection"
    couverture_min_pct: float = Field(100.0, gt=0, le=100)

    @model_validator(mode="after")
    def _au_moins_une(self):
        if not self.familles and not self.sous_zones:
            raise ValueError("donner au moins une famille (U, AU, A, N) ou une sous-zone")
        return self


class FiltreContrainte(Entree):
    """Risque, servitude ou prescription, par catégorie.

    ``seuil`` : ``recouvrement`` ne retient que les intersections significatives (recouvrement
    au-delà du seuil de bruit, ligne qui traverse, point dans la parcelle) ; ``contact`` retient
    aussi les simples contacts de bord.
    """

    type: Literal["zone_risque", "servitude", "prescription"] = Field(examples=["zone_risque"])
    categorie: Code = Field(examples=["inondation"], description="inondation ; code SUP (AC1, PM1…) ; "
                            "prescription_<typepsc> (prescription_07…)")
    niveaux: list[Code] | None = Field(None, max_length=20, description="Niveaux retenus (ex. frequent, moyen, "
                                       "extreme, perimetre) ; absent = tous")
    presence: Literal["exclure", "exiger"] = "exclure"
    seuil: Literal["contact", "recouvrement"] = "recouvrement"


class Emprise(Entree):
    """Rectangle WGS84 (EPSG:4326)."""

    ouest: float = Field(ge=-180, le=180)
    sud: float = Field(ge=-90, le=90)
    est: float = Field(ge=-180, le=180)
    nord: float = Field(ge=-90, le=90)

    @model_validator(mode="after")
    def _ordre(self):
        if self.ouest >= self.est or self.sud >= self.nord:
            raise ValueError("emprise vide : il faut ouest < est et sud < nord")
        return self


class Poids(Entree):
    """Poids personnalisés : cinq pondérations qui font 100, et la pénalité d'un critère INCONNU."""

    surface_utile: float = Field(ge=0, le=100)
    absence_bati: float = Field(ge=0, le=100)
    risques: float = Field(ge=0, le=100)
    forme: float = Field(ge=0, le=100)
    marche: float = Field(ge=0, le=100)
    penalite_inconnu: float = Field(8, ge=0, le=100)

    @model_validator(mode="after")
    def _somme(self):
        somme = self.surface_utile + self.absence_bati + self.risques + self.forme + self.marche
        if abs(somme - 100) > 1e-6:
            raise ValueError(f"les cinq pondérations doivent faire 100 (somme {somme:g})")
        return self


class Filtres(Entree):
    communes: list[Insee] = Field(default_factory=list, max_length=100,
                                  description="Codes INSEE ; vide = toutes les communes importées")
    references: list[IdParcelle] = Field(default_factory=list, max_length=1_000,
                                         description="Identifiants cadastraux exacts (14 caractères)")
    surface: FiltreSurface | None = None
    zonage: FiltreZonage | None = None
    bati: Literal["sans", "avec"] | None = Field(None, description="sans = aucun bâtiment identifié")
    contraintes: list[FiltreContrainte] = Field(default_factory=list, max_length=20)
    ventes: Literal["avec", "sans"] | None = Field(None, description="Ventes DVF portant sur la parcelle")
    mode: Literal["strict", "exploration"] = Field(
        "strict", description="strict : une donnée INCONNUE pour un filtre actif exclut la parcelle ; "
                              "exploration : elle est gardée, avec un avertissement")
    emprise: Emprise | None = None
    poids: Poids | None = Field(None, description="Absent = jeu de poids par défaut (defaut-v1)")
    suivi: list[Literal["a_voir", "visitee", "ecartee", "aucun"]] = Field(
        default_factory=list, max_length=4,
        description="Statuts de suivi de l'utilisateur connecté à retenir (aucun = parcelle non suivie) ; "
                    "vide = pas de filtre")


class Recherche(Filtres):
    page: int = Field(1, ge=1, le=100_000)
    taille: int = Field(50, ge=1, le=200)


class ZonePart(BaseModel):
    libelle: str | None
    libelong: str | None = Field(None, description="Libellé long de la zone dans le PLU (Géoportail de l'urbanisme), "
                                                   "quand la source le donne")
    famille: str
    part_pct: float


class LigneResultat(BaseModel):
    id: str
    code_insee: str
    commune: str
    section: str | None
    numero: str | None
    contenance_m2: int | None = Field(description="Surface cadastrale (fiscale)")
    surface_geom_m2: float | None = Field(description="Surface calculée en Lambert-93")
    zonage: Etat3
    surface_u_au_m2: float | None = Field(description="m² en zone U ou AU (recouvrements) ; null si zonage inconnu")
    part_u_au_pct: float | None
    zones: list[ZonePart]
    bati: Etat3
    bati_emprise_pct: float | None
    risque_inondation: Etat3
    risque_niveaux: str | None
    ventes: int | None = Field(description="Mutations DVF sur la parcelle ; null si DVF inconnu")
    note: float
    lon: float
    lat: float
    avertissements: list[str]


class VersionDonnees(BaseModel):
    donnees: str = Field(description="Empreinte des versions de sources publiées pour les communes interrogées")
    versions_sources: int
    dernier_import: datetime | None
    poids_version: str
    poids_empreinte: str


class CouvertureCriteres(BaseModel):
    code_insee: str
    nom: str
    criteres: dict[str, Literal["connu", "INCONNU"]]
    couches_non_a_jour: list[str]


class PoidsSortie(BaseModel):
    version: str
    empreinte: str
    ponderations: dict[str, float]
    penalite_inconnu: float


class SuiviEntree(Entree):
    statut: StatutSuivi = Field("a_voir", description="a_voir, visitee ou ecartee")
    note_libre: str = Field("", max_length=4000, description="Note libre de l'utilisateur (4 000 caractères au plus)")


class SuiviSortie(BaseModel):
    parcelle_id: str
    statut: StatutSuivi
    note_libre: str
    cree_le: datetime
    modifie_le: datetime


class SuiviCarte(SuiviSortie):
    """Une parcelle suivie, placée sur la carte (lon/lat null si elle n'est plus dans la base)."""

    commune: str | None
    section: str | None
    numero: str | None
    note: float | None = Field(description="Note defaut-v1 de la parcelle")
    lon: float | None
    lat: float | None


class ReponseRecherche(BaseModel):
    total: int
    page: int
    taille: int
    pages: int
    tri: str
    mode: Literal["strict", "exploration"]
    tolerance_couverture_pct: float
    colonnes: list[str]
    resultats: list[LigneResultat]
    version: VersionDonnees
    poids: PoidsSortie
    couverture: list[CouvertureCriteres]
    avertissements: list[str]
    suivis: dict[str, SuiviSortie] = Field(
        default_factory=dict, description="Suivi de l'utilisateur connecté pour les parcelles de la page, par id")


class ReponsePoints(BaseModel):
    total: int = Field(description="Parcelles retenues (comme `total` de la recherche)")
    limite: int = Field(description="Points rendus au plus ; au-delà, les premiers dans l'ordre de la recherche")
    tri: str
    poids: PoidsSortie
    points: list[tuple[str, float, float, float]] = Field(
        description="[id, note, lon, lat] (WGS84) dans l'ordre exact de la recherche : le rang donne la page")


# --- fiche ---------------------------------------------------------------------------------------

class DocumentSortie(BaseModel):
    id: str | None
    type_document: str | None
    titre: str | None
    url: str | None
    date_version: datetime | None


class ZoneFiche(BaseModel):
    libelle: str | None
    libelong: str | None
    famille: str
    typezone: str | None
    intersection_m2: float
    part_pct: float
    etat: Literal["recouvrement", "contact"]
    reglement: str | None
    url_reglement: str | None
    date_validation: str | None
    document: DocumentSortie | None


class ContrainteFiche(BaseModel):
    type: Literal["zone_risque", "servitude", "prescription"]
    categorie: str
    niveau: str | None
    libelle: str | None
    intersection_m2: float | None
    part_pct: float | None
    longueur_m: float | None
    etat: Literal["recouvrement", "contact", "traverse", "ponctuel"]
    date_source: str | None


class BatimentFiche(BaseModel):
    origine: str
    nature: str | None
    intersection_m2: float
    part_pct: float
    etat: Literal["recouvrement", "contact"]
    date_source: str | None


class BatiFiche(BaseModel):
    etat: Etat3
    emprise_pct: float | None
    batiments: list[BatimentFiche]


class VenteFiche(BaseModel):
    mutation_id: str
    date: date
    nature: str
    valeur_fonciere: float | None = Field(description="Prix GLOBAL de la mutation, compté une fois")
    nb_parcelles: int
    qualite_lien: Literal["fiable", "multi_parcelles", "avec_bati", "surface_inconnue"]
    surface_terrain_m2: float | None
    prix_m2_terrain: float | None = Field(description="Seulement si le lien prix → parcelle est fiable")
    types_locaux: list[str]
    avertissement: str | None


class VentesFiche(BaseModel):
    etat: Literal["connu", "inconnu"]
    mutations: list[VenteFiche]


class LigneNote(BaseModel):
    critere: str
    etat: str | None
    valeur: float | None
    unite: str | None
    score: float | None
    ponderation: float | None
    points: float | None
    libelle: str
    source: str
    date: str | None
    versions: list[int]


class NoteFiche(BaseModel):
    valeur: float
    poids_version: str
    calcule_le: datetime | None
    detail: list[LigneNote]


class Reference(BaseModel):
    code_insee: str
    commune: str
    prefixe: str | None
    section: str | None
    numero: str | None


class Surfaces(BaseModel):
    contenance_m2: int | None
    surface_geom_m2: float | None
    surface_u_au_m2: float | None
    part_u_au_pct: float | None


class Fiche(BaseModel):
    id: str
    verdict: list[str] = Field(min_length=3, max_length=3, description="Trois lignes : intérêt, contraintes, "
                                                                        "à vérifier")
    reference: Reference
    surfaces: Surfaces
    zones: list[ZoneFiche]
    risques: list[ContrainteFiche]
    servitudes: list[ContrainteFiche]
    prescriptions: list[ContrainteFiche]
    bati: BatiFiche
    ventes: VentesFiche
    note: NoteFiche | None
    centre: list[float] = Field(description="[lon, lat] d'un point intérieur, WGS84")
    geometrie: dict = Field(description="Géométrie GeoJSON en WGS84 (EPSG:4326)")
    version: VersionDonnees
    suivi: SuiviSortie | None = Field(None, description="Suivi de l'utilisateur connecté (null = non suivie)")


# --- export --------------------------------------------------------------------------------------

class ExportDemande(Entree):
    filtres: Filtres = Field(description="Exactement les filtres de la recherche (page et taille sans objet)")
    format: Literal["csv", "xlsx"] = "csv"
    selection: list[IdParcelle] | None = Field(None, max_length=MAX_SELECTION,
                                               description="Lignes choisies ; absent = tout le résultat filtré")


# --- autour de moi -------------------------------------------------------------------------------

class DemandeProches(Entree):
    """Parcelles autour d'un point (position du téléphone ou adresse géocodée), WGS84."""

    lon: float = Field(ge=-180, le=180, examples=[0.6867])
    lat: float = Field(ge=-90, le=90, examples=[47.3961])
    rayon_m: int = Field(500, ge=10, le=3000, description="Distance maximale au bord de la parcelle, en mètres")
    limite: int = Field(50, ge=1, le=200)
    filtres: Filtres | None = Field(None, description="Filtres d'une recherche (ex. recherche enregistrée) ; "
                                                      "absent = toutes les parcelles")


class LigneProche(LigneResultat):
    distance_m: float = Field(description="Distance du point au bord de la parcelle (0 = dans la parcelle), "
                                          "arrondie au mètre")


class ReponseProches(BaseModel):
    origine: list[float] = Field(description="[lon, lat] du point demandé")
    rayon_m: int
    total: int = Field(description="Parcelles retenues dans le rayon")
    limite: int
    tri: str
    resultats: list[LigneProche]
    suivis: dict[str, SuiviSortie]
    poids: PoidsSortie
    avertissements: list[str]


# --- recherches enregistrées ---------------------------------------------------------------------

class RechercheEnregistreeEntree(Entree):
    nom: str = Field(min_length=1, max_length=80, examples=["Tours — scénario de référence"])
    filtres: Filtres = Field(description="Filtres et poids de la recherche (corps de /parcelles/search sans page)")

    @model_validator(mode="after")
    def _nom(self):
        self.nom = " ".join(self.nom.split())
        if not self.nom:
            raise ValueError("nom vide")
        return self


class PublicationDepuis(BaseModel):
    couche: str
    source: str
    publie_le: datetime = Field(description="Dernière publication de la couche depuis la visite")
    communes: int


class RechercheEnregistree(BaseModel):
    id: int
    nom: str
    filtres: Filtres
    cree_le: datetime
    modifie_le: datetime
    derniere_visite: datetime
    total: int = Field(description="Parcelles retenues aujourd'hui")
    nouveaux: int = Field(description="Parcelles retenues aujourd'hui et absentes du résultat à la dernière visite "
                                      "(nouvel import, changement de zonage, nouvelle vente…)")
    publications: list[PublicationDepuis] = Field(
        description="Couches republiées depuis la dernière visite sur les communes de la recherche")


class Visite(BaseModel):
    recherche: RechercheEnregistree
    nouveaux_ids: list[str] = Field(description="Parcelles nouvelles depuis la visite précédente, dans l'ordre de "
                                                "la recherche (1 000 au plus)")


# --- exploitation --------------------------------------------------------------------------------

class DernierImport(BaseModel):
    id: int
    etat: str
    debut: datetime
    fin: datetime | None


class Sante(BaseModel):
    statut: Literal["ok", "degrade", "indisponible"]
    base: bool
    postgis: str | None
    migration: str | None
    migration_attendue: str
    communes: int | None
    fraicheur: datetime | None = Field(description="Dernière publication d'une version de source")
    dernier_import: DernierImport | None
    problemes: list[str]


class CoucheCouverture(BaseModel):
    couche: str
    source: str | None
    statut: Literal["a_jour", "version_precedente", "INCONNU", "manquante"]
    millesime: str | None
    publie_le: datetime | None
    dernier_essai_etat: str | None
    dernier_essai_le: datetime | None
    erreur: str | None


class CouvertureCommune(BaseModel):
    code_insee: str
    nom: str
    complete: bool = Field(description="Toutes les couches attendues sont à jour")
    criteres: dict[str, Literal["connu", "INCONNU"]]
    couches: list[CoucheCouverture]


class ImportSortie(BaseModel):
    id: int
    commande: str
    communes: list[str]
    etat: str
    debut: datetime
    fin: datetime | None
    duree_s: float | None
    compteurs: dict
    erreurs: int
    premieres_erreurs: list

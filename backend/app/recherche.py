"""Recherche de parcelles : filtres typés -> une requête SQL paramétrée sur les croisements précalculés.

Aucune géométrie n'est intersectée ici (sauf l'emprise optionnelle, par index GiST) : les
filtres lisent ``parcelle_zone``, ``parcelle_batiment`` (via la composante stockée),
``parcelle_contrainte``, ``mutation_parcelle`` et ``parcelle_note`` calculés à l'import.

États à trois valeurs. L'état d'un critère pour une parcelle vient des composantes stockées
(``parcelle_note.composantes``, jeu ``defaut-v1`` : l'état ne dépend pas des poids) ou, pour
les servitudes et prescriptions, de la couverture de la commune. En mode ``strict``, une
donnée INCONNUE pour un filtre actif exclut la parcelle ; en mode ``exploration`` elle est
gardée et la ligne porte un avertissement. Une donnée absente n'est jamais une absence de
contrainte.

Tri stable (décision du plan, 11/12) : note décroissante, puis surface en zone U ou AU
décroissante, puis identifiant croissant — la note ``defaut-v1`` sature à 100 sur Tours.

Les fragments SQL sont des constantes de ce module ; toutes les valeurs venues de la requête
passent en paramètres liés.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Connection, text

from app.schemas import Filtres, Poids
from ingestion.couches import ORDRE_PUBLICATION
from ingestion.parametres import SEUIL_BRUIT_PCT
from scoring.poids import JeuDePoids, charger_poids, depuis_dict

POIDS_DEFAUT: JeuDePoids = charger_poids()
TOLERANCE_COUVERTURE_PCT = SEUIL_BRUIT_PCT
TRI = "note décroissante, puis surface en zone U ou AU décroissante, puis identifiant croissant"

COLONNES = [
    "id", "code_insee", "commune", "section", "numero", "contenance_m2", "surface_geom_m2", "zonage",
    "surface_u_au_m2", "part_u_au_pct", "zones", "bati", "bati_emprise_pct", "risque_inondation",
    "risque_niveaux", "ventes", "note", "lon", "lat", "avertissements",
]

E_ZONAGE = "coalesce(pn.composantes->'surface_utile'->>'etat', 'inconnu')"
E_BATI = "coalesce(pn.composantes->'absence_bati'->>'etat', 'inconnu')"
E_MARCHE = "coalesce(pn.composantes->'marche'->>'etat', 'inconnu')"
# Surface utile (U ou AU) : colonne générée depuis les composantes, lue dans l'index ix_parcelle_note_tri.
SU = "coalesce(pn.surface_utile_m2, 0)"
LIBELLES_CONTRAINTE = {"zone_risque": "risque", "servitude": "servitude", "prescription": "prescription"}

LIBELLES_COMPOSANTES = {
    "surface_utile": "zonage", "absence_bati": "bâti", "risques": "risque inondation", "forme": "forme",
    "marche": "ventes DVF",
}
# États lus un par un (texte) plutôt que le jsonb entier : sur un export de 30 000 lignes, décoder
# les composantes complètes coûtait plusieurs secondes côté Python.
ETATS_SQL = ",\n    ".join(f"coalesce(pn.composantes->'{cle}'->>'etat', 'inconnu') AS e_{cle}"
                           for cle in LIBELLES_COMPOSANTES)


class CommunesInconnues(ValueError):
    def __init__(self, codes: list[str]):
        super().__init__("commune(s) non importée(s) : " + ", ".join(codes))
        self.codes = codes


# --- couverture et version -----------------------------------------------------------------------

def statut_couche(ligne: dict | None) -> str:
    if ligne is None:
        return "manquante"
    return {"disponible": "a_jour", "version_precedente": "version_precedente"}.get(ligne["statut"], "INCONNU")


def criteres_connus(couches: dict[str, dict]) -> dict[str, bool]:
    """Critère connu pour une commune = une version publiée de ses couches.

    Risque inondation : même règle que ``ingestion.notation`` — une cartographie doit couvrir
    la commune (TRI dont le périmètre l'inclut, ou au moins un périmètre de PPRI).
    """
    def publiee(nom: str) -> bool:
        return statut_couche(couches.get(nom)) in ("a_jour", "version_precedente")

    def compteur(nom: str, cle: str) -> bool:
        return publiee(nom) and bool((couches[nom].get("compteurs") or {}).get(cle))

    return {
        "surface": publiee("parcelle"),
        "zonage": publiee("zone_urba"),
        "bati": publiee("batiment_cadastre") or publiee("batiment_bdtopo"),
        "risque_inondation": compteur("zone_inondable_tri", "tri_couvrant") or compteur("zone_inondable_ppri", "ppri"),
        "servitudes": publiee("servitude"),
        "prescriptions": publiee("prescription"),
        "ventes": publiee("mutation"),
    }


@dataclass
class Contexte:
    """Ce que la requête a besoin de savoir des communes interrogées, lu une fois."""

    communes: list[str]
    noms: dict[str, str]
    couches: dict[str, dict[str, dict]] = field(default_factory=dict)  # insee -> couche -> ligne couverture

    def criteres(self, insee: str) -> dict[str, bool]:
        return criteres_connus(self.couches.get(insee, {}))

    def communes_ou(self, critere: str) -> list[str]:
        return [c for c in self.communes if self.criteres(c)[critere]]


def charger_contexte(conn: Connection, demandees: list[str]) -> Contexte:
    if demandees:
        lignes = conn.execute(text("SELECT code_insee, nom FROM commune WHERE code_insee = ANY(:c) ORDER BY code_insee"),
                              {"c": list(dict.fromkeys(demandees))}).all()
        manquantes = sorted(set(demandees) - {l[0] for l in lignes})
        if manquantes:
            raise CommunesInconnues(manquantes)
    else:
        lignes = conn.execute(text("SELECT code_insee, nom FROM commune ORDER BY code_insee")).all()
    ctx = Contexte([l[0] for l in lignes], {l[0]: l[1] for l in lignes})
    for l in conn.execute(text("""
        SELECT perimetre, couche, source, statut, dernier_essai_etat, dernier_essai_le, dernier_essai_erreurs,
               millesime, publie_le, compteurs
        FROM couverture WHERE perimetre = ANY(:c)"""), {"c": ctx.communes}).mappings():
        ctx.couches.setdefault(l["perimetre"], {})[l["couche"]] = dict(l)
    return ctx


def couverture_resumee(ctx: Contexte) -> list[dict[str, Any]]:
    sortie = []
    for insee in ctx.communes:
        couches = ctx.couches.get(insee, {})
        sortie.append({
            "code_insee": insee, "nom": ctx.noms[insee],
            "criteres": {k: ("connu" if v else "INCONNU") for k, v in criteres_connus(couches).items()},
            "couches_non_a_jour": [c for c in ORDRE_PUBLICATION if statut_couche(couches.get(c)) != "a_jour"],
        })
    return sortie


def version_donnees(conn: Connection, communes: list[str], poids: JeuDePoids) -> dict[str, Any]:
    l = conn.execute(text("""
        SELECT count(*) AS n, max(publie_le) AS dernier, coalesce(string_agg(id::text, ',' ORDER BY id), '') AS ids
        FROM source_version WHERE etat = 'publiee' AND perimetre = ANY(:c)"""), {"c": communes}).one()
    return {
        "donnees": "sv-" + hashlib.sha256(l.ids.encode()).hexdigest()[:12],
        "versions_sources": l.n, "dernier_import": l.dernier,
        "poids_version": poids.version, "poids_empreinte": poids.empreinte,
    }


def poids_effectifs(p: Poids | None) -> JeuDePoids:
    if p is None:
        return POIDS_DEFAUT
    jeu = depuis_dict({
        "version": "personnalise",
        "ponderations": {k: p.__getattribute__(k) for k in POIDS_DEFAUT.ponderations},
        "penalite_inconnu": p.penalite_inconnu,
    })
    return JeuDePoids(f"personnalise-{jeu.empreinte}", jeu.ponderations, jeu.penalite_inconnu, {}, jeu.empreinte)


def poids_sortie(jeu: JeuDePoids) -> dict[str, Any]:
    return {"version": jeu.version, "empreinte": jeu.empreinte,
            "ponderations": {k: float(v) for k, v in jeu.ponderations.items()},
            "penalite_inconnu": float(jeu.penalite_inconnu)}


# --- construction du filtre ----------------------------------------------------------------------

@dataclass
class Requete:
    where: str
    params: dict[str, Any]
    inconnus: str  # expression text[] : critères inconnus pour lesquels la ligne a été gardée
    note: str


def _zones_acceptees(z, params: dict[str, Any]) -> tuple[str, str]:
    params["z_familles"] = list(z.familles)
    params["z_sous"] = list(z.sous_zones)
    if z.sous_zones:
        return ("parcelle_zone pz JOIN zone_urba zu ON zu.id = pz.zone_id",
                "(pz.famille = ANY(:z_familles) OR zu.libelle = ANY(:z_sous))")
    return "parcelle_zone pz", "pz.famille = ANY(:z_familles)"


POINT_ORIGINE = "ST_Transform(ST_SetSRID(ST_MakePoint(:o_lon, :o_lat), 4326), 2154)"


def construire(f: Filtres, ctx: Contexte, poids: JeuDePoids, selection: list[str] | None = None,
               compte_id: int | None = None, autour: tuple[float, float, float] | None = None) -> Requete:
    """``compte_id`` : utilisateur connecté (filtre de suivi) ; ``autour`` : (lon, lat, rayon en m)."""
    params: dict[str, Any] = {"pv": POIDS_DEFAUT.version}
    conds: list[str] = ["p.code_insee = ANY(:communes)"]
    params["communes"] = ctx.communes
    criteres: list[tuple[str, str | None, str]] = []  # (condition, inconnu, libellé)

    if autour is not None:
        params.update(o_lon=autour[0], o_lat=autour[1], o_rayon=autour[2])
        conds.append(f"ST_DWithin(p.geom, {POINT_ORIGINE}, :o_rayon)")
    if f.suivi:
        if compte_id is None:
            raise ValueError("le filtre de suivi exige un utilisateur connecté")
        params["suivi_compte"] = compte_id
        suivi = "SELECT 1 FROM app.suivi s WHERE s.compte_id = :suivi_compte AND s.parcelle_id = p.id"
        branches = []
        statuts = [s for s in f.suivi if s != "aucun"]
        if statuts:
            params["suivi_statuts"] = statuts
            branches.append(f"EXISTS ({suivi} AND s.statut = ANY(:suivi_statuts))")
        if "aucun" in f.suivi:
            branches.append(f"NOT EXISTS ({suivi})")
        conds.append("(" + " OR ".join(branches) + ")")  # donnée de l'utilisateur : jamais INCONNUE
    if f.references:
        conds.append("p.id = ANY(:refs)")
        params["refs"] = list(f.references)
    if selection is not None:
        conds.append("p.id = ANY(:selection)")
        params["selection"] = list(selection)
    if f.emprise is not None:
        e = f.emprise
        params.update(e_o=e.ouest, e_s=e.sud, e_e=e.est, e_n=e.nord)
        boite = "ST_Transform(ST_MakeEnvelope(:e_o, :e_s, :e_e, :e_n, 4326), 2154)"
        conds.append(f"p.geom && {boite} AND ST_Intersects(p.geom, {boite})")

    if f.surface is not None:
        s = f.surface
        bornes = []
        if s.min_m2 is not None:
            bornes.append("p.contenance_m2 >= :s_min")
            params["s_min"] = s.min_m2
        if s.max_m2 is not None:
            bornes.append("p.contenance_m2 <= :s_max")
            params["s_max"] = s.max_m2
        criteres.append((" AND ".join(bornes), "p.contenance_m2 IS NULL", "surface cadastrale"))

    if f.zonage is not None:
        z = f.zonage
        source, accepte = _zones_acceptees(z, params)
        if z.mode == "intersection":
            cond = (f"EXISTS (SELECT 1 FROM {source} WHERE pz.parcelle_id = p.id "
                    f"AND pz.etat = 'recouvrement' AND {accepte})")
        else:
            params["z_min"] = z.couverture_min_pct
            params["z_tol"] = TOLERANCE_COUVERTURE_PCT
            cond = (f"(SELECT coalesce(sum(pz.part_pct), 0) FROM {source} WHERE pz.parcelle_id = p.id "
                    f"AND pz.etat = 'recouvrement' AND {accepte}) >= :z_min - :z_tol")
        criteres.append((cond, f"{E_ZONAGE} = 'inconnu'", "zonage"))

    if f.bati is not None:
        criteres.append((f"{E_BATI} = '{'absent' if f.bati == 'sans' else 'present'}'",
                         f"{E_BATI} = 'inconnu'", "bâti"))

    for i, c in enumerate(f.contraintes):
        params[f"c{i}_t"], params[f"c{i}_c"] = c.type, c.categorie
        filtre = f"c.parcelle_id = p.id AND c.type_objet = :c{i}_t AND c.categorie = :c{i}_c"
        if c.niveaux:
            filtre += f" AND c.niveau = ANY(:c{i}_n)"
            params[f"c{i}_n"] = list(c.niveaux)
        if c.seuil == "recouvrement":
            filtre += " AND c.etat <> 'contact'"
        existe = f"EXISTS (SELECT 1 FROM parcelle_contrainte c WHERE {filtre})"
        critere = {"zone_risque": "risque_inondation", "servitude": "servitudes",
                   "prescription": "prescriptions"}[c.type]
        params[f"c{i}_k"] = ctx.communes_ou(critere)
        # Libellé lu par l'utilisateur (« gardée malgré une donnée INCONNUE : risque inondation »), jamais le
        # code technique « zone_risque inondation » (recette du lot 7).
        categorie = c.categorie.removeprefix("prescription_") if c.type == "prescription" else c.categorie
        libelle = f"{LIBELLES_CONTRAINTE[c.type]} {categorie}"
        criteres.append((existe if c.presence == "exiger" else f"NOT {existe}",
                         f"NOT (p.code_insee = ANY(:c{i}_k))", libelle))

    if f.ventes is not None:
        existe = "EXISTS (SELECT 1 FROM mutation_parcelle mp WHERE mp.parcelle_id = p.id)"
        criteres.append((existe if f.ventes == "avec" else f"NOT {existe}", f"{E_MARCHE} = 'inconnu'", "ventes DVF"))

    morceaux_inconnus = []
    for i, (cond, inconnu, libelle) in enumerate(criteres):
        if inconnu is None:
            conds.append(f"({cond})")
        elif f.mode == "strict":
            conds.append(f"(({cond}) AND NOT ({inconnu}))")
        else:
            conds.append(f"(({cond}) OR ({inconnu}))")
            params[f"lib{i}"] = libelle
            morceaux_inconnus.append(f"CASE WHEN {inconnu} THEN CAST(:lib{i} AS text) END")

    inconnus = (f"array_remove(ARRAY[{', '.join(morceaux_inconnus)}]::text[], NULL)"
                if morceaux_inconnus else "ARRAY[]::text[]")
    if poids is POIDS_DEFAUT:
        note = "coalesce(pn.note, 0)::float8"
    else:
        note = "uniwork_note(pn.composantes, CAST(:poids AS jsonb))::float8"
        params["poids"] = json.dumps(poids.pour_sql())
    return Requete(" AND ".join(conds), params, inconnus, note)


# --- exécution -----------------------------------------------------------------------------------

TRI_DISTANCE = "distance au bord de la parcelle (au mètre) croissante, puis " + TRI


def _sql(r: Requete, distance: bool = False) -> str:
    """``distance`` : tri par distance au point d'origine (``autour``), puis l'ordre habituel."""
    dist = (f"round(ST_Distance(p.geom, {POINT_ORIGINE})::numeric)::float8" if distance else "0::float8")
    ordre = "dist ASC, note DESC, su DESC, id ASC" if distance else "note DESC, su DESC, id ASC"
    return f"""
WITH f AS MATERIALIZED (
  SELECT p.id, {r.note} AS note, {SU} AS su, {dist} AS dist
  FROM parcelle p
  LEFT JOIN parcelle_note pn ON pn.parcelle_id = p.id AND pn.poids_version = :pv
  WHERE {r.where}
), t AS (SELECT count(*) AS total FROM f),
pg AS (SELECT id, note, su, dist FROM f ORDER BY {ordre} LIMIT :limite OFFSET :decalage)
SELECT t.total, pg.id, pg.note, pg.su, pg.dist, d.*
FROM t
LEFT JOIN pg ON true
LEFT JOIN LATERAL (
  SELECT p.code_insee, co.nom AS commune, p.section, p.numero, p.contenance_m2, p.surface_geom_m2,
    {ETATS_SQL},
    (pn.composantes->'absence_bati'->>'valeur')::float8 AS bati_valeur,
    z.zones, z.part_u_au,
    (SELECT string_agg(DISTINCT c.niveau, ', ' ORDER BY c.niveau) FROM parcelle_contrainte c
      WHERE c.parcelle_id = p.id AND c.type_objet = 'zone_risque' AND c.etat = 'recouvrement') AS risque_niveaux,
    (SELECT count(*) FROM mutation_parcelle mp WHERE mp.parcelle_id = p.id) AS nb_ventes,
    p.lon, p.lat,
    {r.inconnus} AS inconnus_filtres
  FROM parcelle p JOIN commune co ON co.code_insee = p.code_insee
  LEFT JOIN parcelle_note pn ON pn.parcelle_id = p.id AND pn.poids_version = :pv
  CROSS JOIN LATERAL (
    SELECT coalesce(json_agg(json_build_object('libelle', zu.libelle, 'libelong', nullif(zu.libelong, ''),
                                               'famille', pz.famille, 'part_pct', round(pz.part_pct::numeric, 1))
                             ORDER BY pz.part_pct DESC, zu.libelle), '[]'::json) AS zones,
           least(100, sum(pz.part_pct) FILTER (WHERE pz.famille IN ('U', 'AU'))) AS part_u_au
    FROM parcelle_zone pz JOIN zone_urba zu ON zu.id = pz.zone_id
    WHERE pz.parcelle_id = p.id AND pz.etat = 'recouvrement') z
  WHERE p.id = pg.id
) d ON pg.id IS NOT NULL
ORDER BY {", ".join("pg." + c for c in ordre.split(", "))}
"""


def compter(conn: Connection, r: Requete) -> int:
    sql = f"""SELECT count(*) FROM parcelle p
              LEFT JOIN parcelle_note pn ON pn.parcelle_id = p.id AND pn.poids_version = :pv
              WHERE {r.where}"""
    return conn.execute(text(sql), r.params).scalar_one()


def _arrondi(x: Any, n: int) -> float | None:
    return None if x is None else round(float(x), n)


def mettre_en_forme(l: Any) -> dict[str, Any]:
    zonage, bati, risque, marche = l.e_surface_utile, l.e_absence_bati, l.e_risques, l.e_marche
    avertissements = [f"gardée malgré une donnée INCONNUE : {lib}" for lib in (l.inconnus_filtres or [])]
    avertissements += [f"{lib} INCONNU (pénalité dans la note)" for cle, lib in LIBELLES_COMPOSANTES.items()
                       if getattr(l, f"e_{cle}") == "inconnu"]
    if l.contenance_m2 is None:
        avertissements.append("surface cadastrale non renseignée")
    return {
        "id": l.id, "code_insee": l.code_insee, "commune": l.commune, "section": l.section, "numero": l.numero,
        "contenance_m2": l.contenance_m2, "surface_geom_m2": _arrondi(l.surface_geom_m2, 1),
        "zonage": zonage,
        "surface_u_au_m2": None if zonage == "inconnu" else _arrondi(l.su, 1),
        "part_u_au_pct": None if zonage == "inconnu" else _arrondi(l.part_u_au or 0, 1),
        "zones": l.zones or [],
        "bati": bati,
        "bati_emprise_pct": None if bati == "inconnu" else _arrondi(l.bati_valeur, 1),
        "risque_inondation": risque, "risque_niveaux": l.risque_niveaux,
        "ventes": None if marche == "inconnu" else int(l.nb_ventes),
        "note": _arrondi(l.note, 1), "lon": _arrondi(l.lon, 6), "lat": _arrondi(l.lat, 6),
        "avertissements": avertissements,
    }


def executer(conn: Connection, r: Requete, limite: int | None, decalage: int = 0,
             distance: bool = False) -> tuple[int, list[dict]]:
    """``distance`` : tri par distance à l'origine de ``autour`` ; chaque ligne porte alors ``distance_m``."""
    lignes = conn.execute(text(_sql(r, distance)), {**r.params, "limite": limite, "decalage": decalage}).all()
    total = lignes[0].total if lignes else 0
    sortie = []
    for l in lignes:
        if l.id is None:
            continue
        ligne = mettre_en_forme(l)
        if distance:
            ligne["distance_m"] = float(l.dist)
        sortie.append(ligne)
    return total, sortie


def pages(total: int, taille: int) -> int:
    return max(1, math.ceil(total / taille))


def points(conn: Connection, r: Requete, limite: int) -> tuple[int, str]:
    """Tout le résultat filtré, dans l'ordre de la recherche, réduit à (id, note, lon, lat) : ``(total, JSON)``.

    Pour la carte : couleur de chaque parcelle selon la note des poids actifs, points sous le zoom
    des tuiles, rang d'une parcelle cliquée sur la carte (donc sa page dans la liste).

    Le tableau ``[[id, note, lon, lat], …]`` est écrit par PostgreSQL : la note est déjà au dixième
    (numeric(5,1) ou ``uniwork_note``) et le point au micro-degré (``parcelle.lon/lat``), donc mêmes nombres
    que la recherche. Lot 9, 54 communes sans filtre (50 000 points) : le point recalculé et la rejointure
    à ``parcelle`` pour sa géométrie faisaient 40 % du temps en base ; rapatrier puis arrondir 50 000 lignes
    en Python ajoutait 0,5 s sous le verrou de l'interpréteur, que les autres requêtes attendaient.
    """
    sql = f"""
WITH f AS MATERIALIZED (
  SELECT p.id, {r.note} AS note, {SU} AS su, p.lon, p.lat
  FROM parcelle p
  LEFT JOIN parcelle_note pn ON pn.parcelle_id = p.id AND pn.poids_version = :pv
  WHERE {r.where}
), t AS (
  SELECT f.id, f.note, f.su, f.lon, f.lat FROM f ORDER BY f.note DESC, f.su DESC, f.id ASC LIMIT :limite
)
SELECT (SELECT count(*) FROM f) AS total,
  (SELECT coalesce(json_agg(json_build_array(t.id, round(t.note::numeric, 1), t.lon, t.lat)
                            ORDER BY t.note DESC, t.su DESC, t.id ASC), '[]'::json) FROM t)::text AS points
"""
    ligne = conn.execute(text(sql), {**r.params, "limite": limite}).one()
    return ligne.total, ligne.points

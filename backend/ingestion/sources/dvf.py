"""DVF géolocalisé (Etalab, DGFiP) : mutations par département, 5 dernières années publiées.

Règles :
- le fichier départemental est téléchargé une fois par job et par année, puis filtré par commune ;
- seuls les champs utiles sont lus : AUCUNE adresse ni donnée personnelle n'est chargée, aucune
  tentative de réidentification (conditions de réutilisation DVF) ;
- le prix (``valeur_fonciere``) est porté une seule fois par la mutation : somme des
  dispositions distinctes, jamais recopié par parcelle ;
- qualité du lien prix -> parcelle : ``avec_bati`` (des locaux sont vendus avec le terrain),
  ``multi_parcelles`` (prix global de plusieurs parcelles), ``surface_inconnue`` (mono-parcelle
  sans surface de terrain), ``fiable`` (mono-parcelle, terrain nu, surface connue). Un prix au m²
  n'est calculé que pour ``fiable`` et une nature de vente.
"""

from __future__ import annotations

import re

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

from ingestion.brut import SourceIndisponible
from ingestion.parametres import DVF_NATURES_VENTE, DVF_NB_ANNEES
from ingestion.sources import ContexteCommune, Indisponible, Lot

COUCHES = ("mutation", "mutation_parcelle")
RACINE = "https://files.data.gouv.fr/geo-dvf/"
URL_ANNEE = RACINE + "latest/csv/{annee}/departements/{dep}.csv.gz"
LICENCE = "Licence Ouverte 2.0 (Etalab) — conditions de réutilisation DVF : pas de réidentification"
ATTRIBUTION = "Demandes de valeurs foncières (DGFiP), version géolocalisée Etalab (files.data.gouv.fr/geo-dvf)"
COLONNES = [
    "id_mutation", "date_mutation", "numero_disposition", "nature_mutation", "valeur_fonciere", "code_commune",
    "id_parcelle", "lot1_numero", "code_type_local", "type_local", "surface_reelle_bati", "code_nature_culture",
    "code_nature_culture_speciale", "surface_terrain", "longitude", "latitude",
]


def _annees_et_version(ctx: ContexteCommune) -> tuple[list[int], str | None]:
    def lire() -> tuple[list[int], str | None]:
        racine = ctx.entrepot.requete(RACINE).text
        versions = sorted(set(re.findall(r'href="/geo-dvf/(\d{4}-\d{2})/"', racine)))
        liste = ctx.entrepot.requete(RACINE + "latest/csv/").text
        annees = sorted({int(a) for a in re.findall(r'/latest/csv/(\d{4})/', liste)})
        if not annees:
            raise SourceIndisponible(f"{RACINE}latest/csv/ : aucune année listée (format changé ?)")
        return annees[-DVF_NB_ANNEES:], versions[-1] if versions else None

    return ctx.entrepot.memoiser("dvf:annees", lire)


def _departement(ctx: ContexteCommune, annees: list[int]):
    def lire():
        bruts, tables = [], []
        for annee in annees:
            url = URL_ANNEE.format(annee=annee, dep=ctx.departement)
            brut = ctx.entrepot.telecharger("dvf_geolocalise", url, f"dvf-{annee}-{ctx.departement}.csv.gz")
            df = pd.read_csv(brut.chemin, compression="gzip", usecols=COLONNES, low_memory=False,
                             dtype={"id_mutation": str, "numero_disposition": str, "code_commune": str,
                                    "id_parcelle": str, "lot1_numero": str, "code_type_local": str,
                                    "code_nature_culture": str, "code_nature_culture_speciale": str})
            df["annee_fichier"] = annee
            bruts.append(brut)
            tables.append(df)
        return bruts, pd.concat(tables, ignore_index=True)

    return ctx.entrepot.memoiser(f"dvf:{ctx.departement}", lire)


def agreger(lignes: pd.DataFrame, insee: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lignes DVF (toutes celles des mutations concernées) -> (mutations, liens mutation-parcelle)."""
    if lignes.empty:
        return pd.DataFrame(), pd.DataFrame()
    l = lignes.copy()
    l["valeur_fonciere"] = pd.to_numeric(l["valeur_fonciere"], errors="coerce")
    l["surface_terrain"] = pd.to_numeric(l["surface_terrain"], errors="coerce")
    l["surface_reelle_bati"] = pd.to_numeric(l["surface_reelle_bati"], errors="coerce")
    g = l.groupby("id_mutation", sort=False)

    # Prix : une valeur par disposition (répétée sur chaque ligne), sommée sur les dispositions.
    valeur = (l.groupby(["id_mutation", "numero_disposition"])["valeur_fonciere"].max()
              .groupby(level=0).sum(min_count=1))
    # Locaux distincts (une ligne par local x culture dans DVF).
    locaux = l[l["code_type_local"].notna()].drop_duplicates(
        ["id_mutation", "id_parcelle", "code_type_local", "surface_reelle_bati", "lot1_numero"])
    nb_locaux = locaux.groupby("id_mutation").size()
    types_locaux = locaux.groupby("id_mutation")["type_local"].agg(lambda s: sorted(set(s.dropna())))
    surface_bati = locaux.groupby("id_mutation")["surface_reelle_bati"].sum(min_count=1)
    # Surface de terrain par parcelle : cultures distinctes (la même culture est répétée par local).
    cultures = l[l["surface_terrain"].notna()].drop_duplicates(
        ["id_mutation", "id_parcelle", "code_nature_culture", "code_nature_culture_speciale", "surface_terrain"])
    terrain_parcelle = cultures.groupby(["id_mutation", "id_parcelle"])["surface_terrain"].sum()
    terrain = terrain_parcelle.groupby(level=0).sum()
    parcelles = l.dropna(subset=["id_parcelle"]).drop_duplicates(["id_mutation", "id_parcelle"])
    nb_parcelles = parcelles.groupby("id_mutation").size()
    # Commune de rattachement : la plus représentée parmi les parcelles (égalité : la plus petite).
    commune = (parcelles.groupby(["id_mutation", "code_commune"]).size().reset_index(name="n")
               .sort_values(["id_mutation", "n", "code_commune"], ascending=[True, False, True])
               .drop_duplicates("id_mutation").set_index("id_mutation")["code_commune"])
    # Position : moyenne des parcelles situées dans la commune de rattachement (une vente à cheval
    # sur deux communes éloignées aurait sinon un point entre les deux, hors de l'une et de l'autre).
    dans_commune = parcelles[parcelles["code_commune"].to_numpy() == commune.reindex(parcelles["id_mutation"]).to_numpy()]
    position = dans_commune.groupby("id_mutation")[["longitude", "latitude"]].mean()

    m = pd.DataFrame({
        "id": list(g.groups.keys()),
    }).set_index("id", drop=False)
    m["code_insee"] = commune.reindex(m.index)
    m["date_mutation"] = g["date_mutation"].first()
    m["nature_mutation"] = g["nature_mutation"].first()
    m["valeur_fonciere"] = valeur.reindex(m.index)
    m["nb_parcelles"] = nb_parcelles.reindex(m.index).fillna(0).astype(int)
    m["nb_lignes"] = g.size()
    m["nb_locaux"] = nb_locaux.reindex(m.index).fillna(0).astype(int)
    m["types_locaux"] = [v if isinstance(v, list) else [] for v in types_locaux.reindex(m.index)]
    m["surface_terrain_m2"] = terrain.reindex(m.index)
    m["surface_bati_m2"] = surface_bati.reindex(m.index)
    m["terrain_nu"] = m["nb_locaux"] == 0
    qualite = np.select(
        [~m["terrain_nu"], m["nb_parcelles"] > 1, ~(m["surface_terrain_m2"] > 0)],
        ["avec_bati", "multi_parcelles", "surface_inconnue"], default="fiable",
    )
    m["qualite"] = qualite
    vente = m["nature_mutation"].isin(DVF_NATURES_VENTE) & (m["valeur_fonciere"] > 0)
    m["prix_m2_terrain"] = np.where(
        (m["qualite"] == "fiable") & vente, (m["valeur_fonciere"] / m["surface_terrain_m2"]).round(2), np.nan)
    m["longitude"] = position["longitude"].reindex(m.index)
    m["latitude"] = position["latitude"].reindex(m.index)

    liens = parcelles[["id_mutation", "id_parcelle"]].rename(
        columns={"id_mutation": "mutation_id", "id_parcelle": "parcelle_id"})
    liens["surface_terrain_m2"] = [terrain_parcelle.get((a, b), np.nan) for a, b in
                                   zip(liens["mutation_id"], liens["parcelle_id"])]
    liens["qualite_lien"] = m["qualite"].reindex(liens["mutation_id"]).to_numpy()
    m = m[m["code_insee"] == insee]
    liens = liens[liens["mutation_id"].isin(m.index)]
    return m.reset_index(drop=True), liens.reset_index(drop=True)


def jeton(ctx: ContexteCommune) -> dict[str, str]:
    """Millésime (« geo-dvf AAAA-MM ») que donnerait un import, lu dans l'index sans télécharger."""
    _, version = _annees_et_version(ctx)
    if version is None:
        raise SourceIndisponible(f"{RACINE} : version geo-dvf illisible dans l'index")
    return {c: f"geo-dvf {version}" for c in COUCHES}


def extraire(ctx: ContexteCommune) -> list[Lot | Indisponible]:
    try:
        annees, version = _annees_et_version(ctx)
        bruts, dep = _departement(ctx, annees)
    except SourceIndisponible as exc:
        return [Indisponible(c, str(exc), RACINE) for c in COUCHES]
    url = URL_ANNEE.format(annee="{" + ",".join(map(str, annees)) + "}", dep=ctx.departement)
    return construire_lots(dep, ctx.insee, bruts, url, f"geo-dvf {version}" if version else None,
                           {"annees": annees})


def construire_lots(dep: pd.DataFrame, insee: str, bruts: list, url: str, millesime: str | None,
                    compteurs_source: dict) -> list[Lot]:
    """Lignes DVF d'un département -> lots « mutation » et « mutation_parcelle » de la commune."""
    ids = dep.loc[dep["code_commune"] == insee, "id_mutation"].unique()
    lignes = dep[dep["id_mutation"].isin(ids)]
    mutations, liens = agreger(lignes, insee)
    # Pas de position dans DVF (longitude/latitude vides) : géométrie NULL, la mutation est gardée.
    lon = pd.to_numeric(mutations.get("longitude", pd.Series(dtype=float)), errors="coerce")
    lat = pd.to_numeric(mutations.get("latitude", pd.Series(dtype=float)), errors="coerce")
    positionnee = lon.notna() & lat.notna()
    geom = [Point(x, y) if ok else None for x, y, ok in zip(lon, lat, positionnee)]
    gm = gpd.GeoDataFrame(mutations, geometry=gpd.GeoSeries(geom, crs=4326), crs=4326)
    sans_position = int((~positionnee).sum())
    dates = pd.to_datetime(mutations.get("date_mutation"), errors="coerce")
    periode = f"{dates.min():%Y-%m-%d} au {dates.max():%Y-%m-%d}" if len(dates.dropna()) else None
    compteurs = {
        **compteurs_source, "periode": periode, "lignes_departement": int(len(dep)),
        "lignes_commune": int(len(lignes)), "mutations": int(len(mutations)),
        "par_qualite": mutations["qualite"].value_counts().to_dict() if len(mutations) else {},
        "sans_position": sans_position,
        "prix_m2_fiables": int(mutations["prix_m2_terrain"].notna().sum()) if len(mutations) else 0,
    }
    return [
        Lot("mutation", gm, bruts, url, LICENCE, ATTRIBUTION, millesime, "EPSG:4326", compteurs=compteurs),
        Lot("mutation_parcelle", liens, bruts, url, LICENCE, ATTRIBUTION, millesime, None,
            compteurs={"liens": int(len(liens)),
                       "par_qualite": liens["qualite_lien"].value_counts().to_dict() if len(liens) else {}}),
    ]

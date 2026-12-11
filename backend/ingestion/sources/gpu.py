"""Géoportail de l'urbanisme via API Carto module GPU (IGN) : documents, zonages,
prescriptions (source « gpu ») et servitudes d'utilité publique (source « gpu_sup »).

Constaté le 11/12/2026 : l'API renvoie jusqu'à 5 000 objets par appel et ignore ``_limit`` ;
la pagination se fait par ``_start`` avec arrêt dès qu'une page n'apporte rien de nouveau.
Les documents d'urbanisme sont choisis par emprise (``/document?geom=``) : seuls ceux « en
production » qui recouvrent réellement la commune (pas un simple bord commun) sont retenus.
"""

from __future__ import annotations

import json
from typing import Any

import geopandas as gpd
import pandas as pd
import shapely

from ingestion.brut import SourceIndisponible
from ingestion.sources import ContexteCommune, Indisponible, Lot

COUCHES = ("document_urbanisme", "zone_urba", "prescription", "servitude")
BASE = "https://apicarto.ign.fr/api/gpu"
URL_DOCUMENT = "https://www.geoportail-urbanisme.gouv.fr/document/by-id/{id}"
URL_FICHIER = "https://www.geoportail-urbanisme.gouv.fr/api/document/{id}/files/{nom}"
LICENCE = "Licence Ouverte 2.0 (Etalab)"
ATTRIBUTION = "Géoportail de l'urbanisme (DGALN / IGN), via API Carto module GPU (IGN)"
ATTRIBUTION_SUP = "Servitudes d'utilité publique — Géoportail de l'urbanisme, via API Carto module GPU (IGN)"
PART_MINIMALE = 0.01  # part de la commune ou du document en commun pour retenir un document
RAISON_RNU = ("commune au règlement national d'urbanisme (RNU) selon le Géoportail de l'urbanisme : aucun zonage "
              "opposable, constructibilité appréciée au cas par cas — zonage INCONNU")
RAISON_SANS_DOCUMENT = ("aucun document d'urbanisme en vigueur publié sur le Géoportail de l'urbanisme pour la "
                        "commune — zonage INCONNU")


def famille_zone(typezone: Any) -> str:
    """Normalise le type de zone GPU (U, AUc, AUs, A, N, Nh...) en famille U / AU / A / N."""
    t = (str(typezone).strip().upper() if typezone is not None else "")
    for famille in ("AU", "U", "A", "N"):
        if t.startswith(famille):
            return famille
    return "inconnu"


def _recuperer(ctx: ContexteCommune, endpoint: str, params: dict[str, Any], nom: str, partage: bool = False):
    """Toutes les pages d'un endpoint, rangées en un fichier brut unique.

    ``partage`` : ressource commune à plusieurs communes (zones et prescriptions d'un PLUi, par
    partition) — téléchargée une seule fois par job. Constaté le 11/12/2026 : le PLUi de
    Touraine-Est Vallées (DU_200073161) couvre 10 communes du territoire.
    """
    if partage:
        return ctx.entrepot.memoiser(f"gpu:{nom}", lambda: _recuperer(ctx, endpoint, params, nom))
    url = f"{BASE}/{endpoint}"
    cache = ctx.entrepot.cache_ou_none("gpu", nom)
    if cache:
        return cache, cache.lire_json()["features"]
    vus: dict[Any, dict] = {}
    pages = 0
    attendus = None
    while True:
        p = dict(params)
        if vus:
            p["_start"] = len(vus)
        rep = ctx.entrepot.requete(url, p)
        try:
            d = rep.json()
        except ValueError as exc:
            raise SourceIndisponible(f"{url} : réponse non JSON") from exc
        if "features" not in d:
            raise SourceIndisponible(f"{url} : format inattendu {str(d)[:200]}")
        pages += 1
        attendus = d.get("numberMatched") or d.get("totalFeatures")
        nouveaux = 0
        for f in d["features"]:
            cle = f.get("id") or json.dumps(f.get("properties"), sort_keys=True)
            if cle not in vus:
                vus[cle] = f
                nouveaux += 1
        if nouveaux == 0 or attendus is None or len(vus) >= int(attendus) or pages > 200:
            break
    features = list(vus.values())
    brut = ctx.entrepot.enregistrer_json(
        "gpu", nom, {"type": "FeatureCollection", "features": features}, url,
        {"parametres": params, "pages": pages, "attendus": attendus},
    )
    return brut, features


def _gdf(features: list[dict]) -> gpd.GeoDataFrame:
    if not features:
        return gpd.GeoDataFrame(geometry=[], crs=4326)
    return gpd.GeoDataFrame.from_features(features, crs=4326)


def _documents(ctx: ContexteCommune):
    brut, features = _recuperer(ctx, "document", {"geom": json.dumps(ctx.bbox_geojson_wgs84())},
                                f"documents-{ctx.insee}.json.gz")
    gdf = _gdf(features)
    if len(gdf) == 0:
        return brut, gdf
    gdf = gdf[gdf.get("gpu_status", pd.Series(dtype=str)) == "production"].to_crs(2154)
    commune = ctx.geom_l93
    inter = shapely.area(shapely.intersection(gdf.geometry.values, commune))
    part_doc = inter / shapely.area(gdf.geometry.values)
    part_commune = inter / commune.area
    gdf = gdf[(part_doc >= PART_MINIMALE) | (part_commune >= PART_MINIMALE)]
    return brut, gdf


def extraire(ctx: ContexteCommune) -> list[Lot | Indisponible]:
    sortie: list[Lot | Indisponible] = []
    try:
        sortie.extend(_extraire_urbanisme(ctx))
    except SourceIndisponible as exc:
        sortie.extend(Indisponible(c, str(exc), BASE) for c in ("document_urbanisme", "zone_urba", "prescription"))
    try:
        sortie.append(_extraire_sup(ctx))
    except SourceIndisponible as exc:
        sortie.append(Indisponible("servitude", str(exc), BASE))
    return sortie


def _extraire_urbanisme(ctx: ContexteCommune) -> list[Lot | Indisponible]:
    brut_docs, docs = _documents(ctx)
    rnu = False
    if len(docs) == 0:
        rep = ctx.entrepot.requete(f"{BASE}/municipality", {"insee": ctx.insee}).json()
        rnu = any(f["properties"].get("is_rnu") for f in rep.get("features", []))
    docs = docs.copy()
    docs["id"] = docs["gpu_doc_id"] if "gpu_doc_id" in docs else docs.get("id")
    lot_docs = docs.assign(
        type_document=docs.get("du_type"), idurba=docs.get("name"), statut=docs.get("gpu_status"),
        date_version=docs.get("gpu_timestamp"), grid_nom=docs.get("grid_name"),
        grid_titre=docs.get("grid_title"), url=[URL_DOCUMENT.format(id=i) for i in docs["id"]],
        code_insee=ctx.insee,
    ) if len(docs) else docs.assign(
        id=None, partition=None, type_document=None, idurba=None, statut=None, date_version=None,
        grid_nom=None, grid_titre=None, url=None, code_insee=None)
    millesime = max((str(t)[:10] for t in docs.get("gpu_timestamp", []) if t), default=None)
    compteurs = {"documents": [f"{r.partition} ({r.type_document}, {str(r.date_version)[:10]})"
                               for r in lot_docs.itertuples()], "rnu": rnu}
    lots: list[Lot | Indisponible] = [
        Lot("document_urbanisme", lot_docs, [brut_docs], f"{BASE}/document", LICENCE, ATTRIBUTION,
            millesime, "EPSG:4326", compteurs=dict(compteurs))]
    if len(lot_docs) == 0:
        # Sans document (RNU : La Chapelle-aux-Naux et Rivarennes au 11/12/2026), aucun zonage
        # n'existe : la constructibilité s'apprécie au cas par cas. Zonage et prescriptions sont
        # INCONNUS (jamais « hors zone U » ni « sans prescription »).
        raison = (RAISON_RNU if rnu else RAISON_SANS_DOCUMENT)
        return lots + [Indisponible(c, raison, f"{BASE}/municipality?insee={ctx.insee}", par_nature=rnu)
                       for c in ("zone_urba", "prescription")]

    zones, prescriptions, bruts = [], [], [brut_docs]
    for doc in lot_docs.itertuples():
        brut, f = _recuperer(ctx, "zone-urba", {"partition": doc.partition}, f"zone-urba-{doc.partition}.json.gz",
                             partage=True)
        bruts.append(brut)
        g = _gdf(f)
        if len(g):
            g["document_id"] = doc.id
            zones.append(g)
        for nature in ("surf", "lin", "pct"):
            brut, f = _recuperer(ctx, f"prescription-{nature}", {"partition": doc.partition},
                                 f"prescription-{nature}-{doc.partition}.json.gz", partage=True)
            bruts.append(brut)
            g = _gdf(f)
            if len(g):
                g["document_id"] = doc.id
                g["nature_geom"] = nature
                prescriptions.append(g)

    z = gpd.GeoDataFrame(pd.concat(zones, ignore_index=True), crs=4326) if zones else _gdf([])
    z = ctx.garde_dans_commune(z.to_crs(2154)) if len(z) else z
    if len(z):
        z = z.assign(
            id_source=z["gid"].astype(str), code_insee=ctx.insee, famille=z["typezone"].map(famille_zone),
            reglement=z.get("nomfic"),
            url_reglement=[
                (u if isinstance(u, str) and u.strip() else (URL_FICHIER.format(id=d, nom=n) if n else None))
                for u, d, n in zip(z.get("urlfic", [None] * len(z)), z["document_id"], z.get("nomfic", [None] * len(z)))
            ],
            date_validation=z.get("datvalid"),
        )
    else:
        z = _vide(["id_source", "code_insee", "document_id", "partition", "libelle", "libelong", "typezone",
                   "famille", "reglement", "url_reglement", "date_validation"])
    lots.append(Lot("zone_urba", z, bruts, f"{BASE}/zone-urba", LICENCE, ATTRIBUTION, millesime, "EPSG:4326",
                    compteurs={**compteurs, "familles": z["famille"].value_counts().to_dict() if len(z) else {}}))

    p = gpd.GeoDataFrame(pd.concat(prescriptions, ignore_index=True), crs=4326) if prescriptions else _gdf([])
    p = ctx.garde_dans_commune(p.to_crs(2154)) if len(p) else p
    if len(p):
        p = p.assign(id_source=p["gid"].astype(str), code_insee=ctx.insee, fichier=p.get("nomfic"),
                     date_validation=p.get("datvalid"))
    else:
        p = _vide(["id_source", "code_insee", "document_id", "partition", "nature_geom", "typepsc", "stypepsc",
                   "libelle", "txt", "fichier", "date_validation"])
    lots.append(Lot("prescription", p, bruts[1:], f"{BASE}/prescription-*", LICENCE, ATTRIBUTION, millesime,
                    "EPSG:4326", compteurs={"par_nature": p["nature_geom"].value_counts().to_dict() if len(p) else {}}))
    return lots


def _extraire_sup(ctx: ContexteCommune) -> Lot:
    morceaux, bruts = [], []
    geom = json.dumps(ctx.bbox_geojson_wgs84())
    for nature, endpoint in (("surf", "assiette-sup-s"), ("lin", "assiette-sup-l"), ("pct", "assiette-sup-p")):
        brut, f = _recuperer(ctx, endpoint, {"geom": geom}, f"{endpoint}-{ctx.insee}.json.gz")
        bruts.append(brut)
        g = _gdf(f)
        if len(g):
            g["nature_geom"] = nature
            morceaux.append(g)
    s = gpd.GeoDataFrame(pd.concat(morceaux, ignore_index=True), crs=4326) if morceaux else _gdf([])
    s = ctx.garde_dans_commune(s.to_crs(2154)) if len(s) else s
    if len(s):
        s = s.assign(id_source=s["gid"].astype(str), code_insee=ctx.insee,
                     categorie=s["suptype"].astype(str).str.upper(), fichier=s.get("fichier"),
                     date_source=s.get("datesrcass"))
    else:
        s = _vide(["id_source", "code_insee", "categorie", "partition", "nature_geom", "idass", "nomass", "typeass",
                   "fichier", "date_source"])
    millesime = max((str(t)[:10] for t in s.get("gpu_timestamp", []) if t), default=None) if len(s) else None
    return Lot("servitude", s, bruts, f"{BASE}/assiette-sup-*", LICENCE, ATTRIBUTION_SUP, millesime, "EPSG:4326",
               compteurs={"par_categorie": s["categorie"].value_counts().to_dict() if len(s) else {}})


def _vide(colonnes: list[str]) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame({c: [] for c in colonnes}, geometry=[], crs=2154)

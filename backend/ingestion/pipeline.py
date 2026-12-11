"""Orchestration d'un import : brut + empreinte + date + licence -> transit -> contrôles ->
publication atomique (croisements et notes compris) -> journal.

Une source indisponible ou au format changé n'arrête pas l'import : sa couche est enregistrée
« indisponible » (ou « echec ») avec la raison, la version précédente éventuelle reste servie,
et la couverture la montre INCONNUE si aucune version n'existe.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Callable, Iterator

import geopandas as gpd
from shapely import wkb
from sqlalchemy import Engine, text

from ingestion import publication, staging
from ingestion.brut import Entrepot, SourceIndisponible
from ingestion.couches import COUCHES
from ingestion.parametres import CHUTE_VOLUME_MAX_PCT
from ingestion.sources import ContexteCommune, Indisponible, Lot
from ingestion.sources import bdtopo, cadastre, decoupage, dvf, georisques, gpu
from scoring import JeuDePoids

SOURCES = [decoupage, cadastre, bdtopo, gpu, georisques, dvf]


def _maintenant() -> datetime:
    return datetime.now(timezone.utc)


class Journal:
    """Étapes horodatées du job, affichées au fil de l'eau et rangées dans import_job.journal.

    Partagé par les communes importées en parallèle : une ligne affichée à la fois (sans verrou,
    deux fils écrivaient sur la même ligne du journal du rafraîchissement).
    """

    def __init__(self, sortie: Callable[[str], None] = print):
        self.etapes: list[dict[str, Any]] = []
        self.sortie = sortie
        self._verrou = threading.Lock()

    def noter(self, commune: str, etape: str, etat: str, duree: float, **infos: Any) -> None:
        resume = ", ".join(f"{k}={v}" for k, v in infos.items() if k in ("retenus", "rejets", "reparees", "raison"))
        with self._verrou:
            self.etapes.append({"commune": commune, "etape": etape, "etat": etat, "duree_s": round(duree, 2),
                                "fin": _maintenant().isoformat(), **infos})
            self.sortie(f"[{_maintenant():%H:%M:%S}] {commune} {etape:<24} {etat:<12} {duree:7.1f} s  {resume}")


# Couche que la source dit inexistante (commune au RNU : aucun zonage) : INCONNUE pour la note, pas une panne.
ABSENTE_PAR_NATURE = "absente_par_nature"
CLE_VERROU_IMPORT = 7_315_202_612  # pg_advisory_lock : un seul import (run, refresh) à la fois par base


class VerrouOccupe(Exception):
    """Un autre import tient déjà le verrou de la base."""


@contextmanager
def verrou_import(engine: Engine) -> Iterator[None]:
    """Verrou de session PostgreSQL tenu pendant tout l'import.

    Une tâche planifiée qui démarre pendant un import lancé à la main (ou l'inverse) s'arrête
    aussitôt (code 3) au lieu de publier les mêmes communes en même temps.
    """
    conn = engine.connect()
    try:
        pris = conn.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": CLE_VERROU_IMPORT}).scalar()
        conn.commit()  # le verrou de session survit ; aucune transaction ne reste ouverte
        if not pris:
            raise VerrouOccupe("un autre import est déjà en cours sur cette base (verrou pg_advisory_lock "
                               f"{CLE_VERROU_IMPORT}) ; réessayer après sa fin")
        try:
            yield
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": CLE_VERROU_IMPORT})
            conn.commit()
    finally:
        conn.close()


def ouvrir_job(engine: Engine, commande: str, communes: list[str]) -> int:
    with engine.begin() as conn:
        return conn.execute(text("INSERT INTO import_job (commande, communes) VALUES (:c, :k) RETURNING id"),
                            {"c": commande, "k": communes}).scalar_one()


def etat_du_job(bilans: dict[str, dict[str, Any]]) -> str:
    """État d'un import d'après celui de ses communes : un échec l'emporte, puis un import partiel."""
    etats = {b["etat"] for b in bilans.values()}
    return "echec" if "echec" in etats else ("partiel" if "partiel" in etats else "reussi")


def fermer_job(engine: Engine, job_id: int, etat: str, journal: Journal, erreurs: list, compteurs: dict) -> None:
    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE import_job SET fin = now(), etat = :etat, journal = CAST(:j AS jsonb),
                   erreurs = CAST(:e AS jsonb), compteurs = CAST(:c AS jsonb) WHERE id = :id
        """), {"etat": etat, "j": json.dumps(journal.etapes, ensure_ascii=False, default=str),
               "e": json.dumps(erreurs, ensure_ascii=False, default=str),
               "c": json.dumps(compteurs, ensure_ascii=False, default=str), "id": job_id})


def _empreinte(lot: Lot) -> str | None:
    """Empreinte d'une version : celle du fichier brut, ou celle des empreintes de ses fichiers."""
    shas = [b.sha256 for b in lot.brut]
    if not shas:
        return None
    return shas[0] if len(shas) == 1 else hashlib.sha256("".join(shas).encode()).hexdigest()


def _publiees(engine: Engine, insee: str) -> dict[str, dict[str, Any]]:
    """Version publiée de chaque couche de la commune : id, millésime, empreinte."""
    with engine.connect() as conn:
        lignes = conn.execute(text("""
            SELECT DISTINCT ON (couche) couche, id, millesime, empreinte_sha256 FROM source_version
            WHERE perimetre = :p AND etat = 'publiee' ORDER BY couche, id DESC
        """), {"p": insee}).all()
    return {c: {"version": i, "millesime": m, "empreinte": e} for c, i, m, e in lignes}


def _creer_version(engine: Engine, job_id: int, insee: str, lot: Lot | Indisponible, entrepot: Entrepot) -> int:
    couche = COUCHES[lot.couche]
    if isinstance(lot, Indisponible):
        valeurs = {"source": couche.source, "couche": lot.couche, "perimetre": insee, "url": lot.url,
                   "etat": "indisponible", "erreurs": json.dumps([{"raison": lot.raison}], ensure_ascii=False),
                   "job": job_id, "licence": None, "attribution": None, "fichier": None, "sha": None,
                   "octets": None, "millesime": None, "telecharge": _maintenant(), "crs": None, "compteurs": "{}"}
    else:
        chemins = [b.relatif(entrepot.racine) for b in lot.brut]
        shas = [b.sha256 for b in lot.brut]
        sha = _empreinte(lot)
        compteurs = {**lot.compteurs, "fichiers_bruts": dict(zip(chemins, shas)),
                     "depuis_cache": [b.relatif(entrepot.racine) for b in lot.brut if b.depuis_cache]}
        if lot.remarques:
            compteurs["remarques"] = lot.remarques
        valeurs = {"source": couche.source, "couche": lot.couche, "perimetre": insee, "url": lot.url,
                   "etat": "en_cours", "erreurs": "[]", "job": job_id, "licence": lot.licence,
                   "attribution": lot.attribution, "fichier": "; ".join(chemins), "sha": sha,
                   "octets": sum(b.octets for b in lot.brut), "millesime": lot.millesime,
                   "telecharge": min(b.telecharge_le for b in lot.brut) if lot.brut else _maintenant(),
                   "crs": lot.crs_source, "compteurs": json.dumps(compteurs, ensure_ascii=False, default=str)}
    with engine.begin() as conn:
        return conn.execute(text("""
            INSERT INTO source_version (source, couche, perimetre, url, licence, attribution, fichier_brut,
              empreinte_sha256, octets, millesime, telecharge_le, etat, crs_source, compteurs, erreurs, import_job_id)
            VALUES (:source, :couche, :perimetre, :url, :licence, :attribution, :fichier, :sha, :octets, :millesime,
              :telecharge, :etat, :crs, CAST(:compteurs AS jsonb), CAST(:erreurs AS jsonb), :job)
            RETURNING id
        """), valeurs).scalar_one()


def _maj_version(engine: Engine, version_id: int, etat: str, compteurs: dict | None = None,
                 erreurs: list | None = None) -> None:
    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE source_version SET etat = :etat,
              compteurs = compteurs || CAST(:c AS jsonb), erreurs = erreurs || CAST(:e AS jsonb)
            WHERE id = :id
        """), {"etat": etat, "c": json.dumps(compteurs or {}, ensure_ascii=False, default=str),
               "e": json.dumps(erreurs or [], ensure_ascii=False, default=str), "id": version_id})


def _chute_de_volume(engine: Engine, couche: str, insee: str, retenus: int) -> str | None:
    """Raison du refus si la couche perd trop de lignes par rapport à la version publiée.

    Un fichier tronqué ou une réponse partielle passe les contrôles ligne à ligne : seul le
    volume le trahit. Refusée, la couche garde sa version précédente (``version_precedente``).
    """
    with engine.connect() as conn:
        precedent = conn.execute(text("""
            SELECT (compteurs->'controles'->>'retenus')::int FROM source_version
            WHERE couche = :c AND perimetre = :p AND etat = 'publiee' ORDER BY id DESC LIMIT 1
        """), {"c": couche, "p": insee}).scalar()
    if not precedent or retenus >= precedent * (1 - CHUTE_VOLUME_MAX_PCT / 100):
        return None
    baisse = 100 * (precedent - retenus) / precedent
    return (f"chute de volume suspecte : {retenus} lignes retenues contre {precedent} publiées (-{baisse:.0f} %, "
            f"seuil {CHUTE_VOLUME_MAX_PCT} %) ; import refusé, version précédente conservée")


def _commune_en_base(engine: Engine, ctx: ContexteCommune) -> bool:
    with engine.connect() as conn:
        ligne = conn.execute(text("SELECT nom, code_epci, ST_AsBinary(geom) FROM commune WHERE code_insee = :i"),
                             {"i": ctx.insee}).first()
    if ligne is None:
        return False
    ctx.nom, ctx.code_epci = ligne[0], ligne[1]
    ctx.geom_l93 = wkb.loads(bytes(ligne[2]))
    ctx.geom_wgs84 = gpd.GeoSeries([ctx.geom_l93], crs=2154).to_crs(4326).iloc[0]
    return True


def importer_commune(engine: Engine, job_id: int, insee: str, entrepot: Entrepot, poids: JeuDePoids,
                     journal: Journal, sources: list | None = None, incremental: bool = False) -> dict[str, Any]:
    """Importe, contrôle et publie une commune.

    ``incremental`` (rafraîchissement) : une couche dont la source annonce le millésime déjà publié
    (``jeton`` du connecteur : cadastre, DVF) n'est pas téléchargée ; une couche téléchargée dont
    l'empreinte est celle de la version publiée n'est pas republiée. Les deux sont « inchangee ».
    Sans couche nouvelle, rien n'est republié : la version publiée reste servie telle quelle.
    """
    ctx = ContexteCommune(insee, entrepot)
    validees: dict[str, int] = {}
    bilan: dict[str, Any] = {"couches": {}, "etat": "reussi", "erreurs": []}
    publiees = _publiees(engine, insee) if incremental else {}
    for module in sources or SOURCES:
        t0 = time.perf_counter()
        nom_source = module.__name__.rsplit(".", 1)[-1]
        if "commune" not in module.COUCHES and ctx.geom_l93 is None and not _commune_en_base(engine, ctx):
            raison = "contour communal indisponible (API Découpage administratif) et absent de la base"
            for c in module.COUCHES:
                _creer_version(engine, job_id, insee, Indisponible(c, raison), entrepot)
                bilan["couches"][c] = {"etat": "indisponible", "raison": raison}
            bilan["etat"] = "echec"
            journal.noter(insee, nom_source, "indisponible", 0, raison=raison)
            continue
        if incremental and hasattr(module, "jeton") and all(c in publiees for c in module.COUCHES):
            try:
                jetons = module.jeton(ctx)
            except SourceIndisponible as exc:  # l'extraction qui suit dira si la source répond
                jetons = {}
                journal.noter(insee, nom_source, "jeton_illisible", time.perf_counter() - t0, raison=str(exc)[:160])
            if jetons and all(publiees[c]["millesime"] == jetons.get(c) for c in module.COUCHES):
                for c in module.COUCHES:
                    bilan["couches"][c] = {"etat": "inchangee", "version": publiees[c]["version"],
                                           "millesime": jetons[c], "controle": "millesime annonce par la source"}
                journal.noter(insee, nom_source, "inchangee", time.perf_counter() - t0,
                              raison=f"millésime {jetons[module.COUCHES[0]]} déjà publié : non téléchargé")
                continue
        try:
            elements = module.extraire(ctx)
        except SourceIndisponible as exc:
            elements = [Indisponible(c, str(exc)) for c in module.COUCHES]
        except Exception as exc:  # format changé, réponse inattendue : tracé, jamais silencieux
            elements = [Indisponible(c, f"format inattendu : {exc!r}") for c in module.COUCHES]
            bilan["erreurs"].append({"source": module.__name__, "trace": traceback.format_exc(limit=5)})
        duree_extraction = time.perf_counter() - t0
        for el in elements:
            t1 = time.perf_counter()
            publiee = publiees.get(el.couche)
            if (publiee and isinstance(el, Lot) and _empreinte(el) is not None
                    and _empreinte(el) == publiee["empreinte"]):
                bilan["couches"][el.couche] = {"etat": "inchangee", "version": publiee["version"],
                                               "controle": "empreinte identique a la version publiee"}
                journal.noter(insee, el.couche, "inchangee", duree_extraction,
                              raison="empreinte identique à la version publiée")
                duree_extraction = 0.0
                continue
            version_id = _creer_version(engine, job_id, insee, el, entrepot)
            if isinstance(el, Indisponible):
                etat = ABSENTE_PAR_NATURE if el.par_nature else "indisponible"
                bilan["couches"][el.couche] = {"etat": etat, "raison": el.raison, "version": version_id}
                journal.noter(insee, el.couche, etat, duree_extraction, raison=el.raison[:160])
                continue
            couche = COUCHES[el.couche]
            if el.donnees is None:  # couche d'information sans objets
                _maj_version(engine, version_id, "validee")
                validees[el.couche] = version_id
                bilan["couches"][el.couche] = {"etat": "validee", "version": version_id, **el.compteurs}
                journal.noter(insee, el.couche, "validee", duree_extraction)
                continue
            try:
                with engine.begin() as conn:
                    res = staging.charger(conn, couche, insee, el.donnees, ctx.emprise_wkt())
                etat = "validee"
                erreurs = [{"repare_ou_rejete": t} for t in res.traces]
                chute = _chute_de_volume(engine, el.couche, insee, res.retenus) if couche.non_vide else None
                if couche.non_vide and res.retenus == 0:
                    etat = "echec"
                    erreurs.append({"raison": "aucune ligne retenue : source vide ou format changé"})
                elif chute:
                    etat = "echec"
                    erreurs.append({"raison": chute})
                _maj_version(engine, version_id, etat, {"controles": res.compteurs()}, erreurs)
                if etat == "validee":
                    validees[el.couche] = version_id
                bilan["couches"][el.couche] = {"etat": etat, "version": version_id, **res.compteurs()}
                journal.noter(insee, el.couche, etat, duree_extraction + time.perf_counter() - t1,
                              retenus=res.retenus, rejets=res.rejets, reparees=res.reparees)
            except Exception as exc:
                _maj_version(engine, version_id, "echec", erreurs=[{"raison": repr(exc)}])
                bilan["couches"][el.couche] = {"etat": "echec", "raison": repr(exc), "version": version_id}
                bilan["erreurs"].append({"couche": el.couche, "trace": traceback.format_exc(limit=5)})
                journal.noter(insee, el.couche, "echec", time.perf_counter() - t1, raison=repr(exc)[:160])
            duree_extraction = 0.0

    mutation_inchangee = bilan["couches"].get("mutation", {}).get("etat") == "inchangee"
    if "mutation_parcelle" in validees and "mutation" not in validees and not mutation_inchangee:
        # Liens sans leurs mutations : non publiables, dit tel quel (jamais « validée » pour rien).
        raison = "couche mutation non validée : liens mutation-parcelle non publiés"
        _maj_version(engine, validees.pop("mutation_parcelle"), "echec", erreurs=[{"raison": raison}])
        bilan["couches"]["mutation_parcelle"] = {**bilan["couches"]["mutation_parcelle"], "etat": "echec",
                                                 "raison": raison}
    etats = {c["etat"] for c in bilan["couches"].values()}
    if bilan["etat"] != "echec" and etats - {"validee", "inchangee", ABSENTE_PAR_NATURE}:
        bilan["etat"] = "partiel"
    if ctx.geom_l93 is None:
        bilan["etat"] = "echec"
        return bilan
    if incremental and not validees:
        if etats <= {"inchangee", ABSENTE_PAR_NATURE}:
            bilan["etat"] = "inchangee"
        journal.noter(insee, "publication", "sans_objet", 0,
                      raison="aucune couche nouvelle : la version publiée reste servie")
        return bilan
    t0 = time.perf_counter()
    try:
        bilan["publication"] = publication.publier_commune(engine, job_id, insee, validees, poids)
        journal.noter(insee, "publication", "publiee", time.perf_counter() - t0)
    except Exception as exc:
        for version_id in validees.values():
            _maj_version(engine, version_id, "echec",
                         erreurs=[{"raison": f"publication annulée, version précédente conservée : {exc!r}"}])
        bilan["etat"] = "echec"
        bilan["erreurs"].append({"etape": "publication", "trace": traceback.format_exc(limit=8)})
        journal.noter(insee, "publication", "echec", time.perf_counter() - t0, raison=repr(exc)[:160])
    return bilan


def importer_communes(engine: Engine, job_id: int, communes: list[str], entrepot: Entrepot, poids: JeuDePoids,
                      journal: Journal, paralleles: int = 1, sources: list | None = None,
                      incremental: bool = False) -> dict[str, dict[str, Any]]:
    """Importe plusieurs communes, ``paralleles`` à la fois (fils d'exécution).

    Chaque commune garde sa propre transaction de publication : l'échec de l'une n'annule pas
    les autres. Les ressources communes (DVF départemental, zones d'un PLUi) sont partagées par
    ``Entrepot.memoiser``. Le gros du travail (téléchargements, croisements PostGIS) attend le
    réseau ou la base, d'où des fils plutôt que des processus.
    """
    def une(insee: str) -> dict[str, Any]:
        try:
            return importer_commune(engine, job_id, insee, entrepot, poids, journal, sources, incremental)
        except Exception as exc:  # défaut imprévu : la commune échoue, tracée, les autres continuent
            journal.noter(insee, "commune", "echec", 0, raison=repr(exc)[:160])
            return {"couches": {}, "etat": "echec",
                    "erreurs": [{"etape": "commune", "trace": traceback.format_exc(limit=8)}]}

    if paralleles <= 1 or len(communes) <= 1:
        return {insee: une(insee) for insee in communes}
    with ThreadPoolExecutor(max_workers=paralleles, thread_name_prefix="commune") as pool:
        return dict(zip(communes, pool.map(une, communes)))

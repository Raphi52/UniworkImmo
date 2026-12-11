"""Transit (schéma ``staging``) et contrôles avant publication.

Contrôles, dans l'ordre, chacun compté et tracé (rien n'est écarté en silence) :
1. types : chaque colonne est convertie vers son type déclaré ; une valeur illisible dans une
   colonne obligatoire rejette la ligne (``type_invalide:<col>``), ailleurs elle devient NULL et
   est comptée (``valeurs_illisibles``) ;
2. champs obligatoires vides -> rejet ``champ_obligatoire_absent:<col>`` ;
3. CRS : tout est reprojeté en EPSG:2154 avant chargement ; une couche sans CRS est refusée ;
   un objet hors de l'emprise de la commune (+ marge) est rejeté ``hors_emprise`` ;
4. géométrie absente ou vide -> rejet ; géométrie invalide (ST_IsValid) -> réparée par
   ST_MakeValid, avec trace (identifiant + raison ST_IsValidReason) ; une surface qui ne
   contient plus de polygone après réparation -> rejet ``geometrie_non_surfacique`` ;
5. doublons sur la clé de la couche -> la première occurrence est gardée, les autres rejetées.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from sqlalchemy import Connection, text

from ingestion.couches import Couche
from ingestion.parametres import MARGE_EMPRISE_M, SRID_STOCKAGE

MAX_TRACES = 200


@dataclass
class ResultatControle:
    table: str
    lus: int = 0
    retenus: int = 0
    reparees: int = 0
    rejets: dict[str, int] = field(default_factory=dict)
    valeurs_illisibles: dict[str, int] = field(default_factory=dict)
    traces: list[dict[str, Any]] = field(default_factory=list)

    def compteurs(self) -> dict[str, Any]:
        return {
            "lus": self.lus,
            "retenus": self.retenus,
            "geometries_reparees": self.reparees,
            "rejets": self.rejets,
            "valeurs_illisibles": self.valeurs_illisibles,
        }


def nom_table(couche: str, perimetre: str) -> str:
    return f"{couche}_{perimetre}".lower()


# --- conversion de types ------------------------------------------------------------------

def _scalaire(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if v is pd.NaT:
        return None
    if isinstance(v, np.generic):
        v = v.item()
        if isinstance(v, float) and math.isnan(v):
            return None
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    return v


def _convertir(valeur: Any, type_sql: str) -> tuple[Any, bool]:
    """(valeur convertie, lisible). Une valeur vide est lisible et vaut None."""
    v = _scalaire(valeur)
    if v is None or (isinstance(v, str) and v.strip() == "" and type_sql != "text"):
        return None, True
    try:
        if type_sql == "text":
            return str(v), True
        if type_sql == "integer":
            f = float(v)
            if not f.is_integer():
                return None, False
            return int(f), True
        if type_sql == "double precision":
            f = float(str(v).replace(",", "."))
            return (None, False) if math.isnan(f) else (f, True)
        if type_sql == "numeric":  # décimal exact (prix) : jamais de flottant binaire
            d = Decimal(str(v).replace(",", "."))
            return (None, False) if not d.is_finite() else (d, True)
        if type_sql == "boolean":
            if isinstance(v, bool):
                return v, True
            s = str(v).strip().lower()
            if s in ("true", "t", "1", "oui", "yes"):
                return True, True
            if s in ("false", "f", "0", "non", "no"):
                return False, True
            return None, False
        if type_sql == "date":
            if isinstance(v, datetime):
                return v.date(), True
            if isinstance(v, date):
                return v, True
            return date.fromisoformat(str(v)[:10]), True
        if type_sql == "timestamptz":
            if isinstance(v, datetime):
                return v, True
            return datetime.fromisoformat(str(v).replace("Z", "+00:00")), True
        if type_sql == "text[]":
            if isinstance(v, (list, tuple)):
                return [str(x) for x in v], True
            return None, False
    except (ValueError, TypeError, InvalidOperation):
        return None, False
    raise ValueError(f"type non géré : {type_sql}")


# --- chargement ---------------------------------------------------------------------------

def charger(conn: Connection, couche: Couche, perimetre: str, donnees: pd.DataFrame,
            emprise_wkt: str | None) -> ResultatControle:
    """Crée ``staging.<couche>_<perimetre>``, y copie les lignes, puis applique les contrôles."""
    table = nom_table(couche.nom, perimetre)
    res = ResultatControle(table=f"staging.{table}")
    colonnes = list(couche.colonnes)

    geoms: list[str | None] = []
    if couche.geom:
        if not isinstance(donnees, gpd.GeoDataFrame):
            raise ValueError(f"{couche.nom} : géométrie attendue")
        if donnees.crs is None:
            raise ValueError(f"{couche.nom} : couche sans système de coordonnées (format changé ?)")
        if donnees.crs.to_epsg() != SRID_STOCKAGE:
            donnees = donnees.to_crs(SRID_STOCKAGE)
        g = np.asarray(donnees.geometry.values, dtype=object)
        vides = shapely.is_missing(g) | shapely.is_empty(g)
        g = shapely.force_2d(g)  # BD TOPO livre des altitudes (Z) : stockage et calculs en 2D
        g = shapely.set_srid(g, SRID_STOCKAGE)
        hexa = shapely.to_wkb(g, hex=True, include_srid=True)
        geoms = [None if vide else h for h, vide in zip(hexa, vides)]

    lignes: list[list[Any]] = []
    rejets_types: list[str | None] = []
    for i, rec in enumerate(donnees[colonnes].itertuples(index=False, name=None)):
        ligne: list[Any] = []
        rejet: str | None = None
        for col, val in zip(colonnes, rec):
            conv, lisible = _convertir(val, couche.colonnes[col])
            if not lisible:
                if col in couche.obligatoires and rejet is None:
                    rejet = f"type_invalide:{col}"
                else:
                    res.valeurs_illisibles[col] = res.valeurs_illisibles.get(col, 0) + 1
            ligne.append(conv)
        if couche.geom:
            ligne.append(geoms[i])
        lignes.append(ligne)
        rejets_types.append(rejet)
    res.lus = len(lignes)

    defs = ", ".join(f'"{c}" {t}' for c, t in couche.colonnes.items())
    geom_def = f", geom geometry(Geometry, {SRID_STOCKAGE})" if couche.geom else ""
    conn.execute(text(f'DROP TABLE IF EXISTS staging."{table}"'))
    conn.execute(text(
        f'CREATE TABLE staging."{table}" (_rang bigserial PRIMARY KEY, {defs}{geom_def}, '
        f"_rejet text, _reparee boolean NOT NULL DEFAULT false, _raison_reparation text)"
    ))
    noms = ", ".join(f'"{c}"' for c in colonnes) + (", geom" if couche.geom else "") + ", _rejet"
    raw = conn.connection.dbapi_connection
    with raw.cursor() as cur:
        with cur.copy(f'COPY staging."{table}" ({noms}) FROM STDIN') as copie:
            copie.set_types([couche.colonnes[c] for c in colonnes] + (["text"] if couche.geom else []) + ["text"])
            for ligne, rejet in zip(lignes, rejets_types):
                copie.write_row(ligne + [rejet])

    _controler(conn, couche, table, emprise_wkt, res)
    return res


def _rejeter(conn: Connection, table: str, condition: str, raison: str, params: dict | None = None) -> None:
    conn.execute(
        text(f'UPDATE staging."{table}" SET _rejet = :raison WHERE _rejet IS NULL AND ({condition})'),
        {"raison": raison, **(params or {})},
    )


def _controler(conn: Connection, couche: Couche, table: str, emprise_wkt: str | None,
               res: ResultatControle) -> None:
    for col in couche.obligatoires:
        _rejeter(conn, table, f'"{col}" IS NULL', f"champ_obligatoire_absent:{col}")

    if couche.geom:
        if couche.geom_obligatoire:
            _rejeter(conn, table, "geom IS NULL OR ST_IsEmpty(geom)", "geometrie_absente")
        else:
            # Géométrie facultative vide (en WKB, un point vide s'écrit NaN NaN) : NULL, ligne gardée.
            conn.execute(text(f'UPDATE staging."{table}" SET geom = NULL WHERE geom IS NOT NULL AND ST_IsEmpty(geom)'))
        _rejeter(conn, table, f"geom IS NOT NULL AND ST_SRID(geom) <> {SRID_STOCKAGE}", "crs_inattendu")
        if emprise_wkt:
            _rejeter(
                conn, table,
                "geom IS NOT NULL AND NOT ST_Intersects(geom, ST_Expand(ST_GeomFromText(:emprise, 2154), :marge))",
                "hors_emprise", {"emprise": emprise_wkt, "marge": MARGE_EMPRISE_M},
            )
        # Réparation tracée des géométries invalides.
        conn.execute(text(
            f'UPDATE staging."{table}" SET _raison_reparation = ST_IsValidReason(geom), '
            f"_reparee = true, geom = ST_MakeValid(geom) "
            f"WHERE _rejet IS NULL AND geom IS NOT NULL AND NOT ST_IsValid(geom)"
        ))
        if couche.geom == "MULTIPOLYGON":
            conn.execute(text(
                f'UPDATE staging."{table}" SET geom = ST_Multi(ST_CollectionExtract(geom, 3)) '
                f"WHERE _rejet IS NULL AND geom IS NOT NULL AND GeometryType(geom) <> 'MULTIPOLYGON'"
            ))
            _rejeter(conn, table, "geom IS NOT NULL AND ST_IsEmpty(geom)", "geometrie_non_surfacique")
        elif couche.geom == "POINT":
            _rejeter(conn, table, "geom IS NOT NULL AND GeometryType(geom) <> 'POINT'", "geometrie_non_ponctuelle")

    if couche.cle:
        exprs = ", ".join(
            "md5(ST_AsEWKB(geom)::text)" if c == "_geom" else f'"{c}"' for c in couche.cle
        )
        conn.execute(text(
            f'UPDATE staging."{table}" t SET _rejet = \'doublon\' FROM ('
            f'  SELECT _rang, row_number() OVER (PARTITION BY {exprs} ORDER BY _rang) AS n '
            f'  FROM staging."{table}" WHERE _rejet IS NULL) d '
            f"WHERE t._rang = d._rang AND d.n > 1"
        ))

    lignes = conn.execute(text(
        f'SELECT coalesce(_rejet, \'\'), count(*), count(*) FILTER (WHERE _reparee) '
        f'FROM staging."{table}" GROUP BY 1'
    )).all()
    for rejet, n, reparees in lignes:
        if rejet:
            res.rejets[rejet] = int(n)
        else:
            res.retenus = int(n)
            res.reparees = int(reparees)
    cle_trace = next((c for c in ("id", "id_source", "mutation_id") if c in couche.colonnes), None)
    expr_cle = f'"{cle_trace}"::text' if cle_trace else "_rang::text"
    traces = conn.execute(text(
        f"SELECT {expr_cle}, _raison_reparation, _rejet FROM staging.\"{table}\" "
        f"WHERE _reparee OR _rejet IS NOT NULL ORDER BY _rang LIMIT {MAX_TRACES}"
    )).all()
    res.traces = [
        {"cle": c, "reparation": r, "rejet": j} for c, r, j in traces
    ]

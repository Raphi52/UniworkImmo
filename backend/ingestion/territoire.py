"""Territoire de recette : communes tirées du référentiel administratif, jamais codées en dur.

Deux fichiers par territoire, dans ``config/territoire/`` (versionnés) :

- ``<nom>.definition.json`` — écrit à la main d'après le dossier de transmission : les
  intercommunalités par leur NOM (et le nombre de communes annoncé), les paliers de montée en
  charge (communes nommées ou intercommunalités) ;
- ``<nom>.json`` — le jeu de recette, produit par ``python -m ingestion territoire construire`` :
  date de constitution, codes SIREN des EPCI et codes INSEE (texte) lus dans l'API Découpage
  administratif, écarts constatés avec le dossier, paliers résolus en codes INSEE, empreinte.

Les traitements (``run``, ``refresh``) lisent le jeu de recette ; le reconstruire puis relire son
diff git montre tout changement de rattachement.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from db.config import RACINE_DEPOT
from ingestion.parametres import USER_AGENT

DOSSIER = RACINE_DEPOT / "config" / "territoire"
TERRITOIRE_DEFAUT = "scot-tourangeau"
API = "https://geo.api.gouv.fr"
LICENCE = "Licence Ouverte 2.0 (Etalab)"
ATTRIBUTION = "API Découpage administratif (geo.api.gouv.fr) — INSEE, IGN Admin Express"


class TerritoireInvalide(Exception):
    """Définition incohérente avec le référentiel (EPCI introuvable, commune inconnue...)."""


def normaliser(nom: str) -> str:
    """Nom comparable : minuscules, sans accents, apostrophes et tirets unifiés, espaces réduits."""
    s = nom.replace("’", "'").replace("-", " ")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return " ".join(s.split())


def _get(client: httpx.Client, chemin: str, params: dict[str, str], requetes: list[str]) -> Any:
    rep = client.get(f"{API}{chemin}", params=params)
    rep.raise_for_status()
    requetes.append(str(rep.url))
    return rep.json()


def construire(definition: dict[str, Any], client: httpx.Client | None = None,
               maintenant: datetime | None = None) -> dict[str, Any]:
    """Résout la définition dans le référentiel administratif et rend le jeu de recette."""
    client = client or httpx.Client(timeout=60, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
    maintenant = maintenant or datetime.now(timezone.utc).astimezone()
    requetes: list[str] = []
    dep = definition["departement"]
    epcis = _get(client, "/epcis", {"codeDepartement": dep, "fields": "nom,code,population"}, requetes)

    intercos, communes, ecarts = [], {}, []
    for voulu in definition["intercommunalites"]:
        cible = normaliser(voulu["nom"])
        trouves = [e for e in epcis if cible in normaliser(e["nom"])]
        if len(trouves) != 1:
            raise TerritoireInvalide(
                f"intercommunalité {voulu['nom']!r} : {len(trouves)} correspondance(s) dans le département {dep} "
                f"({[e['nom'] for e in trouves]})")
        epci = trouves[0]
        membres = _get(client, f"/epcis/{epci['code']}/communes",
                       {"fields": "nom,code,codeEpci,codeDepartement,population"}, requetes)
        for c in membres:
            communes[c["code"]] = {"code_insee": str(c["code"]), "nom": c["nom"], "code_epci": epci["code"],
                                   "epci": epci["nom"], "population": c.get("population")}
        annonce = voulu.get("communes_annoncees")
        if annonce is not None and annonce != len(membres):
            ecarts.append(f"{epci['nom']} : {len(membres)} communes constatées pour {annonce} annoncées")
        intercos.append({"nom_dossier": voulu["nom"], "nom": epci["nom"], "code_siren": epci["code"],
                         "population": epci.get("population"), "communes_annoncees": annonce,
                         "communes_constatees": len(membres)})

    total_annonce = definition.get("total_annonce")
    if total_annonce is not None and total_annonce != len(communes):
        ecarts.append(f"total : {len(communes)} communes constatées pour {total_annonce} annoncées")

    liste = sorted(communes.values(), key=lambda c: c["code_insee"])
    par_nom = {normaliser(c["nom"]): c["code_insee"] for c in liste}
    par_epci = {i["nom_dossier"]: [c["code_insee"] for c in liste if c["code_epci"] == i["code_siren"]]
                for i in intercos}
    paliers = []
    for p in definition["paliers"]:
        if "communes" in p:
            inconnues = [n for n in p["communes"] if normaliser(n) not in par_nom]
            if inconnues:
                raise TerritoireInvalide(f"palier {p['code']} : commune(s) hors du territoire {inconnues}")
            codes = sorted({par_nom[normaliser(n)] for n in p["communes"]})
        elif p.get("intercommunalites") == "toutes":
            codes = [c["code_insee"] for c in liste]
        else:
            manquantes = [n for n in p["intercommunalites"] if n not in par_epci]
            if manquantes:
                raise TerritoireInvalide(f"palier {p['code']} : intercommunalité(s) non définie(s) {manquantes}")
            codes = sorted({c for n in p["intercommunalites"] for c in par_epci[n]})
        paliers.append({"code": p["code"], "libelle": p["libelle"], "nb_communes": len(codes), "communes": codes})

    codes = [c["code_insee"] for c in liste]
    return {
        "nom": definition["nom"],
        "libelle": definition["libelle"],
        "version": maintenant.date().isoformat(),
        "constitue_le": maintenant.isoformat(timespec="seconds"),
        "source": {"api": API, "attribution": ATTRIBUTION, "licence": LICENCE, "requetes": requetes},
        "perimetre": {"departement": dep, "intercommunalites": intercos, "total_annonce": total_annonce,
                      "total_constate": len(liste), "ecarts": ecarts},
        "empreinte_codes": hashlib.sha256(",".join(codes).encode()).hexdigest(),
        "communes": liste,
        "paliers": paliers,
    }


@dataclass(frozen=True)
class Territoire:
    nom: str
    version: str
    communes: list[dict[str, Any]]
    paliers: dict[str, list[str]]
    chemin: Path

    @property
    def codes(self) -> list[str]:
        return [c["code_insee"] for c in self.communes]

    def palier(self, code: str | None) -> list[str]:
        if code is None:
            return self.codes
        if code not in self.paliers:
            raise TerritoireInvalide(f"palier {code!r} inconnu (disponibles : {', '.join(self.paliers)})")
        return self.paliers[code]

    def par_population(self, codes: list[str]) -> list[str]:
        population = {c["code_insee"]: c.get("population") or 0 for c in self.communes}
        return sorted(codes, key=lambda c: (-population.get(c, 0), c))

    def nom_commune(self, insee: str) -> str:
        return next((c["nom"] for c in self.communes if c["code_insee"] == insee), insee)


def chemin_definition(nom: str) -> Path:
    return DOSSIER / f"{nom}.definition.json"


def chemin_recette(nom: str) -> Path:
    return DOSSIER / f"{nom}.json"


def charger(nom: str = TERRITOIRE_DEFAUT, dossier: Path | None = None) -> Territoire:
    chemin = (dossier or DOSSIER) / f"{nom}.json"
    if not chemin.exists():
        raise TerritoireInvalide(f"{chemin} absent : lancer 'python -m ingestion territoire construire'")
    d = json.loads(chemin.read_text(encoding="utf-8"))
    codes = [c["code_insee"] for c in d["communes"]]
    if hashlib.sha256(",".join(codes).encode()).hexdigest() != d["empreinte_codes"]:
        raise TerritoireInvalide(f"{chemin} : empreinte des codes incohérente (fichier modifié à la main ?)")
    return Territoire(d["nom"], d["version"], d["communes"], {p["code"]: p["communes"] for p in d["paliers"]}, chemin)


def ecrire(recette: dict[str, Any], chemin: Path) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(recette, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

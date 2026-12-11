"""Composantes de la note : fonctions pures, sans base ni réseau.

Chaque composante rend un état à trois valeurs — ``present``, ``absent`` (non identifié),
``inconnu`` (donnée manquante) — un score dans [0, 1] arrondi à 4 décimales, la valeur
mesurée et une explication lisible. Un état ``inconnu`` n'est jamais traité comme « pas de
contrainte » : son score est 0 et la note lui applique la pénalité du jeu de poids.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from scoring.nombres import fr, m2, pct

PRESENT, ABSENT, INCONNU = "present", "absent", "inconnu"
FAMILLES_CONSTRUCTIBLES = ("U", "AU")


@dataclass(frozen=True)
class Composante:
    cle: str
    etat: str
    score: float
    valeur: float | None
    unite: str
    explication: str

    def stockee(self) -> dict[str, Any]:
        return {"etat": self.etat, "score": self.score, "valeur": self.valeur, "unite": self.unite}


@dataclass(frozen=True)
class Intersection:
    """Une ligne de croisement parcelle x objet (zone, bâtiment, zone de risque)."""

    categorie: str  # famille de zone, origine du bâti, ou niveau de risque
    libelle: str
    m2: float
    pct: float
    etat: str  # recouvrement | contact


@dataclass(frozen=True)
class EntreeParcelle:
    parcelle_id: str
    contenance_m2: int | None
    surface_geom_m2: float
    compacite: float | None
    zonage_connu: bool
    zones: list[Intersection] = field(default_factory=list)
    bati_connu: bool = False
    bati: list[Intersection] = field(default_factory=list)
    bati_emprise_m2: float = 0.0  # union des bâtiments en recouvrement (cadastre + BD TOPO)
    risque_connu: bool = False
    risques: list[Intersection] = field(default_factory=list)
    marche_connu: bool = False
    ventes_fiables_proches: int = 0
    prix_m2_median: float | None = None


def arrondi_score(x: float) -> float:
    return round(min(1.0, max(0.0, x)) + 0.0, 4)


def dans_bornes(valeur: float | None, mini: float, maxi: float) -> bool:
    """Bornes INCLUSES : 500 et 5 000 m² sont dans [500, 5 000]."""
    return valeur is not None and mini <= valeur <= maxi


def score_surface(su: float, p: dict[str, Any]) -> float:
    mini, maxi, nul = float(p["surface_min_m2"]), float(p["surface_max_m2"]), float(p["surface_nulle_au_dela_m2"])
    if su <= 0:
        return 0.0
    if dans_bornes(su, mini, maxi):
        return 1.0
    if su < mini:
        return arrondi_score(su / mini)
    return arrondi_score(1.0 - (su - maxi) / (nul - maxi))


def surface_utile(e: EntreeParcelle, p: dict[str, Any]) -> Composante:
    recouvrements = [z for z in e.zones if z.etat == "recouvrement"]
    # Commune sans document (RNU) : zonage non disponible -> INCONNU (constructibilité au cas par cas,
    # jamais « aucune zone U ou AU »). Voir ingestion.sources.gpu.
    if not e.zonage_connu:
        return Composante("surface_utile", INCONNU, 0.0, None, "m²",
                          "zonage d'urbanisme non disponible pour la commune")
    if not recouvrements:
        return Composante("surface_utile", INCONNU, 0.0, None, "m²",
                          "parcelle hors de toute zone du document d'urbanisme chargé")
    su = round(sum(z.m2 for z in recouvrements if z.categorie in FAMILLES_CONSTRUCTIBLES), 1)
    part = round(sum(z.pct for z in recouvrements if z.categorie in FAMILLES_CONSTRUCTIBLES), 1)
    detail = ", ".join(f"{z.libelle} ({z.categorie}) {pct(z.pct)}" for z in recouvrements)
    if su <= 0:
        return Composante("surface_utile", ABSENT, 0.0, 0.0, "m²",
                          f"aucune surface en zone U ou AU ; zonage : {detail}")
    mini, maxi = p["surface_min_m2"], p["surface_max_m2"]
    position = "dans" if dans_bornes(su, mini, maxi) else "hors de"
    return Composante(
        "surface_utile", PRESENT, score_surface(su, p), su, "m²",
        f"{m2(su, 1)} en zone U/AU ({pct(part)} de la parcelle), {position} la fourchette "
        f"de {fr(mini, 0)} à {m2(maxi)} (bornes incluses) ; zonage : {detail}",
    )


def absence_bati(e: EntreeParcelle, p: dict[str, Any]) -> Composante:
    if not e.bati_connu:
        return Composante("absence_bati", INCONNU, 0.0, None, "% emprise",
                          "aucune source de bâti disponible (cadastre, BD TOPO)")
    recouvrements = [b for b in e.bati if b.etat == "recouvrement"]
    contacts = sum(1 for b in e.bati if b.etat == "contact")
    note_contact = f" ; {contacts} bâtiment(s) en simple contact ignoré(s)" if contacts else ""
    if not recouvrements:
        return Composante("absence_bati", ABSENT, 1.0, 0.0, "% emprise",
                          "aucun bâtiment identifié sur la parcelle" + note_contact)
    part = 100.0 * e.bati_emprise_m2 / e.surface_geom_m2 if e.surface_geom_m2 > 0 else 100.0
    part = round(part, 1)
    seuil = float(p["bati_part_annulante_pct"])
    origines = sorted({b.categorie for b in recouvrements})
    return Composante(
        "absence_bati", PRESENT, arrondi_score(1.0 - part / seuil), part, "% emprise",
        f"{len(recouvrements)} bâtiment(s) identifié(s) ({', '.join(origines)}), emprise "
        f"{m2(e.bati_emprise_m2)} soit {pct(part)} de la parcelle (score nul à {pct(seuil, 0)})" + note_contact,
    )


def risques(e: EntreeParcelle, p: dict[str, Any]) -> Composante:
    if not e.risque_connu:
        return Composante("risques", INCONNU, 0.0, None, "niveau",
                          "aucune cartographie des zones inondables ne couvre la commune")
    scores = p["risque_score_par_niveau"]
    recouvrements = [r for r in e.risques if r.etat == "recouvrement"]
    contacts = [r for r in e.risques if r.etat == "contact"]
    note_contact = (
        " ; simple contact (sous le seuil de bruit) avec : " + ", ".join(sorted({r.libelle for r in contacts}))
        if contacts else ""
    )
    if not recouvrements:
        return Composante("risques", ABSENT, 1.0, None, "niveau",
                          "hors zone inondable identifiée" + note_contact)
    pire = min(recouvrements, key=lambda r: float(scores.get(r.categorie, 0.0)))
    liste = ", ".join(f"{r.libelle} {pct(r.pct)}" for r in sorted(recouvrements, key=lambda r: -r.pct))
    return Composante(
        "risques", PRESENT, arrondi_score(float(scores.get(pire.categorie, 0.0))), round(pire.pct, 1), "% parcelle",
        f"en zone inondable : {liste} ; niveau retenu « {pire.categorie} »" + note_contact,
    )


def forme(e: EntreeParcelle, p: dict[str, Any]) -> Composante:
    if e.compacite is None:
        return Composante("forme", INCONNU, 0.0, None, "compacité", "géométrie de parcelle inexploitable")
    ref = float(p["compacite_reference"])
    return Composante(
        "forme", PRESENT, arrondi_score(e.compacite / ref), round(e.compacite, 3), "compacité",
        f"compacité {fr(e.compacite, 3)} (carré = {fr(ref, 3)}, disque = 1)",
    )


def marche(e: EntreeParcelle, p: dict[str, Any]) -> Composante:
    rayon = p["marche_rayon_m"]
    if not e.marche_connu:
        return Composante("marche", INCONNU, 0.0, None, "ventes", "transactions DVF non disponibles")
    n = e.ventes_fiables_proches
    if n == 0:
        return Composante("marche", ABSENT, 0.0, 0.0, "ventes",
                          f"aucune vente de terrain nu à lien fiable à moins de {fr(rayon, 0)} m")
    prix = f", prix médian {fr(e.prix_m2_median, 0)} €/m²" if e.prix_m2_median is not None else ""
    return Composante(
        "marche", PRESENT, arrondi_score(n / float(p["marche_ventes_pour_score_max"])), float(n), "ventes",
        f"{n} vente(s) de terrain nu à lien fiable à moins de {fr(rayon, 0)} m{prix}",
    )


TOUTES = (surface_utile, absence_bati, risques, forme, marche)

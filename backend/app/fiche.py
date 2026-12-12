"""Fiche parcelle : tout ce que la base sait d'une parcelle, avec provenance, et un verdict en trois lignes.

Le verdict est un RÉSUMÉ des données, pas un avis de constructibilité : la troisième ligne dit
toujours ce qui reste à vérifier (dossier, page 9 : une zone U/AU n'est pas une preuve de
constructibilité).
"""

from __future__ import annotations

import json
import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import Connection, text

from app.recherche import POIDS_DEFAUT, criteres_connus, version_donnees
from scoring.nombres import fr, m2, pct
from scoring.note import calculer_note
from scoring.poids import JeuDePoids

SQL_PARCELLE = """
SELECT p.id, p.code_insee, co.nom AS commune, p.prefixe, p.section, p.numero, p.contenance_m2, p.surface_geom_m2,
       ST_AsGeoJSON(ST_Transform(p.geom, 4326), 7) AS geojson,
       ST_X(pt.c) AS lon, ST_Y(pt.c) AS lat,
       pn.note, pn.composantes, pn.detail, pn.calcule_le
FROM parcelle p JOIN commune co ON co.code_insee = p.code_insee
LEFT JOIN parcelle_note pn ON pn.parcelle_id = p.id AND pn.poids_version = :pv
CROSS JOIN LATERAL (SELECT ST_Transform(ST_PointOnSurface(p.geom), 4326) AS c) pt
WHERE p.id = :id
"""

SQL_ZONES = """
SELECT zu.libelle, zu.libelong, pz.famille, zu.typezone, pz.intersection_m2, pz.part_pct, pz.etat, zu.reglement,
       zu.url_reglement, zu.date_validation,
       d.id AS doc_id, d.type_document, coalesce(d.grid_titre, d.grid_nom) AS doc_titre, d.url AS doc_url,
       d.date_version AS doc_date
FROM parcelle_zone pz JOIN zone_urba zu ON zu.id = pz.zone_id
LEFT JOIN document_urbanisme d ON d.id = zu.document_id
WHERE pz.parcelle_id = :id
ORDER BY pz.etat DESC, pz.part_pct DESC, zu.libelle
"""

SQL_CONTRAINTES = """
SELECT c.type_objet, c.categorie, c.niveau, c.intersection_m2, c.part_pct, c.longueur_m, c.etat,
       coalesce(r.libelle, sv.nomass, ps.libelle, ps.txt) AS libelle,
       coalesce(r.date_source, sv.date_source, ps.date_validation) AS date_source
FROM parcelle_contrainte c
LEFT JOIN zone_risque r ON c.type_objet = 'zone_risque' AND r.id = c.objet_id
LEFT JOIN servitude sv ON c.type_objet = 'servitude' AND sv.id = c.objet_id
LEFT JOIN prescription ps ON c.type_objet = 'prescription' AND ps.id = c.objet_id
WHERE c.parcelle_id = :id
ORDER BY c.type_objet, (c.etat = 'contact'), c.part_pct DESC NULLS LAST, c.longueur_m DESC NULLS LAST, c.categorie
"""

SQL_BATI = """
SELECT pb.origine, b.nature, pb.intersection_m2, pb.part_pct, pb.etat, b.date_source
FROM parcelle_batiment pb JOIN batiment b ON b.id = pb.batiment_id
WHERE pb.parcelle_id = :id
ORDER BY (pb.etat = 'contact'), pb.intersection_m2 DESC
"""

SQL_VENTES = """
SELECT m.id, m.date_mutation, m.nature_mutation, m.valeur_fonciere, m.nb_parcelles, mp.qualite_lien,
       mp.surface_terrain_m2, m.prix_m2_terrain, m.types_locaux
FROM mutation_parcelle mp JOIN mutation m ON m.id = mp.mutation_id
WHERE mp.parcelle_id = :id
ORDER BY m.date_mutation DESC, m.id
"""


def _f(x: Any, n: int = 1) -> float | None:
    return None if x is None else round(float(x), n)


def _vente(l: Any) -> dict[str, Any]:
    avertissement = None
    if l.nb_parcelles > 1:
        avertissement = (f"prix global d'une vente de {l.nb_parcelles} parcelles : ce n'est pas le prix de "
                         "cette parcelle")
    elif l.qualite_lien == "avec_bati":
        avertissement = "vente avec bâti : prix non comparable à un terrain nu"
    elif l.qualite_lien == "surface_inconnue":
        avertissement = "surface de terrain inconnue : pas de prix au m²"
    return {
        "mutation_id": l.id, "date": l.date_mutation, "nature": l.nature_mutation,
        "valeur_fonciere": _f(l.valeur_fonciere, 2), "nb_parcelles": l.nb_parcelles, "qualite_lien": l.qualite_lien,
        "surface_terrain_m2": _f(l.surface_terrain_m2),
        # Le prix au m² n'est rendu que pour un lien fiable (mono-parcelle, terrain nu, surface connue).
        "prix_m2_terrain": _f(l.prix_m2_terrain, 2) if l.qualite_lien == "fiable" else None,
        "types_locaux": list(l.types_locaux or []), "avertissement": avertissement,
    }


def _contrainte(l: Any) -> dict[str, Any]:
    return {"type": l.type_objet, "categorie": l.categorie, "niveau": l.niveau, "libelle": l.libelle,
            "intersection_m2": _f(l.intersection_m2), "part_pct": _f(l.part_pct), "longueur_m": _f(l.longueur_m),
            "etat": l.etat, "date_source": l.date_source}


PENALITE = re.compile(r"pénalité de [0-9]+(?:[.,][0-9]+)? points")
# Niveaux de zone inondable (zone_risque.niveau) en clair, du plus au moins contraignant (scores de defaut-v1).
NIVEAUX_INONDATION = [("frequent", "crue fréquente"), ("moyen", "crue moyenne"), ("perimetre", "périmètre de PPRI"),
                      ("extreme", "crue extrême")]


def _reponderer(note: float, comp: dict, detail: list[dict], poids: JeuDePoids) -> tuple[float, list[dict]]:
    """Note et détail sous un autre jeu de poids, depuis les composantes stockées (formule de ``scoring.note``).

    Seules la pondération, les points et la pénalité des critères INCONNUS changent : l'état, la
    valeur, le score, la source et la date de chaque ligne restent ceux calculés à l'import.
    """
    if poids is POIDS_DEFAUT:
        return note, detail
    lignes = []
    for d in detail:
        cle = d.get("critere")
        if cle not in poids.ponderations:
            lignes.append(d)
            continue
        if d.get("etat") == "inconnu":
            points = -poids.penalite_inconnu
            libelle = PENALITE.sub(f"pénalité de {fr(poids.penalite_inconnu, 2)} points", d.get("libelle") or "")
        else:
            points = (poids.ponderations[cle] * Decimal(str(d.get("score") or 0))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP)
            libelle = d.get("libelle")
        lignes.append({**d, "ponderation": float(poids.ponderations[cle]), "points": float(points),
                       "libelle": libelle})
    return float(calculer_note(comp, poids)), lignes


def _zone_en_clair(z: dict) -> str:
    """« UP « Zone d'intérêt paysager… » 100 % » : le code du PLU suivi de son libellé long quand la source le donne."""
    nom = z["libelle"] or z["famille"]
    if z.get("libelong"):
        nom += f" « {z['libelong']} »"
    return f"{nom} {pct(z['part_pct'], 0)}"


def _verdict(p: Any, note_valeur: float | None, poids: JeuDePoids, comp: dict, zones: list[dict],
             risques: list[dict], servitudes: list[dict], bati: dict, ventes: dict,
             criteres: dict[str, bool]) -> list[str]:
    def etat(cle: str) -> str:
        return (comp.get(cle) or {}).get("etat") or "inconnu"

    # 1. Intérêt : note, surface et zonage.
    note = f"Note {fr(note_valeur)}/100 ({poids.version})" if note_valeur is not None else "Note non calculée"
    surface = f"{m2(p.contenance_m2)} cadastraux" if p.contenance_m2 is not None else "surface cadastrale inconnue"
    recouvrements = [z for z in zones if z["etat"] == "recouvrement"]
    if etat("surface_utile") == "inconnu":
        zonage = "zonage INCONNU"
    else:
        su = (comp.get("surface_utile") or {}).get("valeur") or 0
        detail = ", ".join(_zone_en_clair(z) for z in recouvrements[:3])
        zonage = f"{m2(su, 1)} en zone U ou AU" + (f" ({detail})" if detail else "")
    ligne1 = f"{note} — {surface}, {zonage}."

    # 2. Contraintes identifiées.
    if bati["etat"] == "inconnu":
        b = "bâti INCONNU"
    elif bati["etat"] == "absent":
        b = "aucun bâtiment identifié"
    else:
        n = sum(1 for x in bati["batiments"] if x["etat"] == "recouvrement")
        b = f"{n} bâtiment(s) identifié(s), {pct(bati['emprise_pct'] or 0, 0)} d'emprise"
    r_recouvre = [r for r in risques if r["etat"] != "contact"]
    if etat("risques") == "inconnu":
        r = "risque inondation INCONNU"
    elif r_recouvre:
        # Libellés en clair, du plus contraignant au moins contraignant (jamais le code « perimetre »).
        codes = {x["niveau"] for x in r_recouvre}
        niveaux = [lib for code, lib in NIVEAUX_INONDATION if code in codes]
        niveaux += sorted(c or "niveau inconnu" for c in codes - {code for code, _ in NIVEAUX_INONDATION})
        r = f"en zone inondable ({', '.join(niveaux)})"
    else:
        r = "hors zone inondable identifiée"
    sup = sorted({s["categorie"] for s in servitudes if s["etat"] != "contact"})
    s = (f"servitudes {', '.join(sup)}" if sup else "aucune servitude d'utilité publique") \
        if criteres.get("servitudes") else "servitudes INCONNUES"
    ligne2 = f"Contraintes : {b} ; {r} ; {s}."

    # 3. À vérifier.
    inconnus = [lib for cle, lib in (("surface_utile", "zonage"), ("absence_bati", "bâti"),
                                     ("risques", "risque inondation"), ("marche", "ventes DVF"))
                if etat(cle) == "inconnu"]
    a_lire = sorted({z["libelle"] for z in recouvrements if z["libelle"]})
    morceaux = []
    if inconnus:
        morceaux.append("données manquantes : " + ", ".join(inconnus))
    if a_lire:
        morceaux.append("règlement de la zone " + ", ".join(a_lire) + " à lire")
    if ventes["mutations"]:
        morceaux.append(f"{len(ventes['mutations'])} vente(s) DVF passée(s) (pas une mise en vente)")
    morceaux.append("une zone U ou AU ne prouve pas la constructibilité (OAP, servitudes, accès, réseaux)")
    ligne3 = "À vérifier : " + " ; ".join(morceaux) + "."
    return [ligne1, ligne2, ligne3]


def lire_fiche(conn: Connection, parcelle_id: str, poids: JeuDePoids = POIDS_DEFAUT) -> dict[str, Any] | None:
    """``poids`` : jeu de poids actif (``defaut-v1`` par défaut) ; la note et son détail suivent ce jeu."""
    p = conn.execute(text(SQL_PARCELLE), {"id": parcelle_id, "pv": POIDS_DEFAUT.version}).first()
    if p is None:
        return None
    comp = p.composantes or {}
    zones = []
    part_u_au = 0.0  # somme des parts BRUTES : additionner des parts arrondies décale le dixième
    for z in conn.execute(text(SQL_ZONES), {"id": parcelle_id}):
        if z.etat == "recouvrement" and z.famille in ("U", "AU"):
            part_u_au += float(z.part_pct)
        zones.append({
            "libelle": z.libelle, "libelong": z.libelong, "famille": z.famille, "typezone": z.typezone,
            "intersection_m2": _f(z.intersection_m2), "part_pct": _f(z.part_pct), "etat": z.etat,
            "reglement": z.reglement, "url_reglement": z.url_reglement, "date_validation": z.date_validation,
            "document": None if z.doc_id is None else {
                "id": z.doc_id, "type_document": z.type_document, "titre": z.doc_titre, "url": z.doc_url,
                "date_version": z.doc_date},
        })
    contraintes = [_contrainte(c) for c in conn.execute(text(SQL_CONTRAINTES), {"id": parcelle_id})]
    risques = [c for c in contraintes if c["type"] == "zone_risque"]
    servitudes = [c for c in contraintes if c["type"] == "servitude"]
    prescriptions = [c for c in contraintes if c["type"] == "prescription"]
    batiments = [{"origine": b.origine, "nature": b.nature, "intersection_m2": _f(b.intersection_m2),
                  "part_pct": _f(b.part_pct), "etat": b.etat, "date_source": b.date_source}
                 for b in conn.execute(text(SQL_BATI), {"id": parcelle_id})]
    etat_bati = (comp.get("absence_bati") or {}).get("etat") or "inconnu"
    bati = {"etat": etat_bati, "batiments": batiments,
            "emprise_pct": None if etat_bati == "inconnu" else _f((comp.get("absence_bati") or {}).get("valeur"))}
    etat_marche = (comp.get("marche") or {}).get("etat") or "inconnu"
    ventes = {"etat": "inconnu" if etat_marche == "inconnu" else "connu",
              "mutations": [_vente(v) for v in conn.execute(text(SQL_VENTES), {"id": parcelle_id})]}

    couches = {l["couche"]: dict(l) for l in conn.execute(text(
        "SELECT couche, statut, compteurs FROM couverture WHERE perimetre = :c"), {"c": p.code_insee}).mappings()}
    criteres = criteres_connus(couches)
    su = (comp.get("surface_utile") or {})
    zonage_connu = su.get("etat", "inconnu") != "inconnu"
    detail = p.detail if isinstance(p.detail, list) else json.loads(p.detail or "[]")
    note_valeur: float | None = None
    if p.note is not None:
        note_valeur, detail = _reponderer(float(p.note), comp, detail, poids)
    return {
        "id": p.id,
        "verdict": _verdict(p, note_valeur, poids, comp, zones, risques, servitudes, bati, ventes, criteres),
        "reference": {"code_insee": p.code_insee, "commune": p.commune, "prefixe": p.prefixe, "section": p.section,
                      "numero": p.numero},
        "surfaces": {"contenance_m2": p.contenance_m2, "surface_geom_m2": _f(p.surface_geom_m2),
                     "surface_u_au_m2": _f(su.get("valeur")) if zonage_connu else None,
                     "part_u_au_pct": round(min(100.0, part_u_au), 1) if zonage_connu else None},
        "zones": zones, "risques": risques, "servitudes": servitudes, "prescriptions": prescriptions,
        "bati": bati, "ventes": ventes,
        "note": None if note_valeur is None else {
            "valeur": note_valeur, "poids_version": poids.version, "calcule_le": p.calcule_le,
            "detail": [{**d, "versions": d.get("versions") or [], "source": d.get("source") or "aucune source"}
                       for d in detail]},
        "centre": [round(p.lon, 6), round(p.lat, 6)],
        "geometrie": json.loads(p.geojson),
        "version": version_donnees(conn, [p.code_insee], poids),
    }

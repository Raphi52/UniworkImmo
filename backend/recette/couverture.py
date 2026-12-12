"""Rapport de couverture (dossier v1.0, page 8) : pour chaque commune et chaque couche, à jour / version
précédente / INCONNU / manquant, millésime et date ; pour chaque critère de la note, connu ou INCONNU et
le nombre de parcelles touchées ; puis les contrôles « aucune erreur silencieuse ».

  python -m recette.couverture [--sans-reseau] [--sortie docs/rapports/couverture.md]

Tout est lu dans la base (vue ``couverture``, ``source_version``, ``parcelle_note``, ``import_job``) ;
``--sans-reseau`` saute la comparaison des millésimes publiés à ceux annoncés en ligne (cadastre, DVF).

Codes de sortie : 0 tous les contrôles passent ; 1 au moins un contrôle échoue (détail dans le rapport) ;
2 la vérification en ligne n'a pas pu se faire.
"""

from __future__ import annotations

import argparse
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from sqlalchemy import text

from ingestion.couches import ORDRE_PUBLICATION
from ingestion.sources.cadastre import URL as URL_CADASTRE
from ingestion.sources.dvf import RACINE as RACINE_DVF
from recette.commun import RACINE_DEPOT, Http, SourceEnLigneIndisponible, fr, md, moteur

COURT = {"commune": "commune", "parcelle": "parcelle", "batiment_cadastre": "bâti cad.", "batiment_bdtopo": "bâti BDT",
         "document_urbanisme": "doc. urba", "zone_urba": "zones PLU", "prescription": "prescr.", "servitude": "SUP",
         "zone_inondable_tri": "TRI", "zone_inondable_ppri": "PPRI", "azi": "AZI", "mutation": "DVF",
         "mutation_parcelle": "DVF liens"}
SYMBOLES = {"à jour": "✅", "version précédente": "🕘", "INCONNU": "❓", "manquant": "⛔"}
CRITERES = [("surface_utile", "zonage"), ("absence_bati", "bâti"), ("risques", "risque"), ("marche", "marché")]
RAISON_CRITERE = {
    "surface_utile": "commune au RNU (aucun zonage opposable) ou parcelle hors de toute zone du PLU chargé",
    "absence_bati": "aucune source de bâti disponible",
    "risques": "aucune carte TRI ni périmètre de PPRI ne couvre la commune",
    "marche": "DVF non disponible",
}


def lire(conn) -> dict:
    communes = conn.execute(text("SELECT code_insee, nom FROM commune ORDER BY code_insee")).all()
    couv = conn.execute(text("""
        SELECT perimetre, source, couche, statut, dernier_essai_etat, dernier_essai_le, dernier_essai_erreurs,
               millesime, publie_le, licence, compteurs FROM couverture""")).mappings().all()
    parcelles = dict(conn.execute(text("SELECT code_insee, count(*) FROM parcelle GROUP BY 1")).all())
    notees = dict(conn.execute(text("""
        SELECT p.code_insee, count(*) FROM parcelle_note n JOIN parcelle p ON p.id = n.parcelle_id
        WHERE n.poids_version = 'defaut-v1' GROUP BY 1""")).all())
    inconnus = conn.execute(text("""
        SELECT p.code_insee, c.key, count(*) FROM parcelle_note n JOIN parcelle p ON p.id = n.parcelle_id
        CROSS JOIN LATERAL jsonb_each(n.composantes) c
        WHERE n.poids_version = 'defaut-v1' AND c.value->>'etat' = 'inconnu' GROUP BY 1, 2""")).all()
    # Zonage INCONNU hors RNU : doit être une parcelle sans aucun recouvrement de zone (sinon erreur).
    hors_zone_incoherent = conn.execute(text("""
        SELECT count(*) FROM parcelle_note n JOIN parcelle p ON p.id = n.parcelle_id
        WHERE n.poids_version = 'defaut-v1' AND n.composantes->'surface_utile'->>'etat' = 'inconnu'
          AND EXISTS (SELECT 1 FROM parcelle_zone z WHERE z.parcelle_id = p.id AND z.etat = 'recouvrement')""")).scalar()
    sans_detail = conn.execute(text("""
        SELECT count(*) FROM parcelle_note n WHERE n.poids_version = 'defaut-v1' AND EXISTS (
          SELECT 1 FROM jsonb_array_elements(n.detail) d
          WHERE d->>'points' IS NOT NULL AND (coalesce(d->>'source', '') = '' OR d->>'source' = 'aucune source disponible'
                AND d->>'etat' <> 'inconnu'))""")).scalar()
    job = conn.execute(text("""
        SELECT id, etat, commande, debut, fin, compteurs FROM import_job ORDER BY id DESC LIMIT 1""")).mappings().first()
    rnu = {r[0] for r in conn.execute(text("""
        SELECT DISTINCT perimetre FROM source_version WHERE couche = 'zone_urba' AND etat = 'indisponible'
          AND erreurs::text LIKE '%RNU%'"""))}
    en_cours = conn.execute(text("SELECT count(*) FROM import_job WHERE etat = 'en_cours'")).scalar()
    return {"communes": communes, "couv": couv, "parcelles": parcelles, "notees": notees, "inconnus": inconnus,
            "hors_zone_incoherent": hors_zone_incoherent, "sans_detail": sans_detail, "job": job, "rnu": rnu,
            "en_cours": en_cours}


def statut_cellule(ligne) -> str:
    if ligne is None:
        return "manquant"
    return {"disponible": "à jour", "version_precedente": "version précédente"}.get(ligne["statut"], "INCONNU")


def raison(ligne) -> str:
    erreurs = ligne["dernier_essai_erreurs"] or []
    return "; ".join(str(e.get("raison") or e)[:200] for e in erreurs) or "(aucune raison enregistrée)"


def millesimes_en_ligne(http: Http, communes: list[str]) -> dict:
    """Millésimes annoncés aujourd'hui par les sources qui en publient un (sans rien télécharger)."""
    cadastre = {}
    for insee in communes:
        url = URL_CADASTRE.format(dep=insee[:2], insee=insee, couche="parcelles")
        finale = str(http.client.head(url).url)
        m = re.search(r"/(\d{4}-\d{2}-\d{2})/", finale)
        if not m:
            raise SourceEnLigneIndisponible(f"{url} : millésime illisible ({finale})")
        cadastre[insee] = m.group(1)
    index = http.get(RACINE_DVF).text
    versions = sorted(set(re.findall(r'href="/geo-dvf/(\d{4}-\d{2})/"', index)))
    if not versions:
        raise SourceEnLigneIndisponible(f"{RACINE_DVF} : version illisible")
    return {"cadastre": cadastre, "dvf": f"geo-dvf {versions[-1]}"}


def rapport(d: dict, en_ligne: dict | None, debut: datetime, args) -> tuple[str, list[tuple[str, bool, str]]]:
    noms = dict(d["communes"])
    codes = [c for c, _ in d["communes"]]
    par = {(l["perimetre"], l["couche"]): l for l in d["couv"]}
    couches = [c for c in ORDRE_PUBLICATION]
    inconnus: dict[str, dict[str, int]] = defaultdict(dict)
    for insee, cle, n in d["inconnus"]:
        inconnus[insee][cle] = n

    # contrôles « aucune erreur silencieuse »
    manquants = [(c, k) for c in codes for k in couches if (c, k) not in par]
    sans_raison = [(c, k) for c in codes for k in couches
                   if (c, k) in par and statut_cellule(par[(c, k)]) != "à jour" and not par[(c, k)]["dernier_essai_erreurs"]]
    non_notees = {c: d["parcelles"].get(c, 0) - d["notees"].get(c, 0) for c in codes
                  if d["parcelles"].get(c, 0) != d["notees"].get(c, 0)}
    vides = [c for c in codes if not d["parcelles"].get(c)]
    # Un critère INCONNU doit avoir sa raison : couche absente, RNU, ou carte de risque absente de la commune.
    risque_inexplique = []
    for c in codes:
        tri = par.get((c, "zone_inondable_tri"))
        ppri = par.get((c, "zone_inondable_ppri"))
        carte = bool(tri and (tri["compteurs"] or {}).get("tri_couvrant")) or bool(ppri and (ppri["compteurs"] or {}).get("ppri"))
        if bool(inconnus[c].get("risques")) == carte:
            risque_inexplique.append(c)
    zonage_rnu_incoherent = [c for c in d["rnu"] if inconnus[c].get("surface_utile", 0) != d["parcelles"].get(c, 0)]
    en_retard = []
    if en_ligne:
        for c in codes:
            for k in ("parcelle", "batiment_cadastre"):
                l = par.get((c, k))
                if l and l["millesime"] != en_ligne["cadastre"][c]:
                    en_retard.append(f"{c} {k} : publié {l['millesime']}, en ligne {en_ligne['cadastre'][c]}")
            for k in ("mutation", "mutation_parcelle"):
                l = par.get((c, k))
                if l and l["millesime"] != en_ligne["dvf"]:
                    en_retard.append(f"{c} {k} : publié {l['millesime']}, en ligne {en_ligne['dvf']}")
    job = d["job"]
    controles = [
        (f"{len(codes)} communes en base, chacune avec ses {len(couches)} couches dans la couverture",
         len(codes) == 54 and not manquants, f"{len(manquants)} couple(s) commune × couche manquant(s)"
         + (" : " + ", ".join(f"{c}/{k}" for c, k in manquants[:20]) if manquants else "")),
        ("chaque couche non à jour porte sa raison", not sans_raison,
         f"{len(sans_raison)} sans raison" + (" : " + ", ".join(f"{c}/{k}" for c, k in sans_raison) if sans_raison else "")),
        ("chaque commune a des parcelles, et chaque parcelle a sa note (defaut-v1)", not non_notees and not vides,
         f"{sum(non_notees.values())} parcelle(s) sans note, {len(vides)} commune(s) vide(s)"),
        ("risque INCONNU exactement dans les communes sans carte TRI ni PPRI", not risque_inexplique,
         f"{len(risque_inexplique)} commune(s) incohérente(s)" + (f" : {', '.join(risque_inexplique)}" if risque_inexplique else "")),
        ("communes au RNU : zonage INCONNU pour toutes leurs parcelles", not zonage_rnu_incoherent,
         f"RNU : {', '.join(sorted(d['rnu'])) or 'aucune'} ; incohérentes : {', '.join(zonage_rnu_incoherent) or 'aucune'}"),
        ("zonage INCONNU hors RNU = parcelle sans aucune zone en recouvrement", d["hors_zone_incoherent"] == 0,
         f"{d['hors_zone_incoherent']} parcelle(s) incohérente(s)"),
        ("chaque ligne à points du détail de la note porte sa source", d["sans_detail"] == 0,
         f"{d['sans_detail']} note(s) avec une ligne sans source"),
        ("dernier import terminé sans échec, aucun import en cours", job["etat"] in ("reussi", "partiel") and d["en_cours"] == 0,
         f"import n° {job['id']} « {job['etat']} » ({job['commande']}), fin {job['fin']:%d/%m/%Y %H:%M}"
         if job["fin"] else f"import n° {job['id']} en cours"),
    ]
    if en_ligne is not None:
        controles.append(("millésimes cadastre et DVF publiés = millésimes annoncés en ligne aujourd'hui",
                          not en_retard, f"{len(en_retard)} couche(s) en retard" + (" : " + "; ".join(en_retard[:10]) if en_retard else "")))

    etats = defaultdict(lambda: defaultdict(int))
    for c in codes:
        for k in couches:
            etats[k][statut_cellule(par.get((c, k)))] += 1
    tot_parc = sum(d["parcelles"].get(c, 0) for c in codes)
    o = [
        "# Couverture des données — 54 communes, par commune et par couche",
        "",
        f"Produit par `python -m recette.couverture{' --sans-reseau' if args.sans_reseau else ''}` le "
        f"{debut:%d/%m/%Y à %H:%M}, lu dans la base `uniwork` (vue `couverture`, notes, journal des imports). "
        f"Dernier import : n° {job['id']} « {job['etat']} », `{job['commande']}`, terminé le "
        + (f"{job['fin']:%d/%m/%Y à %H:%M}." if job["fin"] else "(en cours)."),
        "",
        "Légende : ✅ **à jour** (dernière tentative publiée) · 🕘 **version précédente** servie (dernière tentative "
        "en échec) · ❓ **INCONNU** (aucune version publiée : le critère qui en dépend est INCONNU, pénalisé, jamais "
        "lu comme « pas de contrainte ») · ⛔ **manquant** (couche jamais tentée : ce serait une erreur silencieuse).",
        "",
        "## Aucune erreur silencieuse — contrôles",
        "",
        md(["contrôle", "verdict", "constat"], [[t, "✅" if ok else "❌", c] for t, ok, c in controles]),
        "",
        "## Par couche",
        "",
        md(["couche", "source", "✅ à jour", "🕘 précédente", "❓ INCONNU", "⛔ manquant", "millésimes publiés",
            "publié le", "licence"],
           [[k, next((l["source"] for l in d["couv"] if l["couche"] == k), ""), etats[k]["à jour"],
             etats[k]["version précédente"], etats[k]["INCONNU"], etats[k]["manquant"],
             _plage([l["millesime"] for l in d["couv"] if l["couche"] == k and l["millesime"]]),
             _plage([f"{l['publie_le']:%d/%m/%Y}" for l in d["couv"] if l["couche"] == k and l["publie_le"]]),
             next((l["licence"] for l in d["couv"] if l["couche"] == k and l["licence"]), "")] for k in couches]),
        "",
        "Millésime : date de la donnée annoncée par la source (cadastre, DVF), date du document d'urbanisme, date "
        "d'approbation du PPRI, date de dernière modification des objets (BD TOPO) ou, à défaut, date de consultation.",
        "",
    ]
    if en_ligne:
        o += [f"Vérifié en ligne le {debut:%d/%m/%Y} : cadastre Etalab au millésime "
              f"{_plage(list(en_ligne['cadastre'].values()))} pour les 54 communes, DVF « {en_ligne['dvf']} ».", ""]
    o += [
        "## Par commune — critères de la note",
        "",
        f"{fr(tot_parc)} parcelles. Un critère INCONNU retire la pénalité du jeu de poids (8 points en defaut-v1) au "
        "lieu de rapporter sa pondération.",
        "",
        md(["INSEE", "commune", "parcelles", "notées"] + [lib for _, lib in CRITERES] + ["dernier contrôle"],
           [[c, noms[c], fr(d["parcelles"].get(c, 0)), fr(d["notees"].get(c, 0))]
            + [_critere(inconnus[c].get(cle, 0), d["parcelles"].get(c, 0)) for cle, _ in CRITERES]
            + [_plage([f"{l['dernier_essai_le']:%d/%m/%Y}" for (p, _), l in par.items() if p == c and l["dernier_essai_le"]])]
            for c in codes]),
        "",
        "Raisons des critères INCONNUS : " + " ; ".join(f"**{lib}** — {RAISON_CRITERE[cle]}" for cle, lib in CRITERES) + ".",
        "",
        "Totaux INCONNU : " + ", ".join(
            f"{lib} {fr(sum(inconnus[c].get(cle, 0) for c in codes))} parcelles "
            f"({len([c for c in codes if inconnus[c].get(cle)])} communes)" for cle, lib in CRITERES) + ".",
        "",
        "## Par commune et par couche",
        "",
        md(["INSEE", "commune"] + [COURT[k] for k in couches],
           [[c, noms[c]] + [SYMBOLES[statut_cellule(par.get((c, k)))] for k in couches] for c in codes]),
        "",
        "## Couches non à jour : raison enregistrée",
        "",
    ]
    details = [f"- {SYMBOLES[statut_cellule(par.get((c, k)))]} {c} {noms[c]} — {k} : {raison(par[(c, k)]) if (c, k) in par else 'jamais tentée'}"
               for c in codes for k in couches if statut_cellule(par.get((c, k))) != "à jour"]
    o += details or ["Aucune : toutes les couches de toutes les communes sont à jour."]
    vides_dispo = [(c, k) for c in codes for k in ("zone_inondable_tri", "zone_inondable_ppri")
                   if (c, k) in par and statut_cellule(par[(c, k)]) == "à jour"
                   and not ((par[(c, k)]["compteurs"] or {}).get("tri_couvrant") or (par[(c, k)]["compteurs"] or {}).get("ppri"))]
    o += [
        "",
        "## Couches disponibles mais vides (à ne pas confondre avec « pas de contrainte »)",
        "",
        f"Sur {len(codes)} communes, {len({c for c, k in vides_dispo if k == 'zone_inondable_tri'})} ne sont couvertes par "
        f"aucune carte TRI et {len({c for c, k in vides_dispo if k == 'zone_inondable_ppri'})} par aucun périmètre de PPRI "
        "(sources lues avec succès, aucun objet). Les communes sans l'un NI l'autre ont le critère risque INCONNU : "
        + ", ".join(f"{c} {noms[c]}" for c in codes if inconnus[c].get("risques")) + ".",
        "",
        "La géométrie des atlas des zones inondables (AZI) n'est pas publiée par Géorisques : la liste des AZI de la "
        "commune est donnée dans la fiche, la note s'appuie sur TRI et PPRI.",
        "",
    ]
    return "\n".join(o), controles


def _plage(valeurs: list[str]) -> str:
    v = sorted(set(valeurs))
    if not v:
        return "—"
    return v[0] if len(v) == 1 else f"{v[0]} → {v[-1]} ({len(v)} valeurs)"


def _critere(n_inconnu: int, total: int) -> str:
    if n_inconnu == 0:
        return "connu"
    if n_inconnu == total:
        return f"**INCONNU** ({fr(n_inconnu)})"
    return f"connu, INCONNU pour {fr(n_inconnu)}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sans-reseau", action="store_true")
    ap.add_argument("--sortie", default=str(RACINE_DEPOT / "docs" / "rapports" / "couverture.md"))
    args = ap.parse_args(argv)
    debut = datetime.now()
    with moteur().connect() as conn:
        d = lire(conn)
    en_ligne = None
    code_reseau = 0
    if not args.sans_reseau:
        try:
            en_ligne = millesimes_en_ligne(Http(pause_s=0.05), [c for c, _ in d["communes"]])
        except SourceEnLigneIndisponible as exc:
            print(f"[couverture] vérification en ligne impossible : {exc}")
            code_reseau = 2
    texte, controles = rapport(d, en_ligne, debut, args)
    sortie = Path(args.sortie)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(texte, encoding="utf-8", newline="\n")
    echecs = [t for t, ok, _ in controles if not ok]
    print(f"[couverture] rapport : {sortie} — {len(controles) - len(echecs)}/{len(controles)} contrôles passent")
    for t in echecs:
        print(f"[couverture] ÉCHEC : {t}")
    return 1 if echecs else code_reseau


if __name__ == "__main__":
    raise SystemExit(main())

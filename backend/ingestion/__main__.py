"""Ligne de commande de l'ingestion.

  python -m ingestion run --communes 37261              import complet, croisements, notes
  python -m ingestion run --communes 37261 --cache-heures 24   réutilise les bruts de moins de 24 h
  python -m ingestion noter --communes 37261 [--poids f.json]  recalcule les notes sans réimporter
  python -m ingestion couverture [--communes 37261]     état des couches (disponible / INCONNU...)
  python -m ingestion rapport --communes 37261         volumes réels du dernier import (Markdown)

Code de sortie : 0 si chaque commune est publiée (« reussi » ou « partiel » : une couche
indisponible est marquée INCONNUE), 1 si une commune n'a pas pu être publiée, 2 si l'appel est faux.
"""

from __future__ import annotations

import argparse
import re
import sys
import time

from sqlalchemy import text

from db import creer_moteur, migrer
from db.config import configurer_gdal, dossier_donnees


def _communes(valeur: str) -> list[str]:
    codes = [c.strip().upper() for c in valeur.replace(";", ",").split(",") if c.strip()]
    for c in codes:
        if not re.fullmatch(r"[0-9][0-9AB][0-9]{3}", c):
            raise argparse.ArgumentTypeError(f"code INSEE invalide : {c!r} (5 caractères, ex. 37261)")
    return codes


def commande_run(args: argparse.Namespace) -> int:
    from ingestion.brut import Entrepot
    from ingestion.pipeline import Journal, fermer_job, importer_commune, ouvrir_job
    from scoring import charger_poids

    configurer_gdal()
    poids = charger_poids(args.poids)
    migrer()
    engine = creer_moteur()
    entrepot = Entrepot(dossier_donnees(), cache_heures=args.cache_heures)
    commande = "python -m ingestion " + " ".join(sys.argv[1:])
    job_id = ouvrir_job(engine, commande, args.communes)
    print(f"Import {job_id} : communes {', '.join(args.communes)} ; poids {poids.version} ({poids.empreinte})")
    journal = Journal()
    t0 = time.perf_counter()
    bilans, erreurs = {}, []
    try:
        for insee in args.communes:
            bilans[insee] = importer_commune(engine, job_id, insee, entrepot, poids, journal)
            erreurs.extend({"commune": insee, **e} for e in bilans[insee]["erreurs"])
    except BaseException as exc:
        fermer_job(engine, job_id, "echec", journal, [*erreurs, {"interruption": repr(exc)}], {"bilans": bilans})
        raise
    etats = {b["etat"] for b in bilans.values()}
    etat = "echec" if "echec" in etats else ("partiel" if "partiel" in etats else "reussi")
    fermer_job(engine, job_id, etat, journal, erreurs, {"bilans": bilans, "duree_s": round(time.perf_counter() - t0, 1)})

    print(f"\nImport {job_id} terminé : {etat} en {time.perf_counter() - t0:.0f} s")
    for insee, b in bilans.items():
        notes = b.get("publication", {}).get("notes", {})
        print(f"  {insee} : {b['etat']} ; parcelles notées {notes.get('parcelles_notees', 0)} ; "
              f"critères inconnus {notes.get('composantes_inconnues', {})}")
        for couche, c in b["couches"].items():
            if c["etat"] != "validee":
                print(f"    - {couche} : {c['etat']} ({c.get('raison', '')[:200]})")
    for e in erreurs:
        print(f"  ! {e}", file=sys.stderr)
    return 1 if etat == "echec" else 0


def commande_noter(args: argparse.Namespace) -> int:
    from ingestion.publication import renoter_commune
    from scoring import charger_poids

    poids = charger_poids(args.poids)
    migrer()
    engine = creer_moteur()
    for insee in args.communes:
        r = renoter_commune(engine, None, insee, poids)
        print(f"{insee} : {r['parcelles_notees']} parcelles notées avec {poids.version} ; inconnus "
              f"{r['composantes_inconnues']}")
    return 0


def commande_couverture(args: argparse.Namespace) -> int:
    engine = creer_moteur()
    with engine.connect() as conn:
        lignes = conn.execute(text(
            "SELECT perimetre, source, couche, statut, dernier_essai_etat, millesime, version_publiee_id "
            "FROM couverture WHERE (:tout OR perimetre = ANY(:c)) ORDER BY perimetre, source, couche"),
            {"tout": not args.communes, "c": args.communes or []}).all()
    for l in lignes:
        print(" | ".join("" if v is None else str(v) for v in l))
    return 0


def commande_rapport(args: argparse.Namespace) -> int:
    from ingestion.rapport import generer

    engine = creer_moteur()
    for insee in args.communes:
        print(generer(engine, insee, args.job))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m ingestion", description="Ingestion Uniwork Immo")
    sous = p.add_subparsers(dest="commande", required=True)
    r = sous.add_parser("run", help="importer, croiser et noter des communes")
    r.add_argument("--communes", type=_communes, required=True, help="codes INSEE séparés par des virgules")
    r.add_argument("--cache-heures", type=float, default=0.0,
                   help="réutiliser les fichiers bruts téléchargés depuis moins de N heures (défaut 0 : jamais)")
    r.add_argument("--poids", help="fichier de poids JSON (défaut : scoring/poids/defaut-v1.json)")
    r.set_defaults(fonction=commande_run)
    n = sous.add_parser("noter", help="recalculer les notes depuis la base, sans réimporter")
    n.add_argument("--communes", type=_communes, required=True)
    n.add_argument("--poids")
    n.set_defaults(fonction=commande_noter)
    c = sous.add_parser("couverture", help="couverture des couches par commune")
    c.add_argument("--communes", type=_communes)
    c.set_defaults(fonction=commande_couverture)
    rp = sous.add_parser("rapport", help="volumes réels du dernier import (Markdown)")
    rp.add_argument("--communes", type=_communes, required=True)
    rp.add_argument("--job", type=int, help="numéro d'import (défaut : le dernier de la commune)")
    rp.set_defaults(fonction=commande_rapport)
    args = p.parse_args(argv)
    return args.fonction(args)


if __name__ == "__main__":
    sys.exit(main())

"""Ligne de commande de l'ingestion.

  python -m ingestion territoire construire             jeu de recette depuis l'API Découpage administratif
  python -m ingestion territoire afficher --palier P1   communes d'un palier (--codes : liste brute)
  python -m ingestion run --communes 37261              import complet, croisements, notes
  python -m ingestion run --palier P2 --paralleles 4    un palier du jeu de recette (--tout : toutes)
  python -m ingestion run --communes 37261 --cache-heures 24   réutilise les bruts de moins de 24 h
  python -m ingestion refresh                           rafraîchissement incrémental de tout le jeu de recette
  python -m ingestion noter --communes 37261 [--poids f.json]  recalcule les notes sans réimporter
  python -m ingestion couverture [--communes 37261]     état des couches (disponible / INCONNU...)
  python -m ingestion rapport --communes 37261         volumes réels du dernier import (Markdown)
  python -m ingestion rapport --palier --job 12        bilan d'un import de plusieurs communes (Markdown)

``refresh`` ne retélécharge pas une source qui annonce le millésime déjà publié (cadastre, DVF),
ne republie pas une couche dont l'empreinte est inchangée, et ne republie rien pour une commune
sans couche nouvelle. Chaque commune est publiée dans sa propre transaction : en cas d'échec, sa
version précédente reste servie. Un seul import à la fois (verrou en base).

Code de sortie : 0 si chaque commune est publiée ou inchangée (« reussi », « partiel » : une couche
indisponible est marquée INCONNUE), 1 si une commune n'a pas pu être publiée, 2 si l'appel est faux,
3 si un autre import est déjà en cours.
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


def _cible(args: argparse.Namespace) -> list[str]:
    """Communes visées : --communes explicites, sinon le palier (ou tout) du jeu de recette."""
    if args.communes:
        return args.communes
    from ingestion.territoire import charger

    terr = charger(args.territoire)
    # Les plus peuplées d'abord : en parallèle, la plus longue (Tours) ne finit pas seule à la fin.
    return terr.par_population(terr.palier(args.palier))


def _ajouter_cible(p: argparse.ArgumentParser, obligatoire: bool = True) -> None:
    g = p.add_mutually_exclusive_group(required=obligatoire)
    g.add_argument("--communes", type=_communes, help="codes INSEE séparés par des virgules")
    g.add_argument("--palier", help="palier du jeu de recette (P0, P1, P2, P3) ; voir 'territoire afficher'")
    g.add_argument("--tout", action="store_true", help="toutes les communes du jeu de recette")
    p.add_argument("--territoire", default="scot-tourangeau", help="jeu de recette config/territoire/<nom>.json")


def commande_territoire(args: argparse.Namespace) -> int:
    import json

    from ingestion import territoire as t

    if args.action == "construire":
        definition = json.loads(t.chemin_definition(args.territoire).read_text(encoding="utf-8"))
        recette = t.construire(definition)
        t.ecrire(recette, t.chemin_recette(args.territoire))
        per = recette["perimetre"]
        print(f"{t.chemin_recette(args.territoire)} écrit : {per['total_constate']} communes "
              f"(annoncé {per['total_annonce']}), version {recette['version']}")
        for i in per["intercommunalites"]:
            print(f"  {i['code_siren']} {i['nom']} : {i['communes_constatees']} communes "
                  f"(annoncé {i['communes_annoncees']})")
        for p in recette["paliers"]:
            print(f"  palier {p['code']} : {p['nb_communes']} communes — {p['libelle']}")
        for e in per["ecarts"]:
            print(f"  ÉCART : {e}")
        return 0
    terr = t.charger(args.territoire)
    codes = terr.palier(args.palier)
    if args.codes:
        print(",".join(codes))
    else:
        print(f"{terr.nom} (version {terr.version}) — {len(codes)} communes"
              + (f", palier {args.palier}" if args.palier else ""))
        for c in terr.communes:
            if c["code_insee"] in codes:
                print(f"  {c['code_insee']}  {c['nom']:<32} {c['epci']}")
    return 0


def _importer(args: argparse.Namespace, incremental: bool) -> int:
    from ingestion.brut import Entrepot
    from ingestion.pipeline import Journal, VerrouOccupe, fermer_job, importer_communes, ouvrir_job, verrou_import
    from scoring import charger_poids

    communes = _cible(args)
    configurer_gdal()
    poids = charger_poids(args.poids)
    migrer()
    engine = creer_moteur()
    try:
        with verrou_import(engine):
            entrepot = Entrepot(dossier_donnees(), cache_heures=args.cache_heures)
            commande = "python -m ingestion " + " ".join(sys.argv[1:])
            job_id = ouvrir_job(engine, commande, communes)
            mode = "rafraîchissement incrémental" if incremental else "import complet"
            print(f"Import {job_id} ({mode}, {args.paralleles} commune(s) à la fois) : {len(communes)} communes "
                  f"{', '.join(communes)} ; poids {poids.version} ({poids.empreinte})", flush=True)
            journal = Journal()
            t0 = time.perf_counter()
            bilans: dict = {}
            try:
                bilans = importer_communes(engine, job_id, communes, entrepot, poids, journal, args.paralleles,
                                           incremental=incremental)
            except BaseException as exc:
                fermer_job(engine, job_id, "echec", journal, [{"interruption": repr(exc)}], {"bilans": bilans})
                raise
            erreurs = [{"commune": insee, **e} for insee, b in bilans.items() for e in b["erreurs"]]
            etats = {b["etat"] for b in bilans.values()}
            etat = "echec" if "echec" in etats else ("partiel" if "partiel" in etats else "reussi")
            duree = round(time.perf_counter() - t0, 1)
            with engine.connect() as conn:
                taille = conn.execute(text("SELECT pg_database_size(current_database())")).scalar()
            fermer_job(engine, job_id, etat, journal, erreurs,
                       {"bilans": bilans, "duree_s": duree, "mode": "refresh" if incremental else "run",
                        "paralleles": args.paralleles, "taille_base_octets": taille})
    except VerrouOccupe as exc:
        print(f"Abandon : {exc}", file=sys.stderr)
        return 3

    print(f"\nImport {job_id} terminé : {etat} en {duree:.0f} s")
    for insee, b in bilans.items():
        notes = b.get("publication", {}).get("notes", {})
        print(f"  {insee} : {b['etat']} ; parcelles notées {notes.get('parcelles_notees', 0)} ; "
              f"critères inconnus {notes.get('composantes_inconnues', {})}")
        for couche, c in b["couches"].items():
            if c["etat"] not in ("validee", "inchangee"):
                print(f"    - {couche} : {c['etat']} ({c.get('raison', '')[:200]})")
    for e in erreurs:
        print(f"  ! {e}", file=sys.stderr)
    return 1 if etat == "echec" else 0


def commande_run(args: argparse.Namespace) -> int:
    return _importer(args, incremental=False)


def commande_refresh(args: argparse.Namespace) -> int:
    if not (args.communes or args.palier):
        args.tout = True
    return _importer(args, incremental=True)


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
    from ingestion.rapport import generer, generer_import

    engine = creer_moteur()
    if args.palier:
        if args.job is None:
            print("--palier exige --job N (numéro de l'import à résumer)", file=sys.stderr)
            return 2
        from ingestion.territoire import TerritoireInvalide, charger

        try:
            terr = charger(args.territoire)
            noms = {c["code_insee"]: c["nom"] for c in terr.communes}
        except TerritoireInvalide:
            noms = {}
        print(generer_import(engine, args.job, noms))
        return 0
    if not args.communes:
        print("--communes ou --palier requis", file=sys.stderr)
        return 2
    for insee in args.communes:
        print(generer(engine, insee, args.job))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m ingestion", description="Ingestion Uniwork Immo")
    sous = p.add_subparsers(dest="commande", required=True)
    from ingestion.parametres import PARALLELES_DEFAUT

    r = sous.add_parser("run", help="importer, croiser et noter des communes (import complet)")
    f = sous.add_parser("refresh", help="rafraîchissement incrémental (défaut : tout le jeu de recette)")
    for q, obligatoire in ((r, True), (f, False)):
        _ajouter_cible(q, obligatoire)
        q.add_argument("--cache-heures", type=float, default=0.0,
                       help="réutiliser les fichiers bruts téléchargés depuis moins de N heures (défaut 0 : jamais)")
        q.add_argument("--poids", help="fichier de poids JSON (défaut : scoring/poids/defaut-v1.json)")
        q.add_argument("--paralleles", type=int, default=PARALLELES_DEFAUT,
                       help=f"communes importées en même temps (défaut {PARALLELES_DEFAUT} ; 1 = en série)")
    r.set_defaults(fonction=commande_run)
    f.set_defaults(fonction=commande_refresh)
    n = sous.add_parser("noter", help="recalculer les notes depuis la base, sans réimporter")
    n.add_argument("--communes", type=_communes, required=True)
    n.add_argument("--poids")
    n.set_defaults(fonction=commande_noter)
    c = sous.add_parser("couverture", help="couverture des couches par commune")
    c.add_argument("--communes", type=_communes)
    c.set_defaults(fonction=commande_couverture)
    rp = sous.add_parser("rapport", help="volumes réels du dernier import (Markdown)")
    rp.add_argument("--communes", type=_communes)
    rp.add_argument("--job", type=int, help="numéro d'import (défaut : le dernier de la commune)")
    rp.add_argument("--palier", action="store_true",
                    help="bilan de tout l'import --job (volumes par couche, erreurs, durées, taille de la base)")
    rp.add_argument("--territoire", default="scot-tourangeau")
    rp.set_defaults(fonction=commande_rapport)
    t = sous.add_parser("territoire", help="jeu de recette des communes (config/territoire)")
    t.add_argument("action", choices=["construire", "afficher"])
    t.add_argument("--territoire", default="scot-tourangeau")
    t.add_argument("--palier", help="P0, P1, P2 ou P3 (défaut : toutes les communes)")
    t.add_argument("--codes", action="store_true", help="n'afficher que les codes INSEE séparés par des virgules")
    t.set_defaults(fonction=commande_territoire)
    args = p.parse_args(argv)
    return args.fonction(args)


if __name__ == "__main__":
    sys.exit(main())

"""Commandes d'administration de l'API.

    python -m app creer-compte <identifiant> [--role admin|utilisateur] [--mot-de-passe-stdin]
    python -m app demo [--mot-de-passe-stdin]     démonstration fictive du tableau de bord (app/demo.py)
    python -m app demo --retirer                  la retirer

Le mot de passe (d'un compte, ou des deux administrateurs fictifs de la démonstration) est demandé
deux fois sans écho (ou lu sur l'entrée standard avec ``--mot-de-passe-stdin``, pour un script) ;
il n'est jamais passé en argument, pour ne pas rester dans l'historique du terminal. Le premier
compte créé est administrateur. Les migrations sont appliquées d'abord (le schéma ``app`` doit exister).
"""

from __future__ import annotations

import argparse
import getpass
import sys

from app.comptes import CompteInvalide, creer_compte
from app.reglages import MDP_LONGUEUR_MIN


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m app", description="Administration de l'API Uniwork Immo")
    sous = p.add_subparsers(dest="commande", required=True)
    c = sous.add_parser("creer-compte", help="créer un compte local (le premier est administrateur)")
    c.add_argument("identifiant", help="3 à 64 caractères : a-z 0-9 . _ -")
    c.add_argument("--role", choices=["admin", "utilisateur"], help="défaut : admin pour le premier compte")
    c.add_argument("--mot-de-passe-stdin", action="store_true", help="lire le mot de passe sur l'entrée standard")
    d = sous.add_parser("demo", help="créer (ou recréer) la démonstration fictive du tableau de bord")
    d.add_argument("--retirer", action="store_true", help="retirer la démonstration")
    d.add_argument("--mot-de-passe-stdin", action="store_true",
                   help="lire le mot de passe des administrateurs fictifs sur l'entrée standard")
    args = p.parse_args(argv)
    if args.commande == "demo" and args.retirer:
        return _demo(None)

    if args.mot_de_passe_stdin:
        mdp = sys.stdin.readline().rstrip("\r\n")
    else:
        mdp = getpass.getpass(f"Mot de passe ({MDP_LONGUEUR_MIN} caractères au moins) : ")
        if getpass.getpass("Confirmation : ") != mdp:
            print("les deux saisies diffèrent", file=sys.stderr)
            return 2
    if args.commande == "demo":
        return _demo(mdp)
    from db import creer_moteur, migrer

    migrer()
    moteur = creer_moteur()
    try:
        u = creer_compte(moteur, args.identifiant, mdp, args.role)
    except CompteInvalide as exc:
        print(f"refusé : {exc}", file=sys.stderr)
        return 2
    finally:
        moteur.dispose()
    print(f"compte « {u.identifiant} » créé (rôle {u.role})")
    return 0


def _demo(mdp: str | None) -> int:
    """Crée la démonstration (``mdp`` : mot de passe des administrateurs fictifs) ou la retire (None)."""
    from app import demo
    from db import creer_moteur, migrer

    if mdp is not None and not MDP_LONGUEUR_MIN <= len(mdp) <= 256:
        print(f"refusé : mot de passe de {MDP_LONGUEUR_MIN} à 256 caractères", file=sys.stderr)
        return 2
    migrer()
    moteur = creer_moteur()
    try:
        if mdp is None:
            n = demo.retirer(moteur)
            print(f"démonstration retirée : {n['comptes']} comptes, {n['organisations']} organisations, "
                  f"{n['plages']} plage de collecte")
            return 0
        n = demo.creer(moteur, mdp)
    except demo.DemoImpossible as exc:
        print(f"refusé : {exc}", file=sys.stderr)
        return 2
    finally:
        moteur.dispose()
    print(f"démonstration créée : {n['organisations']} organisations fictives (Atlas, Rive, Orme), "
          f"{n['administrateurs']} administrateurs ({', '.join(i for i, _ in demo.ADMINS)}), {n['comptes']} comptes "
          f"utilisateur dont une invitation en attente, {n['evenements']} événements sur 90 jours")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

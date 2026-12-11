"""Commandes d'administration de l'API.

    python -m app creer-compte <identifiant> [--role admin|utilisateur] [--mot-de-passe-stdin]

Le mot de passe est demandé deux fois sans écho (ou lu sur l'entrée standard avec
``--mot-de-passe-stdin``, pour un script) ; il n'est jamais passé en argument, pour ne pas
rester dans l'historique du terminal. Le premier compte créé est administrateur.
Les migrations sont appliquées d'abord (le schéma ``app`` doit exister).
"""

from __future__ import annotations

import argparse
import getpass
import sys

from app.comptes import CompteInvalide, creer_compte


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m app", description="Administration de l'API Uniwork Immo")
    sous = p.add_subparsers(dest="commande", required=True)
    c = sous.add_parser("creer-compte", help="créer un compte local (le premier est administrateur)")
    c.add_argument("identifiant", help="3 à 64 caractères : a-z 0-9 . _ -")
    c.add_argument("--role", choices=["admin", "utilisateur"], help="défaut : admin pour le premier compte")
    c.add_argument("--mot-de-passe-stdin", action="store_true", help="lire le mot de passe sur l'entrée standard")
    args = p.parse_args(argv)

    if args.mot_de_passe_stdin:
        mdp = sys.stdin.readline().rstrip("\r\n")
    else:
        mdp = getpass.getpass("Mot de passe (12 caractères au moins) : ")
        if getpass.getpass("Confirmation : ") != mdp:
            print("les deux saisies diffèrent", file=sys.stderr)
            return 2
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


if __name__ == "__main__":
    raise SystemExit(main())

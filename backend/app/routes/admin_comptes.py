"""Gestion des comptes clients par les administrateurs : organisations, invitations, suspension.

Routeur enregistré dans ``app/main.py`` ; ses routes (POST /admin/clients, /admin/users/invite, ...) sont
ajoutées par le lot 4 du tableau de bord.
"""

from __future__ import annotations

from fastapi import APIRouter

routeur = APIRouter(prefix="/admin", tags=["comptes clients"])

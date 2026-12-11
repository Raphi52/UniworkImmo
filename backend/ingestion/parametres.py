"""Seuils et constantes de l'ingestion — documentés dans docs/rapports/volumes-tours.md.

Seuil de bruit (contact / recouvrement)
---------------------------------------
Cadastre, PLU, cartes d'aléa et bâti sont numérisés sur des fonds différents : leurs limites
communes ne coïncident pas au centimètre, d'où des « lames » d'intersection de quelques m²
le long des bords. Une intersection est un RECOUVREMENT seulement si elle dépasse À LA FOIS
``SEUIL_BRUIT_M2`` et ``SEUIL_BRUIT_PCT`` de la parcelle ; sinon c'est un CONTACT, conservé et
affiché (« simple contact ») mais exclu des superficies et de la note.
Exemples : 0,8 m² sur une parcelle de 300 m² -> contact ; 30 m² sur 5 000 m² (0,6 %) ->
recouvrement ; 20 m² sur 5 000 m² (0,4 %) -> contact.
"""

from __future__ import annotations

SRID_STOCKAGE = 2154  # Lambert-93 : stockage et calculs métriques
SRID_SORTIE = 4326  # WGS84 : GeoJSON exposé

SEUIL_BRUIT_M2 = 1.0
SEUIL_BRUIT_PCT = 0.5

# Emprise de contrôle : un objet importé pour une commune doit toucher sa boîte englobante
# élargie de cette marge (Lambert-93, mètres), sinon il est rejeté (« hors emprise » : CRS faux
# ou données d'une autre commune).
MARGE_EMPRISE_M = 2_000.0

# Garde-fou de volume (couches qui ne peuvent pas être vides : commune, parcelles, bâti, mutations) :
# une nouvelle version qui retient moins de (100 - ce pourcentage) % des lignes de la version publiée
# est refusée (fichier tronqué, réponse partielle) et la version précédente reste servie.
CHUTE_VOLUME_MAX_PCT = 30.0

# Communes importées en même temps (fils d'exécution) ; chaque commune garde sa transaction.
PARALLELES_DEFAUT = 4

# DVF : nombre d'années pleines ou partielles publiées à importer (les plus récentes).
DVF_NB_ANNEES = 5
# Natures de mutation retenues comme « vente » pour les prix de terrain.
DVF_NATURES_VENTE = ("Vente", "Vente terrain à bâtir", "Adjudication")

# Pagination des API
APICARTO_PAGE = 1000
WFS_PAGE = 5000

USER_AGENT = "uniwork-immo/0.1 (outil local de prospection fonciere ; contact via le porteur)"

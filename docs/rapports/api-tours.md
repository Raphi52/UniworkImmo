# API sur Tours (INSEE 37261), lot 2 — mesure rapide

Mesure du **11/12/2026 à 20:14**, API lancée par uvicorn sur le poste du projet (Windows 11,
i7-10700F 16 fils, 32 Go, SSD ; PostgreSQL 16.16 + PostGIS 3.7.0 locaux, `127.0.0.1:55432`).
Base `uniwork` : 30 668 parcelles de Tours notées (`defaut-v1`) ; 6 communes présentes au moment
de la mesure. **Mesure faite pendant qu'un import du lot 4 tournait** (import n° 9 « en_cours ») :
les temps sont ceux d'un poste chargé, pas d'un poste au repos.

Ce n'est pas la recette de performance du dossier (page 8 : p95 ≤ 3 s sur 54 communes, 30 requêtes
représentatives, 5 utilisateurs simulés) : un seul utilisateur, une seule commune. Le lot 7 la refait.

## Rejouer

```powershell
.\scripts\env.ps1 start
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000   # terminal 1
python -m tests.api.scenario_tours --base http://127.0.0.1:8000                 # terminal 2 (après env.ps1)
```

Le script crée un compte temporaire (mot de passe aléatoire, jamais affiché), se connecte par HTTP,
rejoue tout ce qui suit et supprime le compte. Code de sortie 0 seulement si l'OpenAPI liste les
12 routes, le scénario rend des parcelles classées avec leur détail, la tuile de Tours n'est pas vide
et l'export CSV a le même total que la recherche. Les tests : `pytest backend` (dont `backend/tests/api`).

## Scénario de référence (dossier, page 3)

Corps de `POST /parcelles/search` :

```json
{"communes": ["37261"], "surface": {"min_m2": 500, "max_m2": 5000},
 "zonage": {"familles": ["U", "AU"], "mode": "couverture", "couverture_min_pct": 100},
 "bati": "sans",
 "contraintes": [{"type": "zone_risque", "categorie": "inondation", "presence": "exclure"}],
 "mode": "strict", "taille": 50}
```

| Variante | Parcelles retenues |
|---|---|
| Couverture U/AU 100 % (tolérance 0,5 point), strict | **436** |
| Intersection U/AU (au moins un recouvrement), strict | 456 |
| Couverture 100 %, mode exploration | 436 (aucune donnée INCONNUE sur Tours) |

« Hors zone inondable » exclut tous les niveaux (TRI fréquent, moyen, extrême et périmètre du PPRI)
dès un recouvrement ; un simple contact de bord ne compte pas. Le filtre accepte `niveaux` pour ne
viser qu'une partie (ex. `["frequent", "moyen"]`).

Tolérance de la couverture : **0,5 point**, le seuil de bruit de l'ingestion (`SEUIL_BRUIT_PCT`,
`ingestion/parametres.py`) — une lame de bord sous ce seuil est un « contact », pas une surface.

Tri (décision du plan du 11/12, la note `defaut-v1` sature à 100 sur Tours) : **note décroissante,
puis surface en zone U ou AU décroissante, puis identifiant**. Cinq premières : `37261000AR0703`
100,0 (3 980 m², 3 974 m² U/AU) ; `37261000BS0363` 100,0 (3 963 m², 3 852 m²) ; `37261000BS0321`
100,0 (2 411 m², 2 417 m²) ; `37261000AP0202` 100,0 (2 162 m², 2 154 m²) ; `37261000BN0275` 100,0
(1 864 m², 1 896 m²).

Fiche de la première (`GET /parcelles/37261000AR0703`, 79 ms) :

> Note 100.0/100 (defaut-v1) — 3980 m² cadastraux, 3974 m² en zone U ou AU (UP 100 %).
> Contraintes : aucun bâtiment identifié ; hors zone inondable identifiée ; servitudes AC1.
> À vérifier : règlement de la zone UP à lire ; 1 vente(s) DVF passée(s) (pas une mise en vente) ; une zone U ou AU ne prouve pas la constructibilité (OAP, servitudes, accès, réseaux).

Détail de la note : 7 lignes (5 critères notés + surfaces + atlas des zones inondables), toutes avec
source et date.

## Temps mesurés (HTTP, client sur le même poste)

| Requête | Médiane | p95 | Max | n |
|---|---|---|---|---|
| Scénario, page 1 (50 lignes) — premier appel après démarrage | 282 ms | | | 1 |
| Scénario, page 1, répété | **147 ms** | **174 ms** | 218 ms | 30 |
| Scénario avec poids personnalisés (note recalculée en SQL) | 189 ms | 218 ms | 230 ms | 30 |
| Scénario, page 5 | 157 ms | 186 ms | 199 ms | 30 |
| Tout Tours sans filtre (30 668 parcelles triées, page 1) | 266 ms | 297 ms | 303 ms | 30 |
| Fiche parcelle | 79 ms | | | 1 |
| Export CSV du scénario (436 lignes, 61 Ko) | 315 ms | | | 1 |
| Export XLSX de tout Tours (30 668 lignes, 3 Mo) | 11,6 s | | | 1 |

Le « premier appel » n'est pas un démarrage à froid de PostgreSQL (son cache était déjà chaud).

## Tuiles vectorielles

`GET /map/tiles/{z}/{x}/{y}` : MVT produit par `ST_AsMVT`, couche `parcelles`, attributs `id` et
`note`, cache HTTP privé 10 min + ETag (304 vérifié), compression gzip.

| Tuile (centre de Tours) | Taille | Transféré (gzip) | Temps |
|---|---|---|---|
| z13 (mesure préalable, hors API) | 885 Ko | 426 Ko | 1,9 s |
| z14/8223/5736 | 385 Ko | 199 Ko | 1 041 ms |
| z15/16447/11472 | 105 Ko | 58 Ko | 407 ms |
| z16/32894/22945 | 23 Ko | 14 Ko | 126 ms |

D'où un **zoom minimal de 14** : en dessous, la tuile est vide (204). L'interface (lot 3) affiche la
couche des parcelles à partir de z14 et peut sur-zoomer au-delà de z16.

## Ce que la mesure a fait changer

- **Export XLSX** : openpyxl (mode write_only) mettait 21 s pour les 30 668 lignes de Tours, lxml
  n'y changeait rien ; le fichier est désormais écrit directement (SpreadsheetML, ECMA-376) en
  2,7 s, et relu par openpyxl dans les tests. La requête d'export lit les états un par un au lieu
  du jsonb complet des composantes : 8,2 s → 4,3 s.
- **Tuiles** : zoom minimal passé de 13 à 14 et compression gzip (÷ 2).
- **Limite d'export** : 50 000 lignes (`UNIWORK_EXPORT_MAX_LIGNES`), au-delà 413 « affiner les
  filtres ». Pas de tâche différée : tout Tours s'exporte en moins de 12 s sous charge. À revoir
  au lot 4 si un export de 54 communes dépasse la limite ou le délai acceptable.

## Tests (`backend/tests/api`, 54 tests, httpx via le client de Starlette)

Authentification refusée sans session sur les 9 routes métier (et avec un jeton inventé), cookie
httpOnly SameSite=Lax, argon2id, blocage après 5 échecs, admin protégé, commande du premier compte ;
filtres : bornes 500 et 5 000 incluses, zones mixtes (intersection, couverture, sous-zone), contact
ou recouvrement, bâti, ventes, inconnus exclus en strict et gardés avec avertissement en exploration,
aucun doublon sur toutes les pages, tri stable, emprise ; poids personnalisés qui changent l'ordre et
égalent le calcul Python ; export CSV et XLSX identiques à la recherche (total, ordre, colonnes,
version), sélection, limite ; formules neutralisées (vérifié aussi en retirant la neutralisation :
2 tests rouges) ; fiche, couverture, communes, OpenAPI ; Tours réelle (scénario, tuile, export).

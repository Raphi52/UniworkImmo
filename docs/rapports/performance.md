# Recette de performance — 54 communes, 30 requêtes, 5 utilisateurs simulés

Produit par `python -m recette.perf --passes-chaudes 3` le 12/12/2026 à 03:53.

## Résultat

| mesure | cible | p95 mesuré | médiane | max | n | verdict |
|---|---|---|---|---|---|---|
| **toutes requêtes, à chaud** | ≤ 3 s | **1 311 ms** | 240 ms | 1 917 ms | 450 | ✅ tenu |
| **toutes requêtes, à froid** | ≤ 5 s | **1 430 ms** | 246 ms | 2 062 ms | 150 | ✅ tenu |
| page de recherche (`/parcelles/search`), à chaud | ≤ 3 s | 1 255 ms | 339 ms | 1 455 ms | 240 | ✅ |
| page de recherche (`/parcelles/search`), à froid | ≤ 5 s | 1 354 ms | 342 ms | 1 543 ms | 80 | ✅ |

Erreurs : **0** sur 600 requêtes (statut inattendu ou réponse vide). Cibles du dossier **tenues**.

## Machine et conditions

|  |  |
|---|---|
| processeur | Intel(R) Core(TM) i7-10700F CPU @ 2.90GHz (8 cœurs / 16 fils) |
| mémoire | 31,9 Go |
| système | Microsoft Windows 11 Professionnel 10.0.26300 |
| disque | C: sur Emtec X150 480GB (SSD, SATA) |
| base | PostgreSQL 16.16 + PostGIS 3.7.0, locale (127.0.0.1:55432), 2538 MB ; 307 530 parcelles notées sur 54 communes |
| API | uvicorn, un processus (comme la pile Docker), Python 3.12.16, sur le même poste ; client httpx dans le même poste (pas de réseau) |
| données | dernier import terminé le 12/12/2026 à 00:23 ; /health « ok », migration 0005 |
| utilisateurs | 5 en parallèle, une session chacun, les 30 requêtes dans un ordre propre à chaque utilisateur et à chaque passe (mélange déterministe) |
| à froid | PostgreSQL redémarré (cache partagé vide) et API neuve, puis 1 passe dès la première réponse de `/health` — redémarrage 5,3 s |
| à chaud | 3 passes de plus, sans redémarrage |
| à côté | pile Docker démarrée à côté, au repos (5 conteneurs : uniwork-immo-api-1, uniwork-immo-worker-1, uniwork-immo-caddy-1, uniwork-immo-frontend-1, uniwork-immo-db-1), avec sa propre base : elle ne sert aucune requête de la mesure |
| processeur à côté | 0,9 cœur occupé en moyenne par d'autres programmes pendant la mesure (brave 0,7) : charge faible |
| limite | le cache disque de Windows n'est PAS vidé (droits administrateur requis) : après un redémarrage du poste, la première minute peut être plus lente que la passe « à froid » ici |

## Par requête (5 utilisateurs ; à froid : 1 mesure par utilisateur, à chaud : 3 par utilisateur)

| # | requête | famille | froid max | chaud médiane | chaud p95 | chaud max | réponse | erreurs |
|---|---|---|---|---|---|---|---|---|
| 1 | recherche scénario de référence, 54 communes, page 1 | recherche | 1 045 ms | 1 088 ms | 1 246 ms | 1 246 ms | 37 Ko | 0 |
| 2 | recherche scénario, page 5 | recherche | 1 141 ms | 1 103 ms | 1 293 ms | 1 293 ms | 37 Ko | 0 |
| 3 | recherche scénario, 200 lignes | recherche | 1 514 ms | 1 100 ms | 1 276 ms | 1 276 ms | 111 Ko | 0 |
| 4 | recherche sans filtre, 54 communes (307 530 parcelles triées) | recherche | 784 ms | 708 ms | 823 ms | 823 ms | 37 Ko | 0 |
| 5 | recherche sans filtre, page 100 | recherche | 938 ms | 729 ms | 844 ms | 844 ms | 39 Ko | 0 |
| 6 | recherche scénario, Tours | recherche | 284 ms | 114 ms | 295 ms | 295 ms | 25 Ko | 0 |
| 7 | recherche zone AU (intersection), Joué-lès-Tours | recherche | 78 ms | 52 ms | 96 ms | 96 ms | 27 Ko | 0 |
| 8 | recherche 8 communes à risque INCONNU, exploration | recherche | 209 ms | 183 ms | 250 ms | 250 ms | 34 Ko | 0 |
| 9 | recherche 8 communes à risque INCONNU, strict | recherche | 176 ms | 27 ms | 138 ms | 138 ms | 3 Ko | 0 |
| 10 | recherche poids personnalisés (marché 35), 54 communes | recherche | 1 543 ms | 1 298 ms | 1 455 ms | 1 455 ms | 37 Ko | 0 |
| 11 | recherche avec ventes DVF, 54 communes | recherche | 422 ms | 369 ms | 532 ms | 532 ms | 37 Ko | 0 |
| 12 | recherche grandes parcelles A/N 5 000–20 000 m² | recherche | 368 ms | 269 ms | 377 ms | 377 ms | 43 Ko | 0 |
| 13 | recherche servitude AC1 exigée | recherche | 348 ms | 278 ms | 368 ms | 368 ms | 38 Ko | 0 |
| 14 | recherche dans une emprise (centre de Tours) | recherche | 213 ms | 180 ms | 298 ms | 298 ms | 37 Ko | 0 |
| 15 | recherche sous-zones UB et UC, 10 communes | recherche | 247 ms | 176 ms | 235 ms | 235 ms | 30 Ko | 0 |
| 16 | recherche 500–5 000 m² hors zone inondable (contact compris) | recherche | 607 ms | 586 ms | 687 ms | 687 ms | 37 Ko | 0 |
| 17 | points du scénario, 54 communes (carte) | carte | 1 290 ms | 1 138 ms | 1 311 ms | 1 311 ms | 313 Ko | 0 |
| 18 | points sans filtre, 54 communes (50 000 premiers) | carte | 2 062 ms | 1 721 ms | 1 917 ms | 1 917 ms | 2 285 Ko | 0 |
| 19 | points sans filtre, Tours | carte | 678 ms | 639 ms | 721 ms | 721 ms | 1 401 Ko | 0 |
| 20 | fiche 370060000E1399 (meilleure note) | fiche | 27 ms | 16 ms | 52 ms | 52 ms | 5 Ko | 0 |
| 21 | fiche 37056000ZH0095 (commune au RNU) | fiche | 209 ms | 19 ms | 87 ms | 87 ms | 4 Ko | 0 |
| 22 | fiche 37122000AZ0281 avec poids personnalisés | fiche | 97 ms | 18 ms | 115 ms | 115 ms | 5 Ko | 0 |
| 23 | fiche 37212000ZT0032 (plus de 5 ha) | fiche | 121 ms | 22 ms | 100 ms | 100 ms | 5 Ko | 0 |
| 24 | tuile z14 8223/5736 (Tours) | tuile | 665 ms | 641 ms | 739 ms | 739 ms | 376 Ko | 0 |
| 25 | tuile z15 16443/11480 (Joué-lès-Tours) | tuile | 233 ms | 189 ms | 279 ms | 279 ms | 55 Ko | 0 |
| 26 | tuile z16 32885/22978 (Montbazon) | tuile | 65 ms | 24 ms | 66 ms | 66 ms | 5 Ko | 0 |
| 27 | autour de moi, 300 m (Tours) | autre | 155 ms | 101 ms | 187 ms | 187 ms | 24 Ko | 0 |
| 28 | liste des communes | autre | 56 ms | 46 ms | 117 ms | 117 ms | 9 Ko | 0 |
| 29 | couverture des 54 communes | autre | 92 ms | 62 ms | 105 ms | 105 ms | 183 Ko | 0 |
| 30 | export CSV du scénario, Joué-lès-Tours | autre | 301 ms | 284 ms | 346 ms | 346 ms | 105 Ko | 0 |

## Par famille de requêtes

| famille | requêtes | froid p95 | chaud médiane | chaud p95 |
|---|---|---|---|---|
| autre | 4 | 281 ms | 77 ms | 326 ms |
| carte | 3 | 2 062 ms | 1 138 ms | 1 816 ms |
| fiche | 4 | 121 ms | 19 ms | 87 ms |
| recherche | 16 | 1 354 ms | 339 ms | 1 255 ms |
| tuile | 3 | 665 ms | 189 ms | 667 ms |

## Méthode

- p95 = 95e centile par la méthode du rang le plus proche (une valeur réellement mesurée), sur toutes les requêtes de la passe ; une mesure = envoi + lecture complète de la réponse (corps JSON, tuile MVT, CSV).
- Durée des passes : à froid 14,3 s ; à chaud 14,1 s, 14,4 s, 13,7 s.
- Scénario de référence : 500–5 000 m² (contenance, bornes incluses), 100 % en zone U ou AU, sans bâti identifié, hors zone inondable (recouvrement).
- Communes à risque INCONNU (requêtes 8 et 9) : 37054, 37194, 37211, 37212, 37250, 37257, 37271, 37278.
- Rejouer : `python -m recette.perf` depuis la racine du dépôt, PostgreSQL démarré (`.\scripts\env.ps1 start`) ; le script redémarre lui-même PostgreSQL et lance sa propre API (port 8011), puis l'arrête. Code 0 = cibles tenues.

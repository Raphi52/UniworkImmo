# Recette de performance — 54 communes, 30 requêtes, 5 utilisateurs simulés

Produit par `python -m recette.perf --passes-chaudes 3` le 12/12/2026 à 03:29.

## Résultat

| mesure | cible | p95 mesuré | médiane | max | n | verdict |
|---|---|---|---|---|---|---|
| **toutes requêtes, à chaud** | ≤ 3 s | **2 939 ms** | 465 ms | 3 999 ms | 450 | ✅ tenu |
| **toutes requêtes, à froid** | ≤ 5 s | **3 017 ms** | 569 ms | 4 617 ms | 150 | ✅ tenu |
| page de recherche (`/parcelles/search`), à chaud | ≤ 3 s | 2 787 ms | 714 ms | 3 577 ms | 240 | ✅ |
| page de recherche (`/parcelles/search`), à froid | ≤ 5 s | 2 956 ms | 926 ms | 3 263 ms | 80 | ✅ |

Erreurs : **0** sur 600 requêtes (statut inattendu ou réponse vide). Cibles du dossier **tenues**.

## Machine et conditions

|  |  |
|---|---|
| processeur | Intel(R) Core(TM) i7-10700F CPU @ 2.90GHz (8 cœurs / 16 fils) |
| mémoire | 31,9 Go |
| système | Microsoft Windows 11 Professionnel 10.0.26300 |
| disque | C: sur Emtec X150 480GB (SSD, SATA) |
| base | PostgreSQL 16.16 + PostGIS 3.7.0, locale (127.0.0.1:55432), 2537 MB ; 307 530 parcelles notées sur 54 communes |
| API | uvicorn, un processus (comme la pile Docker), Python 3.12.16, sur le même poste ; client httpx dans le même poste (pas de réseau) |
| données | dernier import terminé le 12/12/2026 à 00:23 ; /health « ok », migration 0005 |
| utilisateurs | 5 en parallèle, une session chacun, les 30 requêtes dans un ordre propre à chaque utilisateur et à chaque passe (mélange déterministe) |
| à froid | PostgreSQL redémarré (cache partagé vide) et API neuve, puis 1 passe dès la première réponse de `/health` — redémarrage 4,8 s |
| à chaud | 3 passes de plus, sans redémarrage |
| à côté | pile Docker démarrée à côté, au repos (5 conteneurs : uniwork-immo-api-1, uniwork-immo-worker-1, uniwork-immo-caddy-1, uniwork-immo-frontend-1, uniwork-immo-db-1), avec sa propre base : elle ne sert aucune requête de la mesure |
| processeur à côté | 7,6 cœurs occupés en moyenne par d'autres programmes pendant la mesure (PathOfExileSteam 5,9, electron 1,4) : les temps mesurés en sont allongés |
| limite | le cache disque de Windows n'est PAS vidé (droits administrateur requis) : après un redémarrage du poste, la première minute peut être plus lente que la passe « à froid » ici |

## Par requête (5 utilisateurs ; à froid : 1 mesure par utilisateur, à chaud : 3 par utilisateur)

| # | requête | famille | froid max | chaud médiane | chaud p95 | chaud max | réponse | erreurs |
|---|---|---|---|---|---|---|---|---|
| 1 | recherche scénario de référence, 54 communes, page 1 | recherche | 2 272 ms | 2 240 ms | 2 944 ms | 2 944 ms | 37 Ko | 0 |
| 2 | recherche scénario, page 5 | recherche | 2 720 ms | 2 293 ms | 3 098 ms | 3 098 ms | 37 Ko | 0 |
| 3 | recherche scénario, 200 lignes | recherche | 2 985 ms | 2 198 ms | 3 577 ms | 3 577 ms | 111 Ko | 0 |
| 4 | recherche sans filtre, 54 communes (307 530 parcelles triées) | recherche | 2 365 ms | 1 490 ms | 2 077 ms | 2 077 ms | 37 Ko | 0 |
| 5 | recherche sans filtre, page 100 | recherche | 2 106 ms | 1 454 ms | 2 031 ms | 2 031 ms | 39 Ko | 0 |
| 6 | recherche scénario, Tours | recherche | 602 ms | 215 ms | 314 ms | 314 ms | 25 Ko | 0 |
| 7 | recherche zone AU (intersection), Joué-lès-Tours | recherche | 318 ms | 99 ms | 223 ms | 223 ms | 27 Ko | 0 |
| 8 | recherche 8 communes à risque INCONNU, exploration | recherche | 382 ms | 308 ms | 533 ms | 533 ms | 34 Ko | 0 |
| 9 | recherche 8 communes à risque INCONNU, strict | recherche | 316 ms | 42 ms | 284 ms | 284 ms | 3 Ko | 0 |
| 10 | recherche poids personnalisés (marché 35), 54 communes | recherche | 3 263 ms | 2 787 ms | 3 414 ms | 3 414 ms | 37 Ko | 0 |
| 11 | recherche avec ventes DVF, 54 communes | recherche | 2 148 ms | 839 ms | 1 061 ms | 1 061 ms | 37 Ko | 0 |
| 12 | recherche grandes parcelles A/N 5 000–20 000 m² | recherche | 942 ms | 505 ms | 744 ms | 744 ms | 43 Ko | 0 |
| 13 | recherche servitude AC1 exigée | recherche | 1 561 ms | 678 ms | 801 ms | 801 ms | 38 Ko | 0 |
| 14 | recherche dans une emprise (centre de Tours) | recherche | 526 ms | 374 ms | 489 ms | 489 ms | 37 Ko | 0 |
| 15 | recherche sous-zones UB et UC, 10 communes | recherche | 886 ms | 413 ms | 572 ms | 572 ms | 30 Ko | 0 |
| 16 | recherche 500–5 000 m² hors zone inondable (contact compris) | recherche | 1 520 ms | 1 110 ms | 1 593 ms | 1 593 ms | 37 Ko | 0 |
| 17 | points du scénario, 54 communes (carte) | carte | 2 943 ms | 2 348 ms | 2 980 ms | 2 980 ms | 313 Ko | 0 |
| 18 | points sans filtre, 54 communes (50 000 premiers) | carte | 4 617 ms | 3 177 ms | 3 999 ms | 3 999 ms | 2 285 Ko | 0 |
| 19 | points sans filtre, Tours | carte | 1 525 ms | 1 083 ms | 1 528 ms | 1 528 ms | 1 401 Ko | 0 |
| 20 | fiche 370060000E1399 (meilleure note) | fiche | 200 ms | 29 ms | 118 ms | 118 ms | 5 Ko | 0 |
| 21 | fiche 37056000ZH0095 (commune au RNU) | fiche | 265 ms | 33 ms | 171 ms | 171 ms | 4 Ko | 0 |
| 22 | fiche 37122000AZ0281 avec poids personnalisés | fiche | 47 ms | 35 ms | 272 ms | 272 ms | 5 Ko | 0 |
| 23 | fiche 37212000ZT0032 (plus de 5 ha) | fiche | 110 ms | 32 ms | 157 ms | 157 ms | 5 Ko | 0 |
| 24 | tuile z14 8223/5736 (Tours) | tuile | 1 743 ms | 1 280 ms | 1 694 ms | 1 694 ms | 376 Ko | 0 |
| 25 | tuile z15 16443/11480 (Joué-lès-Tours) | tuile | 857 ms | 378 ms | 680 ms | 680 ms | 55 Ko | 0 |
| 26 | tuile z16 32885/22978 (Montbazon) | tuile | 91 ms | 44 ms | 71 ms | 71 ms | 5 Ko | 0 |
| 27 | autour de moi, 300 m (Tours) | autre | 209 ms | 172 ms | 213 ms | 213 ms | 24 Ko | 0 |
| 28 | liste des communes | autre | 568 ms | 174 ms | 367 ms | 367 ms | 9 Ko | 0 |
| 29 | couverture des 54 communes | autre | 487 ms | 142 ms | 303 ms | 303 ms | 183 Ko | 0 |
| 30 | export CSV du scénario, Joué-lès-Tours | autre | 1 142 ms | 546 ms | 849 ms | 849 ms | 105 Ko | 0 |

## Par famille de requêtes

| famille | requêtes | froid p95 | chaud médiane | chaud p95 |
|---|---|---|---|---|
| autre | 4 | 1 085 ms | 181 ms | 630 ms |
| carte | 3 | 4 617 ms | 2 348 ms | 3 549 ms |
| fiche | 4 | 214 ms | 32 ms | 157 ms |
| recherche | 16 | 2 956 ms | 714 ms | 2 787 ms |
| tuile | 3 | 1 743 ms | 378 ms | 1 509 ms |

## Méthode

- p95 = 95e centile par la méthode du rang le plus proche (une valeur réellement mesurée), sur toutes les requêtes de la passe ; une mesure = envoi + lecture complète de la réponse (corps JSON, tuile MVT, CSV).
- Durée des passes : à froid 33,1 s ; à chaud 30,3 s, 27,0 s, 27,6 s.
- Scénario de référence : 500–5 000 m² (contenance, bornes incluses), 100 % en zone U ou AU, sans bâti identifié, hors zone inondable (recouvrement).
- Communes à risque INCONNU (requêtes 8 et 9) : 37054, 37194, 37211, 37212, 37250, 37257, 37271, 37278.
- Rejouer : `python -m recette.perf` depuis la racine du dépôt, PostgreSQL démarré (`.\scripts\env.ps1 start`) ; le script redémarre lui-même PostgreSQL et lance sa propre API (port 8011), puis l'arrête. Code 0 = cibles tenues.

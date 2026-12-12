# Recette de performance — 54 communes, 30 requêtes, 5 utilisateurs simulés

Produit par `python -m recette.perf --passes-chaudes 3` le 12/12/2026 à 01:53.

## Résultat

| mesure | cible | p95 mesuré | médiane | max | n | verdict |
|---|---|---|---|---|---|---|
| **toutes requêtes, à chaud** | ≤ 3 s | **2 116 ms** | 421 ms | 5 865 ms | 450 | ✅ tenu |
| **toutes requêtes, à froid** | ≤ 5 s | **2 031 ms** | 380 ms | 5 606 ms | 150 | ✅ tenu |
| page de recherche (`/parcelles/search`), à chaud | ≤ 3 s | 1 823 ms | 619 ms | 2 377 ms | 240 | ✅ |
| page de recherche (`/parcelles/search`), à froid | ≤ 5 s | 1 754 ms | 664 ms | 2 408 ms | 80 | ✅ |

Erreurs : **0** sur 600 requêtes (statut inattendu ou réponse vide). Cibles du dossier **tenues**.

## Machine et conditions

|  |  |
|---|---|
| processeur | Intel(R) Core(TM) i7-10700F CPU @ 2.90GHz (8 cœurs / 16 fils) |
| mémoire | 31,9 Go |
| système | Microsoft Windows 11 Professionnel 10.0.26300 |
| disque | C: sur Emtec X150 480GB (SSD, SATA) |
| base | PostgreSQL 16.16 + PostGIS 3.7.0, locale (127.0.0.1:55432), 2969 MB ; 307 530 parcelles notées sur 54 communes |
| API | uvicorn, un processus (comme la pile Docker), Python 3.12.16, sur le même poste ; client httpx dans le même poste (pas de réseau) |
| données | dernier import terminé le 12/12/2026 à 00:23 ; /health « ok », migration 0003 |
| utilisateurs | 5 en parallèle, une session chacun, les 30 requêtes dans un ordre propre à chaque utilisateur et à chaque passe (mélange déterministe) |
| à froid | PostgreSQL redémarré (cache partagé vide) et API neuve, puis 1 passe dès la première réponse de `/health` — redémarrage 3,8 s |
| à chaud | 3 passes de plus, sans redémarrage |
| à côté | pile Docker démarrée à côté, au repos (5 conteneurs : uniwork-immo-api-1, uniwork-immo-worker-1, uniwork-immo-caddy-1, uniwork-immo-frontend-1, uniwork-immo-db-1), avec sa propre base : elle ne sert aucune requête de la mesure |
| limite | le cache disque de Windows n'est PAS vidé (droits administrateur requis) : après un redémarrage du poste, la première minute peut être plus lente que la passe « à froid » ici |

## Par requête (5 utilisateurs ; à froid : 1 mesure par utilisateur, à chaud : 3 par utilisateur)

| # | requête | famille | froid max | chaud médiane | chaud p95 | chaud max | réponse | erreurs |
|---|---|---|---|---|---|---|---|---|
| 1 | recherche scénario de référence, 54 communes, page 1 | recherche | 1 674 ms | 1 445 ms | 2 116 ms | 2 116 ms | 37 Ko | 0 |
| 2 | recherche scénario, page 5 | recherche | 1 572 ms | 1 545 ms | 1 917 ms | 1 917 ms | 37 Ko | 0 |
| 3 | recherche scénario, 200 lignes | recherche | 2 031 ms | 1 514 ms | 1 990 ms | 1 990 ms | 111 Ko | 0 |
| 4 | recherche sans filtre, 54 communes (307 530 parcelles triées) | recherche | 1 195 ms | 1 227 ms | 2 273 ms | 2 273 ms | 37 Ko | 0 |
| 5 | recherche sans filtre, page 100 | recherche | 1 433 ms | 1 189 ms | 1 572 ms | 1 572 ms | 39 Ko | 0 |
| 6 | recherche scénario, Tours | recherche | 373 ms | 151 ms | 724 ms | 724 ms | 25 Ko | 0 |
| 7 | recherche zone AU (intersection), Joué-lès-Tours | recherche | 85 ms | 81 ms | 396 ms | 396 ms | 27 Ko | 0 |
| 8 | recherche 8 communes à risque INCONNU, exploration | recherche | 597 ms | 206 ms | 841 ms | 841 ms | 34 Ko | 0 |
| 9 | recherche 8 communes à risque INCONNU, strict | recherche | 202 ms | 41 ms | 520 ms | 520 ms | 3 Ko | 0 |
| 10 | recherche poids personnalisés (marché 35), 54 communes | recherche | 2 408 ms | 1 580 ms | 2 377 ms | 2 377 ms | 37 Ko | 0 |
| 11 | recherche avec ventes DVF, 54 communes | recherche | 757 ms | 508 ms | 621 ms | 621 ms | 37 Ko | 0 |
| 12 | recherche grandes parcelles A/N 5 000–20 000 m² | recherche | 330 ms | 328 ms | 758 ms | 758 ms | 43 Ko | 0 |
| 13 | recherche servitude AC1 exigée | recherche | 803 ms | 456 ms | 769 ms | 769 ms | 38 Ko | 0 |
| 14 | recherche dans une emprise (centre de Tours) | recherche | 536 ms | 256 ms | 449 ms | 449 ms | 37 Ko | 0 |
| 15 | recherche sous-zones UB et UC, 10 communes | recherche | 731 ms | 679 ms | 1 116 ms | 1 116 ms | 30 Ko | 0 |
| 16 | recherche 500–5 000 m² hors zone inondable (contact compris) | recherche | 1 754 ms | 1 417 ms | 1 836 ms | 1 836 ms | 37 Ko | 0 |
| 17 | points du scénario, 54 communes (carte) | carte | 2 259 ms | 1 805 ms | 2 135 ms | 2 135 ms | 286 Ko | 0 |
| 18 | points sans filtre, 54 communes (50 000 premiers) | carte | 5 606 ms | 3 794 ms | 5 865 ms | 5 865 ms | 2 089 Ko | 0 |
| 19 | points sans filtre, Tours | carte | 1 859 ms | 1 857 ms | 2 287 ms | 2 287 ms | 1 281 Ko | 0 |
| 20 | fiche 370060000E1399 (meilleure note) | fiche | 41 ms | 26 ms | 100 ms | 100 ms | 5 Ko | 0 |
| 21 | fiche 37056000ZH0095 (commune au RNU) | fiche | 138 ms | 26 ms | 263 ms | 263 ms | 4 Ko | 0 |
| 22 | fiche 37122000AZ0281 avec poids personnalisés | fiche | 60 ms | 27 ms | 455 ms | 455 ms | 5 Ko | 0 |
| 23 | fiche 37212000ZT0032 (plus de 5 ha) | fiche | 286 ms | 23 ms | 120 ms | 120 ms | 5 Ko | 0 |
| 24 | tuile z14 8223/5736 (Tours) | tuile | 1 039 ms | 852 ms | 1 696 ms | 1 696 ms | 376 Ko | 0 |
| 25 | tuile z15 16443/11480 (Joué-lès-Tours) | tuile | 253 ms | 219 ms | 552 ms | 552 ms | 55 Ko | 0 |
| 26 | tuile z16 32885/22978 (Montbazon) | tuile | 95 ms | 29 ms | 323 ms | 323 ms | 5 Ko | 0 |
| 27 | autour de moi, 300 m (Tours) | autre | 235 ms | 119 ms | 617 ms | 617 ms | 24 Ko | 0 |
| 28 | liste des communes | autre | 103 ms | 62 ms | 344 ms | 344 ms | 9 Ko | 0 |
| 29 | couverture des 54 communes | autre | 106 ms | 86 ms | 242 ms | 242 ms | 183 Ko | 0 |
| 30 | export CSV du scénario, Joué-lès-Tours | autre | 442 ms | 403 ms | 914 ms | 914 ms | 105 Ko | 0 |

## Par famille de requêtes

| famille | requêtes | froid p95 | chaud médiane | chaud p95 |
|---|---|---|---|---|
| autre | 4 | 418 ms | 113 ms | 678 ms |
| carte | 3 | 5 606 ms | 1 920 ms | 4 177 ms |
| fiche | 4 | 138 ms | 26 ms | 192 ms |
| recherche | 16 | 1 754 ms | 619 ms | 1 823 ms |
| tuile | 3 | 1 039 ms | 244 ms | 1 275 ms |

## Méthode

- p95 = 95e centile par la méthode du rang le plus proche (une valeur réellement mesurée), sur toutes les requêtes de la passe ; une mesure = envoi + lecture complète de la réponse (corps JSON, tuile MVT, CSV).
- Durée des passes : à froid 23,7 s ; à chaud 25,0 s, 24,2 s, 24,1 s.
- Scénario de référence : 500–5 000 m² (contenance, bornes incluses), 100 % en zone U ou AU, sans bâti identifié, hors zone inondable (recouvrement).
- Communes à risque INCONNU (requêtes 8 et 9) : 37054, 37194, 37211, 37212, 37250, 37257, 37271, 37278.
- Rejouer : `python -m recette.perf` depuis la racine du dépôt, PostgreSQL démarré (`.\scripts\env.ps1 start`) ; le script redémarre lui-même PostgreSQL et lance sa propre API (port 8011), puis l'arrête. Code 0 = cibles tenues.

# Montée en charge du moteur — 6, 22 puis 54 communes (lot 4)

Mesures du 11/12/2026 sur le poste de développement : Windows 11, i7-10700F (16 fils), 32 Go, SSD ;
PostgreSQL 16.16 + PostGIS 3.7.0 locaux (`127.0.0.1:55432`, `shared_buffers` 1 Go, `work_mem` 64 Mo),
lancés par `.\scripts\env.ps1 start`. Chaque palier est un **import complet** (tous les fichiers
retéléchargés, aucun cache) de toutes ses communes, lancé depuis `backend\`. Les tableaux par palier sont
produits par `python -m ingestion rapport --palier --job N` : ils sont lus dans le journal de l'import en
base (`import_job`), pas recopiés à la main.

## En bref

| palier | communes | moteur | à la fois | durée totale | parcelles notées | couches non validées | base à la fin |
|---|---|---|---|---|---|---|---|
| P1 | 6 | lot 1 d'origine (mesure de référence) | 1 | **1 515 s** (25 min) | 80 947 | 2 : TRI et PPRI de Chambray-lès-Tours (défaut n° 2) | 944 Mo (591 Mo avant) |
| P2 | 22 | corrigé | 4 | **853 s** (14 min) | 145 068 | 0 | 1 585 Mo |
| P3 | 54 | corrigé | 4 | **1 404 s** (23 min) | **307 530** | 4 : zonage et prescriptions des 2 communes au RNU, INCONNUS par construction | 2 856 Mo |
| refresh | 54 | incrémental | 4 | **354 s** (6 min), code 0 | 0 republiée : 52 inchangées, 2 au RNU recontrôlées | 4 (les mêmes, RNU) | 2 725 Mo |

- **Les 54 communes sont en base avec leurs notes** : 307 530 parcelles, 307 530 notées (`defaut-v1`), aucune
  commune incomplète (comptage SQL par commune en section 6, rejoué après le rafraîchissement : identique).
- Calcul (croisements + notes, cumulé sur les communes) : P1 1 003 + 150 s ; P2 586 + 372 s ; P3 754 + 356 s.
  Les croisements de Joué-lès-Tours passent de **369 s à 34 s** (défaut n° 1).
- Couverture des 54 communes : toutes les couches `disponible`, sauf zonage et prescriptions de La
  Chapelle-aux-Naux et Rivarennes, **`INCONNU`** (communes au RNU).
- `python -m ingestion refresh` lancé à la main par l'action même de la tâche planifiée
  (`.\scripts\planifier-import.ps1 executer`) : **code 0 en 354 s**, cadastre et DVF non retéléchargés
  (millésimes déjà publiés), les autres sources téléchargées puis reconnues identiques par leur empreinte.
- Test de résilience automatisé (source coupée, fichier tronqué, format changé) et `pytest` backend : verts
  (section 5). La tâche planifiée n'est **pas enregistrée** : `planifier-import.ps1 etat` → « aucune tâche
  enregistrée ».
- Recherche type sur les 307 530 parcelles (500 à 5 000 m², 50 meilleures notes) : 3 à 6 ms à chaud dans
  PostgreSQL, 8 à 12 ms limitée à 5 communes (`EXPLAIN ANALYZE`, indicatif : la mesure p95 de l'API relève
  des lots 2 et 7).

## 1. Territoire : 54 communes, contrôlées dans le référentiel

`python -m ingestion territoire construire` interroge l'API Découpage administratif
(`geo.api.gouv.fr/epcis?codeDepartement=37`, puis `/epcis/{siren}/communes`) et écrit le jeu de recette
versionné. Rien n'est codé en dur : la définition écrite à la main ne contient que des **noms** (repris du
dossier, page 2) ; codes SIREN, codes INSEE et rattachements viennent de l'API.

| fichier | rôle |
|---|---|
| `config/territoire/scot-tourangeau.definition.json` | définition d'après le dossier : 3 intercommunalités par leur nom, nombre de communes annoncé, paliers P0 à P3 (communes nommées ou intercommunalités) |
| `config/territoire/scot-tourangeau.json` | jeu de recette : version `2026-12-11`, date et heure de constitution, requêtes faites, 54 communes (code INSEE **en texte**, nom, EPCI, population), paliers résolus en codes, écarts, empreinte des codes (un fichier retouché à la main est refusé au chargement) |

Recontrôle du 11/12/2026 : **aucun écart avec le dossier**.

| intercommunalité (dossier) | nom et SIREN dans le référentiel | annoncé | constaté |
|---|---|---|---|
| Tours Métropole Val de Loire | Tours Métropole Val de Loire, 243700754 | 22 | 22 |
| Touraine-Est Vallées | CC Touraine-Est Vallées, 200073161 | 10 | 10 |
| Touraine Vallée de l'Indre | CC Touraine Vallée de l'Indre, 200072650 | 22 | 22 |
| **Total SCoT** | | **54** | **54** |

Paliers : P0 Tours (37261) ; P1 Tours, Saint-Cyr-sur-Loire, Saint-Avertin, Joué-lès-Tours, Chambray-lès-Tours,
Fondettes (6) ; P2 les 22 communes de la métropole ; P3 les 54. `python -m ingestion territoire afficher
--palier P1` les liste ; `run --palier P2` ou `refresh` (toutes) les importent.

Documents d'urbanisme constatés le même jour (API Carto GPU) : 42 communes ont leur PLU (Tours a en plus le
PSMV) ; **10 communes partagent le PLUi de Touraine-Est Vallées** (`DU_200073161`) ; **2 communes sont au RNU**,
sans document : **La Chapelle-aux-Naux (37056)** et **Rivarennes (37200)** ; aucune carte communale.

## 2. Mesures par palier

### P1 — Tours et 5 communes voisines (6)

Moteur du lot 1 tel que livré, en série : c'est la mesure de référence qui a révélé les défauts n° 1 et 2. Taille de la base mesurée par `pg_database_size` avant (591 Mo) et après (944 Mo) : le moteur d'origine ne l'enregistrait pas dans le journal.

Import n° 8 — **partiel** — `python -m ingestion run --palier P1`

- 6 communes, 1 à la fois ; début 2026-12-11 19:45:33 ; durée totale **1515 s**
- Taille de la base : non mesurée

Par commune (durées en secondes ; import = téléchargement et contrôles, calcul = croisements et notes dans la transaction de publication) :

| INSEE | commune | état | parcelles | notées | import | remplacement | croisements | notes | couches non validées |
|---|---|---|---|---|---|---|---|---|---|
| 37050 | Chambray-lès-Tours | partiel | 7 538 | 7 538 | 19.4 | 2.0 | 66.2 | 6.0 | zone_inondable_tri indisponible; zone_inondable_ppri indisponible |
| 37109 | Fondettes | reussi | 10 393 | 10 393 | 35.9 | 2.0 | 142.1 | 10.7 |  |
| 37122 | Joué-lès-Tours | reussi | 15 776 | 15 776 | 49.7 | 8.7 | 369.4 | 19.6 |  |
| 37208 | Saint-Avertin | reussi | 8 327 | 8 327 | 39.7 | 2.7 | 163.1 | 11.8 |  |
| 37214 | Saint-Cyr-sur-Loire | reussi | 8 245 | 8 245 | 39.4 | 3.5 | 142.9 | 12.6 |  |
| 37261 | Tours | reussi | 30 668 | 30 668 | 132.3 | 28.0 | 119.2 | 89.2 |  |

Durées cumulées (toutes communes) : import 316 s, remplacement 47 s, croisements 1003 s, notes 150 s.

Volumes par couche (somme des communes) :

| couche | lus | retenus | rejets | géométries réparées | communes par état |
|---|---|---|---|---|---|
| commune | 6 | 6 | 0 | 0 | validee 6 |
| parcelle | 80 947 | 80 947 | 0 | 0 | validee 6 |
| batiment_cadastre | 94 786 | 94 786 | 0 | 0 | validee 6 |
| batiment_bdtopo | 91 492 | 91 492 | 0 | 0 | validee 6 |
| document_urbanisme | 7 | 7 | 0 | 2 | validee 6 |
| zone_urba | 885 | 885 | 0 | 2 | validee 6 |
| prescription | 10 993 | 10 993 | 0 | 3 | validee 6 |
| servitude | 452 | 452 | 0 | 0 | validee 6 |
| zone_inondable_tri | 15 | 15 | 0 | 0 | indisponible 1, validee 5 |
| zone_inondable_ppri | 30 | 30 | 0 | 0 | indisponible 1, validee 5 |
| azi | 0 | 0 | 0 | 0 | validee 6 |
| mutation | 26 160 | 26 160 | 0 | 0 | validee 6 |
| mutation_parcelle | 31 576 | 31 576 | 0 | 0 | validee 6 |

Croisements écrits : parcelle_zone 94 971, parcelle_batiment 352 090, mutation_parcelle_mises_a_jour 31 576, parcelle_contrainte_surfacique 281 388, parcelle_contrainte_lineaire_ponctuelle 6 085

Parcelles notées : **80 947** ; critères INCONNUS (parcelles) : risques 7 538, surface_utile 211

Erreurs : 2 couche(s) non validée(s), 0 trace(s) d'exception.

| INSEE | couche | état | raison |
|---|---|---|---|
| 37050 | zone_inondable_tri | indisponible | https://www.georisques.gouv.fr/services ALEA_SYNT_01_01FOR_FXX : réponse non GeoJSON ('') |
| 37050 | zone_inondable_ppri | indisponible | https://mapsref.brgm.fr/wxs/georisques/risques PPRN_PERIMETRE_INOND : réponse non GeoJSON ('') |

### P2 — Tours Métropole Val de Loire (22)

Moteur corrigé (défauts n° 1, 2, 4 et 5), 4 communes à la fois. La durée « import » d'une commune compte aussi l'attente des ressources partagées (fichiers DVF départementaux lus une fois pour toutes).

Import n° 9 — **reussi** — `python -m ingestion run --palier P2 --paralleles 4`

- 22 communes, 4 à la fois ; début 2026-12-11 20:11:49 ; durée totale **853 s**
- Taille de la base à la fin : **1 585 Mo**

Par commune (durées en secondes ; import = téléchargement et contrôles, calcul = croisements et notes dans la transaction de publication) :

| INSEE | commune | état | parcelles | notées | import | remplacement | croisements | notes | couches non validées |
|---|---|---|---|---|---|---|---|---|---|
| 37018 | Ballan-Miré | reussi | 6 627 | 6 627 | 106.7 | 3.2 | 18.9 | 16.4 |  |
| 37025 | Berthenay | reussi | 1 318 | 1 318 | 77.2 | 0.7 | 8.4 | 0.7 |  |
| 37050 | Chambray-lès-Tours | reussi | 7 538 | 7 538 | 151.8 | 17.2 | 19.8 | 15.8 |  |
| 37054 | Chanceaux-sur-Choisille | reussi | 2 965 | 2 965 | 31.5 | 1.0 | 4.2 | 3.1 |  |
| 37099 | Druye | reussi | 1 944 | 1 944 | 39.6 | 0.3 | 5.5 | 1.0 |  |
| 37109 | Fondettes | reussi | 10 393 | 10 393 | 182.7 | 36.7 | 32.1 | 26.8 |  |
| 37122 | Joué-lès-Tours | reussi | 15 776 | 15 776 | 100.4 | 9.9 | 33.6 | 30.1 |  |
| 37139 | Luynes | reussi | 7 896 | 7 896 | 84.4 | 3.0 | 18.7 | 16.6 |  |
| 37151 | La Membrolle-sur-Choisille | reussi | 2 081 | 2 081 | 23.8 | 1.3 | 3.2 | 1.8 |  |
| 37152 | Mettray | reussi | 1 978 | 1 978 | 81.9 | 0.7 | 4.1 | 1.2 |  |
| 37172 | Notre-Dame-d'Oé | reussi | 3 317 | 3 317 | 14.2 | 1.1 | 6.1 | 7.9 |  |
| 37179 | Parçay-Meslay | reussi | 3 276 | 3 276 | 20.6 | 0.7 | 5.1 | 8.3 |  |
| 37195 | La Riche | reussi | 5 079 | 5 079 | 146.8 | 3.1 | 25.0 | 11.3 |  |
| 37203 | Rochecorbon | reussi | 5 711 | 5 711 | 43.2 | 2.2 | 16.4 | 33.6 |  |
| 37208 | Saint-Avertin | reussi | 8 327 | 8 327 | 193.1 | 14.0 | 56.4 | 16.1 |  |
| 37214 | Saint-Cyr-sur-Loire | reussi | 8 245 | 8 245 | 96.5 | 4.7 | 24.1 | 15.2 |  |
| 37217 | Saint-Étienne-de-Chigny | reussi | 4 561 | 4 561 | 84.4 | 0.7 | 5.8 | 8.1 |  |
| 37219 | Saint-Genouph | reussi | 1 719 | 1 719 | 70.0 | 0.6 | 7.5 | 1.1 |  |
| 37233 | Saint-Pierre-des-Corps | reussi | 7 026 | 7 026 | 96.3 | 3.8 | 32.9 | 18.5 |  |
| 37243 | Savonnières | reussi | 4 538 | 4 538 | 52.0 | 2.1 | 15.1 | 34.3 |  |
| 37261 | Tours | reussi | 30 668 | 30 668 | 191.8 | 71.2 | 231.0 | 101.2 |  |
| 37272 | Villandry | reussi | 4 085 | 4 085 | 83.2 | 0.9 | 12.2 | 2.6 |  |

Durées cumulées (toutes communes) : import 1972 s, remplacement 179 s, croisements 586 s, notes 372 s.

Volumes par couche (somme des communes) :

| couche | lus | retenus | rejets | géométries réparées | communes par état |
|---|---|---|---|---|---|
| commune | 22 | 22 | 0 | 0 | validee 22 |
| parcelle | 145 068 | 145 068 | 0 | 1 | validee 22 |
| batiment_cadastre | 146 140 | 146 138 | 2 | 2 | validee 22 |
| batiment_bdtopo | 140 562 | 140 562 | 0 | 0 | validee 22 |
| document_urbanisme | 23 | 23 | 0 | 5 | validee 22 |
| zone_urba | 1 900 | 1 900 | 0 | 4 | validee 22 |
| prescription | 15 156 | 15 156 | 0 | 16 | validee 22 |
| servitude | 667 | 667 | 0 | 1 | validee 22 |
| zone_inondable_tri | 45 | 45 | 0 | 0 | validee 22 |
| zone_inondable_ppri | 44 | 44 | 0 | 0 | validee 22 |
| azi | 0 | 0 | 0 | 0 | validee 22 |
| mutation | 32 452 | 32 452 | 0 | 0 | validee 22 |
| mutation_parcelle | 42 372 | 42 372 | 0 | 0 | validee 22 |

Croisements écrits : parcelle_zone 177 568, parcelle_batiment 519 295, mutation_parcelle_mises_a_jour 42 372, parcelle_contrainte_surfacique 450 546, parcelle_contrainte_lineaire_ponctuelle 10 662

Parcelles notées : **145 068** ; critères INCONNUS (parcelles) : risques 2 965, surface_utile 308

Erreurs : 0 couche(s) non validée(s), 0 trace(s) d'exception.

### P3 — SCoT tourangeau (54)

Moteur corrigé, 4 communes à la fois, les plus peuplées d'abord. État « partiel » : les deux communes au RNU ont zonage et prescriptions INCONNUS, comme demandé ; aucune exception.

Import n° 10 — **partiel** — `python -m ingestion run --palier P3 --paralleles 4`

- 54 communes, 4 à la fois ; début 2026-12-11 20:26:56 ; durée totale **1404 s**
- Taille de la base à la fin : **2 856 Mo**

Par commune (durées en secondes ; import = téléchargement et contrôles, calcul = croisements et notes dans la transaction de publication) :

| INSEE | commune | état | parcelles | notées | import | remplacement | croisements | notes | couches non validées |
|---|---|---|---|---|---|---|---|---|---|
| 37006 | Artannes-sur-Indre | reussi | 4 749 | 4 749 | 94.3 | 1.3 | 5.2 | 2.7 |  |
| 37014 | Azay-le-Rideau | reussi | 7 330 | 7 330 | 79.9 | 0.9 | 7.8 | 7.5 |  |
| 37015 | Azay-sur-Cher | reussi | 5 519 | 5 519 | 81.0 | 0.9 | 11.3 | 3.3 |  |
| 37018 | Ballan-Miré | reussi | 6 627 | 6 627 | 134.4 | 22.3 | 13.2 | 11.4 |  |
| 37025 | Berthenay | reussi | 1 318 | 1 318 | 39.9 | 0.6 | 5.7 | 0.8 |  |
| 37038 | Bréhémont | reussi | 2 338 | 2 338 | 83.3 | 1.1 | 8.1 | 1.7 |  |
| 37050 | Chambray-lès-Tours | reussi | 7 538 | 7 538 | 102.8 | 3.9 | 10.5 | 7.0 |  |
| 37052 | Chançay | reussi | 5 864 | 5 864 | 19.3 | 0.5 | 4.9 | 5.9 |  |
| 37054 | Chanceaux-sur-Choisille | reussi | 2 965 | 2 965 | 77.4 | 14.2 | 3.8 | 1.9 |  |
| 37056 | La Chapelle-aux-Naux | partiel | 1 441 | 1 441 | 25.1 | 0.4 | 4.2 | 0.9 | zone_urba indisponible; prescription indisponible |
| 37067 | Cheillé | reussi | 3 304 | 3 304 | 46.1 | 0.4 | 9.3 | 1.9 |  |
| 37099 | Druye | reussi | 1 944 | 1 944 | 72.7 | 2.5 | 11.3 | 1.0 |  |
| 37104 | Esvres | reussi | 9 306 | 9 306 | 54.3 | 3.4 | 9.1 | 6.3 |  |
| 37109 | Fondettes | reussi | 10 393 | 10 393 | 39.9 | 34.9 | 42.0 | 9.7 |  |
| 37122 | Joué-lès-Tours | reussi | 15 776 | 15 776 | 93.0 | 12.6 | 21.6 | 17.9 |  |
| 37124 | Larçay | reussi | 3 390 | 3 390 | 94.2 | 0.8 | 12.0 | 6.5 |  |
| 37128 | Lignières-de-Touraine | reussi | 3 246 | 3 246 | 44.1 | 0.4 | 7.5 | 2.0 |  |
| 37139 | Luynes | reussi | 7 896 | 7 896 | 97.0 | 3.8 | 11.2 | 6.9 |  |
| 37151 | La Membrolle-sur-Choisille | reussi | 2 081 | 2 081 | 70.9 | 0.5 | 4.1 | 1.6 |  |
| 37152 | Mettray | reussi | 1 978 | 1 978 | 35.6 | 0.5 | 2.7 | 1.3 |  |
| 37153 | Monnaie | reussi | 5 757 | 5 757 | 61.7 | 1.1 | 8.4 | 3.7 |  |
| 37154 | Montbazon | reussi | 4 292 | 4 292 | 61.6 | 0.7 | 5.0 | 3.8 |  |
| 37156 | Montlouis-sur-Loire | reussi | 13 621 | 13 621 | 121.8 | 4.2 | 22.3 | 10.6 |  |
| 37159 | Monts | reussi | 7 111 | 7 111 | 87.8 | 7.1 | 21.6 | 4.8 |  |
| 37172 | Notre-Dame-d'Oé | reussi | 3 317 | 3 317 | 44.5 | 10.4 | 3.1 | 2.5 |  |
| 37179 | Parçay-Meslay | reussi | 3 276 | 3 276 | 46.6 | 5.5 | 3.5 | 2.1 |  |
| 37186 | Pont-de-Ruan | reussi | 1 658 | 1 658 | 27.4 | 0.2 | 1.7 | 0.9 |  |
| 37194 | Reugny | reussi | 3 494 | 3 494 | 43.0 | 0.8 | 4.0 | 1.7 |  |
| 37195 | La Riche | reussi | 5 079 | 5 079 | 92.5 | 17.7 | 28.8 | 7.9 |  |
| 37197 | Rigny-Ussé | reussi | 1 659 | 1 659 | 47.0 | 0.6 | 7.8 | 1.0 |  |
| 37200 | Rivarennes | partiel | 4 014 | 4 014 | 70.7 | 0.7 | 7.7 | 2.1 | zone_urba indisponible; prescription indisponible |
| 37203 | Rochecorbon | reussi | 5 711 | 5 711 | 107.7 | 11.5 | 15.4 | 7.3 |  |
| 37205 | Saché | reussi | 3 460 | 3 460 | 41.3 | 0.4 | 4.4 | 4.0 |  |
| 37208 | Saint-Avertin | reussi | 8 327 | 8 327 | 117.4 | 6.4 | 17.4 | 8.6 |  |
| 37211 | Saint-Branchs | reussi | 7 926 | 7 926 | 63.2 | 0.9 | 6.2 | 3.8 |  |
| 37212 | Sainte-Catherine-de-Fierbois | reussi | 1 452 | 1 452 | 40.8 | 0.2 | 1.8 | 1.3 |  |
| 37214 | Saint-Cyr-sur-Loire | reussi | 8 245 | 8 245 | 91.4 | 11.2 | 16.6 | 9.7 |  |
| 37217 | Saint-Étienne-de-Chigny | reussi | 4 561 | 4 561 | 63.7 | 2.7 | 8.1 | 2.2 |  |
| 37219 | Saint-Genouph | reussi | 1 719 | 1 719 | 100.5 | 7.1 | 6.2 | 1.6 |  |
| 37233 | Saint-Pierre-des-Corps | reussi | 7 026 | 7 026 | 90.6 | 11.4 | 23.7 | 10.3 |  |
| 37243 | Savonnières | reussi | 4 538 | 4 538 | 88.6 | 9.0 | 13.0 | 2.6 |  |
| 37250 | Sorigny | reussi | 4 357 | 4 357 | 60.8 | 1.4 | 4.0 | 7.5 |  |
| 37257 | Thilouze | reussi | 3 022 | 3 022 | 48.9 | 0.4 | 2.5 | 2.3 |  |
| 37261 | Tours | reussi | 30 668 | 30 668 | 177.7 | 74.6 | 189.5 | 74.0 |  |
| 37263 | Truyes | reussi | 4 802 | 4 802 | 46.8 | 0.7 | 6.2 | 2.7 |  |
| 37264 | Vallères | reussi | 3 116 | 3 116 | 44.6 | 0.7 | 9.4 | 1.5 |  |
| 37266 | Veigné | reussi | 9 304 | 9 304 | 87.9 | 4.1 | 9.7 | 6.9 |  |
| 37267 | Véretz | reussi | 4 570 | 4 570 | 68.0 | 1.0 | 8.8 | 12.1 |  |
| 37270 | Vernou-sur-Brenne | reussi | 11 158 | 11 158 | 98.9 | 9.6 | 21.9 | 13.8 |  |
| 37271 | Villaines-les-Rochers | reussi | 3 525 | 3 525 | 60.2 | 0.4 | 2.9 | 16.1 |  |
| 37272 | Villandry | reussi | 4 085 | 4 085 | 68.2 | 10.7 | 11.9 | 16.7 |  |
| 37273 | La Ville-aux-Dames | reussi | 7 241 | 7 241 | 51.7 | 1.3 | 34.2 | 5.7 |  |
| 37278 | Villeperdue | reussi | 1 465 | 1 465 | 16.8 | 0.2 | 1.6 | 1.2 |  |
| 37281 | Vouvray | reussi | 8 971 | 8 971 | 95.0 | 6.5 | 19.1 | 4.8 |  |

Durées cumulées (toutes communes) : import 3820 s, remplacement 327 s, croisements 754 s, notes 356 s.

Volumes par couche (somme des communes) :

| couche | lus | retenus | rejets | géométries réparées | communes par état |
|---|---|---|---|---|---|
| commune | 54 | 54 | 0 | 0 | validee 54 |
| parcelle | 307 530 | 307 530 | 0 | 2 | validee 54 |
| batiment_cadastre | 237 252 | 237 250 | 2 | 5 | validee 54 |
| batiment_bdtopo | 228 242 | 228 242 | 0 | 0 | validee 54 |
| document_urbanisme | 53 | 53 | 0 | 11 | validee 54 |
| zone_urba | 4 007 | 4 007 | 0 | 17 | indisponible 2, validee 52 |
| prescription | 24 400 | 24 400 | 0 | 65 | indisponible 2, validee 52 |
| servitude | 994 | 994 | 0 | 6 | validee 54 |
| zone_inondable_tri | 80 | 80 | 0 | 13 | validee 54 |
| zone_inondable_ppri | 92 | 92 | 0 | 2 | validee 54 |
| azi | 0 | 0 | 0 | 0 | validee 54 |
| mutation | 43 215 | 43 215 | 0 | 0 | validee 54 |
| mutation_parcelle | 65 110 | 65 110 | 0 | 0 | validee 54 |

Croisements écrits : parcelle_zone 378 036, parcelle_batiment 824 440, mutation_parcelle_mises_a_jour 65 110, parcelle_contrainte_surfacique 756 045, parcelle_contrainte_lineaire_ponctuelle 19 309

Parcelles notées : **307 530** ; critères INCONNUS (parcelles) : risques 28 206, surface_utile 5 990

Erreurs : 4 couche(s) non validée(s), 0 trace(s) d'exception.

| INSEE | couche | état | raison |
|---|---|---|---|
| 37056 | zone_urba | indisponible | commune au règlement national d'urbanisme (RNU) selon le Géoportail de l'urbanisme : aucun zonage opposable, constructibilité appréciée au cas par cas — zonage INCONNU |
| 37056 | prescription | indisponible | commune au règlement national d'urbanisme (RNU) selon le Géoportail de l'urbanisme : aucun zonage opposable, constructibilité appréciée au cas par cas — zonage INCONNU |
| 37200 | zone_urba | indisponible | commune au règlement national d'urbanisme (RNU) selon le Géoportail de l'urbanisme : aucun zonage opposable, constructibilité appréciée au cas par cas — zonage INCONNU |
| 37200 | prescription | indisponible | commune au règlement national d'urbanisme (RNU) selon le Géoportail de l'urbanisme : aucun zonage opposable, constructibilité appréciée au cas par cas — zonage INCONNU |

Taille de la base : elle comprend les lignes mortes laissées par les réimports successifs de P1 et P2 (relevé
`pg_stat_user_tables` après P3 : `parcelle_note` 307 318 lignes vivantes et 114 259 mortes, 897 Mo ;
`parcelle_contrainte` 292 Mo ; `batiment` 237 Mo ; `parcelle_batiment` 212 Mo ; `parcelle` 171 Mo).
L'autovacuum rend cette place réutilisable par les imports suivants ; aucun `VACUUM FULL` n'a été lancé, car il
bloque les lectures des autres lots. `parcelle_note` (détail JSON ligne par ligne de chaque note) est la plus
grosse table : à prévoir pour la sauvegarde (lot 6).


## 3. Défauts révélés par la montée et corrections

| # | constat (palier, mesure) | cause | correction (fichier) | effet mesuré |
|---|---|---|---|---|
| 1 | P1 : croisements de **Joué-lès-Tours 369 s**, de Fondettes 142 s, de Saint-Avertin 163 s (Tours seule, au lot 1 : 88 s) ; `INSERT INTO parcelle_batiment` vu actif plus de 5 min dans `pg_stat_activity` | la commune vient d'être insérée dans la transaction : les statistiques des tables partagées ne la connaissent pas, PostgreSQL l'estime à 1 ligne et croise chaque parcelle avec chaque bâtiment par l'index `code_insee` au lieu de l'index spatial | parcelles et bâtiments de la commune copiés dans des tables temporaires indexées (GiST) et analysées, propres à la session (`backend/ingestion/croisements.py`). Un `ANALYZE` des tables partagées aurait gardé un verrou jusqu'au COMMIT et bloqué les communes publiées en parallèle | P2 : croisements de Joué-lès-Tours **34 s**, Fondettes 32 s, Saint-Avertin 56 s, Saint-Cyr 24 s (au lieu de 143 s) |
| 2 | P1 : Chambray-lès-Tours « partiel », TRI et PPRI **indisponibles** (`réponse non GeoJSON ('')`) | sans objet dans l'emprise, les WFS MapServer de Géorisques rendent **HTTP 200 et un corps vide** au lieu d'une collection vide (reproduit à la main : `resultType=hits` annonce `numberMatched="0"`) | corps vide → comptage `resultType=hits` ; « aucun objet » seulement si le service annonce 0, sinon la couche reste indisponible ; le comptage est rangé avec le fichier brut (`backend/ingestion/sources/georisques.py`) | P2 et P3 : Chambray-lès-Tours « reussi », risque évalué |
| 3 | La Chapelle-aux-Naux et Rivarennes au **RNU** : le moteur aurait chargé une couche de zones vide et noté « absent — commune au RNU : aucune zone U ou AU » (rejoué sur le code d'origine) | une commune sans document n'a pas de zonage : sa constructibilité s'apprécie au cas par cas, ce n'est pas une absence de zone U | zonage et prescriptions marqués **indisponibles** avec la raison « commune au RNU … zonage INCONNU » : couverture `INCONNU`, critère `surface_utile` INCONNU avec sa pénalité (`backend/ingestion/sources/gpu.py`) ; branche « RNU → absent » retirée de la note (`backend/scoring/composantes.py`, `backend/ingestion/notation.py`) | P3 : couverture `INCONNU` pour zonage et prescriptions des deux communes ; leurs 5 455 parcelles (4 014 + 1 441) notées avec `surface_utile` INCONNU et sa pénalité |
| 4 | PLUi de Touraine-Est Vallées : zones et prescriptions de **tout le PLUi** téléchargées à nouveau pour chacune des 10 communes | téléchargement par partition, sans partage dans un import | ressources communes d'un import (zones et prescriptions d'une partition, fichiers DVF départementaux) servies **une fois par import**, sous verrou, même en parallèle ; une panne n'est subie qu'une fois (`backend/ingestion/brut.py`, `sources/gpu.py`, `sources/dvf.py`) | une requête par partition et par import (test `test_zones_d_un_plui_telechargees_une_fois_par_job`) |
| 5 | Série : 54 communes ≈ 1 h annoncée au lot 1 ; P1 seul = 25 min | une commune à la fois | `--paralleles N` (défaut 4) : communes importées en fils d'exécution, chacune dans sa propre transaction de publication, les plus peuplées d'abord ; le document partagé d'un PLUi est publié en fin de transaction pour ne verrouiller la ligne commune que quelques millisecondes (`pipeline.py`, `publication.py`, `__main__.py`) | P2 : 22 communes en 853 s |

Trois protections ajoutées pour l'import planifié :

- **garde-fou de volume** : une couche qui ne peut pas être vide (commune, parcelles, bâti, mutations) et qui
  retient moins de 70 % des lignes de sa version publiée est refusée (fichier tronqué, réponse partielle) ;
  la version précédente reste servie (`CHUTE_VOLUME_MAX_PCT` dans `parametres.py`) ;
- **un seul import à la fois** : verrou PostgreSQL de session ; un second `run` ou `refresh` s'arrête
  aussitôt avec le code 3. Constaté pendant P2 : `python -m ingestion refresh --communes 37261` →
  « Abandon : un autre import est déjà en cours … », **code 3** ;
- **fichiers bruts JSON compressés de façon déterministe** (date d'en-tête gzip à 0) : un même contenu donne la
  même empreinte, condition du rafraîchissement incrémental.

## 4. Import planifié hebdomadaire

### Commande `python -m ingestion refresh`

`python -m ingestion refresh` rafraîchit tout le jeu de recette ; `--palier P2` ou `--communes 37261,...`
restreignent, `--paralleles N` règle le nombre de communes traitées en même temps (4 par défaut).

- **Incrémental quand la source le permet** : le cadastre annonce son millésime par la redirection de
  `latest` (requête HEAD, rien n'est téléchargé), DVF par l'index `geo-dvf` ; si c'est le millésime publié, la
  source est sautée. Les autres sources (API Découpage, BD TOPO, GPU, Géorisques) sont téléchargées, et une
  couche dont l'empreinte SHA-256 est celle de la version publiée n'est pas republiée.
- **Publication atomique** : une commune sans couche nouvelle n'est pas republiée du tout ; sinon seules ses
  couches nouvelles sont remplacées, croisements et notes recalculés, le tout dans **une transaction par
  commune**. Au moindre échec, la transaction est annulée et **la version précédente reste servie** (couverture
  `version_precedente`).
- **Un seul import à la fois** (verrou en base, code 3) ; codes de sortie : 0 publié ou inchangé (y compris
  « partiel » : couche indisponible marquée INCONNUE), 1 une commune non publiée, 3 import déjà en cours.

Preuve à la main, le 11/12/2026 à 20:51, par l'action que lancera la tâche :

```
> powershell -File scripts\planifier-import.ps1 executer -Paralleles 4
[env] serveur deja demarre sur 127.0.0.1:55432
[import] rafraichissement (4 communes a la fois), journal ...\.local\logs\refresh-20261211-205118.log
[import] termine : code 0 (0 = publie ou inchange ; 1 = une commune non publiee ; 3 = import deja en cours)
```

Import n° 11 (`python -m ingestion refresh --paralleles 4`) : 354 s ; **52 communes inchangées**, 2
« partiel » (RNU : zonage recontrôlé, toujours INCONNU) ; 4 lignes `source_version` créées (les contrôles
« indisponible » du RNU), aucune publication ; comptage par commune identique avant et après.

### Tâche planifiée : `scripts\planifier-import.ps1`

| action | effet |
|---|---|
| `apercu` (défaut) | construit la tâche **sans l'enregistrer** et affiche sa définition |
| `creer [-Jour Sunday] [-Heure 03:00] [-Paralleles 4]` | crée ou remplace la tâche « Uniwork Immo - import hebdomadaire » de l'utilisateur courant |
| `executer` | ce que lance la tâche : démarre PostgreSQL s'il est arrêté (et le rearrête ensuite), lance `refresh`, journal dans `.local\logs\refresh-<date>.log` (gardé 180 jours), sort avec le code du rafraîchissement |
| `etat` | dernière exécution, dernier code, prochaine exécution |
| `supprimer` | supprime la tâche |

Sans droits administrateur : tâche de l'utilisateur, connexion `Interactive` (aucun mot de passe stocké), niveau
`Limited`. Elle s'exécute donc **session ouverte** ; une échéance manquée (poste éteint) est rattrapée au
démarrage suivant (`StartWhenAvailable`). Durée maximale 4 h, pas de seconde instance.

```
> powershell -File scripts\planifier-import.ps1 apercu
[import] tache      : Uniwork Immo - import hebdomadaire (racine du Planificateur, utilisateur DESKTOP-G31N8D5\User)
[import] connexion  : Interactive, niveau Limited (aucun droit admin)
[import] quand      : chaque semaine, Sunday a 03:00 (valable a partir du 2026-12-11T02:00:00Z)
[import] commande   : powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "C:\Users\User\Projets\uniwork-immo\scripts\planifier-import.ps1" executer -Paralleles 4
[import] dossier    : C:\Users\User\Projets\uniwork-immo
[import] reglages   : rattrapage si manquee=True, duree max PT4H, instances=IgnoreNew
[import] apercu seulement : rien n'est enregistre (creer pour enregistrer la tache)
> powershell -File scripts\planifier-import.ps1 etat
[import] aucune tache enregistree (creer pour l'enregistrer)
```

**La tâche n'a pas été enregistrée** (consigne) : pour l'activer, `.\scripts\planifier-import.ps1 creer`.


## 5. Résilience : la dernière version publiée reste intacte

Tests automatisés `backend/tests/ingestion/` (base PostGIS de test ; aucun réseau : réponses simulées) :

| test | simulation | vérifié |
|---|---|---|
| `test_resilience.py::test_source_coupee_le_refresh_garde_la_derniere_version` | `refresh` avec le réseau coupé pour **tous les vrais connecteurs** (connexion refusée, reprises comprises) | volumes, notes, géométries et versions publiées **identiques** ; aucune publication ; couverture `version_precedente`, jamais `INCONNU` pour une couche déjà publiée |
| `test_resilience.py::test_fichier_tronque_refuse_par_le_garde_fou_de_volume` | fichier cadastral tronqué (2 parcelles sur 10) | couche refusée « chute de volume suspecte : 2 lignes retenues contre 8 publiées » ; parcelles, notes et version publiée intactes |
| `test_resilience.py::test_format_change_page_html_au_lieu_du_geojson` | le vrai connecteur cadastre reçoit une page HTML de maintenance | couches « format inattendu », version précédente servie, fichier reçu gardé pour examen |
| `tests/test_pipeline_db.py::test_publication_atomique_conserve_la_version_precedente` (lot 1) | panne au milieu de la transaction de publication | rien n'est publié, notes et version précédente intactes |
| `test_resilience.py` (6 autres) | rafraîchissement sans nouveauté, une seule couche neuve, millésime annoncé identique, verrou, 2 communes en parallèle, ligne de commande `run` puis `refresh` puis verrou (code 3) | rien republié / seule la couche neuve / pas de téléchargement / un import à la fois |
| `test_connecteurs_montee.py` (6) | défauts révélés par la montée : corps vide de Géorisques (comptage 0 ou non), commune au RNU, PLUi partagé, mémoire partagée en parallèle et panne mémorisée, gzip déterministe | voir section 3 |
| `test_territoire.py` (4) | référentiel simulé : noms, écarts, palier hors territoire, fichier retouché ; jeu de recette livré | 54 communes, 22 + 10 + 22, codes texte, P0 ⊂ P1 ⊂ P2 ⊂ P3, aucun code dans la définition |

Les défauts n° 2 et 3 ont été rejoués sur le code d'origine du lot 1 (extrait par `git archive`) : corps vide →
couche « indisponible » ; commune au RNU → couche de zones vide puis note « absent — commune au RNU : aucune zone
U ou AU ». Le code corrigé donne respectivement une couche vide justifiée par le comptage et un zonage INCONNU.

Exécutions du 11/12/2026, depuis `backend\` après `.\scripts\env.ps1 start` :

```
> python -m pytest -p no:cacheprovider -q tests/ingestion tests/test_pipeline_db.py
33 passed in 30.07s
> python -m pytest -p no:cacheprovider -q
137 passed in 173.50s (0:02:53)
```

La seconde est la suite backend complète (lots 1 à 4, API comprise).


## 6. Comptage par commune (critère de réception)

Requête rejouable (`.\scripts\env.ps1 psql -f <fichier>` ou `psql`), base `uniwork`, après P3 et après le
rafraîchissement (résultats identiques) :

```sql
SELECT c.code_insee, c.nom, count(p.id) AS parcelles, count(n.parcelle_id) AS notees,
       round(avg(n.note), 1) AS note_moyenne, count(*) FILTER (WHERE n.note >= 80) AS note_80_plus
FROM commune c
LEFT JOIN parcelle p ON p.code_insee = c.code_insee
LEFT JOIN parcelle_note n ON n.parcelle_id = p.id AND n.poids_version = 'defaut-v1'
GROUP BY c.code_insee, c.nom ORDER BY c.code_insee;
```

| INSEE | commune | parcelles | notées | note moyenne | note ≥ 80 |
|---|---|---|---|---|---|
| 37006 | Artannes-sur-Indre | 4 749 | 4 749 | 59.9 | 530 |
| 37014 | Azay-le-Rideau | 7 330 | 7 330 | 59.0 | 770 |
| 37015 | Azay-sur-Cher | 5 519 | 5 519 | 61.3 | 858 |
| 37018 | Ballan-Miré | 6 627 | 6 627 | 66.0 | 1 355 |
| 37025 | Berthenay | 1 318 | 1 318 | 39.6 | 5 |
| 37038 | Bréhémont | 2 338 | 2 338 | 44.0 | 14 |
| 37050 | Chambray-lès-Tours | 7 538 | 7 538 | 66.1 | 1 161 |
| 37052 | Chançay | 5 864 | 5 864 | 61.9 | 369 |
| 37054 | Chanceaux-sur-Choisille | 2 965 | 2 965 | 37.7 | 0 |
| 37056 | La Chapelle-aux-Naux | 1 441 | 1 441 | 31.9 | 0 |
| 37067 | Cheillé | 3 304 | 3 304 | 61.3 | 469 |
| 37099 | Druye | 1 944 | 1 944 | 55.7 | 167 |
| 37104 | Esvres | 9 306 | 9 306 | 62.3 | 1 100 |
| 37109 | Fondettes | 10 393 | 10 393 | 64.6 | 2 253 |
| 37122 | Joué-lès-Tours | 15 776 | 15 776 | 64.6 | 2 081 |
| 37124 | Larçay | 3 390 | 3 390 | 65.2 | 542 |
| 37128 | Lignières-de-Touraine | 3 246 | 3 246 | 59.2 | 411 |
| 37139 | Luynes | 7 896 | 7 896 | 57.6 | 527 |
| 37151 | La Membrolle-sur-Choisille | 2 081 | 2 081 | 61.9 | 231 |
| 37152 | Mettray | 1 978 | 1 978 | 64.2 | 332 |
| 37153 | Monnaie | 5 757 | 5 757 | 63.2 | 1 025 |
| 37154 | Montbazon | 4 292 | 4 292 | 66.2 | 928 |
| 37156 | Montlouis-sur-Loire | 13 621 | 13 621 | 63.9 | 1 896 |
| 37159 | Monts | 7 111 | 7 111 | 65.1 | 1 533 |
| 37172 | Notre-Dame-d'Oé | 3 317 | 3 317 | 68.4 | 632 |
| 37179 | Parçay-Meslay | 3 276 | 3 276 | 68.7 | 750 |
| 37186 | Pont-de-Ruan | 1 658 | 1 658 | 58.4 | 150 |
| 37194 | Reugny | 3 494 | 3 494 | 30.9 | 0 |
| 37195 | La Riche | 5 079 | 5 079 | 45.7 | 67 |
| 37197 | Rigny-Ussé | 1 659 | 1 659 | 45.7 | 17 |
| 37200 | Rivarennes | 4 014 | 4 014 | 47.4 | 0 |
| 37203 | Rochecorbon | 5 711 | 5 711 | 61.8 | 600 |
| 37205 | Saché | 3 460 | 3 460 | 56.0 | 298 |
| 37208 | Saint-Avertin | 8 327 | 8 327 | 70.2 | 2 194 |
| 37211 | Saint-Branchs | 7 926 | 7 926 | 28.1 | 0 |
| 37212 | Sainte-Catherine-de-Fierbois | 1 452 | 1 452 | 34.0 | 0 |
| 37214 | Saint-Cyr-sur-Loire | 8 245 | 8 245 | 69.1 | 2 029 |
| 37217 | Saint-Étienne-de-Chigny | 4 561 | 4 561 | 55.1 | 175 |
| 37219 | Saint-Genouph | 1 719 | 1 719 | 46.5 | 26 |
| 37233 | Saint-Pierre-des-Corps | 7 026 | 7 026 | 47.3 | 82 |
| 37243 | Savonnières | 4 538 | 4 538 | 61.3 | 820 |
| 37250 | Sorigny | 4 357 | 4 357 | 32.7 | 0 |
| 37257 | Thilouze | 3 022 | 3 022 | 29.2 | 0 |
| 37261 | Tours | 30 668 | 30 668 | 50.1 | 1 561 |
| 37263 | Truyes | 4 802 | 4 802 | 60.6 | 686 |
| 37264 | Vallères | 3 116 | 3 116 | 59.5 | 231 |
| 37266 | Veigné | 9 304 | 9 304 | 64.7 | 1 600 |
| 37267 | Véretz | 4 570 | 4 570 | 63.9 | 952 |
| 37270 | Vernou-sur-Brenne | 11 158 | 11 158 | 57.5 | 301 |
| 37271 | Villaines-les-Rochers | 3 525 | 3 525 | 30.9 | 0 |
| 37272 | Villandry | 4 085 | 4 085 | 48.6 | 182 |
| 37273 | La Ville-aux-Dames | 7 241 | 7 241 | 51.2 | 106 |
| 37278 | Villeperdue | 1 465 | 1 465 | 37.0 | 0 |
| 37281 | Vouvray | 8 971 | 8 971 | 59.1 | 644 |
| **total** | **54 communes** | **307 530** | **307 530** | | **32 660** |

## 7. Limites et points à faire valider

- **Risque INCONNU sur 8 communes** sans TRI ni PPRI (Chanceaux-sur-Choisille, Sorigny, Saint-Branchs, Thilouze,
  Reugny, Villeperdue, Villaines-les-Rochers, Sainte-Catherine-de-Fierbois) : 28 206 parcelles portent la
  pénalité INCONNU (règle du lot 1 : sans cartographie qui couvre la commune, « hors zone » ne prouve rien).
  Défendable, mais sévère pour des communes de plateau : **choix à faire valider par le client** (lot 7).
- **Zonage INCONNU** : 5 990 parcelles, dont 5 455 dans les deux communes au RNU (4 014 à Rivarennes, 1 441 à La
  Chapelle-aux-Naux) ; les 535 autres sont hors de toute zone du document chargé (à Tours : lits de la Loire et du Cher, lot 1).
- AZI : toujours sans géométrie (Géorisques ne la publie pas) ; la note s'appuie sur TRI et PPRI.
- La tâche planifiée ne tourne que **session ouverte** (pas de mot de passe stocké, pas de droit admin) ; elle
  n'est pas enregistrée.
- `refresh` reconnaît une couche inchangée par l'empreinte de son fichier brut : après une correction d'un
  connecteur, relancer `run` (import complet) pour republier avec le nouveau code.
- En parallèle, la durée « import » d'une commune compte aussi l'attente des ressources partagées et la
  concurrence des autres communes : comparer les communes entre elles sur un même palier, pas d'un palier à l'autre.
- Les temps de réponse de l'API (p95 sur 54 communes, 30 requêtes, 5 utilisateurs) sont mesurés par les lots 2 et 7 ;
  la mesure de la section « En bref » ne porte que sur la requête SQL.


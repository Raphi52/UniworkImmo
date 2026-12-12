# Couverture des données — 54 communes, par commune et par couche

Produit par `python -m recette.couverture` le 12/12/2026 à 01:12, lu dans la base `uniwork` (vue `couverture`, notes, journal des imports). Dernier import : n° 13 « reussi », `python -m ingestion refresh`, terminé le 12/12/2026 à 00:23.

Légende : ✅ **à jour** (dernière tentative publiée) · 🕘 **version précédente** servie (dernière tentative en échec) · ❓ **INCONNU** (aucune version publiée : le critère qui en dépend est INCONNU, pénalisé, jamais lu comme « pas de contrainte ») · ⛔ **manquant** (couche jamais tentée : ce serait une erreur silencieuse).

## Aucune erreur silencieuse — contrôles

| contrôle | verdict | constat |
|---|---|---|
| 54 communes en base, chacune avec ses 13 couches dans la couverture | ✅ | 0 couple(s) commune × couche manquant(s) |
| chaque couche non à jour porte sa raison | ✅ | 0 sans raison |
| chaque commune a des parcelles, et chaque parcelle a sa note (defaut-v1) | ✅ | 0 parcelle(s) sans note, 0 commune(s) vide(s) |
| risque INCONNU exactement dans les communes sans carte TRI ni PPRI | ✅ | 0 commune(s) incohérente(s) |
| communes au RNU : zonage INCONNU pour toutes leurs parcelles | ✅ | RNU : 37056, 37200 ; incohérentes : aucune |
| zonage INCONNU hors RNU = parcelle sans aucune zone en recouvrement | ✅ | 0 parcelle(s) incohérente(s) |
| chaque ligne à points du détail de la note porte sa source | ✅ | 0 note(s) avec une ligne sans source |
| dernier import terminé sans échec, aucun import en cours | ✅ | import n° 13 « reussi » (python -m ingestion refresh), fin 12/12/2026 00:23 |
| millésimes cadastre et DVF publiés = millésimes annoncés en ligne aujourd'hui | ✅ | 0 couche(s) en retard |

## Par couche

| couche | source | ✅ à jour | 🕘 précédente | ❓ INCONNU | ⛔ manquant | millésimes publiés | publié le | licence |
|---|---|---|---|---|---|---|---|---|
| commune | decoupage_administratif | 54 | 0 | 0 | 0 | 2026-12-11 | 11/12/2026 | Licence Ouverte 2.0 (Etalab) |
| parcelle | cadastre_etalab | 54 | 0 | 0 | 0 | 2026-09-01 | 11/12/2026 | Licence Ouverte 2.0 (Etalab) |
| batiment_cadastre | cadastre_etalab | 54 | 0 | 0 | 0 | 2026-09-01 | 11/12/2026 | Licence Ouverte 2.0 (Etalab) |
| batiment_bdtopo | ign_bdtopo | 54 | 0 | 0 | 0 | 2025-12-05 → 2026-09-09 (5 valeurs) | 11/12/2026 | Licence Ouverte 2.0 (Etalab) |
| document_urbanisme | gpu | 54 | 0 | 0 | 0 | 2017-05-05 → 2026-12-04 (37 valeurs) | 11/12/2026 | Licence Ouverte 2.0 (Etalab) |
| zone_urba | gpu | 52 | 0 | 2 | 0 | 2017-05-05 → 2026-12-04 (37 valeurs) | 11/12/2026 | Licence Ouverte 2.0 (Etalab) |
| prescription | gpu | 52 | 0 | 2 | 0 | 2017-05-05 → 2026-12-04 (37 valeurs) | 11/12/2026 | Licence Ouverte 2.0 (Etalab) |
| servitude | gpu_sup | 54 | 0 | 0 | 0 | 2026-01-20 → 2026-12-08 (5 valeurs) | 11/12/2026 | Licence Ouverte 2.0 (Etalab) |
| zone_inondable_tri | georisques | 54 | 0 | 0 | 0 | 2013-10-21 → 2018-12-10 (2 valeurs) | 11/12/2026 | Licence Ouverte 2.0 (Etalab) |
| zone_inondable_ppri | georisques | 54 | 0 | 0 | 0 | 2005-04-28 → 2026-12-11 (5 valeurs) | 11/12/2026 → 12/12/2026 (2 valeurs) | Licence Ouverte 2.0 (Etalab) |
| azi | georisques | 54 | 0 | 0 | 0 | 2026-12-11 | 11/12/2026 | Licence Ouverte 2.0 (Etalab) |
| mutation | dvf_geolocalise | 54 | 0 | 0 | 0 | geo-dvf 2025-12 | 11/12/2026 | Licence Ouverte 2.0 (Etalab) — conditions de réutilisation DVF : pas de réidentification |
| mutation_parcelle | dvf_geolocalise | 54 | 0 | 0 | 0 | geo-dvf 2025-12 | 11/12/2026 | Licence Ouverte 2.0 (Etalab) — conditions de réutilisation DVF : pas de réidentification |

Millésime : date de la donnée annoncée par la source (cadastre, DVF), date du document d'urbanisme, date d'approbation du PPRI, date de dernière modification des objets (BD TOPO) ou, à défaut, date de consultation.

Vérifié en ligne le 12/12/2026 : cadastre Etalab au millésime 2026-09-01 pour les 54 communes, DVF « geo-dvf 2025-12 ».

## Par commune — critères de la note

307 530 parcelles. Un critère INCONNU retire la pénalité du jeu de poids (8 points en defaut-v1) au lieu de rapporter sa pondération.

| INSEE | commune | parcelles | notées | zonage | bâti | risque | marché | dernier contrôle |
|---|---|---|---|---|---|---|---|---|
| 37006 | Artannes-sur-Indre | 4 749 | 4 749 | connu, INCONNU pour 9 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37014 | Azay-le-Rideau | 7 330 | 7 330 | connu, INCONNU pour 8 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37015 | Azay-sur-Cher | 5 519 | 5 519 | connu, INCONNU pour 9 | connu | connu | connu | 11/12/2026 |
| 37018 | Ballan-Miré | 6 627 | 6 627 | connu, INCONNU pour 14 | connu | connu | connu | 11/12/2026 |
| 37025 | Berthenay | 1 318 | 1 318 | connu | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37038 | Bréhémont | 2 338 | 2 338 | connu | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37050 | Chambray-lès-Tours | 7 538 | 7 538 | connu, INCONNU pour 33 | connu | connu | connu | 11/12/2026 |
| 37052 | Chançay | 5 864 | 5 864 | connu, INCONNU pour 6 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37054 | Chanceaux-sur-Choisille | 2 965 | 2 965 | connu, INCONNU pour 4 | connu | **INCONNU** (2 965) | connu | 11/12/2026 |
| 37056 | La Chapelle-aux-Naux | 1 441 | 1 441 | **INCONNU** (1 441) | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37067 | Cheillé | 3 304 | 3 304 | connu, INCONNU pour 2 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37099 | Druye | 1 944 | 1 944 | connu, INCONNU pour 6 | connu | connu | connu | 11/12/2026 |
| 37104 | Esvres | 9 306 | 9 306 | connu, INCONNU pour 12 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37109 | Fondettes | 10 393 | 10 393 | connu, INCONNU pour 16 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37122 | Joué-lès-Tours | 15 776 | 15 776 | connu, INCONNU pour 51 | connu | connu | connu | 11/12/2026 |
| 37124 | Larçay | 3 390 | 3 390 | connu, INCONNU pour 8 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37128 | Lignières-de-Touraine | 3 246 | 3 246 | connu, INCONNU pour 2 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37139 | Luynes | 7 896 | 7 896 | connu, INCONNU pour 7 | connu | connu | connu | 11/12/2026 |
| 37151 | La Membrolle-sur-Choisille | 2 081 | 2 081 | connu, INCONNU pour 3 | connu | connu | connu | 11/12/2026 |
| 37152 | Mettray | 1 978 | 1 978 | connu, INCONNU pour 2 | connu | connu | connu | 11/12/2026 |
| 37153 | Monnaie | 5 757 | 5 757 | connu, INCONNU pour 8 | connu | connu | connu | 11/12/2026 |
| 37154 | Montbazon | 4 292 | 4 292 | connu, INCONNU pour 17 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37156 | Montlouis-sur-Loire | 13 621 | 13 621 | connu, INCONNU pour 13 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37159 | Monts | 7 111 | 7 111 | connu, INCONNU pour 14 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37172 | Notre-Dame-d'Oé | 3 317 | 3 317 | connu, INCONNU pour 7 | connu | connu | connu | 11/12/2026 |
| 37179 | Parçay-Meslay | 3 276 | 3 276 | connu, INCONNU pour 5 | connu | connu | connu | 11/12/2026 |
| 37186 | Pont-de-Ruan | 1 658 | 1 658 | connu, INCONNU pour 3 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37194 | Reugny | 3 494 | 3 494 | connu, INCONNU pour 2 | connu | **INCONNU** (3 494) | connu | 11/12/2026 |
| 37195 | La Riche | 5 079 | 5 079 | connu, INCONNU pour 11 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37197 | Rigny-Ussé | 1 659 | 1 659 | connu | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37200 | Rivarennes | 4 014 | 4 014 | **INCONNU** (4 014) | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37203 | Rochecorbon | 5 711 | 5 711 | connu, INCONNU pour 9 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37205 | Saché | 3 460 | 3 460 | connu, INCONNU pour 3 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37208 | Saint-Avertin | 8 327 | 8 327 | connu, INCONNU pour 21 | connu | connu | connu | 11/12/2026 |
| 37211 | Saint-Branchs | 7 926 | 7 926 | connu, INCONNU pour 5 | connu | **INCONNU** (7 926) | connu | 11/12/2026 |
| 37212 | Sainte-Catherine-de-Fierbois | 1 452 | 1 452 | connu, INCONNU pour 3 | connu | **INCONNU** (1 452) | connu | 11/12/2026 |
| 37214 | Saint-Cyr-sur-Loire | 8 245 | 8 245 | connu, INCONNU pour 19 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37217 | Saint-Étienne-de-Chigny | 4 561 | 4 561 | connu, INCONNU pour 4 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37219 | Saint-Genouph | 1 719 | 1 719 | connu, INCONNU pour 2 | connu | connu | connu | 11/12/2026 |
| 37233 | Saint-Pierre-des-Corps | 7 026 | 7 026 | connu, INCONNU pour 13 | connu | connu | connu | 11/12/2026 |
| 37243 | Savonnières | 4 538 | 4 538 | connu, INCONNU pour 7 | connu | connu | connu | 11/12/2026 |
| 37250 | Sorigny | 4 357 | 4 357 | connu, INCONNU pour 6 | connu | **INCONNU** (4 357) | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37257 | Thilouze | 3 022 | 3 022 | connu, INCONNU pour 3 | connu | **INCONNU** (3 022) | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37261 | Tours | 30 668 | 30 668 | connu, INCONNU pour 71 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37263 | Truyes | 4 802 | 4 802 | connu, INCONNU pour 11 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37264 | Vallères | 3 116 | 3 116 | connu, INCONNU pour 2 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37266 | Veigné | 9 304 | 9 304 | connu, INCONNU pour 27 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37267 | Véretz | 4 570 | 4 570 | connu, INCONNU pour 9 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37270 | Vernou-sur-Brenne | 11 158 | 11 158 | connu, INCONNU pour 13 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37271 | Villaines-les-Rochers | 3 525 | 3 525 | connu, INCONNU pour 2 | connu | **INCONNU** (3 525) | connu | 11/12/2026 |
| 37272 | Villandry | 4 085 | 4 085 | connu, INCONNU pour 3 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37273 | La Ville-aux-Dames | 7 241 | 7 241 | connu, INCONNU pour 21 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |
| 37278 | Villeperdue | 1 465 | 1 465 | connu, INCONNU pour 1 | connu | **INCONNU** (1 465) | connu | 11/12/2026 |
| 37281 | Vouvray | 8 971 | 8 971 | connu, INCONNU pour 8 | connu | connu | connu | 11/12/2026 → 12/12/2026 (2 valeurs) |

Raisons des critères INCONNUS : **zonage** — commune au RNU (aucun zonage opposable) ou parcelle hors de toute zone du PLU chargé ; **bâti** — aucune source de bâti disponible ; **risque** — aucune carte TRI ni périmètre de PPRI ne couvre la commune ; **marché** — DVF non disponible.

Totaux INCONNU : zonage 5 990 parcelles (51 communes), bâti 0 parcelles (0 communes), risque 28 206 parcelles (8 communes), marché 0 parcelles (0 communes).

## Par commune et par couche

| INSEE | commune | commune | parcelle | bâti cad. | bâti BDT | doc. urba | zones PLU | prescr. | SUP | TRI | PPRI | AZI | DVF | DVF liens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 37006 | Artannes-sur-Indre | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37014 | Azay-le-Rideau | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37015 | Azay-sur-Cher | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37018 | Ballan-Miré | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37025 | Berthenay | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37038 | Bréhémont | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37050 | Chambray-lès-Tours | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37052 | Chançay | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37054 | Chanceaux-sur-Choisille | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37056 | La Chapelle-aux-Naux | ✅ | ✅ | ✅ | ✅ | ✅ | ❓ | ❓ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37067 | Cheillé | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37099 | Druye | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37104 | Esvres | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37109 | Fondettes | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37122 | Joué-lès-Tours | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37124 | Larçay | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37128 | Lignières-de-Touraine | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37139 | Luynes | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37151 | La Membrolle-sur-Choisille | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37152 | Mettray | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37153 | Monnaie | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37154 | Montbazon | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37156 | Montlouis-sur-Loire | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37159 | Monts | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37172 | Notre-Dame-d'Oé | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37179 | Parçay-Meslay | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37186 | Pont-de-Ruan | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37194 | Reugny | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37195 | La Riche | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37197 | Rigny-Ussé | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37200 | Rivarennes | ✅ | ✅ | ✅ | ✅ | ✅ | ❓ | ❓ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37203 | Rochecorbon | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37205 | Saché | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37208 | Saint-Avertin | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37211 | Saint-Branchs | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37212 | Sainte-Catherine-de-Fierbois | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37214 | Saint-Cyr-sur-Loire | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37217 | Saint-Étienne-de-Chigny | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37219 | Saint-Genouph | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37233 | Saint-Pierre-des-Corps | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37243 | Savonnières | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37250 | Sorigny | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37257 | Thilouze | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37261 | Tours | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37263 | Truyes | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37264 | Vallères | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37266 | Veigné | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37267 | Véretz | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37270 | Vernou-sur-Brenne | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37271 | Villaines-les-Rochers | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37272 | Villandry | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37273 | La Ville-aux-Dames | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37278 | Villeperdue | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 37281 | Vouvray | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

## Couches non à jour : raison enregistrée

- ❓ 37056 La Chapelle-aux-Naux — zone_urba : commune au règlement national d'urbanisme (RNU) selon le Géoportail de l'urbanisme : aucun zonage opposable, constructibilité appréciée au cas par cas — zonage INCONNU
- ❓ 37056 La Chapelle-aux-Naux — prescription : commune au règlement national d'urbanisme (RNU) selon le Géoportail de l'urbanisme : aucun zonage opposable, constructibilité appréciée au cas par cas — zonage INCONNU
- ❓ 37200 Rivarennes — zone_urba : commune au règlement national d'urbanisme (RNU) selon le Géoportail de l'urbanisme : aucun zonage opposable, constructibilité appréciée au cas par cas — zonage INCONNU
- ❓ 37200 Rivarennes — prescription : commune au règlement national d'urbanisme (RNU) selon le Géoportail de l'urbanisme : aucun zonage opposable, constructibilité appréciée au cas par cas — zonage INCONNU

## Couches disponibles mais vides (à ne pas confondre avec « pas de contrainte »)

Sur 54 communes, 16 ne sont couvertes par aucune carte TRI et 15 par aucun périmètre de PPRI (sources lues avec succès, aucun objet). Les communes sans l'un NI l'autre ont le critère risque INCONNU : 37054 Chanceaux-sur-Choisille, 37194 Reugny, 37211 Saint-Branchs, 37212 Sainte-Catherine-de-Fierbois, 37250 Sorigny, 37257 Thilouze, 37271 Villaines-les-Rochers, 37278 Villeperdue.

La géométrie des atlas des zones inondables (AZI) n'est pas publiée par Géorisques : la liste des AZI de la commune est donnée dans la fiche, la note s'appuie sur TRI et PPRI.

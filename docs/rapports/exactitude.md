# Recette d'exactitude — 30 parcelles comparées aux sources officielles en ligne

Produit par `python -m recette.exactitude --graine recette-v1` le 12/12/2026 à 00:44 (327 s, 481 appels aux services en ligne). Base locale `uniwork` (54 communes) ; rejouer la commande refait le tirage (identique pour la même graine et la même base) et relit les sources.

## Résultat

- **30 parcelles**, 30 communes différentes, 24 strates ; 5 avec vente DVF, 25 sans.
- **180 comparaisons** : 178 conformes, 2 écarts expliqués par la source (millésime), **0 écarts inexpliqués**, 0 non vérifiables (source en ligne indisponible).

| contrôle | ✅ conforme | ⚠️ expliqué | ❌ écart | ❔ non vérifiable |
|---|---|---|---|---|
| Identifiant et contenance | 29 | 1 | 0 | 0 |
| Superficie géométrique | 29 | 1 | 0 | 0 |
| Zonage | 30 | 0 | 0 | 0 |
| Bâti | 30 | 0 | 0 | 0 |
| Risque inondation | 30 | 0 | 0 | 0 |
| Ventes DVF | 30 | 0 | 0 | 0 |

## Échantillon et verdicts

| # | parcelle | commune | strates | note | Identifiant | Superficie | Zonage | Bâti | Risque | Ventes |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `37200000ZC0043` | Rivarennes (37200) | zonage INCONNU — commune au RNU ; inondable — périmètre de PPRI | 30,7 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 2 | `37056000ZD0069` | La Chapelle-aux-Naux (37056) | zonage INCONNU — commune au RNU ; inondable — périmètre de PPRI ; bâtie partiellement (emprise < 10 %) | 28,6 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 3 | `37050000BM0399` | Chambray-lès-Tours (37050) | zonage INCONNU — hors de toute zone du PLU ; contenance ≠ surface géométrique (> 10 %) | 61,8 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 4 | `37212000ZY0002` | Sainte-Catherine-de-Fierbois (37212) | risque INCONNU — commune sans carte TRI ni PPRI ; zone A seule | 28,0 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 5 | `371940000G0164` | Reugny (37194) | risque INCONNU — commune sans carte TRI ni PPRI ; bâtie (emprise ≥ 25 %) | 36,3 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 6 | `37197000ZB0039` | Rigny-Ussé (37197) | inondable — TRI crue fréquente ; inondable — périmètre de PPRI ; zone N seule | 37,6 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 7 | `37273000AI0601` | La Ville-aux-Dames (37273) | inondable — TRI crue moyenne ; inondable — périmètre de PPRI ; petite parcelle U (< 200 m²) | 53,5 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 8 | `37261000DZ0032` | Tours (37261) | inondable — TRI crue extrême seule ; petite parcelle U (< 200 m²) ; bâtie (emprise ≥ 25 %) | 43,7 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 9 | `370060000F1603` | Artannes-sur-Indre (37006) | inondable — périmètre de PPRI ; zone N seule ; contenance ≠ surface géométrique (> 10 %) | 52,6 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 10 | `37109000BI0308` | Fondettes (37109) | simple contact avec une zone inondable ; zonage mixte U + N ; bâtie partiellement (emprise < 10 %) | 78,4 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 11 | `37156000AY0019` | Montlouis-sur-Loire (37156) | zonage mixte U + A ; bâtie partiellement (emprise < 10 %) | 95,2 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 12 | `37203000ZR0210` | Rochecorbon (37203) | zonage mixte U + A | 74,0 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 13 | `37243000AI0178` | Savonnières (37243) | zonage mixte U + N ; bâtie partiellement (emprise < 10 %) | 87,3 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 14 | `37172000AA0294` | Notre-Dame-d'Oé (37172) | zonage mixte avec AU | 85,1 | ⚠️ | ⚠️ | ✅ | ✅ | ✅ | ✅ |
| 15 | `37054000ZI0061` | Chanceaux-sur-Choisille (37054) | zone AU seule ; risque INCONNU — commune sans carte TRI ni PPRI | 59,0 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 16 | `37052000AH0065` | Chançay (37052) | zone A seule | 64,6 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 17 | `372710000D1016` | Villaines-les-Rochers (37271) | zone N seule ; risque INCONNU — commune sans carte TRI ni PPRI ; vente — mutation multi-parcelles | 41,6 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 18 | `37139000AL0372` | Luynes (37139) | petite parcelle U (< 200 m²) ; bâtie partiellement (emprise < 10 %) ; contenance ≠ surface géométrique (> 10 %) | 59,9 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 19 | `37151000AM0129` | La Membrolle-sur-Choisille (37151) | petite parcelle U (< 200 m²) ; bâtie (emprise ≥ 25 %) ; vente — avec bâti | 45,3 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 20 | `37015000ZE0094` | Azay-sur-Cher (37015) | grande parcelle (> 20 000 m²) ; zone N seule | 57,2 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 21 | `37153000ZT0155` | Monnaie (37153) | grande parcelle (> 20 000 m²) ; zone A seule | 52,3 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 22 | `37014000BE0253` | Azay-le-Rideau (37014) | 500–5 000 m² en U, non bâtie | 98,1 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 23 | `37122000BC0296` | Joué-lès-Tours (37122) | bâtie (emprise ≥ 25 %) | 55,3 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 24 | `37272000AI0165` | Villandry (37272) | bâtie (emprise ≥ 25 %) | 68,0 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 25 | `370250000A0450` | Berthenay (37025) | bâtie partiellement (emprise < 10 %) ; inondable — TRI crue moyenne ; inondable — périmètre de PPRI ; zone A seule | 31,3 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 26 | `372660000C0322` | Veigné (37266) | vente — terrain nu mono-parcelle (lien fiable) ; inondable — périmètre de PPRI ; zone N seule | 46,8 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 27 | `37128000ZL0140` | Lignières-de-Touraine (37128) | vente — mutation multi-parcelles ; zone A seule | 67,0 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 28 | `37211000YH0146` | Saint-Branchs (37211) | vente — avec bâti ; risque INCONNU — commune sans carte TRI ni PPRI ; bâtie (emprise ≥ 25 %) | 22,9 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 29 | `37179000ZD0259` | Parçay-Meslay (37179) | note maximale (100) ; 500–5 000 m² en U, non bâtie | 100,0 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| 30 | `371040000E2590` | Esvres (37104) | contenance ≠ surface géométrique (> 10 %) ; petite parcelle U (< 200 m²) | 71,3 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |

## Écarts et cas expliqués

- ⚠️ **écart expliqué** — `37172000AA0294` (Notre-Dame-d'Oé), identifiant et contenance : absente de l'API Carto (réponse : aucune parcelle ; API Carto publie la section AA jusqu'au n° 0288). Etalab 2026-09-01 : contenance 1 638 m² = base : écart entre les deux publications officielles du cadastre (PCI IGN d'API Carto et Etalab DGFiP), pas d'erreur d'import
- ⚠️ **écart expliqué** — `37172000AA0294` (Notre-Dame-d'Oé), superficie géométrique : absente de l'API Carto ; Etalab 2026-09-01 1 619,0 m², base 1 619,0 m² (différence symétrique 0,0 m²). comparée au cadastre Etalab faute de publication API Carto

## Détail par parcelle

### 1. `37200000ZC0043` — Rivarennes (37200)
Strates : zonage INCONNU — commune au RNU ; inondable — périmètre de PPRI. Note de la base : 30,7 (defaut-v1).

- ✅ Identifiant et contenance : 37200000ZC0043, contenance 2 100 m²
- ✅ Superficie géométrique : base 2 087,4 m², API Carto 2 087,4 m² (écart 0,0 m², différence symétrique 0,7 m²)
- ✅ Zonage : commune au RNU selon le GPU ; base : zonage INCONNU
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : perimetre ; base : present perimetre (commune : carte TRI oui, PPRI 2 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 2. `37056000ZD0069` — La Chapelle-aux-Naux (37056)
Strates : zonage INCONNU — commune au RNU ; inondable — périmètre de PPRI ; bâtie partiellement (emprise < 10 %). Note de la base : 28,6 (defaut-v1).

- ✅ Identifiant et contenance : 37056000ZD0069, contenance 1 411 m²
- ✅ Superficie géométrique : base 1 408,2 m², API Carto 1 408,3 m² (écart -0,1 m², différence symétrique 0,5 m²)
- ✅ Zonage : commune au RNU selon le GPU ; base : zonage INCONNU
- ✅ Bâti : en ligne : 2 bâtiment(s) bdtopo/cadastre emprise 2,2 % ; base : present 2,2 % (2 objet(s))
- ✅ Risque inondation : en ligne : perimetre ; base : present perimetre (commune : carte TRI oui, PPRI 2 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 3. `37050000BM0399` — Chambray-lès-Tours (37050)
Strates : zonage INCONNU — hors de toute zone du PLU ; contenance ≠ surface géométrique (> 10 %). Note de la base : 61,8 (defaut-v1).

- ✅ Identifiant et contenance : 37050000BM0399, contenance 1 m²
- ✅ Superficie géométrique : base 0,5 m², API Carto 0,5 m² (écart 0,0 m², différence symétrique 0,0 m²)
- ✅ Zonage : aucune zone du PLU sur la parcelle (GPU) ; base : zonage INCONNU (hors zone)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI oui, PPRI 0 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 4. `37212000ZY0002` — Sainte-Catherine-de-Fierbois (37212)
Strates : risque INCONNU — commune sans carte TRI ni PPRI ; zone A seule. Note de la base : 28,0 (defaut-v1).

- ✅ Identifiant et contenance : 37212000ZY0002, contenance 3 402 m²
- ✅ Superficie géométrique : base 3 397,3 m², API Carto 3 397,2 m² (écart 0,1 m², différence symétrique 0,3 m²)
- ✅ Zonage : GPU : A (A) 100,0 % ; base : A (A) 100,0 % ; U/AU 0,0 m² (base 0,0 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : aucune carte TRI ni PPRI sur la commune ; base : INCONNU (commune : carte TRI non, PPRI 0 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 5. `371940000G0164` — Reugny (37194)
Strates : risque INCONNU — commune sans carte TRI ni PPRI ; bâtie (emprise ≥ 25 %). Note de la base : 36,3 (defaut-v1).

- ✅ Identifiant et contenance : 371940000G0164, contenance 342 m²
- ✅ Superficie géométrique : base 345,7 m², API Carto 345,6 m² (écart 0,1 m², différence symétrique 0,1 m²)
- ✅ Zonage : GPU : UPa (U) 100,0 % ; base : UPa (U) 100,0 % ; U/AU 345,7 m² (base 345,7 m²)
- ✅ Bâti : en ligne : 6 bâtiment(s) bdtopo/cadastre emprise 69,9 % ; base : present 69,9 % (6 objet(s))
- ✅ Risque inondation : aucune carte TRI ni PPRI sur la commune ; base : INCONNU (commune : carte TRI non, PPRI 0 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 6. `37197000ZB0039` — Rigny-Ussé (37197)
Strates : inondable — TRI crue fréquente ; inondable — périmètre de PPRI ; zone N seule. Note de la base : 37,6 (defaut-v1).

- ✅ Identifiant et contenance : 37197000ZB0039, contenance 1 056 m²
- ✅ Superficie géométrique : base 1 065,8 m², API Carto 1 065,9 m² (écart -0,1 m², différence symétrique 0,2 m²)
- ✅ Zonage : GPU : Ni (N) 100,0 % ; base : Ni (N) 100,0 % ; U/AU 0,0 m² (base 0,0 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : extreme, frequent, moyen, perimetre ; base : present extreme, frequent, moyen, perimetre (commune : carte TRI oui, PPRI 2 ; TRI GASPAR : Angers - Authion - Saumur)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 7. `37273000AI0601` — La Ville-aux-Dames (37273)
Strates : inondable — TRI crue moyenne ; inondable — périmètre de PPRI ; petite parcelle U (< 200 m²). Note de la base : 53,5 (defaut-v1).

- ✅ Identifiant et contenance : 37273000AI0601, contenance 39 m²
- ✅ Superficie géométrique : base 36,4 m², API Carto 36,4 m² (écart 0,0 m², différence symétrique 0,1 m²)
- ✅ Zonage : GPU : UAb (U) 100,0 % ; base : UAb (U) 100,0 % ; U/AU 36,4 m² (base 36,4 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : extreme, moyen, perimetre ; base : present extreme, moyen, perimetre (commune : carte TRI oui, PPRI 2 ; TRI GASPAR : Tours)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 8. `37261000DZ0032` — Tours (37261)
Strates : inondable — TRI crue extrême seule ; petite parcelle U (< 200 m²) ; bâtie (emprise ≥ 25 %). Note de la base : 43,7 (defaut-v1).

- ✅ Identifiant et contenance : 37261000DZ0032, contenance 92 m²
- ✅ Superficie géométrique : base 91,7 m², API Carto 91,7 m² (écart 0,0 m², différence symétrique 0,1 m²)
- ✅ Zonage : GPU : US (U) 100,0 % ; base : US (U) 100,0 % ; U/AU 91,7 m² (base 91,7 m²)
- ✅ Bâti : en ligne : 2 bâtiment(s) bdtopo/cadastre emprise 99,9 % ; base : present 100,0 % (2 objet(s))
- ✅ Risque inondation : en ligne : extreme ; base : present extreme (commune : carte TRI oui, PPRI 3 ; TRI GASPAR : Tours)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 9. `370060000F1603` — Artannes-sur-Indre (37006)
Strates : inondable — périmètre de PPRI ; zone N seule ; contenance ≠ surface géométrique (> 10 %). Note de la base : 52,6 (defaut-v1).

- ✅ Identifiant et contenance : 370060000F1603, contenance 2 110 m²
- ✅ Superficie géométrique : base 2 340,3 m², API Carto 2 340,0 m² (écart 0,3 m², différence symétrique 0,3 m²)
- ✅ Zonage : GPU : Ni (N) 100,0 % ; base : Ni (N) 100,0 % ; U/AU 0,0 m² (base 0,0 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : perimetre ; base : present perimetre (commune : carte TRI oui, PPRI 1 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 10. `37109000BI0308` — Fondettes (37109)
Strates : simple contact avec une zone inondable ; zonage mixte U + N ; bâtie partiellement (emprise < 10 %). Note de la base : 78,4 (defaut-v1).

- ✅ Identifiant et contenance : 37109000BI0308, contenance 1 564 m²
- ✅ Superficie géométrique : base 1 553,1 m², API Carto 1 553,0 m² (écart 0,1 m², différence symétrique 0,3 m²)
- ✅ Zonage : GPU : UVa (U) 89,1 %, Nh (N) 10,8 % ; base : UVa (U) 89,1 %, Nh (N) 10,8 % ; U/AU 1 384,6 m² (base 1 384,6 m²)
- ✅ Bâti : en ligne : 5 bâtiment(s) bdtopo/cadastre emprise 9,7 % ; base : present 9,7 % (5 objet(s))
- ✅ Risque inondation : en ligne : hors zone (contact : perimetre) ; base : absent  (commune : carte TRI oui, PPRI 15 ; TRI GASPAR : Tours)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 11. `37156000AY0019` — Montlouis-sur-Loire (37156)
Strates : zonage mixte U + A ; bâtie partiellement (emprise < 10 %). Note de la base : 95,2 (defaut-v1).

- ✅ Identifiant et contenance : 37156000AY0019, contenance 4 962 m²
- ✅ Superficie géométrique : base 4 954,7 m², API Carto 4 954,9 m² (écart -0,2 m², différence symétrique 0,5 m²)
- ✅ Zonage : GPU : Aa (A) 80,1 %, UPb1 (U) 19,9 % ; base : Aa (A) 80,1 %, UPb1 (U) 19,9 % ; U/AU 987,5 m² (base 987,5 m²)
- ✅ Bâti : en ligne : 4 bâtiment(s) bdtopo/cadastre emprise 2,5 % ; base : present 2,5 % (4 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI oui, PPRI 5 ; TRI GASPAR : Tours)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 12. `37203000ZR0210` — Rochecorbon (37203)
Strates : zonage mixte U + A. Note de la base : 74,0 (defaut-v1).

- ✅ Identifiant et contenance : 37203000ZR0210, contenance 8 115 m²
- ✅ Superficie géométrique : base 8 154,4 m², API Carto 8 154,1 m² (écart 0,3 m², différence symétrique 1,0 m²)
- ✅ Zonage : GPU : Av (A) 98,7 %, UB (U) 1,3 % ; base : Av (A) 98,7 %, UB (U) 1,3 % ; U/AU 102,3 m² (base 102,3 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI oui, PPRI 2 ; TRI GASPAR : Tours)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 13. `37243000AI0178` — Savonnières (37243)
Strates : zonage mixte U + N ; bâtie partiellement (emprise < 10 %). Note de la base : 87,3 (defaut-v1).

- ✅ Identifiant et contenance : 37243000AI0178, contenance 2 428 m²
- ✅ Superficie géométrique : base 2 422,0 m², API Carto 2 421,8 m² (écart 0,1 m², différence symétrique 0,5 m²)
- ✅ Zonage : GPU : N (N) 72,1 %, UB (U) 27,9 % ; base : N (N) 72,1 %, UB (U) 27,9 % ; U/AU 675,3 m² (base 675,3 m²)
- ✅ Bâti : en ligne : 2 bâtiment(s) bdtopo/cadastre emprise 7,3 % ; base : present 7,3 % (2 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI oui, PPRI 1 ; TRI GASPAR : Tours)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 14. `37172000AA0294` — Notre-Dame-d'Oé (37172)
Strates : zonage mixte avec AU. Note de la base : 85,1 (defaut-v1).

- ⚠️ Identifiant et contenance : absente de l'API Carto (réponse : aucune parcelle ; API Carto publie la section AA jusqu'au n° 0288) — Etalab 2026-09-01 : contenance 1 638 m² = base : écart entre les deux publications officielles du cadastre (PCI IGN d'API Carto et Etalab DGFiP), pas d'erreur d'import
- ⚠️ Superficie géométrique : absente de l'API Carto ; Etalab 2026-09-01 1 619,0 m², base 1 619,0 m² (différence symétrique 0,0 m²) — comparée au cadastre Etalab faute de publication API Carto
- ✅ Zonage : GPU : Uh (U) 89,2 %, 1AUxe (AU) 10,8 % ; base : Uh (U) 89,2 %, 1AUxe (AU) 10,8 % ; U/AU 1 619,0 m² (base 1 619,0 m²)
- ✅ Bâti : en ligne : 4 bâtiment(s) bdtopo/cadastre emprise 11,1 % ; base : present 11,2 % (4 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI oui, PPRI 0 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 15. `37054000ZI0061` — Chanceaux-sur-Choisille (37054)
Strates : zone AU seule ; risque INCONNU — commune sans carte TRI ni PPRI. Note de la base : 59,0 (defaut-v1).

- ✅ Identifiant et contenance : 37054000ZI0061, contenance 2 564 m²
- ✅ Superficie géométrique : base 2 392,6 m², API Carto 2 392,7 m² (écart -0,0 m², différence symétrique 0,6 m²)
- ✅ Zonage : GPU : 1AUbs (AU) 100,0 % ; base : 1AUbs (AU) 100,0 % ; U/AU 2 392,6 m² (base 2 392,6 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : aucune carte TRI ni PPRI sur la commune ; base : INCONNU (commune : carte TRI non, PPRI 0 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 16. `37052000AH0065` — Chançay (37052)
Strates : zone A seule. Note de la base : 64,6 (defaut-v1).

- ✅ Identifiant et contenance : 37052000AH0065, contenance 919 m²
- ✅ Superficie géométrique : base 917,6 m², API Carto 917,3 m² (écart 0,3 m², différence symétrique 0,4 m²)
- ✅ Zonage : GPU : Aa (A) 100,0 % ; base : Aa (A) 100,0 % ; U/AU 0,0 m² (base 0,0 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI non, PPRI 1 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 17. `372710000D1016` — Villaines-les-Rochers (37271)
Strates : zone N seule ; risque INCONNU — commune sans carte TRI ni PPRI ; vente — mutation multi-parcelles. Note de la base : 41,6 (defaut-v1).

- ✅ Identifiant et contenance : 372710000D1016, contenance 138 m²
- ✅ Superficie géométrique : base 134,8 m², API Carto 134,8 m² (écart 0,0 m², différence symétrique 0,1 m²)
- ✅ Zonage : GPU : N (N) 100,0 % ; base : N (N) 100,0 % ; U/AU 0,0 m² (base 0,0 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : aucune carte TRI ni PPRI sur la commune ; base : INCONNU (commune : carte TRI non, PPRI 0 ; aucun TRI GASPAR)
- ✅ Ventes DVF : 1 mutation(s) identiques (date, valeur comptée une fois, nombre de parcelles) : 2023-509570 2023-06-28 400 € 2 parcelle(s)

### 18. `37139000AL0372` — Luynes (37139)
Strates : petite parcelle U (< 200 m²) ; bâtie partiellement (emprise < 10 %) ; contenance ≠ surface géométrique (> 10 %). Note de la base : 59,9 (defaut-v1).

- ✅ Identifiant et contenance : 37139000AL0372, contenance 43 m²
- ✅ Superficie géométrique : base 32,8 m², API Carto 32,7 m² (écart 0,1 m², différence symétrique 0,1 m²)
- ✅ Zonage : GPU : UAvp (U) 100,0 % ; base : UAvp (U) 100,0 % ; U/AU 32,8 m² (base 32,8 m²)
- ✅ Bâti : en ligne : 1 bâtiment(s) bdtopo emprise 3,9 % ; base : present 3,9 % (1 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI oui, PPRI 1 ; TRI GASPAR : Tours)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 19. `37151000AM0129` — La Membrolle-sur-Choisille (37151)
Strates : petite parcelle U (< 200 m²) ; bâtie (emprise ≥ 25 %) ; vente — avec bâti. Note de la base : 45,3 (defaut-v1).

- ✅ Identifiant et contenance : 37151000AM0129, contenance 20 m²
- ✅ Superficie géométrique : base 20,0 m², API Carto 20,0 m² (écart -0,0 m², différence symétrique 0,0 m²)
- ✅ Zonage : GPU : UC (U) 100,0 % ; base : UC (U) 100,0 % ; U/AU 20,0 m² (base 19,9 m²)
- ✅ Bâti : en ligne : 2 bâtiment(s) bdtopo/cadastre emprise 99,8 % ; base : present 99,9 % (2 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI oui, PPRI 0 ; aucun TRI GASPAR)
- ✅ Ventes DVF : 1 mutation(s) identiques (date, valeur comptée une fois, nombre de parcelles) : 2025-480210 2025-02-17 172 000 € 3 parcelle(s)

### 20. `37015000ZE0094` — Azay-sur-Cher (37015)
Strates : grande parcelle (> 20 000 m²) ; zone N seule. Note de la base : 57,2 (defaut-v1).

- ✅ Identifiant et contenance : 37015000ZE0094, contenance 104 050 m²
- ✅ Superficie géométrique : base 104 078,2 m², API Carto 104 079,0 m² (écart -0,8 m², différence symétrique 2,7 m²)
- ✅ Zonage : GPU : N (N) 100,0 % ; base : N (N) 100,0 % ; U/AU 0,0 m² (base 0,0 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI oui, PPRI 2 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 21. `37153000ZT0155` — Monnaie (37153)
Strates : grande parcelle (> 20 000 m²) ; zone A seule. Note de la base : 52,3 (defaut-v1).

- ✅ Identifiant et contenance : 37153000ZT0155, contenance 38 117 m²
- ✅ Superficie géométrique : base 38 009,6 m², API Carto 38 009,5 m² (écart 0,2 m², différence symétrique 1,5 m²)
- ✅ Zonage : GPU : Aa (A) 100,0 % ; base : Aa (A) 100,0 % ; U/AU 0,0 m² (base 0,0 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI oui, PPRI 0 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 22. `37014000BE0253` — Azay-le-Rideau (37014)
Strates : 500–5 000 m² en U, non bâtie. Note de la base : 98,1 (defaut-v1).

- ✅ Identifiant et contenance : 37014000BE0253, contenance 913 m²
- ✅ Superficie géométrique : base 898,5 m², API Carto 898,6 m² (écart -0,1 m², différence symétrique 0,2 m²)
- ✅ Zonage : GPU : UL (U) 100,0 % ; base : UL (U) 100,0 % ; U/AU 898,5 m² (base 898,5 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI non, PPRI 3 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 23. `37122000BC0296` — Joué-lès-Tours (37122)
Strates : bâtie (emprise ≥ 25 %). Note de la base : 55,3 (defaut-v1).

- ✅ Identifiant et contenance : 37122000BC0296, contenance 328 m²
- ✅ Superficie géométrique : base 316,6 m², API Carto 316,6 m² (écart -0,0 m², différence symétrique 0,2 m²)
- ✅ Zonage : GPU : UAc (U) 100,0 % ; base : UAc (U) 100,0 % ; U/AU 316,6 m² (base 316,6 m²)
- ✅ Bâti : en ligne : 2 bâtiment(s) bdtopo/cadastre emprise 30,0 % ; base : present 30,0 % (2 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI oui, PPRI 1 ; TRI GASPAR : Tours)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 24. `37272000AI0165` — Villandry (37272)
Strates : bâtie (emprise ≥ 25 %). Note de la base : 68,0 (defaut-v1).

- ✅ Identifiant et contenance : 37272000AI0165, contenance 485 m²
- ✅ Superficie géométrique : base 493,9 m², API Carto 493,9 m² (écart 0,0 m², différence symétrique 0,2 m²)
- ✅ Zonage : GPU : Uap (U) 100,0 % ; base : Uap (U) 100,0 % ; U/AU 493,9 m² (base 493,9 m²)
- ✅ Bâti : en ligne : 5 bâtiment(s) bdtopo/cadastre emprise 54,5 % ; base : present 54,6 % (5 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI oui, PPRI 2 ; TRI GASPAR : Tours)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 25. `370250000A0450` — Berthenay (37025)
Strates : bâtie partiellement (emprise < 10 %) ; inondable — TRI crue moyenne ; inondable — périmètre de PPRI ; zone A seule. Note de la base : 31,3 (defaut-v1).

- ✅ Identifiant et contenance : 370250000A0450, contenance 1 711 m²
- ✅ Superficie géométrique : base 1 706,8 m², API Carto 1 706,7 m² (écart 0,1 m², différence symétrique 0,4 m²)
- ✅ Zonage : GPU : Ai (A) 100,0 % ; base : Ai (A) 100,0 % ; U/AU 0,0 m² (base 0,0 m²)
- ✅ Bâti : en ligne : 2 bâtiment(s) bdtopo/cadastre emprise 4,8 % ; base : present 4,8 % (2 objet(s))
- ✅ Risque inondation : en ligne : extreme, moyen, perimetre ; base : present extreme, moyen, perimetre (commune : carte TRI oui, PPRI 2 ; TRI GASPAR : Tours)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 26. `372660000C0322` — Veigné (37266)
Strates : vente — terrain nu mono-parcelle (lien fiable) ; inondable — périmètre de PPRI ; zone N seule. Note de la base : 46,8 (defaut-v1).

- ✅ Identifiant et contenance : 372660000C0322, contenance 1 628 m²
- ✅ Superficie géométrique : base 1 699,5 m², API Carto 1 699,7 m² (écart -0,1 m², différence symétrique 1,0 m²)
- ✅ Zonage : GPU : Np (N) 100,0 % ; base : Np (N) 100,0 % ; U/AU 0,0 m² (base 0,0 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : perimetre ; base : present perimetre (commune : carte TRI oui, PPRI 1 ; aucun TRI GASPAR)
- ✅ Ventes DVF : 1 mutation(s) identiques (date, valeur comptée une fois, nombre de parcelles) : 2021-642787 2021-11-19 900 € 1 parcelle(s)

### 27. `37128000ZL0140` — Lignières-de-Touraine (37128)
Strates : vente — mutation multi-parcelles ; zone A seule. Note de la base : 67,0 (defaut-v1).

- ✅ Identifiant et contenance : 37128000ZL0140, contenance 4 957 m²
- ✅ Superficie géométrique : base 4 942,4 m², API Carto 4 942,7 m² (écart -0,3 m², différence symétrique 0,5 m²)
- ✅ Zonage : GPU : A (A) 100,0 % ; base : A (A) 100,0 % ; U/AU 0,0 m² (base 0,0 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI non, PPRI 2 ; aucun TRI GASPAR)
- ✅ Ventes DVF : 1 mutation(s) identiques (date, valeur comptée une fois, nombre de parcelles) : 2024-455848 2024-06-13 6 433 € 2 parcelle(s)

### 28. `37211000YH0146` — Saint-Branchs (37211)
Strates : vente — avec bâti ; risque INCONNU — commune sans carte TRI ni PPRI ; bâtie (emprise ≥ 25 %). Note de la base : 22,9 (defaut-v1).

- ✅ Identifiant et contenance : 37211000YH0146, contenance 310 m²
- ✅ Superficie géométrique : base 304,2 m², API Carto 304,1 m² (écart 0,1 m², différence symétrique 0,1 m²)
- ✅ Zonage : GPU : UB (U) 100,0 % ; base : UB (U) 100,0 % ; U/AU 304,2 m² (base 304,2 m²)
- ✅ Bâti : en ligne : 2 bâtiment(s) bdtopo/cadastre emprise 29,2 % ; base : present 29,2 % (2 objet(s))
- ✅ Risque inondation : aucune carte TRI ni PPRI sur la commune ; base : INCONNU (commune : carte TRI non, PPRI 0 ; aucun TRI GASPAR)
- ✅ Ventes DVF : 1 mutation(s) identiques (date, valeur comptée une fois, nombre de parcelles) : 2022-629231 2022-09-07 71 000 € 1 parcelle(s)

### 29. `37179000ZD0259` — Parçay-Meslay (37179)
Strates : note maximale (100) ; 500–5 000 m² en U, non bâtie. Note de la base : 100,0 (defaut-v1).

- ✅ Identifiant et contenance : 37179000ZD0259, contenance 635 m²
- ✅ Superficie géométrique : base 656,7 m², API Carto 656,8 m² (écart -0,1 m², différence symétrique 0,2 m²)
- ✅ Zonage : GPU : UBh (U) 100,0 % ; base : UBh (U) 100,0 % ; U/AU 656,7 m² (base 656,7 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI oui, PPRI 0 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

### 30. `371040000E2590` — Esvres (37104)
Strates : contenance ≠ surface géométrique (> 10 %) ; petite parcelle U (< 200 m²). Note de la base : 71,3 (defaut-v1).

- ✅ Identifiant et contenance : 371040000E2590, contenance 126 m²
- ✅ Superficie géométrique : base 105,4 m², API Carto 105,4 m² (écart -0,0 m², différence symétrique 0,1 m²)
- ✅ Zonage : GPU : UA (U) 100,0 % ; base : UA (U) 100,0 % ; U/AU 105,4 m² (base 105,4 m²)
- ✅ Bâti : en ligne : 0 bâtiment(s)  emprise 0,0 % ; base : absent 0,0 % (0 objet(s))
- ✅ Risque inondation : en ligne : hors zone ; base : absent  (commune : carte TRI oui, PPRI 1 ; aucun TRI GASPAR)
- ✅ Ventes DVF : aucune vente 2021–2025 en ligne ni en base

## Méthode

- **Tirage** : chaque parcelle de la base reçoit l'empreinte md5(identifiant + graine) ; pour chaque strate, dans l'ordre ci-dessous, les parcelles qui la remplissent sont prises par empreinte croissante, une commune encore absente de l'échantillon d'abord. Une parcelle porte toutes les strates qu'elle remplit.
- **Strates** : zonage INCONNU — commune au RNU (2) ; zonage INCONNU — hors de toute zone du PLU (1) ; risque INCONNU — commune sans carte TRI ni PPRI (2) ; inondable — TRI crue fréquente (1) ; inondable — TRI crue moyenne (1) ; inondable — TRI crue extrême seule (1) ; inondable — périmètre de PPRI (1) ; simple contact avec une zone inondable (1) ; zonage mixte U + A (2) ; zonage mixte U + N (1) ; zonage mixte avec AU (1) ; zone AU seule (1) ; zone A seule (1) ; zone N seule (1) ; petite parcelle U (< 200 m²) (2) ; grande parcelle (> 20 000 m²) (2) ; 500–5 000 m² en U, non bâtie (1) ; bâtie (emprise ≥ 25 %) (2) ; bâtie partiellement (emprise < 10 %) (1) ; vente — terrain nu mono-parcelle (lien fiable) (1) ; vente — mutation multi-parcelles (1) ; vente — avec bâti (1) ; note maximale (100) (1) ; contenance ≠ surface géométrique (> 10 %) (1).
- **Seuil de bruit** (identique à l'import) : une intersection est un recouvrement au-delà de 1 m² ET 0,5 % de la parcelle ; sinon un simple contact.
- **Tolérances** : superficie et surface U/AU ±max(1 m², 0,5 %) et différence symétrique ≤ 1 % ; emprise bâtie ±2 points ; contenance, zones (identifiant GPU), niveaux d'aléa, mutations (identifiant, date, valeur au centime, nombre de parcelles) : égalité stricte.
- **Écart expliqué** : seulement quand une preuve en ligne l'explique — le fichier Etalab « latest » redonne la valeur de la base (deux publications du cadastre à des millésimes différents), ou la source a été mise à jour après l'import (date GPU ou millésime Etalab postérieurs). Tout le reste est un écart inexpliqué.
- **Zonage** : zones du GPU « en production » sur l'emprise de la parcelle, intersectées avec la géométrie de la BASE (on contrôle les zones et leur croisement, pas le cadastre). Commune au RNU (`is_rnu`) : le zonage attendu est INCONNU.
- **Bâti** : union des bâtiments BD TOPO (hors « En projet ») et PCI Express en recouvrement — mêmes deux familles de sources que l'import (BD TOPO et cadastre).
- **Risque** : critère attendu INCONNU si aucune carte TRI ni aucun périmètre de PPRI ne touche la commune (règle de l'import : une parcelle « hors zone » ne prouve rien sans carte) ; sinon niveaux recouvrant la parcelle. La liste GASPAR des TRI est donnée à titre d'information.
- **DVF** : fichiers départementaux geo-dvf des années 2021 à 2025 ; valeur = somme des dispositions distinctes (le prix est répété sur chaque ligne d'une disposition).

Sources interrogées :

- API Carto GPU : https://apicarto.ign.fr/api/gpu (municipality, zone-urba)
- API Carto cadastre : https://apicarto.ign.fr/api/cadastre/parcelle (IGN, PCI)
- DVF géolocalisé : https://files.data.gouv.fr/geo-dvf/latest/csv/{2021,2022,2023,2024,2025}/departements/37.csv.gz
- Géoplateforme WFS : https://data.geopf.fr/wfs/ows (BDTOPO_V3:batiment, PARCELLAIRE_EXPRESS:batiment)
- Géorisques : https://www.georisques.gouv.fr/services (cartes TRI), https://mapsref.brgm.fr/wxs/georisques/risques (PPRI), https://georisques.gouv.fr/api/v1/gaspar/tri
- cadastre Etalab : https://cadastre.data.gouv.fr/data/etalab-cadastre/latest/geojson/communes/… (départage)

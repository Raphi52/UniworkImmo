# Lot 8 — lisibilité : captures avant / après

Captures réelles de l'interface compilée sur la base locale (54 communes), prises par `frontend/e2e/lot8.spec.ts`
(`npx playwright test --project=lot8`, 1600 × 960, téléphone 390 × 844). Les `avant-…` ont été prises le 11/12/2026
par ce même fichier sur le commit `af5f3bb`, avant toute modification du lot ; les `apres-…` après le lot, base renotée
(`python -m ingestion noter`, 54 communes, code 0 en 499 s). Scénario de référence de Tours : surface 500 – 5 000 m²,
zonage U ou AU à 100 %, sans bâti, hors zone inondable, mode strict : 436 parcelles.

Chaque capture a été relue ; ce qu'elle montre :

| Capture | Avant | Après |
|---|---|---|
| `01-tours-zoom12` | Points presque tous du même bleu foncé ; légende fixe « 80 – 100 … 0 – 20 ». | Points en **5 couleurs** ; légende « relative au résultat » enfoncée, bornes réelles **97 – 100** (88), **93,6 – 96,9** (87), **90,4 – 93,5** (89), **84,5 – 90,3** (86), **75,8 – 84,4** (86) ; « Classes par quantiles des 436 notes du résultat, bornes réelles. » |
| `01b-tours-zoom12-echelle-absolue` | — | Bascule « absolue (0-100) » : retour au bleu quasi uniforme, effectifs **403** en 80 – 100 et **33** en 60 – 80, 0 ailleurs : c'est ce que l'échelle relative départage. |
| `02-tours-zoom15` | Contours colorés d'un seul bleu autour d'AR 703 (zoom 15,5). | Même vue : contours en **4 couleurs** (bleu nuit, bleu, turquoise, vert clair), même légende relative que les points. |
| `03a-fiche-AR703-verdict` | — | Pastille **100,0** dans la couleur de la classe 97 – 100 ; Intérêt : « 3 980 m² cadastraux, 3 974,5 m² en zone U ou AU (UP « Zone d'intérêt paysagers des coteaux de la Loire et du Cher » 100 %). » |
| `03-fiche-AR703-detail-note` | « 3974 m² en zone U/AU (100.0 % de la parcelle), dans la fourchette 500-5000 m² … zonage : UP (U) 100.0 % » | « 3 974,5 m² en zone U/AU (**100 %** de la parcelle), dans la fourchette de 500 à 5 000 m² (bornes incluses) ; zonage : **UP (U) 100 %** » |
| `04-fiche-AR703-zonage` | Tableau des zones : UP et son libellé long en gris. | Inchangé sur ce point (libellé long déjà servi par la fiche) : « UP — Zone d'intérêt paysagers des coteaux de la Loire et du Cher — 100 % — 3 974,5 m² ». |
| `05-liste-infobulle-zone` | — | Survol du code **UP** souligné en pointillé dans la liste : infobulle « Zone d'intérêt paysagers des coteaux de la Loire et du Cher ». |
| `06-couverture` | Une seule date par couche : celle de l'import (« 11/12/2026 » partout). | Date de la **source** en premier (parcelles **01/09/2026**, TRI **21/10/2013**, PPRI 18/07/2016, DVF **12/2025**, « non datée » quand la source n'en donne pas), date d'import en gris dessous ; légende « date de la source puis date d'import » ; les 13 colonnes tiennent toujours dans l'écran. |
| `07-fiche-pdf` | Verdict « 3980 m² cadastraux, 3974 m² en zone U ou AU (UP 100 %). » ; détail « 3974 m² en zone U/AU (100.0 % de la parcelle), dans la fourchette 500-5000 m² … UP (U) 100.0 % » ; légende sans échelle de note. | Verdict avec le libellé long ; parcelle et pastille dans la couleur de la carte ; légende « Note, échelle relative au résultat : 97 – 100, 93,6 – 96,9, 90,4 – 93,5, 84,5 – 90,3, 75,8 – 84,4 » ; détail « (100 % de la parcelle) … UP (U) 100 % ». |
| `08-mobile-autour` | Carte en bleus et turquoise ; pastilles 100,0, 99,9, 95,6 en bleu foncé ; codes de zone nus. | Rendu des couleurs identique (légende repliée sur téléphone : le mode n'est pas lisible sur la capture) ; le test vérifie que la pastille a la couleur de sa classe dans la légende de la carte ; codes de zone soulignés (infobulle). |

Le zoom « 15 » est celui de la capture 04 du lot 3 : fiche centrée au zoom 16,5 puis un cran de dézoom (15,5).

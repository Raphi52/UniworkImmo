# Tests — toute la suite, backend et frontend

Produit par `python -m recette.rapport_tests` le 12/12/2026 à 01:58, sur le poste de développement (base locale `uniwork` : 54 communes ; base de test `uniwork_test`). Journaux complets : `.local/recette/tests-<suite>.log`.

**Résultat : toutes les suites sont vertes.**

| suite | commande | ce qu'elle couvre | code | bilan | durée |
|---|---|---|---|---|---|
| backend | `python -m pytest backend -q -rs -p no:cacheprovider` | ingestion, croisements, note, DVF, API (comptes, recherche, fiche, tuiles, exports, suivi, PDF) | ✅ 0 | 192 passed | 112 s |
| recette | `python -m pytest backend/recette -q -rs -p no:cacheprovider` | fonctions des scripts de recette (seuil de bruit, p95, tirage) | ✅ 0 | 8 passed | 4 s |
| infra | `python -m pytest infra/tests -v -rs` | sauvegarde et restauration (scripts PowerShell), locale et pile Docker | ✅ 0 | 8 passed | 120 s |
| typecheck | `npm.cmd run typecheck` | interface : types TypeScript (tsc --noEmit) | ✅ 0 | aucune erreur | 5 s |
| lint | `npm.cmd run lint` | interface : ESLint, 0 avertissement toléré | ✅ 0 | aucune erreur | 12 s |
| e2e | `npx.cmd playwright test` | parcours de bout en bout sur la vraie base (Chromium), ordinateur et téléphone, captures comprises | ✅ 0 | 32 passed | 260 s |

## Tests sautés

Aucun.

## Parcours de bout en bout (Playwright)

| projet | test |
|---|---|
| parcours | parcours.spec.ts:14:1 › sans session, l'interface renvoie vers la connexion ; un mauvais mot de passe est refusé |
| parcours | parcours.spec.ts:28:1 › parcours : scénario de référence, liste ↔ carte, fiche, poids, export |
| parcours | parcours.spec.ts:126:1 › aucun résultat et donnée inconnue sont affichés comme tels |
| captures | captures.spec.ts:19:1 › 01 connexion |
| captures | captures.spec.ts:26:1 › 02 connexion refusée |
| captures | captures.spec.ts:35:1 › 03 vue d'ensemble de Tours : un point par parcelle retenue |
| captures | captures.spec.ts:40:1 › 04 carte colorée par note et liste classée |
| captures | captures.spec.ts:54:1 › 05 fiche parcelle et détail de la note |
| captures | captures.spec.ts:69:1 › 07 filtre en pastille ouvert |
| captures | captures.spec.ts:75:1 › 08 poids de la note réglés |
| captures | captures.spec.ts:88:1 › 09 export de la sélection |
| captures | captures.spec.ts:98:1 › 10 aucun résultat |
| captures | captures.spec.ts:109:1 › 11 donnée inconnue (commune au RNU, mode exploration) |
| captures | captures.spec.ts:131:1 › 13 chargement |
| captures | captures.spec.ts:143:1 › 14 erreur : API injoignable |
| captures | captures.spec.ts:152:1 › 15 couverture des données par commune |
| quotidien | quotidien.spec.ts:26:1 › suivi : statut et note libre dans la fiche, la liste et sur la carte, filtre par statut |
| quotidien | quotidien.spec.ts:85:1 › recherches enregistrées : nom, filtres et poids, badge « nouveau depuis ta dernière visite » |
| quotidien | quotidien.spec.ts:159:1 › fiche PDF : téléchargée depuis la fiche, puis ouverte |
| mobile | mobile.spec.ts:15:1 › 390 px : connexion, filtres, liste, carte et fiche avec suivi, sans débordement |
| mobile | mobile.spec.ts:65:1 › autour de moi (390 px) : position du navigateur, parcelles triées par distance puis note, fiche |
| mobile | mobile.spec.ts:117:1 › autour de moi (390 px) : sans position, repli sur une adresse (API Adresse, sans clé) |
| lot8 | lot8.spec.ts:40:1 › scénario de Tours : échelle relative au résultat, zoom 12 et zoom des contours, fiche AR 703, fiche PDF |
| lot8 | lot8.spec.ts:125:1 › sans session : deux 401 simultanés, une seule redirection vers la connexion |
| lot8 | lot8.spec.ts:142:1 › couverture : date ou millésime de la source, puis date d'import |
| lot8 | lot8.spec.ts:163:3 › téléphone 390 px › autour de moi : même règle d'échelle que la carte, pastilles comprises |
| final | final.spec.ts:47:3 › ordinateur › 54 communes : scénario de référence, carte et liste, fiche de la première parcelle |
| final | final.spec.ts:73:3 › ordinateur › données INCONNUES : commune au RNU et commune sans carte de risque, en mode exploration |
| final | final.spec.ts:114:3 › ordinateur › poids de la note ouverts sur le scénario des 54 communes |
| final | final.spec.ts:126:3 › ordinateur › couverture des 54 communes |
| final | final.spec.ts:139:3 › téléphone › 390 px : 54 communes, liste, carte, fiche, couverture |
| final | final.spec.ts:177:3 › téléphone › 390 px : autour de moi hors de Tours (Montlouis-sur-Loire) |

## Fichiers de tests backend

`tests/api/test_auth.py`, `tests/api/test_communes_couverture.py`, `tests/api/test_export.py`, `tests/api/test_fiche.py`, `tests/api/test_lisibilite.py`, `tests/api/test_poids.py`, `tests/api/test_proches_pdf.py`, `tests/api/test_recherche.py`, `tests/api/test_schema_app.py`, `tests/api/test_suivi_recherches.py`, `tests/api/test_tours.py`, `tests/api/test_tuiles_openapi.py`, `tests/ingestion/test_connecteurs_montee.py`, `tests/ingestion/test_resilience.py`, `tests/ingestion/test_rnu.py`, `tests/ingestion/test_territoire.py`, `tests/test_connecteurs.py`, `tests/test_dvf.py`, `tests/test_nombres.py`, `tests/test_pipeline_db.py`, `tests/test_schema.py`, `tests/test_scoring.py`, `tests/test_staging.py`.

## Correspondance avec la recette du dossier (page 8)

| critère du dossier | preuve |
|---|---|
| Couverture : 54 communes, couches couvertes et manquantes, aucune erreur silencieuse | `python -m recette.couverture` → `docs/rapports/couverture.md` ; tests `ingestion/test_resilience.py`, `ingestion/test_rnu.py`, `api/test_communes_couverture.py` |
| Exactitude : 30 parcelles stratifiées comparées aux sources officielles | `python -m recette.exactitude` → `docs/rapports/exactitude.md` |
| Filtres : bornes 500/5 000, zones multiples, intersections, absence de bâti, inconnus, combinaisons, aucun doublon | `api/test_recherche.py`, `api/test_tours.py`, `test_scoring.py` |
| DVF : mutation multi-parcelles, date et valeur, prix non dupliqué | `test_dvf.py` ; comparaison en ligne des mutations dans `exactitude.md` |
| Performance : p95 ≤ 3 s à chaud, ≤ 5 s à froid, 54 communes, 30 requêtes, 5 utilisateurs | `python -m recette.perf` → `docs/rapports/performance.md` |
| Export / résilience : total exporté cohérent, panne source et import invalide sans perte, restauration | `api/test_export.py`, `ingestion/test_resilience.py`, `infra/tests` (sauvegarde et restauration), `docs/rapports/restauration.md` |

# Captures finales (lot 7) — 54 communes, ordinateur et téléphone

Produites par `npx playwright test --project=final` (`frontend/e2e/final.spec.ts`) sur la base locale des 54 communes
(import du 12/12/2026 à 00:23), puis relues une à une. Chaque parcours vérifie d'abord ce que la capture doit montrer
(total égal à celui de l'API, fiche en trois lignes, 54 lignes de couverture, page sans débordement sur téléphone).
Ordinateur : 1600 × 960 ; téléphone : 390 × 844 (densité 2).

| capture | ce qu'elle montre (lu sur l'image) |
|---|---|
| `01-54-communes-toutes-parcelles.png` | « Communes toutes », **307 530 parcelles** classées par note ; deux avertissements groupés : « Données INCONNUES (risque inondation) — 8 communes : … et 2 autres (voir Couverture) » et « Données INCONNUES (zonage, prescriptions) — 2 communes : La Chapelle-aux-Naux (37056), Rivarennes (37200) » ; carte de toute l'agglomération au zoom 9, un point par parcelle pour les 50 000 premières ; légende relative « 89,5 – 100 » à « 74,8 – 77,5 ». Les communes du plateau sans carte de risque n'ont aucun point : leur note plafonne à 72. |
| `02-54-communes-scenario-reference.png` | Scénario de référence sur les 54 communes (Surface 500 – 5 000 m², Zonage U, AU ≥ 100 %, Bâti sans, Risques hors inondable) : **6 842 parcelles** ; tête de liste à 100,0 (Ballan-Miré AO 257, Veigné B 3371, Tours AR 703…) ; légende relative « 97,6 – 100 » … « 63 – 86,5 ». |
| `03-54-communes-fiche-premiere-parcelle.png` | Fiche de Ballan-Miré AO 257 : verdict « 4 313 m² cadastraux, 4 302 m² en zone U ou AU (UB « Zone mixte du centre-ville élargi » 100 %) », « aucun bâtiment identifié ; hors zone inondable identifiée ; servitudes AC1, T1 », « À vérifier : règlement de la zone UB à lire… » ; parcelle cerclée de noir sur la carte au zoom des contours. |
| `04-rnu-zonage-inconnu-exploration.png` | La Chapelle-aux-Naux (RNU), zonage U demandé, mode **Exploration** : 1 441 parcelles gardées, chaque ligne marquée « zonage INCONNU » et « gardée malgré une donnée INCONNUE : zonage » ; fiche C 1200 : « 64 m² cadastraux, zonage INCONNU », « en zone inondable (périmètre de PPRI) », « données manquantes : zonage ». |
| `05-sans-carte-risque-inconnu-exploration.png` | Sorigny (ni TRI ni PPRI), scénario de référence en exploration : 189 parcelles, note maximale 72,0 ; lignes « risque INCONNU » et « gardée malgré une donnée INCONNUE : risque inondation » ; fiche YR 424 « Zone inondable INCONNU », « données manquantes : risque inondation ». |
| `06-54-communes-poids-ouverts.png` | Réglage **Poids de la note** ouvert sur le scénario des 54 communes : Surface en zone U ou AU 30, Absence de bâti 25, Hors zone inondable 20, Forme compacte 10, Ventes de terrain proches 15, Pénalité par critère INCONNU −8, « Jeu par défaut (defaut-v1) ». |
| `07-couverture-54-communes.png` | Couverture : « 54 communes référencées · 54 avec parcelles importées · 52 complètes (tout à jour) · 10 avec un critère INCONNU » ; tableau par commune et par couche, date de la source puis date d'import. |
| `08-couverture-communes-avec-inconnu.png` | Filtre « Avec INCONNU » : les 10 communes — 8 « Inondation INCONNU » (Chanceaux-sur-Choisille, Reugny, Saint-Branchs, Sainte-Catherine-de-Fierbois, Sorigny, Thilouze, Villaines-les-Rochers, Villeperdue) et 2 « Zonage INCONNU » (La Chapelle-aux-Naux, Rivarennes : zonage et prescriptions « INCONNU, essai indisponible 12/12/2026 »). |
| `11-mobile-54-communes-liste.png` | Téléphone, scénario sur les 54 communes : « Liste · 6 842 », les deux avertissements groupés, puis les parcelles (Ballan-Miré AO 257 100,0…) visibles et touchables sous l'en-tête. |
| `12-mobile-54-communes-carte.png` | Téléphone, bascule **Carte** : toute l'agglomération en points colorés par note, légende repliée, échelle 10 km. |
| `13-mobile-fiche.png` | Téléphone, fiche plein écran de Ballan-Miré AO 257 : note 100,0, verdict en trois lignes, **Mon suivi** (À voir, Visitée, Écartée), surfaces et zone inondable « non identifiée ». |
| `14-mobile-couverture.png` | Téléphone, Couverture : marque « Uniwork Immo » à gauche, navigation sur sa ligne sous la marque, titre sous l'en-tête ; résumé 54 / 54 / 52 / 10 ; tableau défilant dans son cadre. |
| `15-mobile-autour-de-moi-montlouis.png` | Téléphone, **Autour de moi** hors de Tours (position simulée à Montlouis-sur-Loire, précision 15 m) : 814 parcelles à moins de 500 m, « AZ 313 · Montlouis-sur-Loire — vous y êtes » (100,0), puis AZ 411 à 22 m, AZ 413 à 26 m ; carte au zoom des contours. |

Défauts trouvés par cette relecture et corrigés dans le lot 7 (avant les captures ci-dessus) :

1. Avec les 54 communes, l'API émettait **un avertissement par commune** (dix lignes, clés techniques
   « risque_inondation ») : sur téléphone, l'en-tête de la liste recouvrait tous les résultats, impossibles à
   toucher. Désormais un avertissement par ensemble de critères, en français (`backend/app/routes/parcelles.py`).
2. Verdict de la fiche : « en zone inondable (perimetre) » → « (périmètre de PPRI) », « (moyen) » → « (crue moyenne) »
   (`backend/app/fiche.py`).
3. Ligne gardée en exploration : « zone_risque inondation » → « risque inondation » (`backend/app/recherche.py`).
4. Couverture sur téléphone : l'en-tête sur deux lignes débordait sur le titre et la marque partait à droite
   (`frontend/src/app/globals.css`, `frontend/src/components/EnTete.tsx`).
5. Ligne de résultat : la puce « gardée malgré une donnée INCONNUE : risque inondation », sur deux lignes, débordait
   au-dessus de sa hauteur fixe de 20 px et coupait les accents sous l'étiquette « risque INCONNU »
   (`frontend/src/app/globals.css`).

Défaut trouvé par la suite de tests et corrigé : une requête sur 30 environ coupée (ECONNRESET) entre le relais
`/api` de Next et l'API, quand une connexion inactive était réutilisée à l'instant où uvicorn la fermait (5 s des
deux côtés, reproduit : 1 coupure sur 30 à 5 s, 0 sur 30 à 75 s). L'API se lance désormais avec
`--timeout-keep-alive 130` (au-delà des 2 min de Caddy) : `frontend/e2e/serveur-api.mjs`,
`infra/backend.Dockerfile` (image reconstruite, `/api/health` « ok »), `README.md`.

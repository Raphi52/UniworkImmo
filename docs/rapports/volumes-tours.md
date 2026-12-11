# Volumes réels — Tours (INSEE 37261), lot 1

Import de référence : **n° 6 du 11/12/2026**, `python -m ingestion run --communes 37261` lancé depuis le
dépôt après `.\scripts\env.ps1 start`, sans cache (tous les fichiers retéléchargés). Résultat
**« reussi », code de sortie 0, 265 s**. Les tableaux ci-dessous sont produits par
`python -m ingestion rapport --communes 37261 --job 6` (lus en base, pas recopiés).

Poste : Windows 11, i7-10700F (16 fils), 32 Go, SSD. PostgreSQL 16.16 + PostGIS 3.7.0 locaux
(`127.0.0.1:55432`, `shared_buffers` 1 Go, `work_mem` 64 Mo). Base après import : 570 Mo ; fichiers bruts : 66 Mo.

## En bref

- **30 668 parcelles** importées et **toutes notées** (jeu de poids `defaut-v1`) ; 1 475 ont une note ≥ 80.
- Toutes les sources ont répondu ; **aucune couche n'est INCONNUE** pour Tours. Seule lacune : la
  **géométrie de l'Atlas des zones inondables** (AZI « Vallée de la Loire », 1995), que Géorisques ne
  publie pas ; la zone inondable vient des cartes du TRI de Tours et du périmètre du PPRI.
- **71 parcelles** ont un zonage d'urbanisme **INCONNU** : elles ne sont couvertes par aucune zone du PLU
  ni du PSMV chargés (lit de la Loire et du Cher, emprises hors document) ; elles portent la pénalité.
- Aucun rejet aux contrôles sur l'import de référence ; **4 géométries réparées** (1 document, 3 prescriptions),
  chacune tracée avec sa raison.

## Import n° 6 (tableaux générés)

### Import n° 6 — reussi
- Commande : `python -m ingestion run --communes 37261`
- Début 2026-12-11 19:19:58 CET ; durée totale 265 s
- Publication (une transaction) : 160.63 s dont notes 47.1 s, croisements 87.7 s, remplacement 25.7 s

### Couches importées (version du job)
| couche | source | état | couverture | millésime | lus | retenus | rejets | réparées | brut | sha256 | durée s | raison |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| commune | decoupage_administratif | publiee | disponible | 2026-12-11 | 1 | 1 | 0 | 0 | 0.00 Mo | 4b9eb696e8e2 | 0.4 |  |
| parcelle | cadastre_etalab | publiee | disponible | 2026-09-01 | 30 668 | 30 668 | 0 | 0 | 2.48 Mo | b57a5d8a8a72 | 6.8 |  |
| batiment_cadastre | cadastre_etalab | publiee | disponible | 2026-09-01 | 44 157 | 44 157 | 0 | 0 | 2.10 Mo | b7ed43b0192c | 2.9 |  |
| batiment_bdtopo | ign_bdtopo | publiee | disponible | 2026-09-09 | 42 808 | 42 808 | 0 | 0 | 7.55 Mo | a7ca8673be4b | 42.6 |  |
| document_urbanisme | gpu | publiee | disponible | 2026-12-03 | 2 | 2 | 0 | 1 | 0.02 Mo | 2d50974693a0 | 11.3 |  |
| zone_urba | gpu | publiee | disponible | 2026-12-03 | 133 | 133 | 0 | 0 | 1.23 Mo | 0a55fe01522b | 0.1 |  |
| prescription | gpu | publiee | disponible | 2026-12-03 | 8 951 | 8 951 | 0 | 3 | 1.21 Mo | 3b7e7a82f30a | 0.9 |  |
| servitude | gpu_sup | publiee | disponible | 2026-12-08 | 321 | 321 | 0 | 0 | 1.18 Mo | 21330f7adc09 | 0.5 |  |
| zone_inondable_tri | georisques | publiee | disponible | 2013-10-21 | 3 | 3 | 0 | 0 | 1.93 Mo | a0c0d9ca7529 | 22.1 |  |
| zone_inondable_ppri | georisques | publiee | disponible | 2016-07-18 | 3 | 3 | 0 | 0 | 0.42 Mo | 94e435bd1824 | 0.4 |  |
| azi | georisques | publiee | disponible | 2026-12-11 |  |  | 0 |  | 0.00 Mo | d304804270f4 | 0.0 |  |
| mutation | dvf_geolocalise | publiee | disponible | geo-dvf 2025-12 | 16 561 | 16 561 | 0 | 0 | 5.73 Mo | b9a7cc324d4c | 12.3 |  |
| mutation_parcelle | dvf_geolocalise | publiee | disponible | geo-dvf 2025-12 | 18 566 | 18 566 | 0 | 0 | 5.73 Mo | b9a7cc324d4c | 4.2 |  |

La durée d'une couche comprend son téléchargement ; les couches d'une même source partagent
ses fichiers (DVF : 5 fichiers départementaux, une seule empreinte combinée).

### Volumes publiés
| table | lignes |
|---|---|
| parcelle | 30 668 |
| parcelle (géométrie réparée) | 0 |
| batiment (cadastre) | 44 157 |
| batiment (BD TOPO) | 42 808 |
| document_urbanisme | 2 |
| zone_urba | 133 |
| prescription | 8 951 |
| servitude | 321 |
| zone_risque | 6 |
| mutation | 16 561 |
| mutation sans position | 333 |
| mutation avec prix au m² fiable | 167 |
| mutation_parcelle | 18 566 |

Répartitions :

- zone_urba par famille : A 4, AU 1, N 17, U 111
- zone_risque par niveau : ppri_perimetre perimetre 3, tri_alea extreme 1, tri_alea frequent 1, tri_alea moyen 1
- prescription par géométrie : lin 1 168, pct 1 612, surf 6 171
- servitude par catégorie : AC1 292, I4 9, AC2 7, PM2 6, AC4 2, PM1 2, A9 1, EL2BIS 1, T1 1
- mutation par nature : Vente 13 849, Vente en l'état futur d'achèvement 2 649, Echange 36, Adjudication 25, Vente terrain à bâtir 2
- liens DVF par qualité : avec_bati 14 569, avec_bati (parcelle absente du cadastre) 491, fiable 179, fiable (parcelle absente du cadastre) 14, multi_parcelles 808, multi_parcelles (parcelle absente du cadastre) 64, surface_inconnue 2 412, surface_inconnue (parcelle absente du cadastre) 29

### Croisements précalculés
| table | état | lignes |
|---|---|---|
| parcelle_batiment | contact | 102 822 |
| parcelle_batiment | recouvrement | 97 310 |
| parcelle_contrainte prescription | contact | 12 337 |
| parcelle_contrainte prescription | ponctuel | 1 593 |
| parcelle_contrainte prescription | recouvrement | 103 176 |
| parcelle_contrainte prescription | traverse | 2 627 |
| parcelle_contrainte servitude | contact | 1 023 |
| parcelle_contrainte servitude | recouvrement | 57 139 |
| parcelle_contrainte zone_risque | contact | 287 |
| parcelle_contrainte zone_risque | recouvrement | 51 668 |
| parcelle_zone | contact | 2 915 |
| parcelle_zone | recouvrement | 30 950 |

### Notes
| poids | parcelles notées | moyenne | min | max | note ≥ 80 |
|---|---|---|---|---|---|
| defaut-v1 | 30 668 | 49.6 | 5.4 | 100.0 | 1 475 |

| critère | présent | absent | INCONNU |
|---|---|---|---|
| absence_bati | 25 628 | 5 040 | 0 |
| forme | 30 668 | 0 | 0 |
| marche | 28 901 | 1 767 | 0 |
| risques | 18 579 | 12 089 | 0 |
| surface_utile | 29 410 | 1 187 | 71 |

Contrôle de vraisemblance des risques : le périmètre du PPRI couvre 42 % de la surface communale, la crue
de référence du TRI 36 %, la crue extrême 42 %, la crue fréquente 6 % ; les parcelles étant plus denses
dans le val que sur le plateau nord, 61 % d'entre elles touchent une zone inondable.

## Sources, accès constaté le 11/12/2026

| couche | point d'accès | licence | constat |
|---|---|---|---|
| commune | `geo.api.gouv.fr/communes/37261` (API Découpage administratif) | Licence Ouverte 2.0 | Tours, EPCI 243700754. Pas de date de version publiée : millésime = date de consultation. |
| parcelle, batiment_cadastre | `cadastre.data.gouv.fr/data/etalab-cadastre/latest/geojson/communes/37/37261/` | Licence Ouverte 2.0 | « latest » redirige vers le millésime **2026-09-01**. Les bâtiments n'ont pas d'identifiant : doublons détectés par géométrie identique. |
| batiment_bdtopo | WFS `data.geopf.fr/wfs/ows`, `BDTOPO_V3:batiment` | Licence Ouverte 2.0 | **Accessible sans clé** : BD TOPO utilisée en plus du bâti cadastral. Géométries 3D ramenées en 2D. Bâtiments « En projet » écartés (0 à Tours). |
| document_urbanisme, zone_urba, prescription | API Carto module GPU (`apicarto.ign.fr/api/gpu`) | Licence Ouverte 2.0 | Documents en vigueur : **PLU de Tours `37261_PLU_20260408`** (DU_37261) et **PSMV `243700754_PSMV_20261125`** (secteur sauvegardé, zone « US » typée U). Le PLU en production n'apparaît pas dans `geoportail-urbanisme.gouv.fr/api/document?grid=37261` (seulement des versions archivées) : les documents sont choisis par emprise via `/api/gpu/document`. L'API ignore `_limit` et rend jusqu'à 5 000 objets par appel. |
| servitude | API Carto GPU, `assiette-sup-s/-l/-p` | Licence Ouverte 2.0 | 321 assiettes touchant Tours (surtout AC1, monuments historiques). |
| zone_inondable_tri | WFS `www.georisques.gouv.fr/services`, couches `ALEA_SYNT_01_01FOR/02MOY/04FAI_FXX` + `LIMITETRI_FXX` | Licence Ouverte 2.0 | TRI de Tours (`FRG_TRI_TOURS`), débordement de la Loire, cartographie du 21/10/2013. Chaque scénario est **un objet servi en 58 à 76 polygones** portant le même identifiant : fusionnés par objet. |
| zone_inondable_ppri | WFS `mapsref.brgm.fr/wxs/georisques/risques`, `PPRN_PERIMETRE_INOND` | Licence Ouverte 2.0 | PPRI Val de Tours – Val de Luynes (révision), approuvé le 18/07/2016 (`37DDT20120007`). |
| azi | API Géorisques `api/v1/gaspar/azi?code_insee=37261` | Licence Ouverte 2.0 | AZI `41DDT19950002` « Vallée de la Loire » (diffusion 1995) **recensé, sans géométrie** (voir plus bas). |
| mutation, mutation_parcelle | `files.data.gouv.fr/geo-dvf/latest/csv/{2021..2025}/departements/37.csv.gz` | Licence Ouverte 2.0 + conditions DVF | Version **geo-dvf 2025-12**, mutations du **04/01/2021 au 31/12/2025** ; 216 671 lignes pour le département, 37 578 pour Tours. Aucune adresse lue (colonnes sélectionnées), aucune réidentification. |

## Sources indisponibles, écarts et marquage

**Pour Tours, aucune source n'a été indisponible lors de l'import de référence.** Écarts constatés :

1. **AZI sans géométrie.** L'API Géorisques ne rend que la liste des AZI par commune. La couche `azi` est
   enregistrée (état publié, compteur `azi_recenses`, mention `geometrie : indisponible (non publiée par l'API)`)
   et chaque fiche porte la ligne d'information « Atlas des zones inondables recensé(s) sur la commune… ».
   Le critère risque reste connu à Tours parce que le TRI et le PPRI couvrent la commune ; sans eux il serait INCONNU.
2. **BD TOPO accessible sans clé** : utilisée (le repli « bâti cadastral seul » n'a pas été nécessaire). Le
   critère bâti prend l'union des deux sources, sans double compte.
3. **Environnement** : PostGIS n'existe pas sur conda-forge pour Windows (`micromamba search` : aucune entrée
   win-64). Le serveur vient des archives officielles sans installateur — PostgreSQL 16.16 (EnterpriseDB) et
   PostGIS 3.7.0 (OSGeo, MD5 vérifié) dans `.local\pgsql` ; `.local\env` (conda-forge) fournit Python, GDAL,
   geopandas et le reste de la pile.

**Comment une source indisponible est marquée** (vérifié par `tests/test_pipeline_db.py::test_sources_indisponibles_donnent_inconnu_et_penalite`) :

- la couche reçoit une ligne `source_version` à l'état `indisponible` (réponse absente) ou `echec` (format
  changé, contrôle ou publication en échec) avec la raison dans `erreurs` ; l'import continue et finit
  « partiel » avec le code 0 ;
- la vue `couverture` donne par commune et par couche : `disponible`, `version_precedente` (le dernier essai
  a échoué, l'ancienne version reste servie) ou **`INCONNU`** (aucune version publiée) ;
- dans la note, le critère alimenté par cette couche passe à l'état `inconnu` : score 0 **et** pénalité de
  8 points, ligne « INCONNU — … : pénalité de 8 points (une donnée absente n'est pas une absence de contrainte) ».

Cas réellement rencontré pendant la mise au point (import n° 5) : le connecteur BD TOPO a planté sur une date
manquante. La couche a été marquée `indisponible` avec sa raison, l'import a fini « partiel » en code 0, et la
version précédente du bâti BD TOPO est restée servie (`couverture` : `version_precedente`). Défaut corrigé et
couvert par `tests/test_connecteurs.py`.

## Erreurs rencontrées pendant la mise au point (imports n° 1 à 5) et correctifs

| import | erreur constatée | cause | correctif (et test) |
|---|---|---|---|
| 1 | BD TOPO en échec : « Geometry has Z dimension » | le WFS livre des altitudes | géométries ramenées en 2D au transit (`test_geometrie_3d_ramenee_en_2d`) |
| 1 | mutations en échec : « NumericDumper cannot dump float » | prix en flottant vers une colonne `numeric` | conversion en décimal exact (`test_prix_decimal_exact`) |
| 1 | 166 polygones TRI rejetés comme doublons | un scénario servi en dizaines de polygones au même identifiant | fusion par objet dans le connecteur (`test_tri_scenario_en_plusieurs_polygones_fusionne`) |
| 1 | composantes et détail stockés comme chaîne JSON | texte encodé une seconde fois à l'écriture | écriture d'objets JSON (`test_fonction_sql_identique_au_calcul_python`) |
| 2 | 334 mutations rejetées « hors emprise » | DVF sans longitude/latitude → point vide | géométrie NULL, mutation gardée (333 à Tours) (`test_mutation_sans_position_gardee_sans_geometrie`) |
| 3 | 1 mutation rejetée « hors emprise » | vente à cheval sur deux communes, position moyenne hors des deux | position calculée sur les parcelles de la commune de rattachement (`test_position_sur_les_parcelles_…`) |
| 4–5 | date « nan » puis plantage BD TOPO | date de modification absente | seules les chaînes sont des dates (`test_bdtopo_dates_manquantes_et_altitudes`) |

## Règles appliquées

- **Seuil de bruit** (`backend/ingestion/parametres.py`) : une intersection est un **recouvrement** si elle
  dépasse **1 m² et 0,5 % de la parcelle** ; sinon c'est un **simple contact**, conservé et affiché mais exclu des
  superficies et de la note. À Tours : 2 915 contacts de zonage, 287 contacts avec une zone inondable,
  102 822 contacts avec un bâtiment (bâtiments dessinés en limite de parcelle).
- **Surfaces** : `parcelle.contenance_m2` (cadastrale, fiscale) et `parcelle.surface_geom_m2` (calculée en
  Lambert-93) sont distinctes ; la surface utile de la note est géométrique (part en zone U ou AU).
- **DVF** : le prix reste dans `mutation` (somme des dispositions distinctes), jamais recopié par parcelle ;
  qualité du lien `fiable` (mono-parcelle, terrain nu, surface connue), `multi_parcelles`, `avec_bati`,
  `surface_inconnue` ; prix au m² seulement pour `fiable` et une vente (167 mutations à Tours).
  `parcelle_connue` signale les 598 liens vers une parcelle disparue du cadastre actuel (division, fusion).
- **Note 0-100** : pondérations `surface_utile 30, absence_bati 25, risques 20, forme 10, marche 15`, pénalité
  d'un critère inconnu 8 (`backend/scoring/poids/defaut-v1.json`, versionné).

## Requête de réception

Depuis le dépôt : `.\scripts\env.ps1 psql -f <fichier.sql>` (ou coller dans `.\scripts\env.ps1 psql`).

```sql
-- Nombre de parcelles de Tours notées (jeu de poids par défaut) : 30 668 à l'import n° 6
SELECT count(*) AS parcelles_notees
FROM parcelle_note n JOIN parcelle p ON p.id = n.parcelle_id
WHERE p.code_insee = '37261' AND n.poids_version = 'defaut-v1';

-- Les 10 meilleures, détail ligne par ligne (critère, état, points, explication, source, date)
WITH top AS (
  SELECT n.parcelle_id, n.note, n.detail
  FROM parcelle_note n JOIN parcelle p ON p.id = n.parcelle_id
  WHERE p.code_insee = '37261' AND n.poids_version = 'defaut-v1'
  ORDER BY n.note DESC, n.parcelle_id
  LIMIT 10
)
SELECT t.parcelle_id, t.note, d.rang AS ligne, d.l->>'critere' AS critere, d.l->>'etat' AS etat,
       d.l->>'points' AS points, d.l->>'libelle' AS explication, d.l->>'source' AS source, d.l->>'date' AS date
FROM top t CROSS JOIN LATERAL jsonb_array_elements(t.detail) WITH ORDINALITY AS d(l, rang)
ORDER BY t.note DESC, t.parcelle_id, d.rang;
```

Résultat à l'import n° 6 : 30 668 parcelles notées ; 70 lignes de détail pour les 10 premières (7 par parcelle :
5 critères notés + surfaces + AZI). Tête de classement : `37261000AP0202` (100,0 — 2 162 m² cadastraux,
zone UM, sans bâti, hors zone inondable, 6 ventes de terrain fiables à moins de 500 m, médiane 1 283 €/m²),
`37261000AR0703`, `37261000AT0563`, `37261000BR0294`, `37261000BS0321`, `37261000BS0363`, `37261000BY0626`
(100,0), puis `37261000AR0702`, `37261000AY0556`, `37261000AY0562` (99,9). Les ex aequo sont départagés par
identifiant.

**Autre jeu de poids, sans réimporter** (pondérations seulement ; changer une borne ou le rayon demande
`python -m ingestion noter --communes 37261 --poids <fichier>`, toujours sans réimport) :

```sql
SELECT n.parcelle_id, uniwork_note(n.composantes,
  '{"ponderations": {"surface_utile": 40, "absence_bati": 30, "risques": 20, "forme": 5, "marche": 5},
    "penalite_inconnu": 10}'::jsonb) AS note_v2
FROM parcelle_note n JOIN parcelle p ON p.id = n.parcelle_id
WHERE p.code_insee = '37261' AND n.poids_version = 'defaut-v1'
ORDER BY note_v2 DESC, n.parcelle_id LIMIT 10;
```

## Durées et montée en charge

Import complet de Tours : 265 s, dont téléchargements et contrôles ~100 s (BD TOPO 43 s, TRI 22 s) et
publication 161 s (remplacement 26 s, croisements 88 s, notes 47 s). Tours est la plus grande commune du
SCoT ; à volume comparable, 54 communes en série prendraient de l'ordre d'une heure, à mesurer au lot 4.
Les tests (`pytest backend`, 59 tests) prennent 20 à 75 s selon la charge de la base.

## Limites connues

- Les « ventes proches » ne voient que les mutations des communes importées : en lisière de Tours, les ventes
  des communes voisines manqueront jusqu'au lot 4 (54 communes).
- Le risque est connu à l'échelle de la commune (TRI ou PPRI la couvrent) ; les petits cours d'eau hors TRI et
  hors PPRI ne sont pas cartographiés par ces sources.
- Une zone U ou AU n'est pas une preuve de constructibilité (dossier, page 9) ; parcs, places et cœurs d'îlot
  non bâtis peuvent obtenir une bonne note : la note présélectionne, elle ne conclut pas.

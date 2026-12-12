# Choix à valider avec le client

Dossier v1.0, page 9 : « seuils de filtrage, priorité des données P1, couverture réelle des sources, politique de
cache, dimensionnement et coût d'hébergement, licence des fonds cartographiques, cible de performance et modalités
de support ». Chiffres mesurés le 12/12/2026 sur la base des 54 communes (307 530 parcelles, import du 12/12 à 00:23),
par requêtes SQL sur les notes stockées et la fonction `uniwork_note` ; rapports cités dans `docs/rapports/`.

## 1. Les poids de la note — à calibrer EN PREMIER

### Valeurs actuelles (`backend/scoring/poids/defaut-v1.json`)

| critère | pondération | ce qui donne le score maximal |
|---|---|---|
| surface utile | **30** | 500 à 5 000 m² en zone U ou AU (bornes incluses) ; proportionnel en dessous, décroît jusqu'à 0 à 20 000 m² |
| absence de bâti | **25** | aucun bâtiment identifié (cadastre et BD TOPO) ; 0 à 25 % d'emprise bâtie |
| risques | **20** | hors zone inondable identifiée ; crue fréquente 0, crue moyenne 0,2, périmètre de PPRI 0,3, crue extrême 0,7 |
| forme | **10** | compacité au moins celle d'un carré (0,785) |
| marché | **15** | au moins 5 ventes de terrain nu (lien fiable) à moins de 500 m |
| pénalité d'un critère **INCONNU** | **−8** | au lieu de rapporter sa pondération (une donnée absente n'est pas une absence de contrainte) |

### Effet constaté : la note départage mal le haut du classement

| constat | valeur |
|---|---|
| parcelles à **100** sur les 54 communes | **135** (3 584 à 95 ou plus, 9 363 à 90 ou plus) |
| répartition | médiane 56,9 · 9 sur 10 sous 80,6 · 99 sur 100 sous 95,6 |
| scénario de référence (500–5 000 m², 100 % U/AU, sans bâti, hors zone inondable) | **6 842** parcelles, dont **130 à 100** et **2 524 à 95 ou plus** ; médiane 93 |
| conséquence | les **deux premières pages** de 50 lignes (et 30 lignes de la troisième) sont à 100 : l'ordre n'y est fait que par le tri secondaire (surface en zone U ou AU décroissante, décision du chef au lot 2) |
| marché saturé | **142 269** parcelles (46 %) ont déjà le score marché maximal : en ville, ce critère ne départage plus |
| forme | score maximal pour 10 716 parcelles seulement : c'est le critère qui départage le plus finement |
| plateau sans carte de risque (8 communes, 28 206 parcelles) | note **maximale 72** : aucune n'entre jamais dans le haut du classement (pénalité 8 au lieu de 20 possibles) |
| communes au RNU (2, 5 455 parcelles) | note maximale **62** |

Sensibilité (les 307 530 parcelles, sans filtre, même tri) :

| jeu de poids (surface / bâti / risques / forme / marché, pénalité) | à 100 | à 95 ou plus | parmi les 50 premières, en commun avec defaut-v1 |
|---|---|---|---|
| defaut-v1 (30 / 25 / 20 / 10 / 15, 8) | 135 | 3 584 | 50 / 50 |
| marché renforcé (25 / 20 / 15 / 5 / 35, 8) | 175 | 5 798 | 39 / 50 |
| surface et forme (40 / 25 / 15 / 15 / 5, 8) | 120 | 3 331 | 43 / 50 |
| pénalité réduite (30 / 25 / 20 / 10 / 15, **4**) | 135 | 3 584 | 50 / 50 ; plateau : maximum 76 au lieu de 72 |

Changer les pondérations seules déplace peu le haut du classement (39 à 43 des 50 premières restent) et ne réduit
pas les ex æquo : le plafond vient de la **forme des scores** (score 1 sur toute la fourchette 500–5 000 m², marché
plein dès 5 ventes), plus que des pondérations.

### Proposition : une séance de calibrage d'une demi-journée

1. **Avant** : le client fournit une dizaine de parcelles qu'il a **achetées** et une dizaine qu'il a **refusées**
   (identifiants cadastraux, ou adresses), sur plusieurs communes, avec en une ligne la raison du refus.
2. **En séance** : on les note avec defaut-v1 et deux ou trois jeux alternatifs (réglage **Poids** de l'interface,
   effet immédiat), on lit leur **détail de note** ligne par ligne. Critère de réussite : les achetées au-dessus des
   refusées, et la raison de chaque refus visible dans une ligne du détail.
3. **Décider** : les cinq pondérations et la pénalité INCONNU ; la forme du score de surface (préférer une taille
   dans la fourchette, ou rester plat) ; le plafond du marché (5 ventes) et son rayon (500 m) ; le seuil de bâti
   annulant (25 %) ; les scores par niveau de crue.
4. **Après** : le jeu retenu est versionné (`backend/scoring/poids/client-v1.json`) et devient le jeu par défaut,
   les notes sont recalculées sans réimporter (`python -m ingestion noter --communes <les 54 codes> --poids …`), et
   les parcelles de la séance sont gardées comme **jeu de recette** du classement.

## 2. Seuils

| seuil | valeur actuelle | où | question au client |
|---|---|---|---|
| fourchette de surface | 500 à 5 000 m², bornes incluses ; score nul à 20 000 m² | poids | fourchette de ses opérations ? |
| surface filtrée | contenance cadastrale (fiscale), distincte de la surface géométrique | API | filtrer plutôt sur la surface en zone U/AU ? |
| bruit d'intersection | recouvrement au-delà de 1 m² **et** 0,5 % de la parcelle, sinon simple contact (affiché, sans effet) | ingestion | acceptable ? |
| couverture de zonage | tolérance 0,5 point (« 100 % » accepte 99,5 %) | API | — |
| bâti | toute construction compte, légère comprise ; score nul à 25 % d'emprise | poids | exclure les abris légers ? |
| risques | contact ignoré ; scores par niveau ci-dessus | poids | une parcelle à 5 % en crue extrême doit-elle perdre autant qu'à 100 % ? |
| marché | 5 années DVF (2021–2025), terrain nu mono-parcelle seulement pour le prix au m² | ingestion, poids | — |
| export | 50 000 lignes ; carte : 50 000 points | API | — |

## 3. Couverture réelle des sources (voir `docs/rapports/couverture.md`)

- **54 communes sur 54**, 13 couches chacune ; toutes à jour au 12/12/2026 (cadastre 2026-09-01, DVF « geo-dvf
  2025-12 » = ventes 2021 à 2025, BD TOPO 2025-12 à 2026-09, PLU publiés de 2017 à 2026, cartes TRI de 2013 et 2018,
  PPRI approuvés de 2005 à 2026).
- **Zonage INCONNU** : 2 communes au RNU (La Chapelle-aux-Naux 37056, Rivarennes 37200 : 5 455 parcelles, aucun
  zonage opposable) et 535 parcelles hors de toute zone du PLU ailleurs. **À décider** : traiter le RNU comme une
  famille à part (« RNU, au cas par cas ») plutôt qu'INCONNU pénalisé ?
- **Risque INCONNU** : 8 communes sans carte TRI ni périmètre de PPRI (Chanceaux-sur-Choisille, Reugny,
  Saint-Branchs, Sainte-Catherine-de-Fierbois, Sorigny, Thilouze, Villaines-les-Rochers, Villeperdue : 28 206
  parcelles). Règle tenue (« une donnée absente n'est jamais une absence de contrainte »), **sévère pour le
  plateau**. Options : la garder ; réduire la pénalité du seul risque ; ajouter une source (les atlas des zones
  inondables existent mais Géorisques n'en publie pas la géométrie).
- **Exactitude** (`docs/rapports/exactitude.md`) : 30 parcelles comparées en ligne, 178 comparaisons sur 180
  conformes, 2 écarts expliqués (une parcelle divisée récemment, présente au cadastre Etalab mais pas encore dans
  le PCI de l'IGN), 0 écart inexpliqué.
- **Non importé** (priorité des données P1 à fixer) : autres risques (retrait-gonflement des argiles, remontée de
  nappe, cavités, sismicité), OAP, réseaux, accès. Les servitudes et prescriptions sont affichées dans la fiche mais
  n'entrent pas dans la note.

## 4. Hébergement

- **Aujourd'hui** : le poste de développement (Windows, PostgreSQL local) et la pile Docker Compose
  (`https://localhost`, `infra/`), démarrée sur ce poste. Rien n'est en ligne.
- **Dimensionnement mesuré** : base 2,97 Go (54 communes) ; sauvegarde compressée 406 Mo ; import complet 23 min,
  mise à jour hebdomadaire 6 min ; p95 de 1,6 à 2,1 s à 5 utilisateurs selon la charge du poste (deux mesures du
  12/12/2026 sur i7-10700F, 32 Go, SSD, poste de travail partagé)
  (`docs/rapports/performance.md`). Un serveur de 4 cœurs, 8 Go de mémoire et 20 Go de disque, plus les
  sauvegardes sur un autre disque, est une base de discussion — non mesurée sur une telle machine.
- **À décider** : où tourne l'outil (poste du client, serveur interne, hébergeur) ; **l'usage « Autour de moi » sur
  le terrain exige que le téléphone joigne l'application** : un poste local ne suffit pas, il faut une adresse
  joignable en HTTPS (la pile Docker la prévoit) ; qui fait les sauvegardes et la mise à jour ; support et coût.
- **Cache** : aucune donnée n'est appelée en ligne pendant la recherche (croisements précalculés) ; seuls les fonds
  de carte et la recherche d'adresse (Géoplateforme de l'IGN) sont appelés depuis le navigateur.

## 5. Licences du fond de carte et des données

- **Fonds de carte** : Plan IGN (`GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2`) et photographies aériennes
  (`ORTHOIMAGERY.ORTHOPHOTOS`) par le service WMTS de la Géoplateforme de l'IGN, sans clé ; attribution affichée
  « © IGN – Géoplateforme, Licence Ouverte 2.0 ». **À valider** : conditions d'usage du service (volume, disponibilité,
  absence d'engagement de service) pour un usage professionnel régulier, sur geoservices.ign.fr, avant la mise en
  service.
- **Recherche d'adresse** (« Autour de moi ») : service de géocodage de la Géoplateforme ; l'adresse saisie part
  vers l'IGN.
- **Données** : cadastre Etalab (DGFiP), Géoportail de l'urbanisme, Géorisques, BD TOPO (IGN) : Licence Ouverte
  2.0 ; DVF : Licence Ouverte 2.0 **et** conditions de réutilisation DVF (pas de réidentification des personnes ;
  aucune donnée nominative n'est chargée).
- **Logiciels** : MapLibre GL (BSD-3), Next.js et React (MIT), FastAPI (MIT), PostgreSQL et PostGIS (licences
  PostgreSQL et GPL v2 pour PostGIS, utilisé comme serveur, non redistribué modifié).

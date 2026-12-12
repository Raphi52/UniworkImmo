# Uniwork Immo — guide utilisateur (une page)

Uniwork Immo **classe les parcelles** des 54 communes du SCoT de l'agglomération tourangelle par une **note de 0 à
100**, expliquée ligne par ligne (source et date de chaque ligne). Il **présélectionne** : une zone U ou AU ne prouve
pas la constructibilité ; le règlement, les OAP, les servitudes, l'accès, les réseaux et les autorisations se
vérifient ensuite avec les professionnels compétents. Le cadastre ne vaut pas bornage ; DVF décrit des ventes
passées, pas des annonces.

**Ouvrir** : http://127.0.0.1:3000 (installation sur le poste) ou https://localhost (pile Docker), puis **Se connecter** avec votre
identifiant. La session dure 12 heures.

## Chercher

1. **Communes** : cochez une ou plusieurs communes (Tours au départ) ; **aucune cochée = les 54**.
2. Pastilles de filtres, chacune avec **Appliquer** : **Surface** (contenance cadastrale, bornes incluses : 500 et
   5 000 m² sont dedans) · **Zonage** (U, AU, A, N ou sous-zones du PLU ; « intersection » = touche la zone,
   « couverture minimale » = part de la parcelle en zone) · **Bâti** (sans / avec bâtiment identifié) · **Risques**
   (hors zone inondable, ou zone exigée) · **Ventes** (DVF) · **Suivi** (vos statuts).
3. **Strict / Exploration** : une donnée **INCONNUE** n'est jamais lue comme « pas de contrainte ». En **strict**,
   une parcelle dont un critère filtré est INCONNU est écartée ; en **exploration**, elle est gardée et signalée
   « … INCONNU » sur sa ligne. L'en-tête de la liste dit quelles communes ont des données INCONNUES.
4. **Poids** : réglez l'importance de chaque critère (surface utile, absence de bâti, risques, forme, marché ; total
   100) et la pénalité d'un critère INCONNU ; la liste, la carte et la fiche suivent immédiatement.
   **Effacer** retire les filtres (les communes restent).

La **liste** est classée par note, puis par surface en zone U ou AU, puis par identifiant. La **carte** colore
chaque parcelle selon sa note : échelle **relative au résultat** (les classes départagent les parcelles affichées)
ou **absolue** (0-100). Sous le zoom 14, un point par parcelle ; au-delà, les contours. Fond **Plan IGN** ou
**Photos aériennes**. Sur téléphone, **Liste / Carte** bascule entre les deux.

## Lire une fiche

Cliquez une ligne ou une parcelle de la carte. La fiche donne : un **verdict en trois lignes** (note et surfaces,
contraintes, **À vérifier**), les surfaces cadastrale et géométrique, les zones du PLU et leur part (avec le
règlement), les risques, servitudes, prescriptions, le bâti, les **ventes DVF**, et le **Détail de la note** :
chaque critère, son état (présent, absent, **INCONNU**), ses points, sa **source** et sa **date**.
**PDF** produit la fiche imprimable (carte de situation, détail, sources).

## Suivre, enregistrer, exporter

- **Mon suivi** dans la fiche : **À voir**, **Visitée**, **Écartée**, et une note libre visible de vous seul ; le
  statut apparaît sur la ligne et sur la carte.
- **Recherches** : enregistrez les filtres et poids affichés ; à la réouverture, les parcelles **nouvelles depuis
  votre dernière visite** sont signalées.
- **Exporter** : **CSV** ou **Excel (XLSX)** du résultat entier ou des lignes cochées (50 000 lignes au plus), avec
  la version des données.

## Sur le terrain : Autour de moi

**Autour de moi** (téléphone) : **Utiliser ma position** ou saisissez une **Adresse** ; les parcelles proches sont
triées par distance puis par note, dans le **Rayon** choisi ; la fiche indique la distance.

## Fraîcheur des données

**Couverture** : pour chaque commune, l'état de chaque source (à jour, version précédente servie, **INCONNU**) avec
sa date ou son millésime. Les données sont mises à jour chaque semaine par l'import planifié ; en cas de panne
d'une source, la version précédente reste servie et la couverture le dit.
Sources : cadastre Etalab (DGFiP), Géoportail de l'urbanisme, Géorisques, IGN BD TOPO, DVF (DGFiP) — Licence
Ouverte 2.0 ; fonds de carte IGN.

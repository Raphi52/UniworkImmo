# Captures de l'interface (lot 3) — 11/12/2026

Écran d'ordinateur 1600 × 960, base locale réelle (54 communes, Tours importée), produites par
`npx playwright test --project=captures` (depuis `frontend\`). Chaque image a été relue ; ce qu'elle montre :

| Fichier | Ce que montre la capture |
|---|---|
| `01-connexion.png` | Carte de connexion centrée : identifiant, mot de passe, « Se connecter ». |
| `02-connexion-erreur.png` | Même écran après un refus : « Identifiant ou mot de passe incorrect. » encadré au-dessus des champs. |
| `03-tours-vue-ensemble-points.png` | Scénario de référence sur Tours : **436 parcelles** classées par note ; au zoom 12, un point par parcelle retenue, coloré par la note ; légende ; date de publication des données. |
| `04-tours-carte-par-note-et-liste.png` | Zoom ≈ 15,5 : contours du cadastre, parcelles retenues colorées par la note (Plan IGN en gris), parcelle n° 1 (AR 703) cernée de noir et sélectionnée dans la liste. |
| `04b-tours-fond-photos-aeriennes.png` | Même vue sur les photos aériennes IGN (désaturées). |
| `05-fiche-verdict-et-detail-note.png` | Fiche AR 703 : note 100,0, verdict en trois lignes (intérêt, contraintes, à vérifier), surfaces, bâti, zone inondable ; « Détail de la note » ouvert, chaque ligne avec points, source et date. La carte rétrécit à côté de la fiche, l'attribution IGN reste lisible. |
| `06-fiche-zonage-reglement-ventes.png` | Même fiche, « Zonage et règlement » ouvert : zone UP 100 %, lien vers le règlement, validé le 20/01/2020, PLU de Tours du 12/05/2026. |
| `07-filtre-zonage.png` | Pastille « Zonage » ouverte : familles U et AU cochées, mode couverture minimale, part minimale 100 % (tolérance 0,5 point). |
| `08-poids-reglage-immediat.png` | Poids réglés (forme 40, les autres répartis, somme 100) : ordre de la liste et couleurs des points changés, « poids personnalise-… » en pied de liste. |
| `09-export.png` | Menu « Exporter » : tout le résultat (436) ou la sélection (2 lignes cochées), en CSV ou XLSX. |
| `10-aucun-resultat.png` | Surface ≥ 2 000 000 m² : « 0 parcelle », « Aucune parcelle ne correspond », bouton « Effacer les filtres », export désactivé. |
| `11-strict-donnee-inconnue-aucun-resultat.png` | Commune au RNU (La Chapelle-aux-Naux) en mode strict avec un filtre de zonage : 0 résultat, expliqué par les données INCONNUES, bouton « Passer en exploration ». |
| `12-exploration-donnee-inconnue-fiche.png` | Même commune en exploration : 1 441 parcelles gardées, chacune marquée « zonage INCONNU » ; fiche « En zone U ou AU : INCONNU » ; carte colorée sur quatre classes de note. |
| `13-chargement.png` | Premier chargement (réponses retenues 5 s) : lignes fantômes, « Recherche en cours… », « Chargement des parcelles… » sur la carte. |
| `14-erreur-api.png` | API coupée : « Recherche impossible — API injoignable », bouton « Réessayer », pas d'ancien total affiché. |
| `15-couverture.png` | Couverture par commune : 54 référencées, 52 complètes, 10 avec un critère INCONNU ; date de publication de chaque couche. |
| `16-couverture-inconnu.png` | Filtre « Avec INCONNU » : les 10 communes (8 sans carte d'inondation, 2 au RNU avec zonage et prescriptions INCONNUS). |

# Captures du travail au quotidien (lot 5) — 11/12/2026

Base locale réelle (54 communes, Tours importée), compte de test `recette-e2e` remis à zéro au début de
chaque test (aucun suivi, aucune recherche enregistrée). Produites par les tests eux-mêmes, depuis `frontend\` :

- ordinateur 1600 × 960 : `npx playwright test --project=quotidien` (captures 17 à 22) ;
- téléphone 390 × 844, tactile, densité 2 : `npx playwright test --project=mobile` (captures 23 à 29).

Chaque image a été relue ; ce qu'elle montre :

| Fichier | Ce que montre la capture |
|---|---|
| `17-suivi-parcelle-visitee-fiche-liste-carte.png` | Scénario de référence sur Tours (436 parcelles). AR 703 marquée **Visitée** : dans la liste, « ✓ Visitée · Visitée le 11/12 : terrain en friche derrièr… » ; BS 363 « À voir · Voir l'accès depuis la rue », BS 321 « Écartée · Trop enclavée ». Sur la carte, signe ✓ sur AR 703 ; la légende liste les trois statuts. Fiche : bouton **PDF**, bloc « Mon suivi » (Visitée enfoncé, note libre affichée). |
| `18-filtre-suivi-visitees.png` | Pastille « Suivi visitée » : **1 parcelle**, seule AR 703 reste colorée et signée sur la carte ; la légende du suivi ne garde que « Visitée ». |
| `19-recherches-enregistrees-badge-nouveau.png` | Bouton **Recherches 3** (badge) ; menu ouvert : « Tours — mes parcelles à voir » avec la pastille **3 nouvelles** (3 parcelles, dernière visite le 11/12/2026 22:54), « Tours — scénario de référence » sans nouveauté (436 parcelles) ; champ pour enregistrer la recherche affichée ; « Rien n'est envoyé par mail ». Sur la carte, les 3 parcelles passées « à voir » depuis la visite. |
| `20-recherche-ouverte-parcelles-nouvelles.png` | Recherche ouverte : bandeau « « Tours — mes parcelles à voir » : 3 nouvelles parcelles depuis votre visite du 11/12/2026 22:50, signalées « nouveau » », 3 lignes marquées **NOUVEAU** ; filtres et poids rétablis (« Suivi à voir », « Poids personnalisés ») ; le badge a disparu (compteur remis à zéro). |
| `21-fiche-37261000AR0703.pdf` | Le PDF téléchargé par le bouton « PDF » de la fiche (3 pages, à ouvrir). |
| `22-fiche-pdf-ouverte.png` | Ce PDF ouvert dans la visionneuse de Chromium : « Fiche parcelle 37261000AR0703 », page 1/3 — note 100,0, ligne « Suivi : Visitée (le 11/12/2026 …) — … », verdict en trois lignes, carte de situation (parcelle dans la couleur de sa note, parcelles voisines, bâti, limites et libellés des zones UP/UCc/UA/UJ, échelle 50 m, nord, encart de la commune), faits clés, début du détail de la note avec sources et dates. |
| `23-mobile-liste.png` | Téléphone 390 px : en-tête sur trois rangées (marque ; « Autour de moi · Couverture · compte » ; pastilles qui défilent), bascule « Liste · 436 / Carte », liste lisible, pagination. Rien ne déborde. |
| `24-mobile-carte.png` | Même écran, vue Carte : points du résultat colorés par note ; légende repliée au-dessus de l'attribution IGN ; fonds Plan IGN / Photos aériennes. |
| `25-mobile-fiche-suivi.png` | Fiche plein écran sur téléphone : PDF et fermeture en haut, verdict, « Mon suivi » avec trois gros boutons (À voir enfoncé), note libre, « Enregistré le … », faits clés. |
| `26-mobile-autour-de-moi.png` | « Autour de moi » par la position du navigateur (précision 12 m, posée sur AR 703) : rayon 500 m, « Masquer les écartées », 1 095 parcelles dans le rayon (les 50 plus proches) ; carte compacte centrée sur la position au zoom des contours ; liste AR 703 « vous y êtes » (✓ Visitée), AR 702 « à 24 m », AR 450 « à 28 m ». |
| `27-mobile-autour-fiche.png` | Fiche ouverte depuis « autour de moi » : « à 24 m de votre position », statut **Écartée** posé du pouce. |
| `28-mobile-autour-adresse-suggestions.png` | Position refusée : saisie « 8 rue Nationale Tours », suggestions réelles de l'API Adresse (Géoplateforme IGN, sans clé). |
| `29-mobile-autour-adresse.png` | Adresse choisie « 8 Rue Nationale 37000 Tours » : 1 434 parcelles à moins de 500 m, carte centrée sur le point de l'adresse ; liste DY 315 (0 m, 52,1) puis DY 324 (0 m, 37,0) puis DY 225 (2 m, 52,5) : la distance prime, la note départage. |

Le badge de la capture 19 vient d'un changement de **suivi** (trois parcelles passées « à voir » après la
visite), mécanisme réel mais pas le seul : les causes « données » (changement de zonage, nouvelle vente DVF,
nouvelle publication) sont prouvées par les tests de l'API sur le territoire synthétique
(`backend/tests/api/test_suivi_recherches.py`), sans modifier la base réelle.

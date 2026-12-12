# Uniwork Immo — interface (lot 3)

Next.js 16 (App Router, TypeScript) + MapLibre GL 5. Écrans : connexion, carte et liste classée
synchronisées, filtres en pastilles, poids de la note, fiche parcelle, couverture des données, export.

## Lancer sur le poste

Prérequis : `.\scripts\env.ps1 start` (PostgreSQL et `.env`), puis l'API du lot 2 :

```powershell
node frontend\e2e\serveur-api.mjs          # API sur http://127.0.0.1:8000
cd frontend
npm install
npm run build ; npm run start               # interface sur http://127.0.0.1:3000
```

`npm run dev` sert la même interface en développement. L'interface appelle l'API sous `/api` (relais
de Next, même origine : le cookie de session httpOnly suit) ; `UNIWORK_API_URL` change l'adresse de l'API
vue du serveur Next (défaut `http://127.0.0.1:8000`). Un compte se crée avec
`python -m app creer-compte <identifiant>` (voir `backend/app/__main__.py`).

`npm run build` et `npm run start` passent par `scripts/next-prod.mjs`, qui impose `NODE_ENV=production` :
un `NODE_ENV=development` hérité du terminal fait échouer la compilation de production.

## Fond de carte

Plan IGN v2 (affiché en niveaux de gris : la seule couleur de la carte est celle de la note) ou
orthophotos, servis par le WMTS public de la Géoplateforme IGN (`data.geopf.fr`), sans clé, données IGN
sous Licence Ouverte Etalab 2.0, attribution affichée en bas de carte.

## Carte et note

- Zoom ≥ 14 : tuiles vectorielles de l'API (`/map/tiles`, couche `parcelles`) ; seules les parcelles du
  résultat filtré sont colorées, selon la note des **poids actifs** (5 classes, `src/lib/notes.ts`).
- Zoom < 14 : un point par parcelle retenue (l'API ne sert pas de tuile en dessous).
- Couleurs et rangs viennent de `POST /parcelles/points` (mêmes filtres et tri que la recherche,
  sans pagination) ; un clic sur la carte ramène la liste à la page de la parcelle.

## Vérifier

```powershell
npm run typecheck
npm run lint
npx playwright test --project=parcours      # parcours métier sur la base locale
npx playwright test --project=captures      # captures d'écran dans docs\captures\
npx playwright test --project=quotidien     # suivi, recherches enregistrées, fiche PDF (captures 17 à 22)
npx playwright test --project=mobile        # téléphone 390 × 844, « autour de moi » (captures 23 à 29)
npx playwright test --project=themes        # thèmes Blanc, Noir, Bleu, Vert, Violet (captures dans test-results)
```

**Thèmes** : menu du compte (nom de l'utilisateur, en haut à droite) → Thème : Blanc (par défaut), Noir, Bleu,
Vert ou Violet. Le choix vaut tout de suite, sur toutes les pages, et reste gardé dans ce navigateur. La carte et
l'échelle de couleur de la note ne changent pas d'un thème à l'autre.

Playwright lance l'API et l'interface compilée s'ils ne tournent pas déjà, et crée une fois le compte
`recette-e2e` (mot de passe aléatoire dans `.local\e2e-compte.json`, ignoré par git).

## Travail au quotidien (lot 5)

- **Suivi** : dans la fiche, statut À voir / Visitée / Écartée (enregistré d'un clic) et note libre, propres à
  chaque compte ; repris dans la liste, signé sur la carte (cible, coche, croix grise) et filtrable par la
  pastille « Suivi » (dont « Non suivie »).
- **Recherches enregistrées** : bouton « Recherches » de la liste — nom, filtres et poids. Le badge compte les
  parcelles apparues depuis la dernière visite (nouvel import, changement de zonage, nouvelle vente, suivi
  changé) ; ouvrir la recherche les marque « nouveau » et remet le compteur à zéro. Rien n'est envoyé ailleurs.
- **Autour de moi** (`/autour`, bouton sur la carte en ordinateur, lien de l'en-tête sur téléphone) : position
  du navigateur, sinon une adresse (API Adresse de la Géoplateforme IGN, sans clé, appelée par le navigateur) ;
  parcelles triées par distance au bord puis note ; la géolocalisation exige une page sécurisée (`https` ou
  `127.0.0.1`), sinon le navigateur la refuse et l'adresse prend le relais.
- **Fiche PDF** : bouton « PDF » de la fiche (`GET /parcelles/{id}/pdf`, poids actifs compris).
- **Téléphone** : sous 760 px, un panneau à la fois (bascule Liste / Carte), fiche plein écran, légende repliée.

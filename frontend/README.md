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
```

Playwright lance l'API et l'interface compilée s'ils ne tournent pas déjà, et crée une fois le compte
`recette-e2e` (mot de passe aléatoire dans `.local\e2e-compte.json`, ignoré par git).

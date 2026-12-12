# Uniwork Immo

Outil **local** de prospection foncière pour un marchand de biens, sur les 54 communes du SCoT de
l'agglomération tourangelle (Indre-et-Loire). Il importe les données publiques (cadastre, PLU du Géoportail
de l'urbanisme, risques Géorisques, bâti, ventes DVF), les croise une fois pour toutes dans PostgreSQL/PostGIS,
puis **classe chaque parcelle par une note de 0 à 100 expliquée ligne par ligne** : chaque ligne de la note
donne son critère, son état, ses points, sa source et sa date. Les poids sont réglables depuis l'interface.

- Chaque critère vaut `présent`, `absent` ou **`INCONNU`** : une donnée manquante n'est jamais lue comme une
  absence de contrainte. Une source indisponible est marquée INCONNUE dans la couverture, et l'import continue.
- Une recherche ne fait que lire et trier des croisements déjà calculés : aucune API externe n'est appelée
  pendant l'usage.
- Aucune donnée nominative de propriétaire, aucune API payante, aucune clé. Tout reste sur le poste.
- Une zone U ou AU ne prouve pas la constructibilité : l'outil présélectionne, il ne conclut pas.

Cahier des charges : `docs/Uniwork_Immo_Dossier_Transmission_v1.0.pdf`.

| Dossier | Contenu |
|---|---|
| `backend/` | Python 3.12 : ingestion (`python -m ingestion`), note (`scoring`), API FastAPI (`app`), migrations Alembic, tests |
| `frontend/` | Interface Next.js + MapLibre GL : carte, filtres, liste classée, fiche parcelle, couverture, export |
| `config/territoire/` | Les 54 communes (construites depuis l'API Découpage administratif) |
| `infra/` | Docker Compose : PostGIS, API, import planifié, interface, HTTPS (Caddy) ; `infra/tests/` : test des scripts de sauvegarde |
| `scripts/` | `env.ps1` (environnement local), `planifier-import.ps1`, `sauvegarder.ps1`, `restaurer.ps1` |
| `docs/rapports/` | Mesures : volumes, API, montée en charge, restauration |

Deux façons de l'installer, indépendantes : **sans Docker** (sections 1 à 3, le poste de développement) ou
**avec Docker Compose** (section 4). Elles ont chacune leur base.

---

## 1. Installation sans Docker (Windows, sans droits administrateur)

Prérequis : Windows 10/11 64 bits, PowerShell, `git`, accès à internet (conda-forge, cadastre.data.gouv.fr…),
environ 10 Go libres. **Node.js 20** seulement pour l'interface. Ni Python, ni PostgreSQL, ni GDAL à installer :
`scripts\env.ps1` les télécharge dans `.local\` (ignoré par git).

Toutes les commandes se tapent dans **une fenêtre PowerShell ouverte à la racine du dépôt**.

```powershell
# 0. Autoriser les scripts du dépôt pour cet utilisateur (une fois ; sinon « l'exécution de scripts est désactivée »)
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

# 1. Environnement : micromamba + Python 3.12/GDAL/geopandas (conda-forge) dans .local\env,
#    PostgreSQL 16 + PostGIS 3.7 (archives officielles) dans .local\pgsql. Plusieurs minutes, une fois.
.\scripts\env.ps1 install

# 2. Base : crée le cluster .local\pg (127.0.0.1:55432, mots de passe aléatoires dans .local\pgpass.conf),
#    les bases uniwork et uniwork_test, PostGIS, et le fichier .env ; démarre le serveur.
#    Configure aussi CETTE fenêtre : « python » est désormais celui de .local\env.
.\scripts\env.ps1 start

# 3. Migrations (schéma de la base)
python -m alembic -c backend\alembic.ini upgrade head

# 4. Premier compte (administrateur) : mot de passe demandé deux fois, 12 caractères au moins
python -m app creer-compte marchand

# 5. Premier import : Tours seule (≈ 5 min), ou les 54 communes (≈ 23 min)
python -m ingestion run --communes 37261
python -m ingestion run --tout --paralleles 4
python -m ingestion couverture            # couches disponibles / INCONNUES par commune

# 6. API : http://127.0.0.1:8000 (documentation : http://127.0.0.1:8000/docs). Laisser la fenêtre ouverte.
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --timeout-keep-alive 130
```

Interface, dans **une deuxième fenêtre** PowerShell (l'API doit tourner) :

```powershell
cd frontend
npm ci              # une fois, puis après chaque mise à jour de package-lock.json
npm run build
npm run start       # http://127.0.0.1:3000 ; /api est relayé vers l'API (127.0.0.1:8000)
```

Ouvrir http://127.0.0.1:3000 et se connecter avec le compte de l'étape 4.

### Chaque jour ensuite

Une fenêtre PowerShell neuve ne connaît pas l'environnement : `.\scripts\env.ps1 start` démarre la base
(ou constate qu'elle tourne) **et** configure la fenêtre ; puis relancer l'API (étape 6) et l'interface.

```powershell
.\scripts\env.ps1 start
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --timeout-keep-alive 130
```

`.\scripts\env.ps1 status` donne l'état ; `.\scripts\env.ps1 stop` arrête la base ;
`.\scripts\env.ps1 psql` ouvre une console SQL sur la base `uniwork`.

### Rôles de la base (installation sans Docker)

Un seul rôle, `uniwork`, propriétaire de la base, sert l'import et l'API : il n'a **aucun droit
d'administration** (ni superutilisateur, ni création de base ou de rôle). Le superutilisateur `postgres` ne sert
qu'à `env.ps1 init` et à `restaurer.ps1`. La séparation plus stricte (un rôle API en lecture seule hors comptes)
est celle de la pile Docker (section 4).

---

## 2. Mise à jour des données

```powershell
.\scripts\env.ps1 start
python -m ingestion refresh --paralleles 4     # incrémental, ≈ 6 min pour 54 communes
python -m ingestion couverture
```

`refresh` ne retélécharge pas une source qui annonce le millésime déjà publié (cadastre, DVF), ne republie pas
une couche inchangée (même empreinte), et publie chaque commune dans sa propre transaction : **en cas d'échec,
la version précédente reste servie**. Codes de sortie : `0` publié ou inchangé, `1` une commune non publiée
(voir `python -m ingestion rapport --palier --job <n>` et `GET /admin/imports`), `3` un autre import tourne déjà.

Import hebdomadaire automatique (tâche planifiée Windows de l'utilisateur, sans droits administrateur ; la
session doit être ouverte, une exécution manquée est rattrapée au démarrage suivant) :

```powershell
.\scripts\planifier-import.ps1 apercu                       # montre la tâche sans l'enregistrer
.\scripts\planifier-import.ps1 creer -Jour Sunday -Heure 03:00
.\scripts\planifier-import.ps1 etat
```

Journaux : `.local\logs\refresh-*.log`. État vu de l'API : `GET /health` (fraîcheur, dernier import) et
`GET /admin/imports` (administrateurs).

---

## 3. Sauvegarde et restauration

```powershell
.\scripts\sauvegarder.ps1                                    # .local\sauvegardes, 7 gardées
.\scripts\sauvegarder.ps1 -Dossier D:\Sauvegardes\uniwork -Garder 14   # garde les 14 plus récentes
.\scripts\restaurer.ps1 -Rapport docs\rapports\restauration.md           # contrôle, puis base restaurée supprimée
```

- `sauvegarder.ps1` écrit `uniwork-AAAAMMJJ-HHMMSS.dump` (`pg_dump` format custom) et son manifeste `.json` :
  SHA-256, tailles, versions, et le nombre exact de lignes de chaque table **au même instant que le dump**
  (instantané partagé `pg_export_snapshot`). Il relit le dump (`pg_restore --list`) puis ne garde que les
  `-Garder <n>` plus récentes ; une sauvegarde en échec ne supprime rien. Rôle utilisé : `uniwork`.
  Garder les sauvegardes sur un autre disque que la base (`-Dossier D:\...`).
- `restaurer.ps1` vérifie l'empreinte, restaure dans une base **séparée et vide** (`uniwork_restauration` par
  défaut ; jamais écrasée sans `-Remplacer` ; la base sauvegardée est refusée comme cible), lance `ANALYZE`,
  recompte chaque table et la compare au manifeste, puis **supprime la base restaurée** : elle occupe autant
  de disque que la source (1,9 Go sur les 54 communes), et elle est supprimée aussi en cas d'échec.
  `-Garder` (sans nombre, ici) la conserve. Code `0` si tout est identique, `1` sinon. La base source n'est
  jamais touchée.
- Journal : la sortie d'erreur des outils (progression de `docker compose cp`, `NOTICE` de `psql`) est
  réaffichée sans jamais être fatale ; seul le code de sortie de chaque outil juge. Les deux scripts se
  journalisent donc tels quels, en tâche planifiée comme dans PowerShell ; pour un journal complet, `*>&1`
  (`2>&1` seul ne recopie pas les lignes `[sauvegarde]`, écrites par `Write-Host`) :
  `.\scripts\sauvegarder.ps1 *>&1 | Tee-Object -Append D:\Sauvegardes\uniwork\journal.log`.
- Preuve exécutée : `docs/rapports/restauration.md` (réécrit à chaque rejeu). Test des deux scripts sous
  capture, en local et `-Docker` (les cas Docker sont sautés si la pile est arrêtée), ≈ 5 min :
  `python -m pytest infra\tests -v`.
- Durées mesurées sur les 54 communes (base de 2,7 Go) : sauvegarde 3,5 à 4,5 min (dump de 406 Mo),
  restauration 10 à 17 min (`pg_restore --jobs 4` : 577 s et 1 026 s selon la charge du poste, surtout la
  reconstruction des index). Une migration lancée pendant une sauvegarde attend la fin du dump.

Sauvegarde quotidienne automatique (facultatif, exemple à 02:00 ; la base doit tourner) :

```powershell
$a = New-ScheduledTaskAction -Execute powershell.exe -WorkingDirectory (Get-Location) `
  -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$PWD\scripts\sauvegarder.ps1`" -Dossier D:\Sauvegardes\uniwork"
Register-ScheduledTask -TaskName 'Uniwork Immo - sauvegarde' -Action $a -Trigger (New-ScheduledTaskTrigger -Daily -At 02:00)
```

**Remettre une sauvegarde en service** : la restaurer en la gardant (`-Garder`), vérifier le code `0`, arrêter
l'API et l'import, puis permuter les noms, en gardant l'ancienne base :

```powershell
.\scripts\env.ps1 start
.\scripts\restaurer.ps1 -Garder          # code 0 exigé ; uniwork_restauration reste
& .\.local\pgsql\bin\psql.exe -h 127.0.0.1 -p 55432 -U postgres -d postgres `
  -c "ALTER DATABASE uniwork RENAME TO uniwork_avant_restauration" `
  -c "ALTER DATABASE uniwork_restauration RENAME TO uniwork"
```

Pile Docker : mêmes scripts avec `-Docker` (les outils tournent dans le conteneur `db`, aucun outil PostgreSQL
n'est nécessaire sur le poste ; sauvegardes dans `.local\sauvegardes-docker`) :

```powershell
.\scripts\sauvegarder.ps1 -Docker
.\scripts\restaurer.ps1 -Docker
```

---

## 4. Installation avec Docker Compose

La pile `infra/docker-compose.yml` contient six services :

| Service | Image | Rôle |
|---|---|---|
| `db` | `postgis/postgis:16-3.5` + `infra/postgres/20-uniwork.sh` | PostgreSQL/PostGIS, volume `pgdata` ; port `127.0.0.1:55433` |
| `migrations` | `infra/backend.Dockerfile` | migrations Alembic + droits du rôle API, puis s'arrête |
| `api` | idem | FastAPI, rôle **`uniwork_api`** à droits minimaux |
| `worker` | idem | import hebdomadaire (`python -m ingestion refresh`), rôle propriétaire `uniwork` |
| `frontend` | `infra/frontend.Dockerfile` | interface Next.js |
| `caddy` | `caddy:2-alpine` + `infra/Caddyfile` | HTTPS sur `https://localhost` ; `/api/*` → API, le reste → interface |

Prérequis : **Docker Desktop** (installation système, à faire par l'utilisateur ; au moins 2 Go de mémoire pour
la machine virtuelle Docker avec une commune, 4 à 6 Go conseillés pour les 54). Si `docker` est introuvable
après l'installation, ajouter ses binaires au `PATH` de la fenêtre :
`$env:PATH = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin;$env:PATH"`.

```powershell
cd infra
.\generer-env.ps1                  # infra\.env : mots de passe aléatoires (ignoré par git), une fois
docker compose up -d --build       # construit les images (≈ 6 min la première fois) et démarre tout
docker compose ps                  # db et api « healthy », migrations « Exited (0) »

# Premier import (Tours ≈ 5 min ; --tout --paralleles 2 pour les 54 communes)
docker compose run --rm worker python -m ingestion run --communes 37261

# Premier compte (mot de passe demandé deux fois)
docker compose exec api python -m app creer-compte marchand
```

Puis ouvrir **https://localhost** (et `https://localhost/api/docs` pour l'API).

**Certificat** : avec `UNIWORK_DOMAINE=localhost` et `UNIWORK_TLS=internal` (défaut), Caddy signe le site avec
sa propre autorité locale ; rien ne sort du poste. Le navigateur affiche un avertissement tant que cette racine
n'est pas approuvée. Pour l'approuver (choix de l'utilisateur, pour son seul compte Windows) :

```powershell
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ..\.local\caddy-root.crt
Import-Certificate -FilePath ..\.local\caddy-root.crt -CertStoreLocation Cert:\CurrentUser\Root
```

Variables (`infra\.env`, modèle sans secret `infra\.env.example`) : `UNIWORK_ECOUTE=127.0.0.1` garde l'outil sur
ce poste (`0.0.0.0` l'ouvre au réseau local) ; `UNIWORK_PORT_HTTPS`, `UNIWORK_PORT_HTTP` si 443/80 sont pris ;
`UNIWORK_IMPORT_JOUR`/`UNIWORK_IMPORT_HEURE` pour l'import (défaut dimanche 03:00, fuseau `TZ`) ;
`UNIWORK_PG_*` pour la mémoire de PostgreSQL.

**Droits minimaux** : `uniwork` (propriétaire : migrations, import) et `uniwork_api` n'ont aucun attribut
d'administration. `uniwork_api` lit les données publiées et n'écrit que dans le schéma `app` (comptes, sessions) ;
il ne peut ni créer de table (même temporaire), ni modifier les données, ni lire le schéma de transit `staging`.
Le superutilisateur `postgres` reste dans le conteneur `db`. Les droits sont posés par
`infra/worker/preparer_base.py` à chaque démarrage (et hérités par les tables des futures migrations).

Exploitation courante :

```powershell
docker compose logs -f worker                         # prochain créneau, codes des imports
docker compose run --rm worker python -m ingestion refresh --paralleles 2   # rafraîchir maintenant
docker compose up -d --build                          # après une mise à jour du code
docker compose stop ; docker compose start            # arrêt / reprise (données gardées dans les volumes)
```

`docker compose down -v` **supprime les volumes, donc la base** : à réserver à une remise à zéro, après une
sauvegarde.

### Ce qui a été exécuté ici (11/12/2026)

Poste : Windows 11, Docker Desktop 4.102 (moteur 29.10.1, Compose v5.8.1, moteur de virtualisation
`docker-vmm`, **machine virtuelle de 1,9 Go**). Pile lancée en vrai sur **Tours (37261)** :

| Commande (depuis `infra\`) | Résultat |
|---|---|
| `python -c "yaml.safe_load(...)"` et `docker compose config -q` | YAML lu sans erreur, 6 services ; code 0 |
| `docker compose build` | backend 76 s, interface 4 min 11 s ; code 0 |
| `docker compose up -d` | 6 services démarrés, `api` healthy, `migrations` Exited (0) ; code 0 |
| `docker compose run --rm worker python -m ingestion run --communes 37261` | **import réussi en 265 s**, 30 668 parcelles notées ; code 0 |
| `docker compose exec api python -m app creer-compte recette --mot-de-passe-stdin` | compte créé par le rôle `uniwork_api` ; code 0 |
| `curl https://localhost/api/health` (racine Caddy) | 200, `statut: ok`, migration 0002, dernier import réussi |
| connexion, `POST /api/parcelles/search` (Tours), sans session | 200 (cookie `Secure; HttpOnly`), 200 (30 668 parcelles triées), 401 |
| même recherche (page de 50), appels successifs | 24 s au premier appel après l'import (caches froids, restauration locale en parallèle), puis 1,5 s, 0,5 s, 0,34 s |
| `GET /api/map/tiles/15/16447/11472` et `16/32894/22945` | 200, tuiles vectorielles de 57 Ko et 14 Ko (gzip) |
| `https://localhost/`, `/api/docs`, `http://localhost/` | 200 (interface), 200 (Swagger → `/api/openapi.json`), 308 vers HTTPS |
| rôle `uniwork_api` : `CREATE TABLE`, `CREATE TEMP TABLE`, `DELETE FROM commune`, `staging` | tous refusés (`permission denied`) |
| `.\scripts\sauvegarder.ps1 -Docker` puis `restaurer.ps1 -Docker -Remplacer` | 32 tables sur 32 identiques ; codes 0 |
| image reconstruite avec la migration 0003 (lot 5), `docker compose up -d` | `/api/health` ok en 0003 ; les 3 nouvelles tables du schéma `app` lisibles par `uniwork_api`, `DROP` refusé ; aller-retour sauvegarde/restauration : 35 tables sur 35 identiques |
| `python -m pytest infra\worker -q` (planificateur : jours, heures, passage à l'heure d'été) | 16 passed ; code 0 |
| `& .\scripts\sauvegarder.ps1 -Docker 2>&1 \| Tee-Object …` puis `restaurer.ps1 -Docker`, même capture (cas qui échouait en code 1 sur `docker compose cp`) | progression de `docker compose cp` réaffichée ; 35 tables sur 35 identiques ; base `uniwork_restauration` supprimée ; codes 0 |
| `python -m pytest infra\tests -v` (scripts en CRLF : capture processus et PowerShell, `-Garder`, base source refusée ; local et Docker) | 8 passed en 4 min 56 ; code 0 |

Non exécuté ici : les 54 communes dans Docker (machine virtuelle de 2 Go), un certificat public (Let's Encrypt),
l'ouverture au réseau local.

### Installation sans Docker rejouée depuis un terminal neuf (11/12/2026)

Processus `powershell -NoProfile` neuf (avant `env.ps1`, `python` était `C:\Python312\python.exe`), base déjà
installée sur ce poste ; l'API a écouté sur 8010 parce que 8000 était pris par une autre session :

| Commande | Résultat |
|---|---|
| `.\scripts\env.ps1 install` | « installation terminee » (tout était présent) |
| `.\scripts\env.ps1 start` | serveur sur 127.0.0.1:55432, `python` = `.local\env\python.exe`, `PYTHONPATH=…\backend` ; code 0 |
| `python -m alembic -c backend\alembic.ini upgrade head` | migration appliquée jusqu'à la dernière ; code 0 |
| `python -m app creer-compte … --mot-de-passe-stdin` | compte créé ; code 0 |
| `python -m ingestion couverture --communes 37261` | 13 couches listées ; code 0 |
| `python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8010` | `GET /health` 200 (54 communes), connexion 200, recherche Tours 200 (30 668) |

---

## 5. Dépannage

| Symptôme | Cause et remède |
|---|---|
| « l'exécution de scripts est désactivée sur ce système » | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (section 1, étape 0) |
| `python` introuvable, ou n'est pas celui de `.local\env` ; `No module named ingestion` | fenêtre neuve non configurée : `.\scripts\env.ps1 start` (pose `PATH` et `PYTHONPATH=backend`) |
| `UNIWORK_DATABASE_URL absent` | `.env` manquant : `.\scripts\env.ps1 start` le génère |
| `le serveur ne repond pas apres 60 s` | lire `.local\pg-server.log` (port 55432 déjà pris, disque plein…) |
| Import : code `3` « un autre import est déjà en cours » | un seul import à la fois (verrou en base) : attendre la fin de l'autre |
| Import : code `1` | une commune n'a pas pu être publiée, sa version précédente reste servie : `GET /admin/imports`, `python -m ingestion rapport --palier --job <n>` |
| Couverture `INCONNU` pour une couche | source indisponible ou commune sans document (RNU) : la note pénalise l'incertitude, rien n'est inventé ; relancer `refresh` plus tard |
| L'interface affiche des erreurs réseau | l'API ne tourne pas sur 127.0.0.1:8000 (section 1, étape 6) |
| Connexion acceptée mais chaque page suivante répond 401, en `http://` | `UNIWORK_COOKIE_SECURE=1` posé hors HTTPS : le navigateur ne renvoie pas le cookie ; ne le poser que derrière HTTPS (pile Docker) |
| `docker` introuvable | ajouter `%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin` au `PATH` (section 4) |
| `docker compose up` reste bloqué sans créer de conteneur | constaté avec le moteur `docker-vmm` dès qu'un fichier du poste est monté dans un conteneur : la pile n'en monte aucun (Caddyfile et script d'initialisation sont intégrés aux images). Ne pas ajouter de montage `./…:` |
| `docker compose up` : variable absente de `infra/.env` | lancer `.\generer-env.ps1` dans `infra\` |
| Changer les mots de passe de `infra\.env` après coup | inutile et nuisible : ils sont fixés dans le volume `pgdata` à la première initialisation |
| Avertissement de certificat dans le navigateur | approuver la racine Caddy (section 4) ; avec `curl` sous Windows : `--cacert root.crt --ssl-no-revoke` (une autorité locale n'a pas de liste de révocation) |
| Recherches lentes dans Docker | machine virtuelle trop petite : augmenter sa mémoire dans Docker Desktop, puis `UNIWORK_PG_SHARED_BUFFERS` (¼ de la mémoire) |
| Ports 80/443 occupés | `UNIWORK_PORT_HTTP` / `UNIWORK_PORT_HTTPS` dans `infra\.env` ; pour garder des redirections justes, préférer libérer 443 |
| `restaurer.ps1` : « la base … existe deja » | une base gardée par `-Garder` : ajouter `-Remplacer` (supprime puis recrée la base cible, jamais la source) ou choisir `-BaseCible` |
| `restaurer.ps1` : « base cible … = base sauvegardee » | la restauration se fait toujours dans une base séparée : choisir une autre `-BaseCible` |
| `uniwork_restauration` encore présente après un contrôle | gardée par `-Garder`, ou suppression refusée (ligne « avertissement : base … NON supprimee » dans la sortie, connexion ouverte dessus) : `DROP DATABASE uniwork_restauration WITH (FORCE)` en `postgres` |
| Journal d'une sauvegarde sans les lignes `[sauvegarde]` | capture `2>&1` : ces lignes sont écrites par `Write-Host` ; capturer `*>&1` (section 3) |
| `restaurer.ps1` : « SHA-256 … different du manifeste » | dump altéré ou incomplet : prendre une autre sauvegarde |

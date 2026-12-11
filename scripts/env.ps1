<#
.SYNOPSIS
  Environnement local Uniwork Immo, sans droits administrateur.

.DESCRIPTION
  Tout vit dans .local\ (ignore par git) :
    .local\bin\micromamba.exe   gestionnaire de paquets conda-forge (binaire utilisateur)
    .local\env\                 Python 3.12 + GDAL + geopandas + SQLAlchemy... (conda-forge)
    .local\pgsql\               serveur PostgreSQL 16 (archive EnterpriseDB) + PostGIS 3.7 (paquet OSGeo)
    .local\pg\                  cluster PostgreSQL (donnees), port 55432, ecoute 127.0.0.1 seulement
    .local\data\                fichiers bruts telecharges par l'ingestion

  PostGIS n'est pas publie sur conda-forge pour win-64 (micromamba search : aucune entree) :
  le serveur vient donc des archives officielles, sans installateur ni droits admin.

  Actions :
    install   telecharge micromamba, cree .local\env, telecharge et extrait PostgreSQL + PostGIS
    init      cree le cluster .local\pg, les roles, les bases uniwork et uniwork_test, PostGIS, .env
    start     demarre le serveur (et l'initialise s'il n'existe pas)
    stop      arrete le serveur
    status    etat du serveur et de l'environnement
    psql      ouvre psql sur la base uniwork (arguments supplementaires transmis a psql)

  Chaque appel configure aussi la session PowerShell courante (PATH, PYTHONPATH, GDAL_DATA,
  PROJ_DATA, PGPASSFILE) : apres ".\scripts\env.ps1 start", la commande "python" est celle
  de .local\env et "python -m ingestion run --communes 37261" fonctionne depuis le depot.

.EXAMPLE
  .\scripts\env.ps1 install
  .\scripts\env.ps1 start
  python -m ingestion run --communes 37261
  .\scripts\env.ps1 psql -c "select count(*) from parcelle"
#>
param(
  [Parameter(Position = 0)]
  [ValidateSet('install', 'init', 'start', 'stop', 'status', 'psql')]
  [string]$Action = 'status',
  [Parameter(Position = 1, ValueFromRemainingArguments = $true)]
  [string[]]$Reste
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2

$Racine   = Split-Path -Parent $PSScriptRoot
$Local    = Join-Path $Racine '.local'
$Mamba    = Join-Path $Local 'bin\micromamba.exe'
$EnvDir   = Join-Path $Local 'env'
$PgHome   = Join-Path $Local 'pgsql'
$PgBin    = Join-Path $PgHome 'bin'
$PgData   = Join-Path $Local 'pg'
$PgLog    = Join-Path $Local 'pg-server.log'
$PgPass   = Join-Path $Local 'pgpass.conf'
$Dl       = Join-Path $Local 'dl'
$DotEnv   = Join-Path $Racine '.env'
$PgHost   = '127.0.0.1'
$PgPort   = 55432

# Versions figees : changer ici et relancer "install".
$PaquetsConda = @(
  'python=3.12', 'gdal', 'geopandas', 'pyogrio', 'shapely>=2', 'sqlalchemy>=2', 'geoalchemy2',
  'alembic', 'psycopg>=3', 'psycopg-c', 'fastapi', 'uvicorn', 'pytest', 'httpx', 'argon2-cffi', 'openpyxl'
)
$PgZipUrl      = 'https://get.enterprisedb.com/postgresql/postgresql-16.16-1-windows-x64-binaries.zip'
$PostgisZipUrl = 'https://download.osgeo.org/postgis/windows/pg16/postgis-bundle-pg16-3.7.0x64.zip'
$MambaUrl      = 'https://github.com/mamba-org/micromamba-releases/releases/latest/download/micromamba-win-64'

function Write-Etape([string]$Texte) { Write-Host "[env] $Texte" }

function Set-Session {
  # Configure la session courante : variables d'environnement du processus PowerShell.
  $chemins = @($EnvDir, (Join-Path $EnvDir 'Library\bin'), (Join-Path $EnvDir 'Scripts'))
  $actuel = @($env:PATH -split ';' | Where-Object { $_ -and ($chemins -notcontains $_) })
  $env:PATH = (($chemins + $actuel) -join ';')
  $env:PYTHONPATH = (Join-Path $Racine 'backend')
  $env:PYTHONUTF8 = '1'
  $env:GDAL_DATA = (Join-Path $EnvDir 'Library\share\gdal')
  $env:PROJ_DATA = (Join-Path $EnvDir 'Library\share\proj')
  $env:PROJ_LIB = $env:PROJ_DATA
  $env:PGPASSFILE = $PgPass
  $env:PGHOST = $PgHost
  $env:PGPORT = "$PgPort"
}

function Get-Telechargement([string]$Url, [string]$Dossier, [string]$Nom) {
  # Chaque telechargement dans son propre dossier ; on ne retelecharge pas un fichier present.
  New-Item -ItemType Directory -Force -Path $Dossier | Out-Null
  $cible = Join-Path $Dossier $Nom
  if (-not (Test-Path $cible)) {
    Write-Etape "telechargement $Url"
    $tmp = "$cible.part"
    & curl.exe -sSL --fail -o $tmp $Url
    if ($LASTEXITCODE -ne 0) { throw "echec du telechargement $Url (curl code $LASTEXITCODE)" }
    Move-Item -Force $tmp $cible
  }
  return $cible
}

function New-Secret {
  $octets = New-Object byte[] 24
  $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  $rng.GetBytes($octets)
  return (($octets | ForEach-Object { $_.ToString('x2') }) -join '')
}

function Invoke-Install {
  if (-not (Test-Path $Mamba)) {
    New-Item -ItemType Directory -Force -Path (Split-Path $Mamba) | Out-Null
    Write-Etape 'telechargement de micromamba'
    & curl.exe -sSL --fail -o $Mamba $MambaUrl
    if ($LASTEXITCODE -ne 0) { throw 'echec du telechargement de micromamba' }
  }
  if (-not (Test-Path (Join-Path $EnvDir 'python.exe'))) {
    Write-Etape 'creation de .local\env depuis conda-forge (plusieurs minutes)'
    $env:MAMBA_ROOT_PREFIX = (Join-Path $Local 'mamba')
    & $Mamba create -y -p $EnvDir -c conda-forge --override-channels @PaquetsConda
    if ($LASTEXITCODE -ne 0) { throw "micromamba create a echoue (code $LASTEXITCODE)" }
  }
  if (-not (Test-Path (Join-Path $PgBin 'postgres.exe'))) {
    $pgZip = Get-Telechargement $PgZipUrl (Join-Path $Dl 'edb') 'pg16.zip'
    $gisZip = Get-Telechargement $PostgisZipUrl (Join-Path $Dl 'postgis') 'postgis.zip'
    $md5Attendu = ((& curl.exe -sSL --fail "$PostgisZipUrl.md5") -split '\s+')[0].ToLower()
    $md5Lu = (Get-FileHash -Algorithm MD5 $gisZip).Hash.ToLower()
    if ($md5Attendu -ne $md5Lu) { throw "empreinte MD5 PostGIS incorrecte ($md5Lu au lieu de $md5Attendu)" }
    $x = Join-Path $Local '_extraction'
    if (Test-Path $x) { Remove-Item -Recurse -Force $x }
    Write-Etape 'extraction de PostgreSQL'
    Expand-Archive -Path $pgZip -DestinationPath $x
    Move-Item (Join-Path $x 'pgsql') $PgHome
    foreach ($inutile in @('pgAdmin 4', 'StackBuilder', 'doc')) {
      $p = Join-Path $PgHome $inutile
      if (Test-Path $p) { Remove-Item -Recurse -Force $p }
    }
    Write-Etape 'extraction de PostGIS (sans ecraser les DLL de PostgreSQL)'
    Expand-Archive -Path $gisZip -DestinationPath (Join-Path $x 'postgis')
    $src = Get-ChildItem (Join-Path $x 'postgis') -Directory | Select-Object -First 1
    Get-ChildItem -Recurse -File $src.FullName | ForEach-Object {
      $rel = $_.FullName.Substring($src.FullName.Length + 1)
      $dest = Join-Path $PgHome $rel
      if (-not (Test-Path $dest)) {
        New-Item -ItemType Directory -Force -Path (Split-Path $dest) | Out-Null
        Copy-Item $_.FullName $dest
      }
    }
    Remove-Item -Recurse -Force $x
  }
  Write-Etape 'installation terminee'
}

function Test-Serveur {
  if (-not (Test-Path (Join-Path $PgData 'PG_VERSION'))) { return $false }
  & (Join-Path $PgBin 'pg_ctl.exe') -D $PgData status *> $null
  return ($LASTEXITCODE -eq 0)
}

function Invoke-Psql([string]$Utilisateur, [string]$Base, [string]$Sql) {
  & (Join-Path $PgBin 'psql.exe') -X -q -v ON_ERROR_STOP=1 -h $PgHost -p $PgPort -U $Utilisateur -d $Base -c $Sql
  if ($LASTEXITCODE -ne 0) { throw "psql a echoue : $Sql" }
}

function Get-MotDePasse([string]$Utilisateur) {
  # Lit le mot de passe d'un role dans .local\pgpass.conf (format host:port:base:role:mdp).
  foreach ($ligne in [System.IO.File]::ReadAllLines($PgPass)) {
    $champs = $ligne.Split(':')
    if ($champs.Count -ge 5 -and $champs[3] -eq $Utilisateur) { return ($champs[4..($champs.Count - 1)] -join ':') }
  }
  throw "mot de passe du role $Utilisateur absent de $PgPass"
}

function Invoke-Init {
  # Reprenable : chaque etape verifie ce qui existe deja (cluster, roles, bases, PostGIS, .env).
  if (-not (Test-Path (Join-Path $PgBin 'initdb.exe'))) { throw 'serveur absent : lancer d''abord ".\scripts\env.ps1 install"' }
  if (-not (Test-Path (Join-Path $PgData 'PG_VERSION'))) {
    New-Cluster
  } elseif (-not (Test-Path $PgPass)) {
    throw "cluster present mais $PgPass absent : mots de passe inconnus"
  }
  $mdpApp = Get-MotDePasse 'uniwork'
  Start-Serveur
  Invoke-Psql 'postgres' 'postgres' "DO `$`$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'uniwork') THEN CREATE ROLE uniwork LOGIN PASSWORD '$mdpApp'; END IF; END `$`$"
  foreach ($base in @('uniwork', 'uniwork_test')) {
    $existe = & (Join-Path $PgBin 'psql.exe') -X -tA -h $PgHost -p $PgPort -U postgres -d postgres -c "SELECT 1 FROM pg_database WHERE datname = '$base'"
    if ("$existe".Trim() -ne '1') { Invoke-Psql 'postgres' 'postgres' "CREATE DATABASE $base OWNER uniwork" }
    Invoke-Psql 'postgres' $base 'SET client_min_messages = warning; CREATE EXTENSION IF NOT EXISTS postgis'
  }
  if (-not (Test-Path $DotEnv)) {
    $contenu = @"
# Genere par scripts\env.ps1 init - ne pas commiter (ignore par git).
UNIWORK_DATABASE_URL=postgresql+psycopg://uniwork:$mdpApp@${PgHost}:$PgPort/uniwork
UNIWORK_TEST_DATABASE_URL=postgresql+psycopg://uniwork:$mdpApp@${PgHost}:$PgPort/uniwork_test
UNIWORK_DATA_DIR=.local/data
"@
    [System.IO.File]::WriteAllText($DotEnv, $contenu)
    Write-Etape '.env ecrit'
  }
  Write-Etape 'cluster pret : bases uniwork et uniwork_test avec PostGIS'
}

function New-Cluster {
  $mdpAdmin = New-Secret
  $mdpApp = New-Secret
  $pwfile = Join-Path $Local 'initdb.pw'
  [System.IO.File]::WriteAllText($pwfile, $mdpAdmin)
  try {
    Write-Etape "initdb dans $PgData"
    & (Join-Path $PgBin 'initdb.exe') -D $PgData -U postgres --pwfile=$pwfile -E UTF8 --locale=C --auth=scram-sha-256
    if ($LASTEXITCODE -ne 0) { throw "initdb a echoue (code $LASTEXITCODE)" }
  } finally { Remove-Item -Force $pwfile }
  $conf = @"

# --- Uniwork Immo (scripts\env.ps1) ---
listen_addresses = '$PgHost'
port = $PgPort
shared_buffers = 1GB
work_mem = 64MB
maintenance_work_mem = 512MB
effective_cache_size = 8GB
max_parallel_workers_per_gather = 4
random_page_cost = 1.1
"@
  [System.IO.File]::AppendAllText((Join-Path $PgData 'postgresql.conf'), $conf)
  $pass = "${PgHost}:${PgPort}:*:postgres:$mdpAdmin`n${PgHost}:${PgPort}:*:uniwork:$mdpApp`n"
  [System.IO.File]::WriteAllText($PgPass, $pass)
}

function Start-Serveur {
  if (-not (Test-Path (Join-Path $PgData 'PG_VERSION'))) { Invoke-Init; return }
  if (Test-Serveur) { Write-Etape "serveur deja demarre sur ${PgHost}:$PgPort"; return }
  # Le serveur herite des poignees de sortie de pg_ctl : lance depuis un tube (pipeline PowerShell,
  # script appele par un autre programme), il le garderait ouvert et l'appelant attendrait sans fin.
  # On le cree donc par WMI (Win32_Process.Create) : processus de l'utilisateur, sans poignee heritee,
  # qui survit a la fermeture de la fenetre comme un service. Arret : ".\scripts\env.ps1 stop".
  $ligne = '"{0}" -D "{1}" -l "{2}" start' -f (Join-Path $PgBin 'pg_ctl.exe'), $PgData, $PgLog
  $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $ligne; CurrentDirectory = $Local }
  if ($r.ReturnValue -ne 0) { throw "lancement de pg_ctl refuse (Win32_Process.Create code $($r.ReturnValue))" }
  $pret = $false
  for ($i = 0; $i -lt 120 -and -not $pret; $i++) {
    & (Join-Path $PgBin 'pg_isready.exe') -q -h $PgHost -p $PgPort
    if ($LASTEXITCODE -eq 0) { $pret = $true } else { Start-Sleep -Milliseconds 500 }
  }
  if (-not $pret) { throw "le serveur ne repond pas apres 60 s (journal : $PgLog)" }
  Write-Etape "serveur demarre sur ${PgHost}:$PgPort"
}

function Stop-Serveur {
  if (-not (Test-Serveur)) { Write-Etape 'serveur deja arrete'; return }
  # pg_ctl stop ne lance aucun processus durable : appel direct sans risque de tube bloque.
  & (Join-Path $PgBin 'pg_ctl.exe') -D $PgData -m fast -w stop
  if ($LASTEXITCODE -ne 0) { throw 'pg_ctl stop a echoue' }
}

Set-Session
switch ($Action) {
  'install' { Invoke-Install }
  'init'    { Invoke-Init }
  'start'   { Invoke-Init }
  'stop'    { Stop-Serveur }
  'status'  {
    $py = Join-Path $EnvDir 'python.exe'
    Write-Etape ("python   : " + $(if (Test-Path $py) { $py } else { 'ABSENT (install)' }))
    Write-Etape ("postgres : " + $(if (Test-Path (Join-Path $PgBin 'postgres.exe')) { $PgHome } else { 'ABSENT (install)' }))
    Write-Etape ("cluster  : " + $(if (Test-Path (Join-Path $PgData 'PG_VERSION')) { $PgData } else { 'non initialise (init)' }))
    Write-Etape ("serveur  : " + $(if (Test-Serveur) { "demarre sur ${PgHost}:$PgPort" } else { 'arrete' }))
  }
  'psql'    {
    $args_ = @('-h', $PgHost, '-p', "$PgPort", '-U', 'uniwork', '-d', 'uniwork')
    if ($Reste) { $args_ += $Reste }
    & (Join-Path $PgBin 'psql.exe') @args_
    exit $LASTEXITCODE
  }
}

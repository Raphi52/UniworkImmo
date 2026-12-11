<#
  Fonctions partagees par scripts\sauvegarder.ps1 et scripts\restaurer.ps1 (chargees par dot-source).

  Deux cibles :
    local   le PostgreSQL de scripts\env.ps1 (127.0.0.1:55432, outils .local\pgsql\bin, mots de passe
            .local\pgpass.conf) ;
    Docker  le service db de infra\docker-compose.yml : les outils tournent DANS le conteneur
            (docker compose exec), par la socket locale, sans mot de passe ni outil sur le poste.
#>

$Racine  = Split-Path -Parent $PSScriptRoot
$PgBin   = Join-Path $Racine '.local\pgsql\bin'
$Compose = Join-Path $Racine 'infra\docker-compose.yml'
$PgHote  = '127.0.0.1'
$PgPort  = 55432

# Requete qui ecrit une requete de comptage exact par table (executee par \gexec) : toutes les
# tables de tous les schemas utilisateur (public, app, staging...), partitions comptees via leur parent.
$SqlComptages = @'
SELECT format('SELECT %L, count(*) FROM %I.%I', n.nspname || '.' || c.relname, n.nspname, c.relname)
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE c.relkind IN ('r', 'p') AND NOT c.relispartition
   AND n.nspname <> 'information_schema' AND n.nspname !~ '^pg_'
 ORDER BY n.nspname, c.relname
'@

function Write-Etape([string]$Texte) { Write-Host "[sauvegarde] $Texte" }

function Initialize-Cible([bool]$Docker) {
  if ($Docker) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
      # Docker Desktop recent installe ses binaires ici sans toujours les mettre dans le PATH.
      foreach ($d in @("$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin", "$env:ProgramFiles\Docker\Docker\resources\bin")) {
        if (Test-Path (Join-Path $d 'docker.exe')) { $env:PATH = "$d;$env:PATH"; break }
      }
    }
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'docker introuvable (Docker Desktop installe et demarre ?)' }
    & docker compose -f $Compose exec -T db pg_isready -q -U postgres -d postgres
    if ($LASTEXITCODE -ne 0) { throw 'service db de la pile Docker injoignable : "docker compose up -d db" dans infra\' }
  } else {
    if (-not (Test-Path (Join-Path $PgBin 'pg_dump.exe'))) { throw "outils PostgreSQL absents ($PgBin) : .\scripts\env.ps1 install" }
    $env:PGPASSFILE = Join-Path $Racine '.local\pgpass.conf'
    & (Join-Path $PgBin 'pg_isready.exe') -q -h $PgHote -p $PgPort
    if ($LASTEXITCODE -ne 0) { throw "PostgreSQL local arrete ($PgHote`:$PgPort) : .\scripts\env.ps1 start" }
  }
}

function Invoke-Pg {
  # Lance un outil PostgreSQL (psql, pg_restore, vacuumdb...) en local ou dans le conteneur db ;
  # $Entree (ASCII) est envoye sur l'entree standard. Rend la sortie standard ; leve si code <> 0.
  param([bool]$Docker, [string]$Outil, [string]$Role, [string[]]$Arguments, [string]$Entree = '')
  if ($Docker) {
    $ligne = @('compose', '-f', $Compose, 'exec', '-T', 'db', $Outil, '--username', $Role, '--no-password') + $Arguments
    if ($Entree) { $sortie = $Entree | & docker @ligne } else { $sortie = & docker @ligne }
  } else {
    $exe = Join-Path $PgBin "$Outil.exe"
    $ligne = @('--host', $PgHote, '--port', "$PgPort", '--username', $Role, '--no-password') + $Arguments
    if ($Entree) { $sortie = $Entree | & $exe @ligne } else { $sortie = & $exe @ligne }
  }
  if ($LASTEXITCODE -ne 0) { throw "$Outil a echoue (code $LASTEXITCODE)" }
  return $sortie
}

function Invoke-DockerDb([string[]]$Arguments) {
  # Commande quelconque dans le conteneur db (cat, rm, test...).
  $sortie = & docker compose -f $Compose exec -T db @Arguments
  if ($LASTEXITCODE -ne 0) { throw "docker compose exec db $($Arguments -join ' ') a echoue (code $LASTEXITCODE)" }
  return $sortie
}

function Copy-DockerDb([string]$Source, [string]$Destination) {
  & docker compose -f $Compose cp $Source $Destination
  if ($LASTEXITCODE -ne 0) { throw "docker compose cp $Source $Destination a echoue (code $LASTEXITCODE)" }
}

function ConvertFrom-Comptages([object[]]$Lignes) {
  # Lignes "schema.table|nombre" (psql non aligne) -> dictionnaire ordonne table -> nombre.
  $comptes = [ordered]@{}
  foreach ($l in $Lignes) {
    $t = "$l".Trim()
    if (-not $t) { continue }
    $i = $t.LastIndexOf('|')
    if ($i -lt 1) { throw "ligne de comptage illisible : $t" }
    $comptes[$t.Substring(0, $i)] = [int64]$t.Substring($i + 1)
  }
  return $comptes
}

function Get-Comptages([bool]$Docker, [string]$Role, [string]$Base) {
  # Comptages exacts de toutes les tables de $Base (hors instantane : base au repos).
  $script = "\pset format unaligned`n\pset tuples_only on`n\pset fieldsep '|'`n$SqlComptages`n\gexec`n"
  $lignes = Invoke-Pg $Docker 'psql' $Role @('-X', '-q', '-v', 'ON_ERROR_STOP=1', '-d', $Base, '-f', '-') $script
  return (ConvertFrom-Comptages $lignes)
}

function Format-Octets([int64]$N) {
  if ($N -ge 1GB) { return ('{0:N2} Go' -f ($N / 1GB)) }
  if ($N -ge 1MB) { return ('{0:N1} Mo' -f ($N / 1MB)) }
  return ('{0:N0} Ko' -f ($N / 1KB))
}

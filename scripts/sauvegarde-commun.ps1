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

function Invoke-Natif {
  <#
    Seul point d'appel des commandes natives (docker, psql, pg_restore...) des deux scripts. Rend la
    sortie standard, lignes de texte comme un appel direct.

    La sortie d'erreur n'est PAS un echec : docker compose cp y ecrit sa progression, psql ses NOTICE,
    pg_restore ses avertissements. Or sous $ErrorActionPreference = 'Stop', Windows PowerShell 5.1 change
    chaque ligne de stderr en erreur fatale (NativeCommandError) des que la sortie d'erreur du script est
    captee dans PowerShell (& .\scripts\sauvegarder.ps1 2>&1, journal par Tee-Object...). Elle est donc
    captee ici (2>&1, preference 'Continue' limitee a cette fonction) et reaffichee a l'ecran ; le code de
    sortie est seul juge : different de 0, l'erreur levee reprend les dernieres lignes de stderr.
    -SansEchec : nettoyage au mieux, un code different de 0 est seulement signale.
  #>
  param([string]$Exe, [string[]]$Arguments, [string]$Entree = '', [string]$Nom = '', [switch]$SansEchec)
  if (-not $Nom) { $Nom = [System.IO.Path]::GetFileNameWithoutExtension($Exe) }
  $ErrorActionPreference = 'Continue'
  if ($Entree) { $flux = $Entree | & $Exe @Arguments 2>&1 } else { $flux = & $Exe @Arguments 2>&1 }
  $code = $LASTEXITCODE
  $sortie = New-Object System.Collections.Generic.List[string]
  $erreurs = New-Object System.Collections.Generic.List[string]
  foreach ($element in @($flux)) {
    if ($element -is [System.Management.Automation.ErrorRecord]) {
      $texte = "$($element.Exception.Message)".Trim()
      if ($texte) { $erreurs.Add($texte); Write-Host "  [$Nom] $texte" }
    } elseif ($null -ne $element) {
      $sortie.Add([string]$element)
    }
  }
  if ($code -ne 0) {
    $detail = if ($erreurs.Count -gt 0) { ' : ' + (@($erreurs | Select-Object -Last 5) -join ' | ') } else { '' }
    $message = "$Nom $($Arguments -join ' ') a echoue (code $code)$detail"
    if (-not $SansEchec) { throw $message }
    Write-Etape "avertissement : $message"
  }
  return $sortie.ToArray()
}

function Initialize-Cible([bool]$Docker) {
  if ($Docker) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
      # Docker Desktop recent installe ses binaires ici sans toujours les mettre dans le PATH.
      foreach ($d in @("$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin", "$env:ProgramFiles\Docker\Docker\resources\bin")) {
        if (Test-Path (Join-Path $d 'docker.exe')) { $env:PATH = "$d;$env:PATH"; break }
      }
    }
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'docker introuvable (Docker Desktop installe et demarre ?)' }
    try { Invoke-DockerDb @('pg_isready', '-q', '-U', 'postgres', '-d', 'postgres') | Out-Null }
    catch { throw "service db de la pile Docker injoignable ($_) : `"docker compose up -d db`" dans infra\" }
  } else {
    if (-not (Test-Path (Join-Path $PgBin 'pg_dump.exe'))) { throw "outils PostgreSQL absents ($PgBin) : .\scripts\env.ps1 install" }
    $env:PGPASSFILE = Join-Path $Racine '.local\pgpass.conf'
    try { Invoke-Natif (Join-Path $PgBin 'pg_isready.exe') @('-q', '-h', $PgHote, '-p', "$PgPort") | Out-Null }
    catch { throw "PostgreSQL local arrete ($PgHote`:$PgPort) : .\scripts\env.ps1 start" }
  }
}

function Invoke-Pg {
  # Lance un outil PostgreSQL (psql, pg_restore, vacuumdb...) en local ou dans le conteneur db ;
  # $Entree (ASCII) est envoye sur l'entree standard. Rend la sortie standard ; leve si code <> 0.
  param([bool]$Docker, [string]$Outil, [string]$Role, [string[]]$Arguments, [string]$Entree = '')
  # Les here-strings ont les fins de ligne du fichier : CRLF sur une extraction Git Windows. Le psql Linux
  # du conteneur garde le \r dans les commandes \! et \setenv (« database "uniwork" does not exist ») :
  # le texte part toujours en LF.
  $Entree = $Entree.Replace("`r`n", "`n")
  if ($Docker) {
    $ligne = @('compose', '-f', $Compose, 'exec', '-T', 'db', $Outil, '--username', $Role, '--no-password') + $Arguments
    return Invoke-Natif -Exe 'docker' -Arguments $ligne -Entree $Entree -Nom $Outil
  }
  $ligne = @('--host', $PgHote, '--port', "$PgPort", '--username', $Role, '--no-password') + $Arguments
  return Invoke-Natif -Exe (Join-Path $PgBin "$Outil.exe") -Arguments $ligne -Entree $Entree -Nom $Outil
}

function Invoke-DockerDb([string[]]$Arguments, [switch]$SansEchec) {
  # Commande quelconque dans le conteneur db (cat, rm, pg_isready...).
  return Invoke-Natif -Exe 'docker' -Arguments (@('compose', '-f', $Compose, 'exec', '-T', 'db') + $Arguments) -Nom 'docker' -SansEchec:$SansEchec
}

function Copy-DockerDb([string]$Source, [string]$Destination) {
  # docker compose cp ecrit sa progression sur stderr : reaffichee par Invoke-Natif, jamais fatale.
  Invoke-Natif -Exe 'docker' -Arguments @('compose', '-f', $Compose, 'cp', $Source, $Destination) -Nom 'docker' | Out-Null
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

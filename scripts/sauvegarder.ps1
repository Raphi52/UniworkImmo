<#
.SYNOPSIS
  Sauvegarde de la base Uniwork Immo : pg_dump format custom, comptages, empreinte, rotation.

.DESCRIPTION
  Produit dans le dossier de sauvegarde, pour chaque execution :
    <base>-AAAAMMJJ-HHMMSS.dump   pg_dump --format=custom (compresse, restaurable en parallele)
    <base>-AAAAMMJJ-HHMMSS.json   manifeste : SHA-256 du dump, tailles, versions, duree, et le
                                  nombre exact de lignes de chaque table AU MEME INSTANT que le dump

  Coherence : une transaction REPEATABLE READ exporte son instantane (pg_export_snapshot), compte
  chaque table, puis lance pg_dump --snapshot sur ce meme instantane. Les comptages du manifeste
  decrivent donc exactement le contenu du dump, meme si l'API ecrit pendant la sauvegarde.

  Le dump est relu (pg_restore --list) avant la rotation : seules les <Garder> sauvegardes les plus
  recentes de la base sont gardees, les plus anciennes (dump + manifeste) sont supprimees. Une
  sauvegarde en echec ne supprime rien.

  Role utilise : uniwork, proprietaire de la base (pas le superutilisateur).

  Code de sortie : 0 si la sauvegarde est ecrite et relue. La sortie d'erreur des outils (progression
  de docker compose cp, NOTICE de psql) est reaffichee sans jamais etre fatale, seul leur code de sortie
  juge : le script se journalise tel quel (2>&1, Tee-Object, tache planifiee).

.PARAMETER Docker
  Sauvegarde la base de la pile Docker (service db de infra\docker-compose.yml) au lieu du
  PostgreSQL local de scripts\env.ps1. pg_dump tourne dans le conteneur ; le dump est copie ici.

.EXAMPLE
  .\scripts\sauvegarder.ps1                                   # local, .local\sauvegardes, 7 gardees
  .\scripts\sauvegarder.ps1 -Dossier D:\Sauvegardes\uniwork -Garder 14
  .\scripts\sauvegarder.ps1 -Docker                           # pile Docker, .local\sauvegardes-docker
#>
param(
  [string]$Base = 'uniwork',
  [string]$Dossier = '',
  [ValidateRange(1, 365)]
  [int]$Garder = 7,
  [ValidateRange(0, 9)]
  [int]$Compression = 6,
  [switch]$Docker
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
. (Join-Path $PSScriptRoot 'sauvegarde-commun.ps1')

if ($Base -notmatch '^[a-z_][a-z0-9_]*$') { throw "nom de base invalide : $Base" }
if (-not $Dossier) { $Dossier = Join-Path $Racine $(if ($Docker) { '.local\sauvegardes-docker' } else { '.local\sauvegardes' }) }
$Dossier = [System.IO.Path]::GetFullPath($Dossier)
New-Item -ItemType Directory -Force -Path $Dossier | Out-Null
Initialize-Cible $Docker.IsPresent

$horodatage = Get-Date -Format 'yyyyMMdd-HHmmss'
$nom = "$Base-$horodatage"
$dump = Join-Path $Dossier "$nom.dump"
$partiel = "$dump.partiel"
$manifeste = Join-Path $Dossier "$nom.json"
$debut = Get-Date
$chrono = [System.Diagnostics.Stopwatch]::StartNew()

$infos = (Invoke-Pg $Docker.IsPresent 'psql' 'uniwork' @('-X', '-A', '-t', '-q', '-F', '|', '-d', $Base, '-c',
  "SELECT current_setting('server_version'), postgis_lib_version(), pg_database_size(current_database())")).Split('|')
Write-Etape "base $Base ($(Format-Octets ([int64]$infos[2])), PostgreSQL $($infos[0]), PostGIS $($infos[1])) -> $dump"

# Instantane partage : comptages et pg_dump voient exactement les memes lignes.
if ($Docker) {
  $comptagesFichier = "/tmp/$nom.comptages"
  $dumpConteneur = "/tmp/$nom.dump"
  $commandeDump = "pg_dump --snapshot=`"`$UNIWORK_SNAPSHOT`" --format=custom --compress=$Compression --username=uniwork --no-password --file=$dumpConteneur $Base"
} else {
  $tmp = Join-Path $Racine ".local\tmp"
  New-Item -ItemType Directory -Force -Path $tmp | Out-Null
  $comptagesFichier = (Join-Path $tmp "$nom.comptages").Replace('\', '/')  # \o interprete les barres inverses
  $commandeDump = '"{0}" --snapshot=%UNIWORK_SNAPSHOT% --format=custom --compress={1} --host={2} --port={3} --username=uniwork --no-password --file="{4}" {5}' -f `
    (Join-Path $PgBin 'pg_dump.exe'), $Compression, $PgHote, $PgPort, $partiel, $Base
}
$script = @"
\set ON_ERROR_STOP on
\pset format unaligned
\pset tuples_only on
\pset fieldsep '|'
BEGIN ISOLATION LEVEL REPEATABLE READ, READ ONLY;
SELECT pg_export_snapshot() AS instantane_uniwork \gset
\setenv UNIWORK_SNAPSHOT :instantane_uniwork
\o '$comptagesFichier'
$SqlComptages
\gexec
\o
\! $commandeDump
\if :SHELL_ERROR
\warn 'pg_dump en echec'
DO `$`$BEGIN RAISE EXCEPTION 'pg_dump en echec : sauvegarde abandonnee'; END`$`$;
\endif
COMMIT;
"@

try {
  Invoke-Pg $Docker.IsPresent 'psql' 'uniwork' @('-X', '-q', '-d', $Base, '-f', '-') $script | Out-Null
  if ($Docker) {
    $lignes = Invoke-DockerDb @('cat', $comptagesFichier)
    Invoke-Pg $true 'pg_restore' 'postgres' @('--list', $dumpConteneur) | Out-Null  # relu avant copie
    Copy-DockerDb "db:$dumpConteneur" $partiel
  } else {
    $lignes = Get-Content -LiteralPath $comptagesFichier
    Invoke-Natif -Exe (Join-Path $PgBin 'pg_restore.exe') -Arguments @('--list', $partiel) | Out-Null  # dump relu
  }
  Move-Item -Force $partiel $dump
} catch {
  if (Test-Path $partiel) { Remove-Item -Force $partiel }
  throw
} finally {
  if ($Docker) {
    Invoke-DockerDb @('rm', '-f', $comptagesFichier, "/tmp/$nom.dump") -SansEchec | Out-Null
  } elseif (Test-Path $comptagesFichier) {
    Remove-Item -Force $comptagesFichier
  }
}

$comptes = ConvertFrom-Comptages $lignes
$taille = (Get-Item $dump).Length
$sha = (Get-FileHash -Algorithm SHA256 $dump).Hash.ToLower()
$chrono.Stop()
$total = [int64]0
foreach ($n in $comptes.Values) { $total += $n }
[ordered]@{
  base               = $Base
  cible              = $(if ($Docker) { 'docker' } else { 'local' })
  fichier            = "$nom.dump"
  prise_le           = $debut.ToString('yyyy-MM-ddTHH:mm:sszzz')  # instantane exporte dans la seconde qui suit
  serveur            = $infos[0]
  postgis            = $infos[1]
  taille_base_octets = [int64]$infos[2]
  taille_dump_octets = $taille
  sha256             = $sha
  duree_s            = [math]::Round($chrono.Elapsed.TotalSeconds, 1)
  coherence          = 'comptages et pg_dump sur le meme instantane (pg_export_snapshot, REPEATABLE READ)'
  tables             = $comptes
} | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $manifeste -Encoding UTF8
Write-Etape ("sauvegarde ecrite : {0} ({1}) en {2:N0} s ; {3} tables, {4:N0} lignes ; sha256 {5}" -f `
  $dump, (Format-Octets $taille), $chrono.Elapsed.TotalSeconds, $comptes.Count, $total, $sha)

# Rotation : seulement les fichiers "<base>-AAAAMMJJ-HHMMSS.dump" de ce dossier, les plus recents gardes.
$motif = '^' + [regex]::Escape($Base) + '-\d{8}-\d{6}\.dump$'
$sauvegardes = @(Get-ChildItem -LiteralPath $Dossier -File | Where-Object { $_.Name -match $motif } | Sort-Object Name -Descending)
$aSupprimer = @($sauvegardes | Select-Object -Skip $Garder)
foreach ($f in $aSupprimer) {
  Remove-Item -Force -LiteralPath $f.FullName
  $m = [System.IO.Path]::ChangeExtension($f.FullName, '.json')
  if (Test-Path -LiteralPath $m) { Remove-Item -Force -LiteralPath $m }
  Write-Etape "rotation : $($f.Name) supprimee"
}
Write-Etape "rotation : $([math]::Min($sauvegardes.Count, $Garder)) sauvegarde(s) gardee(s) sur $Garder dans $Dossier"
exit 0

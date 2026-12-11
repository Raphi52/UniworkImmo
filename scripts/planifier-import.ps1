<#
.SYNOPSIS
  Import hebdomadaire Uniwork Immo : tache planifiee Windows de l'utilisateur, sans droits admin.

.DESCRIPTION
  La tache lance chaque semaine "python -m ingestion refresh" (rafraichissement incremental des
  communes du jeu de recette config\territoire\scot-tourangeau.json) : une source qui annonce le
  millesime deja publie n'est pas retelechargee, une couche inchangee n'est pas republiee, chaque
  commune est publiee dans sa propre transaction et garde sa version precedente en cas d'echec.

  Actions :
    creer      cree (ou remplace) la tache "Uniwork Immo - import hebdomadaire" de l'utilisateur
               courant, a la racine du Planificateur de taches. Ouverture de session requise
               (LogonType Interactive : aucun mot de passe stocke, aucun droit admin) ; une
               execution manquee (poste eteint) est rattrapee au prochain demarrage.
    apercu     construit la meme tache SANS l'enregistrer et affiche sa definition.
    executer   ce que lance la tache : demarre PostgreSQL (scripts\env.ps1 start) s'il est arrete,
               lance le rafraichissement, ecrit le journal dans .local\logs\refresh-<date>.log,
               rearrete PostgreSQL s'il l'a demarre, et sort avec le code du rafraichissement
               (0 publie ou inchange, 1 une commune non publiee, 3 un autre import en cours).
    etat       etat de la tache : derniere execution, dernier code, prochaine execution.
    supprimer  supprime la tache.

.EXAMPLE
  .\scripts\planifier-import.ps1 apercu
  .\scripts\planifier-import.ps1 creer -Jour Sunday -Heure 03:00
  .\scripts\planifier-import.ps1 executer          # meme chose que la tache, a la main
  .\scripts\planifier-import.ps1 etat
#>
param(
  [Parameter(Position = 0)]
  [ValidateSet('creer', 'apercu', 'executer', 'etat', 'supprimer')]
  [string]$Action = 'apercu',
  [ValidateSet('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')]
  [string]$Jour = 'Sunday',
  [ValidatePattern('^\d{2}:\d{2}$')]
  [string]$Heure = '03:00',
  [ValidateRange(1, 16)]
  [int]$Paralleles = 4
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2

$Racine   = Split-Path -Parent $PSScriptRoot
$NomTache = 'Uniwork Immo - import hebdomadaire'
$Journaux = Join-Path $Racine '.local\logs'
$PgReady  = Join-Path $Racine '.local\pgsql\bin\pg_isready.exe'

function Write-Etape([string]$Texte) { Write-Host "[import] $Texte" }

function New-DefinitionTache {
  $arguments = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "{0}" executer -Paralleles {1}' -f $PSCommandPath, $Paralleles
  $action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $arguments -WorkingDirectory $Racine
  $quand = [datetime]::ParseExact($Heure, 'HH:mm', [Globalization.CultureInfo]::InvariantCulture)
  $declencheur = New-ScheduledTaskTrigger -Weekly -WeeksInterval 1 -DaysOfWeek $Jour -At $quand
  $utilisateur = [Security.Principal.WindowsIdentity]::GetCurrent().Name
  $principal = New-ScheduledTaskPrincipal -UserId $utilisateur -LogonType Interactive -RunLevel Limited
  $reglages = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 4) -MultipleInstances IgnoreNew
  $description = "Rafraichissement incremental des donnees Uniwork Immo (python -m ingestion refresh). " +
                 "Journal : $Journaux. Cree par scripts\planifier-import.ps1."
  return New-ScheduledTask -Action $action -Trigger $declencheur -Principal $principal -Settings $reglages -Description $description
}

function Show-Definition($Tache) {
  $a = $Tache.Actions[0]
  $t = $Tache.Triggers[0]
  Write-Etape "tache      : $NomTache (racine du Planificateur, utilisateur $($Tache.Principal.UserId))"
  Write-Etape "connexion  : $($Tache.Principal.LogonType), niveau $($Tache.Principal.RunLevel) (aucun droit admin)"
  Write-Etape "quand      : chaque semaine, $Jour a $Heure (valable a partir du $($t.StartBoundary))"
  Write-Etape "commande   : $($a.Execute) $($a.Arguments)"
  Write-Etape "dossier    : $($a.WorkingDirectory)"
  Write-Etape "reglages   : rattrapage si manquee=$($Tache.Settings.StartWhenAvailable), duree max $($Tache.Settings.ExecutionTimeLimit), instances=$($Tache.Settings.MultipleInstances)"
}

function Test-Postgres {
  if (-not (Test-Path $PgReady)) { return $false }
  & $PgReady -q -h 127.0.0.1 -p 55432
  return ($LASTEXITCODE -eq 0)
}

function Invoke-Executer {
  New-Item -ItemType Directory -Force -Path $Journaux | Out-Null
  $journal = Join-Path $Journaux ("refresh-{0}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
  $etaitDemarre = Test-Postgres
  # env.ps1 configure aussi CETTE session (PATH, PYTHONPATH, GDAL_DATA...) : appel dans le meme processus.
  & (Join-Path $PSScriptRoot 'env.ps1') start | Out-Null
  $env:PYTHONUNBUFFERED = '1'
  Write-Etape "rafraichissement ($Paralleles communes a la fois), journal $journal"
  Push-Location (Join-Path $Racine 'backend')
  try {
    # cmd.exe redirige les octets tels quels (UTF-8 de Python) ; PowerShell 5.1 les reencoderait.
    & cmd.exe /d /c "python -m ingestion refresh --paralleles $Paralleles > `"$journal`" 2>&1"
    $code = $LASTEXITCODE
  } finally {
    Pop-Location
    if (-not $etaitDemarre) { & (Join-Path $PSScriptRoot 'env.ps1') stop | Out-Null }
  }
  # Journaux de plus de 180 jours : supprimes (environ 26 par semestre).
  Get-ChildItem $Journaux -Filter 'refresh-*.log' | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-180) } |
    Remove-Item -Force
  Write-Etape "termine : code $code (0 = publie ou inchange ; 1 = une commune non publiee ; 3 = import deja en cours)"
  return $code
}

switch ($Action) {
  'apercu' {
    Show-Definition (New-DefinitionTache)
    Write-Etape 'apercu seulement : rien n''est enregistre (creer pour enregistrer la tache)'
  }
  'creer' {
    $tache = New-DefinitionTache
    Register-ScheduledTask -TaskName $NomTache -TaskPath '\' -InputObject $tache -Force | Out-Null
    Show-Definition $tache
    Write-Etape 'tache enregistree (etat : .\scripts\planifier-import.ps1 etat)'
  }
  'executer' {
    exit (Invoke-Executer)
  }
  'etat' {
    $tache = Get-ScheduledTask -TaskName $NomTache -TaskPath '\' -ErrorAction SilentlyContinue
    if ($null -eq $tache) { Write-Etape 'aucune tache enregistree (creer pour l''enregistrer)'; exit 0 }
    $info = $tache | Get-ScheduledTaskInfo
    Write-Etape "etat : $($tache.State) ; derniere execution $($info.LastRunTime) (code $($info.LastTaskResult)) ; prochaine $($info.NextRunTime)"
  }
  'supprimer' {
    Unregister-ScheduledTask -TaskName $NomTache -TaskPath '\' -Confirm:$false -ErrorAction SilentlyContinue
    Write-Etape 'tache supprimee'
  }
}

<#
.SYNOPSIS
  Restaure une sauvegarde de scripts\sauvegarder.ps1 dans une base separee et compare les comptages.

.DESCRIPTION
  1. Choisit le dump (-Fichier, sinon le plus recent du dossier) et verifie son SHA-256 contre le
     manifeste <dump>.json ecrit par sauvegarder.ps1.
  2. Cree la base cible VIDE (defaut uniwork_restauration, proprietaire uniwork). Une base cible
     existante n'est jamais ecrasee sans -Remplacer.
  3. pg_restore --exit-on-error en parallele (-Paralleles), puis ANALYZE (vacuumdb).
  4. Compte exactement chaque table de la base restauree et compare au manifeste, table par table.
  5. Supprime la base restauree (autant d'espace disque que la base source), meme en cas d'echec,
     sauf avec -Garder.
  6. -Rapport <fichier.md> : ecrit le compte rendu (fichier, empreinte, durees, tableau complet).

  Code de sortie : 0 si chaque table a le meme nombre de lignes des deux cotes, 1 sinon. La sortie
  d'erreur des outils (progression de docker, NOTICE de psql) est reaffichee sans jamais etre fatale :
  le script se journalise tel quel (2>&1, Tee-Object, tache planifiee).

  Restaurer la base de production : restaurer d'abord ici avec -Garder, verifier, puis permuter les
  noms (README.md, section Sauvegarde et restauration). Le script ne touche jamais la base source.

.PARAMETER Garder
  Conserve la base restauree apres la comparaison (pour la remettre en service ou l'examiner).

.EXAMPLE
  .\scripts\restaurer.ps1 -Rapport docs\rapports\restauration.md
  .\scripts\restaurer.ps1 -Fichier D:\Sauvegardes\uniwork\uniwork-20261211-220000.dump -Garder
  .\scripts\restaurer.ps1 -Docker                             # pile Docker, .local\sauvegardes-docker
#>
param(
  [string]$Fichier = '',
  [string]$Dossier = '',
  [string]$Base = 'uniwork',
  [string]$BaseCible = 'uniwork_restauration',
  [switch]$Remplacer,
  [ValidateRange(1, 16)]
  [int]$Paralleles = 4,
  [string]$Rapport = '',
  [switch]$Garder,
  [switch]$Docker
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2
. (Join-Path $PSScriptRoot 'sauvegarde-commun.ps1')

if ($BaseCible -notmatch '^[a-z_][a-z0-9_]*$') { throw "nom de base cible invalide : $BaseCible" }
$enDocker = $Docker.IsPresent
if (-not $Fichier) {
  if (-not $Dossier) { $Dossier = Join-Path $Racine $(if ($enDocker) { '.local\sauvegardes-docker' } else { '.local\sauvegardes' }) }
  $motif = '^' + [regex]::Escape($Base) + '-\d{8}-\d{6}\.dump$'
  $dernier = Get-ChildItem -LiteralPath $Dossier -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match $motif } | Sort-Object Name -Descending | Select-Object -First 1
  if ($null -eq $dernier) { throw "aucune sauvegarde $Base-*.dump dans $Dossier (lancer .\scripts\sauvegarder.ps1)" }
  $Fichier = $dernier.FullName
}
$Fichier = [System.IO.Path]::GetFullPath($Fichier)
if (-not (Test-Path -LiteralPath $Fichier)) { throw "sauvegarde introuvable : $Fichier" }
$cheminManifeste = [System.IO.Path]::ChangeExtension($Fichier, '.json')
if (-not (Test-Path -LiteralPath $cheminManifeste)) { throw "manifeste absent : $cheminManifeste (comptages de reference)" }
$manifeste = Get-Content -Raw -Encoding UTF8 -LiteralPath $cheminManifeste | ConvertFrom-Json
if ($BaseCible -eq $Base -or $BaseCible -eq $manifeste.base) {
  throw "base cible $BaseCible = base sauvegardee : la restauration se fait toujours dans une base separee (-BaseCible)"
}
Initialize-Cible $enDocker

# 1. Empreinte
$sha = (Get-FileHash -Algorithm SHA256 -LiteralPath $Fichier).Hash.ToLower()
if ($sha -ne $manifeste.sha256) { throw "SHA-256 du dump different du manifeste ($sha au lieu de $($manifeste.sha256)) : fichier altere" }
$taille = (Get-Item -LiteralPath $Fichier).Length
Write-Etape "sauvegarde $Fichier ($(Format-Octets $taille)) : SHA-256 conforme au manifeste"

# 2. Base cible vide
$existe = "$(Invoke-Pg $enDocker 'psql' 'postgres' @('-X', '-A', '-t', '-q', '-d', 'postgres', '-c', "SELECT 1 FROM pg_database WHERE datname = '$BaseCible'"))".Trim()
if ($existe -eq '1') {
  if (-not $Remplacer) { throw "la base $BaseCible existe deja : -Remplacer pour la supprimer et la recreer, ou -BaseCible <autre>" }
  Write-Etape "base $BaseCible existante supprimee (-Remplacer)"
  Invoke-Pg $enDocker 'psql' 'postgres' @('-X', '-q', '-v', 'ON_ERROR_STOP=1', '-d', 'postgres', '-c', "DROP DATABASE $BaseCible WITH (FORCE)") | Out-Null
}

function Remove-BaseCible {
  # La base de verification occupe autant de disque que la source : supprimee des que le controle est
  # fini. Un echec de suppression est signale sans changer le verdict de la comparaison.
  try {
    Invoke-Pg $enDocker 'psql' 'postgres' @('-X', '-q', '-v', 'ON_ERROR_STOP=1', '-d', 'postgres', '-c', "DROP DATABASE $BaseCible WITH (FORCE)") | Out-Null
    Write-Etape "base $BaseCible supprimee (-Garder pour la conserver)"
    return $true
  } catch {
    Write-Etape "avertissement : base $BaseCible NON supprimee ($_) : DROP DATABASE $BaseCible a faire a la main"
    return $false
  }
}

Invoke-Pg $enDocker 'psql' 'postgres' @('-X', '-q', '-v', 'ON_ERROR_STOP=1', '-d', 'postgres', '-c', "CREATE DATABASE $BaseCible OWNER uniwork TEMPLATE template0") | Out-Null
$baseCreee = $true   # a supprimer en sortant, y compris sur erreur (sauf -Garder)
try {
  $tablesAvant = "$(Invoke-Pg $enDocker 'psql' 'postgres' @('-X', '-A', '-t', '-q', '-d', $BaseCible, '-c', "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.relkind IN ('r','p') AND n.nspname <> 'information_schema' AND n.nspname !~ '^pg_'"))".Trim()
  Write-Etape "base $BaseCible creee vide ($tablesAvant table avant restauration)"

  # 3. Restauration + ANALYZE
  $chrono = [System.Diagnostics.Stopwatch]::StartNew()
  $argsRestore = @('--dbname', $BaseCible, '--jobs', "$Paralleles", '--exit-on-error')
  if ($enDocker) {
    $dansConteneur = "/tmp/restauration-$([System.IO.Path]::GetFileName($Fichier))"
    Copy-DockerDb $Fichier "db:$dansConteneur"
    try { Invoke-Pg $true 'pg_restore' 'postgres' ($argsRestore + $dansConteneur) | Out-Null }
    finally { Invoke-DockerDb @('rm', '-f', $dansConteneur) -SansEchec | Out-Null }
  } else {
    Invoke-Pg $false 'pg_restore' 'postgres' ($argsRestore + $Fichier) | Out-Null
  }
  $dureeRestore = $chrono.Elapsed.TotalSeconds
  Write-Etape ("pg_restore --jobs {0} termine en {1:N0} s" -f $Paralleles, $dureeRestore)
  Invoke-Pg $enDocker 'vacuumdb' 'postgres' @('--analyze-only', '--quiet', '--jobs', "$Paralleles", '--dbname', $BaseCible) | Out-Null
  $dureeAnalyze = $chrono.Elapsed.TotalSeconds - $dureeRestore
  $chrono.Stop()
  $tailleCible = [int64]"$(Invoke-Pg $enDocker 'psql' 'postgres' @('-X', '-A', '-t', '-q', '-d', $BaseCible, '-c', 'SELECT pg_database_size(current_database())'))".Trim()

  # 4. Comparaison table par table
  $restaure = Get-Comptages $enDocker 'postgres' $BaseCible
  $reference = [ordered]@{}
  foreach ($p in $manifeste.tables.PSObject.Properties) { $reference[$p.Name] = [int64]$p.Value }
  $noms = @(@($reference.Keys) + @($restaure.Keys) | Sort-Object -Unique)
  $lignesTableau = New-Object System.Collections.Generic.List[string]
  $ecarts = 0
  $totalRef = [int64]0
  $totalRes = [int64]0
  foreach ($t in $noms) {
    $a = if ($reference.Contains($t)) { $reference[$t] } else { $null }
    $b = if ($restaure.Contains($t)) { $restaure[$t] } else { $null }
    if ($null -ne $a) { $totalRef += $a }
    if ($null -ne $b) { $totalRes += $b }
    $ok = ($null -ne $a) -and ($null -ne $b) -and ($a -eq $b)
    if (-not $ok) { $ecarts++ }
    $fa = if ($null -eq $a) { 'absente' } else { '{0:N0}' -f $a }
    $fb = if ($null -eq $b) { 'absente' } else { '{0:N0}' -f $b }
    $lignesTableau.Add(('| `{0}` | {1} | {2} | {3} |' -f $t, $fa, $fb, $(if ($ok) { 'identique' } else { '**ÉCART**' })))
  }
  $code = if ($ecarts -eq 0) { 0 } else { 1 }
  Write-Etape ("comparaison : {0} tables, {1} identiques, {2} ecart(s) ; {3:N0} lignes sauvegardees, {4:N0} restaurees" -f `
    $noms.Count, ($noms.Count - $ecarts), $ecarts, $totalRef, $totalRes)

  # 5. Base de verification : supprimee sauf -Garder
  if ($Garder) {
    $finBase = "gardée (``-Garder``) : à supprimer quand elle ne sert plus ($(Format-Octets $tailleCible))"
    Write-Etape "base $BaseCible gardee (-Garder)"
  } else {
    $finBase = if (Remove-BaseCible) { "supprimée après la comparaison ($(Format-Octets $tailleCible) libérés ; ``-Garder`` pour la conserver)" } else { '**non supprimée** (voir la sortie du script)' }
    $baseCreee = $false
  }

  # 6. Compte rendu
  if ($Rapport) {
    $cheminRapport = [System.IO.Path]::GetFullPath($Rapport)
    New-Item -ItemType Directory -Force -Path (Split-Path $cheminRapport) | Out-Null
    $cible = if ($enDocker) { 'pile Docker (service `db` de `infra/docker-compose.yml`)' } else { "PostgreSQL local de ``scripts\env.ps1`` ($PgHote`:$PgPort)" }
    $option = if ($enDocker) { ' -Docker' } else { '' }
    $demarrer = if ($enDocker) { 'docker compose -f infra\docker-compose.yml up -d' } else { '.\scripts\env.ps1 start' }
    $verdict = if ($code -eq 0) { "**$($noms.Count) tables sur $($noms.Count) identiques**, 0 écart — code de sortie 0" } else { "**$ecarts écart(s)** sur $($noms.Count) tables — code de sortie 1" }
    $md = @"
# Restauration vérifiée

Rapport écrit par ``scripts\restaurer.ps1`` le $(Get-Date -Format 'dd/MM/yyyy à HH:mm') ; il est réécrit à chaque rejeu.

Résultat : $verdict.

## Rejouer

``````powershell
$demarrer
.\scripts\sauvegarder.ps1$option
.\scripts\restaurer.ps1$option -Rapport docs\rapports\restauration.md
``````

## Ce qui a été fait

| Étape | Constat |
|---|---|
| Cible | $cible |
| Sauvegarde | ``$([System.IO.Path]::GetFileName($Fichier))`` — $(Format-Octets $taille), format custom (``pg_dump --format=custom``), commencée le $(([datetime]$manifeste.prise_le).ToString('dd/MM/yyyy à HH:mm:ss')), durée $([math]::Round([double]$manifeste.duree_s)) s |
| Base source | ``$($manifeste.base)`` — $(Format-Octets ([int64]$manifeste.taille_base_octets)), PostgreSQL $($manifeste.serveur), PostGIS $($manifeste.postgis) |
| Empreinte | SHA-256 ``$sha`` recalculée = celle du manifeste |
| Comptages de référence | comptés dans la transaction qui a exporté l'instantané lu par ``pg_dump`` (manifeste ``$([System.IO.Path]::GetFileName($cheminManifeste))`` : « $($manifeste.coherence) ») |
| Base restaurée | ``$BaseCible``, créée vide ($tablesAvant table) par le script, propriétaire ``uniwork`` ; la base source n'est pas touchée |
| Restauration | ``pg_restore --jobs $Paralleles --exit-on-error`` : $([math]::Round($dureeRestore)) s, puis ``vacuumdb --analyze-only`` : $([math]::Round($dureeAnalyze)) s |
| Taille restaurée | $(Format-Octets $tailleCible) (la base source garde l'espace mort laissé par les imports successifs ; la restauration ne le recrée pas) |
| Comparaison | ``count(*)`` exact de chaque table des deux côtés : $($noms.Count) tables, $('{0:N0}' -f $totalRef) lignes sauvegardées, $('{0:N0}' -f $totalRes) lignes restaurées |
| Base de vérification | $finBase |

## Comptages table par table

| Table | Sauvegarde | Restauration | Verdict |
|---|---:|---:|---|
$($lignesTableau -join "`n")
| **Total** | **$('{0:N0}' -f $totalRef)** | **$('{0:N0}' -f $totalRes)** | $(if ($code -eq 0) { 'identique' } else { '**ÉCART**' }) |

## Méthode

- ``sauvegarder.ps1`` ouvre une transaction ``REPEATABLE READ``, exporte son instantané (``pg_export_snapshot``),
  compte chaque table dans cette transaction, puis lance ``pg_dump --snapshot`` sur le même instantané : les
  comptages de référence décrivent exactement le contenu du dump, même si l'API écrit pendant la sauvegarde.
- ``restaurer.ps1`` vérifie l'empreinte, restaure dans une base neuve et vide, recompte chaque table
  (``count(*)``, pas d'estimation statistique) et compare les deux listes : une table manquante d'un côté
  compte comme un écart. La base restaurée est ensuite supprimée (``-Garder`` pour la conserver).
- La sortie d'erreur des outils (progression de ``docker compose cp``, ``NOTICE`` de ``psql``) est réaffichée
  sans être fatale ; seul le code de sortie de chaque outil juge. Les deux scripts se journalisent donc tels
  quels (``2>&1``, ``Tee-Object``, tâche planifiée) : test ``infra\tests\test_sauvegarde_capture.py``.
"@
    [System.IO.File]::WriteAllText($cheminRapport, $md.Replace("`r`n", "`n"), (New-Object System.Text.UTF8Encoding $false))
    Write-Etape "rapport ecrit : $cheminRapport"
  }
} finally {
  # Erreur ou interruption avant l'etape 5 : la base partiellement restauree ne reste pas sur le disque.
  if ($baseCreee -and -not $Garder) { Remove-BaseCible | Out-Null }
}
exit $code

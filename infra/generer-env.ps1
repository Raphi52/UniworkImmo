<#
.SYNOPSIS
  Cree infra\.env depuis infra\.env.example avec des mots de passe aleatoires.

.DESCRIPTION
  Chaque valeur "<a-generer>" devient 48 caracteres hexadecimaux tires par le generateur
  cryptographique de .NET. Refuse d'ecraser un infra\.env existant (ses mots de passe sont deja
  dans le volume de la base : les changer la rendrait injoignable) sauf avec -Forcer, a reserver a
  une pile neuve (volumes supprimes).

.EXAMPLE
  .\infra\generer-env.ps1
#>
param([switch]$Forcer)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2

$modele = Join-Path $PSScriptRoot '.env.example'
$cible = Join-Path $PSScriptRoot '.env'
if ((Test-Path $cible) -and -not $Forcer) {
  Write-Host "[env] $cible existe deja : rien n'est change (-Forcer pour une pile neuve seulement)"
  exit 0
}

$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
function New-Secret {
  $octets = New-Object byte[] 24
  $rng.GetBytes($octets)
  return (($octets | ForEach-Object { $_.ToString('x2') }) -join '')
}

$lignes = foreach ($ligne in [System.IO.File]::ReadAllLines($modele)) {
  if ($ligne -match '^([A-Z_]+)=<a-generer>$') { "$($Matches[1])=$(New-Secret)" } else { $ligne }
}
$entete = "# Genere par infra\generer-env.ps1 le $(Get-Date -Format 'yyyy-MM-dd HH:mm') - NE PAS COMMITER (ignore par git)."
[System.IO.File]::WriteAllText($cible, (@($entete) + $lignes -join "`n") + "`n")
Write-Host "[env] $cible ecrit (3 mots de passe generes)"

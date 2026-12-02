<#
.SYNOPSIS
  Copy a local Aktif tree to the corporate UNC publish root (zip first, then manifest).

.DESCRIPTION
  Clients read only \\...\9-Uygulama\Aktif via otomatik_guncelleyici.
  This script never talks to GitHub; it publishes an already-built Aktif folder.

.PARAMETER SourceAktif
  Local Aktif directory containing manifest.json and Paketler\<release>\TalepKontrol.zip

.PARAMETER DestinationAktif
  UNC Aktif root (default: from repo config.json update_share)
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true)]
    [string]$SourceAktif,

    [Parameter(Mandatory = $false)]
    [string]$DestinationAktif = "",

    [switch]$PruneOldPackages
)

$ErrorActionPreference = "Stop"

function Resolve-DefaultUnc {
    $repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
    $cfgPath = Join-Path $repoRoot "talep_work\Talep Kontrol\config.json"
    if (-not (Test-Path -LiteralPath $cfgPath)) {
        throw "config.json bulunamadı; DestinationAktif verin: $cfgPath"
    }
    $cfg = Get-Content -LiteralPath $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $share = [string]$cfg.update_share
    if ([string]::IsNullOrWhiteSpace($share)) {
        throw "config.update_share boş."
    }
    return $share
}

if ([string]::IsNullOrWhiteSpace($DestinationAktif)) {
    $DestinationAktif = Resolve-DefaultUnc
}

$src = (Resolve-Path -LiteralPath $SourceAktif).Path
$manifestPath = Join-Path $src "manifest.json"
if (-not (Test-Path -LiteralPath $manifestPath)) {
    throw "Kaynak manifest yok: $manifestPath"
}

$manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
$releaseId = [string]$manifest.release_id
$relPackage = [string]$manifest.package
if ([string]::IsNullOrWhiteSpace($releaseId) -or [string]::IsNullOrWhiteSpace($relPackage)) {
    throw "manifest.release_id / package eksik."
}

$srcZip = Join-Path $src ($relPackage -replace "/", [IO.Path]::DirectorySeparatorChar)
if (-not (Test-Path -LiteralPath $srcZip)) {
    throw "Kaynak ZIP yok: $srcZip"
}

$destRoot = $DestinationAktif.TrimEnd("\")
if (-not (Test-Path -LiteralPath $destRoot)) {
    throw "UNC Aktif erişilemiyor: $destRoot"
}

$destPkgDir = Join-Path $destRoot ("Paketler\" + $releaseId)
$destZip = Join-Path $destPkgDir "TalepKontrol.zip"
$destManifest = Join-Path $destRoot "manifest.json"

Write-Host "Kaynak : $src"
Write-Host "Hedef  : $destRoot"
Write-Host "Release: $releaseId"

if ($PSCmdlet.ShouldProcess($destZip, "Copy TalepKontrol.zip")) {
    New-Item -ItemType Directory -Force -Path $destPkgDir | Out-Null
    $tmpZip = Join-Path $destPkgDir (".TalepKontrol." + [guid]::NewGuid().ToString("N") + ".tmp")
    try {
        Copy-Item -LiteralPath $srcZip -Destination $tmpZip -Force
        Move-Item -LiteralPath $tmpZip -Destination $destZip -Force
    }
    finally {
        if (Test-Path -LiteralPath $tmpZip) { Remove-Item -LiteralPath $tmpZip -Force -ErrorAction SilentlyContinue }
    }
}

if ($PSCmdlet.ShouldProcess($destManifest, "Replace manifest.json")) {
    $tmpMan = Join-Path $destRoot (".manifest." + [guid]::NewGuid().ToString("N") + ".tmp")
    try {
        Copy-Item -LiteralPath $manifestPath -Destination $tmpMan -Force
        Move-Item -LiteralPath $tmpMan -Destination $destManifest -Force
    }
    finally {
        if (Test-Path -LiteralPath $tmpMan) { Remove-Item -LiteralPath $tmpMan -Force -ErrorAction SilentlyContinue }
    }
}

if ($PruneOldPackages) {
    $packagesRoot = Join-Path $destRoot "Paketler"
    Get-ChildItem -LiteralPath $packagesRoot -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -ne $releaseId } |
        ForEach-Object {
            if ($PSCmdlet.ShouldProcess($_.FullName, "Remove old package")) {
                Remove-Item -LiteralPath $_.FullName -Recurse -Force
            }
        }
}

Write-Host "UNC yayını tamam: $releaseId"
Write-Host "Doğrulama: Kurulu PC'lerde uygulamayı kapatıp yeniden açın; son_kurulum.json sha256 eşleşmeli."

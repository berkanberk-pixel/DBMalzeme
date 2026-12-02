<#
.SYNOPSIS
  Download the latest Aktif GitHub Release and publish it to UNC.

.DESCRIPTION
  Used on a domain-joined machine (file server / ops PC) that can reach both
  GitHub and \\cedas.com\...\9-Uygulama\Aktif. Cloud-hosted runners cannot
  reach that UNC; this is the pull agent.

  Expected release tag prefix: aktif-
  Expected assets: manifest.json and TalepKontrol.zip
  (optional asset name: Paketler_<release>_TalepKontrol.zip)

.PARAMETER Repo
  owner/name (default berkanberk-pixel/DBMalzeme)

.PARAMETER DestinationAktif
  UNC Aktif root. Empty = config.json update_share.

.PARAMETER GitHubToken
  Optional PAT for private repos (or set env GITHUB_TOKEN / GH_TOKEN).
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$Repo = "berkanberk-pixel/DBMalzeme",
    [string]$DestinationAktif = "",
    [string]$GitHubToken = "",
    [string]$WorkDir = "",
    [switch]$PruneOldPackages
)

$ErrorActionPreference = "Stop"

function Get-AuthHeaders {
    param([string]$Token)
    $headers = @{
        "Accept"               = "application/vnd.github+json"
        "X-GitHub-Api-Version" = "2022-11-28"
        "User-Agent"           = "TalepKontrol-AktifSync"
    }
    if (-not [string]::IsNullOrWhiteSpace($Token)) {
        $headers["Authorization"] = "Bearer $Token"
    }
    return $headers
}

if ([string]::IsNullOrWhiteSpace($GitHubToken)) {
    if ($env:GITHUB_TOKEN) { $GitHubToken = $env:GITHUB_TOKEN }
    elseif ($env:GH_TOKEN) { $GitHubToken = $env:GH_TOKEN }
}

$headers = Get-AuthHeaders -Token $GitHubToken
$api = "https://api.github.com/repos/$Repo/releases?per_page=20"
Write-Host "Release listesi: $api"
$releases = Invoke-RestMethod -Uri $api -Headers $headers -Method Get
$aktif = $releases | Where-Object { $_.tag_name -like "aktif-*" -and -not $_.draft } | Select-Object -First 1
if (-not $aktif) {
    throw "aktif-* etiketiyle yayınlanmış Release bulunamadı ($Repo)."
}

$tag = [string]$aktif.tag_name
$releaseId = $tag.Substring("aktif-".Length)
Write-Host "Seçilen Release: $tag ($($aktif.name))"

if ([string]::IsNullOrWhiteSpace($WorkDir)) {
    $WorkDir = Join-Path $env:TEMP ("talep-aktif-sync-" + [guid]::NewGuid().ToString("N"))
}
$stage = Join-Path $WorkDir "Aktif"
$pkgDir = Join-Path $stage ("Paketler\" + $releaseId)
New-Item -ItemType Directory -Force -Path $pkgDir | Out-Null

$manifestAsset = $aktif.assets | Where-Object { $_.name -eq "manifest.json" } | Select-Object -First 1
$zipAsset = $aktif.assets | Where-Object {
    $_.name -eq "TalepKontrol.zip" -or $_.name -like "*TalepKontrol.zip"
} | Select-Object -First 1
if (-not $manifestAsset -or -not $zipAsset) {
    throw "Release varlıkları eksik (manifest.json + TalepKontrol.zip gerekli)."
}

$destManifest = Join-Path $stage "manifest.json"
$destZip = Join-Path $pkgDir "TalepKontrol.zip"

$dlHeaders = Get-AuthHeaders -Token $GitHubToken
$dlHeaders["Accept"] = "application/octet-stream"

Write-Host "İndiriliyor: $($manifestAsset.name)"
Invoke-WebRequest -Uri $manifestAsset.url -Headers $dlHeaders -OutFile $destManifest
Write-Host "İndiriliyor: $($zipAsset.name)"
Invoke-WebRequest -Uri $zipAsset.url -Headers $dlHeaders -OutFile $destZip

$syncScript = Join-Path $PSScriptRoot "Sync-AktifToUnc.ps1"
$splat = @{
    SourceAktif      = $stage
    DestinationAktif = $DestinationAktif
}
if ($PruneOldPackages) { $splat.PruneOldPackages = $true }
if ($WhatIfPreference) { $splat.WhatIf = $true }

& $syncScript @splat
Write-Host "GitHub → UNC tamam ($tag)."

<#
.SYNOPSIS
  Download the latest Aktif GitHub Release and publish it to UNC.

.DESCRIPTION
  Used on a domain-joined machine (file server / ops PC) that can reach both
  GitHub and \\cedas.com\...\9-Uygulama\Aktif. Cloud-hosted runners cannot
  reach that UNC; this is the pull agent.

  Expected release tag prefix: aktif-talep-
  Expected assets: manifest.json and TalepKontrol.zip
  (optional asset name: Paketler_<release>_TalepKontrol.zip)

  Selection order:
    1) GET /releases/latest when tag matches aktif-talep-* (GitHub Latest flag)
    2) newest published_at among non-draft aktif-talep-* releases
       (non-prerelease preferred)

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

# Turkish console messages: prefer UTF-8 so İ/ş/ğ etc. are not mojibake.
try {
    if ($PSVersionTable.PSVersion.Major -ge 6) {
        [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
    }
    else {
        $utf8 = [System.Text.Encoding]::UTF8
        [Console]::OutputEncoding = $utf8
        $OutputEncoding = $utf8
        try { chcp 65001 > $null } catch { }
    }
}
catch { }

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

function Test-AktifTalepTag {
    param([string]$TagName)
    return (-not [string]::IsNullOrWhiteSpace($TagName)) -and ($TagName -like "aktif-talep-*")
}

function Get-PublishedAtDate {
    param($Release)
    $raw = [string]$Release.published_at
    if ([string]::IsNullOrWhiteSpace($raw)) {
        $raw = [string]$Release.created_at
    }
    if ([string]::IsNullOrWhiteSpace($raw)) {
        return [datetime]::MinValue
    }
    return [datetime]::Parse($raw, [System.Globalization.CultureInfo]::InvariantCulture,
        [System.Globalization.DateTimeStyles]::RoundtripKind)
}

function Select-AktifRelease {
    param(
        [string]$RepoName,
        [hashtable]$Headers
    )

    # 1) Prefer GitHub's Latest release when it is an Aktif talep package.
    $latestUri = "https://api.github.com/repos/$RepoName/releases/latest"
    Write-Host "Latest endpoint: $latestUri"
    try {
        $latest = Invoke-RestMethod -Uri $latestUri -Headers $Headers -Method Get
        if ($latest -and -not $latest.draft -and -not $latest.prerelease -and (Test-AktifTalepTag $latest.tag_name)) {
            Write-Host "GitHub Latest eşleşti: $($latest.tag_name)"
            return $latest
        }
        if ($latest) {
            Write-Host "GitHub Latest aktif-talep-* değil ($($latest.tag_name)); listeye düşülüyor."
        }
    }
    catch {
        Write-Host "Latest endpoint alınamadı; liste + published_at kullanılacak. ($($_.Exception.Message))"
    }

    # 2) Fallback: newest published_at among non-draft aktif-talep-* (prefer non-prerelease).
    $listUri = "https://api.github.com/repos/$RepoName/releases?per_page=30"
    Write-Host "Release listesi: $listUri"
    $releases = @(Invoke-RestMethod -Uri $listUri -Headers $Headers -Method Get)
    $candidates = @(
        $releases |
            Where-Object { -not $_.draft -and (Test-AktifTalepTag $_.tag_name) }
    )
    if ($candidates.Count -eq 0) {
        return $null
    }

    $stable = @($candidates | Where-Object { -not $_.prerelease })
    if ($stable.Count -gt 0) {
        $candidates = $stable
    }

    $sorted = @(
        $candidates | Sort-Object -Property @{ Expression = { Get-PublishedAtDate $_ } } -Descending
    )
    $picked = $sorted[0]
    Write-Host "Liste yedeği (published_at): $($picked.tag_name)"
    return $picked
}

if ([string]::IsNullOrWhiteSpace($GitHubToken)) {
    if ($env:GITHUB_TOKEN) { $GitHubToken = $env:GITHUB_TOKEN }
    elseif ($env:GH_TOKEN) { $GitHubToken = $env:GH_TOKEN }
}

$headers = Get-AuthHeaders -Token $GitHubToken
$aktif = Select-AktifRelease -RepoName $Repo -Headers $headers
if (-not $aktif) {
    throw "aktif-talep-* etiketiyle yayınlanmış Release bulunamadı ($Repo)."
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

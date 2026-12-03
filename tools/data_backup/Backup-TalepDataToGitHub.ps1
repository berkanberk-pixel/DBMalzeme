<#
.SYNOPSIS
  Package Talep Kontrol / DBMalzeme UNC data folders and upload as a GitHub Release.

.DESCRIPTION
  Runs on a domain-joined Windows ops PC that can read UNC shares under
  8-Talep Kontrol (and optionally corporate_document_root). Does NOT commit
  large data into git history — Release assets only (tag data-backup-YYYYMMDD).

  Prefer this pull/push agent over stuffing CSV/SQLite into the repo.
  Aktif uygulama paketleri zaten aktif-* Release’tedir; bu betik veri klasörleridir.

  Domain often blocks api.github.com:
    -Mode PackageOnly  → stage ZIPs + manifest locally
    -Mode UploadOnly   → upload a previously staged package dir (from a host that can reach GitHub)
    -Mode Full         → package then upload (default)

.PARAMETER PathsFile
  JSON path set (default: paths.default.json next to this script).

.PARAMETER Repo
  owner/name override (default from paths file / berkanberk-pixel/DBMalzeme).

.PARAMETER GitHubToken
  PAT with contents:write for Releases (or env GITHUB_TOKEN / GH_TOKEN).
  Never commit the token. Prefer User/Machine env on the ops PC.

.PARAMETER WorkDir
  Staging directory for ZIPs + manifest.

.PARAMETER KeepWeeks
  How many data-backup-* releases to retain (0 = no prune).

.PARAMETER AllowUnconfirmed
  Include roots marked needs_halit_confirm=true without interactive check.
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidateSet('Full', 'PackageOnly', 'UploadOnly')]
    [string]$Mode = 'Full',

    [string]$PathsFile = '',
    [string]$Repo = '',
    [string]$GitHubToken = '',
    [string]$WorkDir = '',
    [string]$PackageDir = '',
    [int]$KeepWeeks = -1,
    [switch]$AllowUnconfirmed,
    [switch]$SkipPrune,
    [string]$TagDate = ''  # yyyyMMdd override for re-runs
)

$ErrorActionPreference = 'Stop'
$ScriptDir = $PSScriptRoot

function Get-AuthHeaders {
    param([string]$Token)
    $headers = @{
        'Accept'               = 'application/vnd.github+json'
        'X-GitHub-Api-Version' = '2022-11-28'
        'User-Agent'           = 'TalepKontrol-DataBackup'
    }
    if (-not [string]::IsNullOrWhiteSpace($Token)) {
        $headers['Authorization'] = "Bearer $Token"
    }
    return $headers
}

function Test-ExcludedName {
    param([string]$Name, [string[]]$Globs)
    foreach ($g in $Globs) {
        if ($Name -like $g) { return $true }
    }
    return $false
}

function Resolve-ConfigPath {
    param([string]$RepoRoot, [string]$Relative)
    $p = Join-Path $RepoRoot $Relative
    if (-not (Test-Path -LiteralPath $p)) {
        throw "config.json bulunamadı: $p"
    }
    return $p
}

function Get-RepoRoot {
    $candidate = Resolve-Path (Join-Path $ScriptDir '..\..') -ErrorAction SilentlyContinue
    if ($candidate) { return [string]$candidate.Path }
    return (Get-Location).Path
}

function New-ZipFromPaths {
    param(
        [string]$ZipPath,
        [string[]]$SourcePaths,
        [string[]]$ExcludeGlobs,
        [string[]]$ExcludePrefixes
    )
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem

    if (Test-Path -LiteralPath $ZipPath) {
        Remove-Item -LiteralPath $ZipPath -Force
    }
    $zipDir = Split-Path -Parent $ZipPath
    if (-not (Test-Path -LiteralPath $zipDir)) {
        New-Item -ItemType Directory -Force -Path $zipDir | Out-Null
    }

    $zip = [System.IO.Compression.ZipFile]::Open($ZipPath, [System.IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($root in $SourcePaths) {
            if ([string]::IsNullOrWhiteSpace($root) -or -not (Test-Path -LiteralPath $root)) {
                Write-Warning "Atlandı (yok): $root"
                continue
            }
            $rootItem = Get-Item -LiteralPath $root
            $rootFull = $rootItem.FullName.TrimEnd('\', '/')
            $rootName = $rootItem.Name

            if ($rootItem.PSIsContainer) {
                $files = Get-ChildItem -LiteralPath $rootFull -Recurse -File -Force -ErrorAction SilentlyContinue
                foreach ($f in $files) {
                    $rel = $f.FullName.Substring($rootFull.Length).TrimStart('\', '/')
                    $entryName = Join-Path $rootName $rel
                    $norm = ($entryName -replace '/', '\')
                    $skip = $false
                    foreach ($pref in $ExcludePrefixes) {
                        $p = ($pref -replace '/', '\')
                        if ($norm.StartsWith($p, [System.StringComparison]::OrdinalIgnoreCase)) {
                            $skip = $true
                            break
                        }
                    }
                    if ($skip) { continue }
                    if (Test-ExcludedName -Name $f.Name -Globs $ExcludeGlobs) {
                        Write-Host "  secret/exclude: $entryName"
                        continue
                    }
                    [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                        $zip, $f.FullName, ($entryName -replace '\\', '/'),
                        [System.IO.Compression.CompressionLevel]::Optimal
                    )
                }
            }
            else {
                if (Test-ExcludedName -Name $rootItem.Name -Globs $ExcludeGlobs) {
                    Write-Host "  secret/exclude file: $($rootItem.Name)"
                    continue
                }
                [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
                    $zip, $rootFull, $rootName,
                    [System.IO.Compression.CompressionLevel]::Optimal
                )
            }
        }
    }
    finally {
        $zip.Dispose()
    }
}

function Get-FileSha256 {
    param([string]$Path)
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Invoke-GhApi {
    param(
        [string]$Method,
        [string]$Uri,
        [hashtable]$Headers,
        [object]$Body = $null
    )
    try {
        if ($null -ne $Body) {
            $json = $Body | ConvertTo-Json -Depth 8 -Compress
            return Invoke-RestMethod -Method $Method -Uri $Uri -Headers $Headers -Body $json -ContentType 'application/json'
        }
        return Invoke-RestMethod -Method $Method -Uri $Uri -Headers $Headers
    }
    catch {
        $msg = $_.Exception.Message
        if ($msg -match 'api\.github\.com' -or $msg -match 'Unable to connect' -or $msg -match 'Forbidden' -or $msg -match 'Proxy') {
            throw @"
GitHub API erişilemedi ($Uri).
Domain sık sık api.github.com engeller.
Çözüm: -Mode PackageOnly ile ZIP üretin; ağı açık bir makinede -Mode UploadOnly -PackageDir <klasör> çalıştırın.
İsteğe bağlı: HTTPS_PROXY / kurumsal proxy; veya 'gh' CLI kurulu ve oturum açılmış olsun.
Alt hata: $msg
"@
        }
        throw
    }
}

function Find-GhExe {
    $cmd = Get-Command gh -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

function Publish-ReleaseWithGh {
    param(
        [string]$Repo,
        [string]$Tag,
        [string]$Title,
        [string]$NotesFile,
        [string[]]$AssetPaths,
        [string]$Token
    )
    $gh = Find-GhExe
    if (-not $gh) { return $false }

    $env:GH_TOKEN = $Token
    $env:GITHUB_TOKEN = $Token

    Write-Host "gh ile Release oluşturuluyor: $Tag"
    & $gh release view $Tag --repo $Repo 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "Release zaten var; varlıklar yükleniyor."
        foreach ($a in $AssetPaths) {
            & $gh release upload $Tag $a --repo $Repo --clobber
            if ($LASTEXITCODE -ne 0) { throw "gh release upload başarısız: $a" }
        }
    }
    else {
        $args = @('release', 'create', $Tag, '--repo', $Repo, '--title', $Title, '--notes-file', $NotesFile)
        $args += $AssetPaths
        & $gh @args
        if ($LASTEXITCODE -ne 0) { throw "gh release create başarısız ($Tag)." }
    }
    return $true
}

function Publish-ReleaseWithApi {
    param(
        [string]$Repo,
        [string]$Tag,
        [string]$Title,
        [string]$BodyText,
        [string[]]$AssetPaths,
        [hashtable]$Headers,
        [string]$Token
    )
    $apiBase = "https://api.github.com/repos/$Repo"
    $existing = $null
    try {
        $existing = Invoke-GhApi -Method Get -Uri "$apiBase/releases/tags/$Tag" -Headers $Headers
    }
    catch {
        $existing = $null
    }

    $existingAssets = @()
    if (-not $existing) {
        $created = Invoke-GhApi -Method Post -Uri "$apiBase/releases" -Headers $Headers -Body @{
            tag_name         = $Tag
            name             = $Title
            body             = $BodyText
            draft            = $false
            prerelease       = $false
            generate_release_notes = $false
        }
        $releaseId = $created.id
        $uploadUrlTemplate = [string]$created.upload_url
    }
    else {
        $releaseId = $existing.id
        $uploadUrlTemplate = [string]$existing.upload_url
        $existingAssets = @($existing.assets)
        Write-Host "Mevcut Release güncelleniyor id=$releaseId"
    }

    $uploadBase = ($uploadUrlTemplate -replace '\{\?name,label\}$', '')
    foreach ($asset in $AssetPaths) {
        $name = [System.IO.Path]::GetFileName($asset)
        $uri = "$uploadBase?name=$([uri]::EscapeDataString($name))"
        Write-Host "Yükleniyor (API): $name"
        $old = @($existingAssets | Where-Object { $_.name -eq $name })
        foreach ($o in $old) {
            Invoke-GhApi -Method Delete -Uri "$apiBase/releases/assets/$($o.id)" -Headers $Headers | Out-Null
        }
        $bytes = [System.IO.File]::ReadAllBytes($asset)
        $uploadHeaders = Get-AuthHeaders -Token $Token
        $uploadHeaders['Content-Type'] = 'application/zip'
        if ($name -like '*.json' -or $name -like '*.md') {
            $uploadHeaders['Content-Type'] = 'application/octet-stream'
        }
        Invoke-RestMethod -Method Post -Uri $uri -Headers $uploadHeaders -Body $bytes | Out-Null
    }
}

function Remove-OldBackupReleases {
    param(
        [string]$Repo,
        [string]$Prefix,
        [int]$Keep,
        [hashtable]$Headers
    )
    if ($Keep -le 0) { return }
    $api = "https://api.github.com/repos/$Repo/releases?per_page=50"
    $all = Invoke-GhApi -Method Get -Uri $api -Headers $Headers
    $backups = @($all | Where-Object { $_.tag_name -like "$Prefix*" -and -not $_.draft } |
        Sort-Object { $_.tag_name } -Descending)
    if ($backups.Count -le $Keep) {
        Write-Host "Prune: $($backups.Count) yedek ≤ keep $Keep"
        return
    }
    $toDelete = $backups | Select-Object -Skip $Keep
    foreach ($r in $toDelete) {
        Write-Host "Eski yedek siliniyor: $($r.tag_name)"
        if ($PSCmdlet.ShouldProcess($r.tag_name, 'Delete GitHub Release')) {
            Invoke-GhApi -Method Delete -Uri "https://api.github.com/repos/$Repo/releases/$($r.id)" -Headers $Headers | Out-Null
            # Optional: also delete tag via git locally — API delete release keeps tag sometimes
            try {
                Invoke-GhApi -Method Delete -Uri "https://api.github.com/repos/$Repo/git/refs/tags/$($r.tag_name)" -Headers $Headers | Out-Null
            }
            catch {
                Write-Warning "Tag silinemedi $($r.tag_name): $($_.Exception.Message)"
            }
        }
    }
}

# --- main ---
$RepoRoot = Get-RepoRoot
if ([string]::IsNullOrWhiteSpace($PathsFile)) {
    $PathsFile = Join-Path $ScriptDir 'paths.default.json'
}
if (-not (Test-Path -LiteralPath $PathsFile)) {
    throw "Paths file yok: $PathsFile"
}
$paths = Get-Content -LiteralPath $PathsFile -Raw -Encoding UTF8 | ConvertFrom-Json

if ([string]::IsNullOrWhiteSpace($Repo)) {
    if ($paths.repo) { $Repo = [string]$paths.repo }
    else { $Repo = 'berkanberk-pixel/DBMalzeme' }
}
$prefix = [string]$paths.release_tag_prefix
if ([string]::IsNullOrWhiteSpace($prefix)) { $prefix = 'data-backup-' }

if ($KeepWeeks -lt 0) {
    if ($null -ne $paths.retention_weeks) { $KeepWeeks = [int]$paths.retention_weeks }
    else { $KeepWeeks = 8 }
}

if ([string]::IsNullOrWhiteSpace($GitHubToken)) {
    if ($env:GITHUB_TOKEN) { $GitHubToken = $env:GITHUB_TOKEN }
    elseif ($env:GH_TOKEN) { $GitHubToken = $env:GH_TOKEN }
}

$configRel = [string]$paths.config_json_relative
$configPath = Resolve-ConfigPath -RepoRoot $RepoRoot -Relative $configRel
$cfg = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json

$stamp = if ($TagDate) { $TagDate } else { Get-Date -Format 'yyyyMMdd' }
$tag = "$prefix$stamp"
$title = "Talep Kontrol data backup $stamp"

if ([string]::IsNullOrWhiteSpace($WorkDir)) {
    $WorkDir = Join-Path $env:TEMP ("talep-data-backup-" + $stamp)
}
if ([string]::IsNullOrWhiteSpace($PackageDir)) {
    $PackageDir = Join-Path $WorkDir 'package'
}
New-Item -ItemType Directory -Force -Path $PackageDir | Out-Null

$excludeGlobs = @($paths.exclude_name_globs)
$excludePrefixes = @($paths.exclude_relative_prefixes)
$maxBytes = 1900000000
if ($paths.max_asset_bytes) { $maxBytes = [int64]$paths.max_asset_bytes }

$manifest = [ordered]@{
    schema_version = 1
    created_at     = (Get-Date).ToUniversalTime().ToString('o')
    tag            = $tag
    repo           = $Repo
    mode           = $Mode
    host           = $env:COMPUTERNAME
    user           = $env:USERNAME
    roots          = @()
    assets         = @()
    exclusions     = @{
        name_globs         = $excludeGlobs
        relative_prefixes  = $excludePrefixes
    }
    notes          = 'Secrets and Aktif packages excluded. Confirm path set with Halit before first prod run.'
}

$assetFiles = @()

if ($Mode -eq 'Full' -or $Mode -eq 'PackageOnly') {
    Write-Host "Paketleme: $PackageDir"
    foreach ($root in $paths.roots) {
        if (-not $root.enabled) {
            Write-Host "Kapalı: $($root.id)"
            continue
        }
        if ($root.needs_halit_confirm -and -not $AllowUnconfirmed) {
            Write-Warning "Atlandı (needs_halit_confirm, -AllowUnconfirmed yok): $($root.id) — $($root.notes)"
            $manifest.roots += [ordered]@{
                id      = $root.id
                status  = 'skipped_needs_halit_confirm'
                notes   = [string]$root.notes
            }
            continue
        }

        $baseKey = [string]$root.from_config
        $basePath = [string]$cfg.$baseKey
        if ([string]::IsNullOrWhiteSpace($basePath)) {
            throw "config.$baseKey boş ($($root.id))"
        }

        $sourcePaths = @()
        if ($root.child_folders -and $root.child_folders.Count -gt 0) {
            foreach ($child in $root.child_folders) {
                $sourcePaths += (Join-Path $basePath $child)
            }
        }
        else {
            $sourcePaths += $basePath
        }

        $assetName = [string]$root.asset_name
        if ([string]::IsNullOrWhiteSpace($assetName)) { $assetName = "$($root.id).zip" }
        $zipPath = Join-Path $PackageDir $assetName

        Write-Host "ZIP: $assetName ← $($sourcePaths -join '; ')"
        if ($WhatIfPreference) {
            Write-Host "WhatIf: zip oluşturulmayacak"
            continue
        }
        New-ZipFromPaths -ZipPath $zipPath -SourcePaths $sourcePaths `
            -ExcludeGlobs $excludeGlobs -ExcludePrefixes $excludePrefixes

        if (-not (Test-Path -LiteralPath $zipPath)) {
            Write-Warning "ZIP oluşmadı: $zipPath"
            continue
        }
        $len = (Get-Item -LiteralPath $zipPath).Length
        if ($len -le 22) {
            # empty zip ~22 bytes
            Write-Warning "Boş paket (kaynak yok?): $assetName — siliniyor"
            Remove-Item -LiteralPath $zipPath -Force
            $manifest.roots += [ordered]@{
                id     = $root.id
                status = 'empty_skipped'
                sources = $sourcePaths
            }
            continue
        }
        if ($len -gt $maxBytes) {
            throw "Asset $assetName $len bayt > limit $maxBytes. Klasörü bölün veya Git LFS/harici depo kullanın."
        }

        $sha = Get-FileSha256 -Path $zipPath
        $assetFiles += $zipPath
        $manifest.roots += [ordered]@{
            id      = $root.id
            status  = 'packaged'
            sources = $sourcePaths
            asset   = $assetName
            bytes   = $len
            sha256  = $sha
            notes   = [string]$root.notes
        }
        $manifest.assets += [ordered]@{
            name   = $assetName
            bytes  = $len
            sha256 = $sha
        }
    }

    $manifestPath = Join-Path $PackageDir 'backup-manifest.json'
    ($manifest | ConvertTo-Json -Depth 8) | Set-Content -LiteralPath $manifestPath -Encoding UTF8
    $assetFiles += $manifestPath

    $notesPath = Join-Path $PackageDir 'RELEASE_NOTES.md'
    $noteLines = @(
        "# $title",
        '',
        "UNC-centric weekly data backup (not git history).",
        "Host: $($env:COMPUTERNAME) / $($env:USERNAME)",
        "Created (UTC): $($manifest.created_at)",
        '',
        '## Assets',
        ''
    )
    foreach ($a in $manifest.assets) {
        $noteLines += ('- `{0}` — {1} bytes — sha256 {2}' -f $a.name, $a.bytes, $a.sha256)
    }
    $noteLines += ''
    $noteLines += 'Secrets, PAT, and `9-Uygulama\Aktif` packages are excluded.'
    $noteLines += 'Path set: tools/data_backup/paths.default.json (Halit confirm for flagged roots).'
    $noteLines | Set-Content -LiteralPath $notesPath -Encoding UTF8
    Write-Host "Manifest: $manifestPath"
}

if ($Mode -eq 'UploadOnly') {
    if (-not (Test-Path -LiteralPath $PackageDir)) {
        throw "PackageDir yok: $PackageDir"
    }
    $assetFiles = @(Get-ChildItem -LiteralPath $PackageDir -File | Where-Object {
            $_.Name -like '*.zip' -or $_.Name -eq 'backup-manifest.json'
        } | ForEach-Object { $_.FullName })
    $notesPath = Join-Path $PackageDir 'RELEASE_NOTES.md'
    if (-not (Test-Path -LiteralPath $notesPath)) {
        "# $title`n`nUploadOnly staged package." | Set-Content -LiteralPath $notesPath -Encoding UTF8
    }
}

if ($Mode -eq 'Full' -or $Mode -eq 'UploadOnly') {
    if ($WhatIfPreference) {
        Write-Host "WhatIf: Release yüklenmeyecek ($tag)"
        return
    }
    if ([string]::IsNullOrWhiteSpace($GitHubToken)) {
        throw "GitHubToken / GH_TOKEN / GITHUB_TOKEN gerekli (contents:write)."
    }
    if (-not $assetFiles -or $assetFiles.Count -eq 0) {
        throw "Yüklenecek asset yok. Önce PackageOnly veya Full paketleyin; needs_halit_confirm kökleri -AllowUnconfirmed ile açın."
    }
    if (-not $notesPath) { $notesPath = Join-Path $PackageDir 'RELEASE_NOTES.md' }
    $bodyText = Get-Content -LiteralPath $notesPath -Raw -Encoding UTF8
    $headers = Get-AuthHeaders -Token $GitHubToken

    $usedGh = $false
    try {
        $usedGh = Publish-ReleaseWithGh -Repo $Repo -Tag $tag -Title $title `
            -NotesFile $notesPath -AssetPaths $assetFiles -Token $GitHubToken
    }
    catch {
        Write-Warning "gh yolu başarısız, REST deneniyor: $($_.Exception.Message)"
        $usedGh = $false
    }
    if (-not $usedGh) {
        Publish-ReleaseWithApi -Repo $Repo -Tag $tag -Title $title -BodyText $bodyText `
            -AssetPaths $assetFiles -Headers $headers -Token $GitHubToken
    }
    Write-Host "Release yayınlandı: https://github.com/$Repo/releases/tag/$tag"

    if (-not $SkipPrune -and $KeepWeeks -gt 0) {
        try {
            Remove-OldBackupReleases -Repo $Repo -Prefix $prefix -Keep $KeepWeeks -Headers $headers
        }
        catch {
            Write-Warning "Prune atlandı (API?): $($_.Exception.Message)"
        }
    }
}
else {
    Write-Host "PackageOnly tamam. Upload için (GitHub erişimi olan makinede):"
    Write-Host "  powershell -File tools\data_backup\Backup-TalepDataToGitHub.ps1 -Mode UploadOnly -PackageDir '$PackageDir'"
}

Write-Host "Bitti ($Mode)."

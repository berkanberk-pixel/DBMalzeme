# Aktif UNC — Halit one-time setup (ops runbook)

Merge that enabled CI: `d2abb76694daf568b2980e2e0a7939852daf3342` (PR #22).  
Cloud agents **cannot** set repository Actions variables, secrets, or self-hosted runner
registration tokens (GitHub API returns 403 for the integration token). Halit (repo admin)
must run the steps below once on a domain-joined Windows machine that already has write
ACL to `...\9-Uygulama\Aktif`. Do **not** invent or paste UNC passwords into GitHub.

Preferred path for day-1: **scheduled pull agent** (B). Self-hosted runner (A) is optional.

Default UNC target (from `config.json` `update_share`):

`\\cedas.com\paylasim\GM_Planlama_Tesis_Direktorlugu\MALZEME YÖNETİMİ MÜDÜRLÜĞÜ\3 - Müdürlük Ortak Alan\1-Ortak Döküman Alanı\8-Talep Kontrol\9-Uygulama\Aktif`

---

## Checklist (copy/paste)

| # | Adım | Kim | Durum |
|---|---|---|---|
| 1 | Confirm Actions run on `main` created Release `aktif-*` with `manifest.json` + `TalepKontrol.zip` | Halit | |
| 2 | Create fine-grained or classic PAT (`contents: read` on `berkanberk-pixel/DBMalzeme`) — store only on the domain PC, not in chat | Halit | |
| 3 | Clone or sync repo scripts onto domain PC (or copy `tools\aktif_publish\*.ps1`) | Halit | |
| 4 | One-shot dry test: `Sync-AktifFromGitHub.ps1 -WhatIf` then real sync | Halit | |
| 5 | Schedule Task Scheduler job (every 15–30 min) | Halit | |
| 6 | *(Optional)* Set repo variables + register self-hosted runner if using path A | Halit | |
| 7 | Verify client: close/reopen Talep Kontrol → `son_kurulum.json` SHA = UNC manifest | Halit | |

---

## Path B — scheduled GitHub → UNC pull (recommended)

### B1. GitHub token on the domain PC only

1. GitHub → Settings → Developer settings → Personal access tokens.
2. Fine-grained: resource owner of the repo, repository `DBMalzeme`, permission **Contents: Read**.
3. On the domain PC (not in repo secrets unless you later choose path A):

```powershell
[Environment]::SetEnvironmentVariable('GH_TOKEN', '<PAT>', 'User')
# or Machine if the scheduled task runs as a service account that can read Machine env
```

Do not commit the PAT. Do not put SMB passwords in GitHub.

### B2. Scripts location

```powershell
git clone https://github.com/berkanberk-pixel/DBMalzeme.git C:\TalepKontrol-ops
# or update: git -C C:\TalepKontrol-ops pull
```

### B3. One-time manual publish

```powershell
cd C:\TalepKontrol-ops
powershell -ExecutionPolicy Bypass -File tools\aktif_publish\Sync-AktifFromGitHub.ps1 -PruneOldPackages
```

Optional explicit UNC (same shape as `update_share`):

```powershell
powershell -ExecutionPolicy Bypass -File tools\aktif_publish\Sync-AktifFromGitHub.ps1 `
  -DestinationAktif '\\cedas.com\paylasim\...\8-Talep Kontrol\9-Uygulama\Aktif' `
  -PruneOldPackages
```

### B4. Task Scheduler (every 15 minutes)

Run as a domain user that already can **write** Aktif and **read** GitHub.

```powershell
$action = New-ScheduledTaskAction `
  -Execute 'powershell.exe' `
  -Argument '-NoProfile -ExecutionPolicy Bypass -File C:\TalepKontrol-ops\tools\aktif_publish\Sync-AktifFromGitHub.ps1 -PruneOldPackages'
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration ([TimeSpan]::MaxValue)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName 'TalepKontrol-Aktif-Sync' -Action $action -Trigger $trigger -Settings $settings -Description 'Pull latest aktif-* GitHub Release to UNC Aktif'
```

Ensure the task user’s environment has `GH_TOKEN` (or pass `-GitHubToken` via a secured local script wrapper — never commit the token).

---

## Path A — self-hosted Actions runner (optional)

Use when you want merge-to-main to push UNC in the same workflow (`publish-unc` job).

### A1. Repository variables (admin UI or admin `gh`)

Cloud agent token cannot set these (403). Halit:

```bash
gh variable set AKTIF_UNC_SELF_HOSTED --body true --repo berkanberk-pixel/DBMalzeme
# optional override; empty = config.json update_share
gh variable set AKTIF_UNC_ROOT --body '\\cedas.com\paylasim\...\9-Uygulama\Aktif' --repo berkanberk-pixel/DBMalzeme
```

Or: Repo → Settings → Secrets and variables → Actions → Variables.

| Variable | Value |
|---|---|
| `AKTIF_UNC_SELF_HOSTED` | `true` |
| `AKTIF_UNC_ROOT` | *(optional)* full Aktif UNC; else `update_share` |

No SMB username/password secret is required if the runner identity already has NTFS/SMB write to Aktif.

### A2. Register Windows runner with labels

On the domain PC (admin):

1. Repo → Settings → Actions → Runners → New self-hosted runner → Windows.
2. Or: `gh api -X POST repos/berkanberk-pixel/DBMalzeme/actions/runners/registration-token` (admin token).
3. Install per GitHub instructions; configure labels exactly:

`self-hosted`, `Windows`, `cedas`

4. Start the runner service under an account that can write the Aktif UNC.

Workflow job `publish-unc` uses `runs-on: [self-hosted, Windows, cedas]` and only runs when `vars.AKTIF_UNC_SELF_HOSTED == 'true'` (or manual `workflow_dispatch` with `publish_unc`).

---

## After first sync — client check

1. On a PC with Talep Kontrol installed: fully quit → reopen shortcut.
2. Win+R → `%LOCALAPPDATA%\TalepKontrol\Guncelleme\son_kurulum.json`
3. `sha256` must equal UNC `Aktif\manifest.json` → `sha256`.
4. Log: `%LOCALAPPDATA%\TalepKontrol\Guncelleme\guncelleme.log` → `guncellendi` / `guncel`.

---

## What this cloud agent already did / could not do

| Item | Result |
|---|---|
| Merge PR #22, delete feature branch | Done — merge `d2abb76694daf568b2980e2e0a7939852daf3342` |
| CI build + Release on `main` | Triggered by merge |
| Set `AKTIF_UNC_*` variables | **Blocked** — integration token 403 |
| Create runner registration token | **Blocked** — 403 |
| Reach `\\cedas.com\...` | **Impossible** from cloud runner |
| Invent UNC credentials | **Not done** (forbidden) |

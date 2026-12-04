# -*- coding: utf-8 -*-
"""In-app GitHub ↔ UNC Aktif dual-source sync (admin PC).

Compares UNC Aktif manifest with the latest GitHub Release tagged aktif-*.
Applies whichever is newer (published_at / sha256 / release_id) onto UNC, then
clients keep using the existing otomatik_guncelleyici / package-update path.

Token stays machine-local — DPAPI on Windows, local Secrets pad otherwise
(same protect helpers as Hermes). Never write the PAT to config, UNC, logs, or
API responses (hint only).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import hermes_ai as _sec

PRODUCT = 'Talep Kontrol'
SECRET_NAME = 'github_aktif_pat'
DEFAULT_REPO = 'berkanberk-pixel/DBMalzeme'
TAG_PREFIX = 'aktif-'
API_VERSION = '2022-11-28'
USER_AGENT = 'TalepKontrol-AktifGitHubPull/1.0'
HINT_RE = re.compile(r'[A-Za-z0-9_\-]{4}\Z')
RELEASE_ID_RE = re.compile(r'[A-Za-z0-9_-]{1,100}\Z')


def userdata_root() -> Path:
    return _sec.userdata_root()


def profile_dir(root: Path | None = None) -> Path:
    base = root or userdata_root()
    return base / 'GitHubAktif'


def secrets_dir(root: Path | None = None) -> Path:
    return _sec.secrets_dir(root)


def profile_path(root: Path | None = None) -> Path:
    return profile_dir(root) / 'profile.json'


def secret_blob_path(root: Path | None = None) -> Path:
    return secrets_dir(root) / f'{SECRET_NAME}.dpapi'


def last_result_path(root: Path | None = None) -> Path:
    return profile_dir(root) / 'last_result.json'


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name('.' + path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _atomic_write_json(path: Path, payload: dict) -> None:
    raw = (json.dumps(payload, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    _atomic_write_bytes(path, raw)


def secret_hint(plain: str) -> str:
    text = str(plain or '').strip()
    if len(text) < 4:
        return ''
    tail = text[-4:]
    return tail if HINT_RE.fullmatch(tail) else ''


def read_secret_store(root: Path | None = None) -> str:
    path = secret_blob_path(root)
    if not path.is_file():
        return _sec.secret_store_for_blob(None)
    try:
        return _sec.secret_store_for_blob(path.read_bytes()[:8])
    except OSError:
        return _sec.secret_store_for_blob(None)


def save_secret(plain: str, root: Path | None = None) -> str:
    text = str(plain or '').strip()
    if not text:
        raise ValueError('GitHub jetonu boş olamaz.')
    if len(text) > 8192:
        raise ValueError('GitHub jetonu çok uzun.')
    blob = _sec.protect_secret(text)
    _atomic_write_bytes(secret_blob_path(root), blob)
    return secret_hint(text)


def clear_secret(root: Path | None = None) -> None:
    path = secret_blob_path(root)
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        raise OSError(f'GitHub jetonu silinemedi: {exc}') from exc


def read_secret(root: Path | None = None) -> str:
    path = secret_blob_path(root)
    if not path.is_file():
        return ''
    return _sec.unprotect_secret(path.read_bytes())


def default_profile() -> dict:
    return {
        'schema': 1,
        'product': PRODUCT,
        'repo': DEFAULT_REPO,
        'hasSecret': False,
        'secretHint': '',
        'secretStore': _sec.secret_store_for_blob(None),
        'pruneOldPackages': True,
        'lastCompareUtc': '',
        'lastPreferred': '',
        'lastMessage': '',
        'lastSyncedReleaseId': '',
        'lastSyncedSha256': '',
        'updatedUtc': '',
    }


def load_profile(root: Path | None = None) -> dict:
    path = profile_path(root)
    base = default_profile()
    if not path.is_file():
        base['hasSecret'] = secret_blob_path(root).is_file()
        base['secretStore'] = read_secret_store(root)
        return base
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        base['hasSecret'] = secret_blob_path(root).is_file()
        base['secretStore'] = read_secret_store(root)
        return base
    if not isinstance(data, dict):
        return base
    out = {**base, **{k: data.get(k, base[k]) for k in base}}
    out.pop('token', None)
    out.pop('apiKey', None)
    out.pop('pat', None)
    out['hasSecret'] = secret_blob_path(root).is_file()
    out['secretStore'] = read_secret_store(root)
    out['repo'] = str(out.get('repo') or DEFAULT_REPO).strip() or DEFAULT_REPO
    out['pruneOldPackages'] = bool(out.get('pruneOldPackages', True))
    return out


def save_profile(payload: dict | None = None, *, root: Path | None = None, token: str | None = None) -> dict:
    current = load_profile(root)
    body = payload if isinstance(payload, dict) else {}
    repo = str(body.get('repo') or current.get('repo') or DEFAULT_REPO).strip() or DEFAULT_REPO
    if '/' not in repo or repo.count('/') != 1:
        raise ValueError('Repo owner/name biçiminde olmalı (örn. berkanberk-pixel/DBMalzeme).')
    prune = body.get('pruneOldPackages')
    if prune is None:
        prune = current.get('pruneOldPackages', True)

    hint = str(current.get('secretHint') or '')
    has_secret = secret_blob_path(root).is_file()
    if token is not None:
        key = str(token).strip()
        if key:
            hint = save_secret(key, root)
            has_secret = True
    if body.get('clearSecret') is True:
        clear_secret(root)
        hint = ''
        has_secret = False

    profile = {
        'schema': 1,
        'product': PRODUCT,
        'repo': repo,
        'hasSecret': has_secret,
        'secretHint': hint if has_secret else '',
        'secretStore': read_secret_store(root),
        'pruneOldPackages': bool(prune),
        'lastCompareUtc': current.get('lastCompareUtc') or '',
        'lastPreferred': current.get('lastPreferred') or '',
        'lastMessage': current.get('lastMessage') or '',
        'lastSyncedReleaseId': current.get('lastSyncedReleaseId') or '',
        'lastSyncedSha256': current.get('lastSyncedSha256') or '',
        'updatedUtc': datetime.now(timezone.utc).isoformat(),
    }
    _atomic_write_json(profile_path(root), profile)
    return public_status(root)


def public_status(root: Path | None = None) -> dict:
    profile = load_profile(root)
    return {
        'repo': profile.get('repo') or DEFAULT_REPO,
        'hasSecret': bool(profile.get('hasSecret')),
        'secretHint': profile.get('secretHint') or '',
        'secretStore': profile.get('secretStore') or '',
        'pruneOldPackages': bool(profile.get('pruneOldPackages', True)),
        'lastCompareUtc': profile.get('lastCompareUtc') or '',
        'lastPreferred': profile.get('lastPreferred') or '',
        'lastMessage': profile.get('lastMessage') or '',
        'lastSyncedReleaseId': profile.get('lastSyncedReleaseId') or '',
        'lastSyncedSha256': profile.get('lastSyncedSha256') or '',
        'updatedUtc': profile.get('updatedUtc') or '',
        'note': (
            'GitHub PAT yalnız bu PC’de DPAPI/Secrets altındadır. '
            'Çekme UNC↔GitHub karşılaştırır; daha yeni olan UNC’ye yazılır; '
            'istemci kurulum mevcut package-update yolunu kullanır.'
        ),
    }


def _parse_iso(value: Any) -> datetime | None:
    text = str(value or '').strip()
    if not text:
        return None
    try:
        if text.endswith('Z'):
            text = text[:-1] + '+00:00'
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _candidate(
    *,
    source: str,
    release_id: str = '',
    sha256: str = '',
    published_at: str = '',
    size_bytes: int | None = None,
    package: str = '',
    tag: str = '',
    reachable: bool = False,
    error: str = '',
    extra: dict | None = None,
) -> dict:
    out = {
        'source': source,
        'releaseId': str(release_id or '').strip(),
        'sha256': str(sha256 or '').strip().lower(),
        'publishedAt': str(published_at or '').strip(),
        'sizeBytes': size_bytes if type(size_bytes) is int else None,
        'package': str(package or '').strip(),
        'tag': str(tag or '').strip(),
        'reachable': bool(reachable),
        'error': str(error or ''),
    }
    if extra:
        out.update(extra)
    return out


def pick_newer(unc: dict | None, github: dict | None) -> dict:
    """Choose newer of UNC vs GitHub by sha / published_at / release_id.

    Returns preferred ('unc'|'github'|'equal'|'none'|'ambiguous'), reason, and winners.
    """
    unc_ok = bool(unc and unc.get('reachable') and unc.get('releaseId') and not unc.get('error'))
    gh_ok = bool(github and github.get('reachable') and github.get('releaseId') and not github.get('error'))
    if not unc_ok and not gh_ok:
        return {'preferred': 'none', 'reason': 'kaynak_yok', 'applySource': None}
    if not unc_ok:
        return {'preferred': 'github', 'reason': 'yalniz_github', 'applySource': 'github'}
    if not gh_ok:
        return {'preferred': 'unc', 'reason': 'yalniz_unc', 'applySource': 'unc'}

    u_sha = (unc.get('sha256') or '').lower()
    g_sha = (github.get('sha256') or '').lower()
    u_rel = unc.get('releaseId') or ''
    g_rel = github.get('releaseId') or ''

    if u_sha and g_sha and u_sha == g_sha:
        return {'preferred': 'equal', 'reason': 'ayni_sha', 'applySource': 'unc'}
    if u_rel and g_rel and u_rel == g_rel and u_sha and g_sha and u_sha != g_sha:
        # Same release id but different hash → prefer GitHub artifact (refresh UNC).
        return {'preferred': 'github', 'reason': 'ayni_release_farkli_sha', 'applySource': 'github'}

    u_ts = _parse_iso(unc.get('publishedAt'))
    g_ts = _parse_iso(github.get('publishedAt'))
    if u_ts and g_ts:
        if g_ts > u_ts:
            return {'preferred': 'github', 'reason': 'github_published_daha_yeni', 'applySource': 'github'}
        if u_ts > g_ts:
            return {'preferred': 'unc', 'reason': 'unc_published_daha_yeni', 'applySource': 'unc'}
        # Equal timestamps, different sha/release → prefer GitHub (CI publish clock).
        if u_sha != g_sha or u_rel != g_rel:
            return {'preferred': 'github', 'reason': 'ayni_zaman_github', 'applySource': 'github'}
        return {'preferred': 'equal', 'reason': 'ayni_zaman_ayni_kimlik', 'applySource': 'unc'}

    if g_ts and not u_ts:
        return {'preferred': 'github', 'reason': 'yalniz_github_tarih', 'applySource': 'github'}
    if u_ts and not g_ts:
        return {'preferred': 'unc', 'reason': 'yalniz_unc_tarih', 'applySource': 'unc'}

    if u_rel == g_rel:
        return {'preferred': 'equal', 'reason': 'ayni_release_tarih_yok', 'applySource': 'unc'}
    # No reliable chronology (talep-<hex> is not ordered).
    return {
        'preferred': 'ambiguous',
        'reason': 'tarih_yok_farkli_release',
        'applySource': None,
    }


def read_unc_candidate(aktif_root: Path | None) -> dict:
    if aktif_root is None:
        return _candidate(source='unc', error='update_share / Aktif kökü yok')
    try:
        manifest_path = Path(aktif_root) / 'manifest.json'
        if not manifest_path.is_file():
            return _candidate(source='unc', error=f'manifest yok: {manifest_path}')
        data = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
        return _candidate(
            source='unc',
            release_id=str(data.get('release_id') or ''),
            sha256=str(data.get('sha256') or ''),
            published_at=str(data.get('published_utc') or data.get('published_at') or ''),
            size_bytes=data.get('size_bytes') if type(data.get('size_bytes')) is int else None,
            package=str(data.get('package') or ''),
            reachable=True,
            extra={'manifestPath': str(manifest_path)},
        )
    except Exception as exc:
        return _candidate(source='unc', error=str(exc))


def _api_headers(token: str, *, accept: str = 'application/vnd.github+json') -> dict:
    headers = {
        'Accept': accept,
        'X-GitHub-Api-Version': API_VERSION,
        'User-Agent': USER_AGENT,
    }
    if token:
        headers['Authorization'] = 'Bearer ' + token
    return headers


def _http_json(url: str, *, headers: dict, timeout: float = 45.0) -> Any:
    req = urllib.request.Request(url, headers=headers, method='GET')
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        return json.loads(raw.decode('utf-8'))


def is_dns_or_name_resolution_error(exc_or_text) -> bool:
    """True for Windows DNS 11001 / getaddrinfo failures (soft: still use UNC)."""
    text = str(exc_or_text or '')
    low = text.casefold()
    markers = (
        '11001',
        'getaddrinfo',
        'name or service not known',
        'nodename nor servname',
        'temporary failure in name resolution',
        'gaierror',
        'failed to resolve',
        'nameresolutionfailure',
        'no such host is known',
        'dns',
    )
    if any(m in low for m in markers):
        # Avoid treating HTTP 4xx bodies that casually mention "dns" — require host/resolve context
        # except for the hard WinError / gaierror codes above.
        if '11001' in low or 'getaddrinfo' in low or 'gaierror' in low or 'no such host' in low:
            return True
        if 'resolve' in low or 'name resolution' in low or 'nodename' in low:
            return True
        if 'dns' in low and ('fail' in low or 'error' in low or 'eriş' in low or 'unreachable' in low):
            return True
    win = getattr(exc_or_text, 'winerror', None)
    if win == 11001:
        return True
    errno = getattr(exc_or_text, 'errno', None)
    # EAI_NONAME / common POSIX name errors
    if errno in (8, -2, -3, 11001):
        return True
    return False


def _download_asset(url: str, dest: Path, *, token: str, timeout: float = 300.0) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name('.' + dest.name + '.' + uuid.uuid4().hex + '.tmp')
    headers = _api_headers(token, accept='application/octet-stream')
    req = urllib.request.Request(url, headers=headers, method='GET')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, tmp.open('wb') as out:
            shutil.copyfileobj(resp, out)
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


def fetch_latest_aktif_release(
    *,
    repo: str,
    token: str,
    transport: Callable | None = None,
) -> dict:
    """Return GitHub candidate + raw assets metadata for aktif-* latest non-draft."""
    transport = transport or _http_json
    api = f'https://api.github.com/repos/{repo}/releases?per_page=20'
    try:
        releases = transport(api, headers=_api_headers(token))
    except urllib.error.HTTPError as exc:
        body = ''
        try:
            body = exc.read().decode('utf-8', 'replace')[:200]
        except Exception:
            body = ''
        return _candidate(source='github', error=f'HTTP {exc.code}: {body or exc.reason}')
    except Exception as exc:
        err = str(exc)
        if is_dns_or_name_resolution_error(exc) or is_dns_or_name_resolution_error(err):
            err = f'DNS/ad çözümleme başarısız (11001): {err}'
        return _candidate(source='github', error=err)

    if not isinstance(releases, list):
        return _candidate(source='github', error='Release listesi beklenen biçimde değil.')

    chosen = None
    for item in releases:
        if not isinstance(item, dict):
            continue
        tag = str(item.get('tag_name') or '')
        if item.get('draft'):
            continue
        if tag.startswith(TAG_PREFIX):
            chosen = item
            break
    if chosen is None:
        return _candidate(source='github', error=f'{TAG_PREFIX}* Release bulunamadı ({repo}).')

    tag = str(chosen.get('tag_name') or '')
    release_id = tag[len(TAG_PREFIX):] if tag.startswith(TAG_PREFIX) else ''
    assets = chosen.get('assets') if isinstance(chosen.get('assets'), list) else []
    manifest_asset = next((a for a in assets if isinstance(a, dict) and a.get('name') == 'manifest.json'), None)
    zip_asset = next(
        (
            a for a in assets
            if isinstance(a, dict) and (
                a.get('name') == 'TalepKontrol.zip'
                or str(a.get('name') or '').endswith('TalepKontrol.zip')
            )
        ),
        None,
    )
    published = str(chosen.get('published_at') or chosen.get('created_at') or '')
    sha = ''
    size = None
    package = ''
    # Prefer values from release-side manifest when we can; otherwise fill after download.
    extra = {
        'htmlUrl': str(chosen.get('html_url') or ''),
        'name': str(chosen.get('name') or ''),
        'manifestAssetUrl': str((manifest_asset or {}).get('url') or ''),
        'zipAssetUrl': str((zip_asset or {}).get('url') or ''),
        'manifestAssetName': str((manifest_asset or {}).get('name') or ''),
        'zipAssetName': str((zip_asset or {}).get('name') or ''),
        'prerelease': bool(chosen.get('prerelease')),
    }
    if not manifest_asset or not zip_asset:
        return _candidate(
            source='github',
            release_id=release_id,
            published_at=published,
            tag=tag,
            reachable=False,
            error='Release varlıkları eksik (manifest.json + TalepKontrol.zip).',
            extra=extra,
        )
    return _candidate(
        source='github',
        release_id=release_id,
        sha256=sha,
        published_at=published,
        size_bytes=size,
        package=package,
        tag=tag,
        reachable=True,
        extra=extra,
    )


def _load_staged_manifest(stage_aktif: Path) -> dict:
    data = json.loads((stage_aktif / 'manifest.json').read_text(encoding='utf-8-sig'))
    release_id = str(data.get('release_id') or '').strip()
    package = str(data.get('package') or '').replace('\\', '/').strip()
    sha = str(data.get('sha256') or '').strip().lower()
    size = data.get('size_bytes')
    if not release_id or not RELEASE_ID_RE.fullmatch(release_id):
        raise ValueError('GitHub manifest.release_id geçersiz.')
    parts = package.split('/')
    if len(parts) != 3 or parts[0] != 'Paketler' or parts[1] != release_id or parts[2] != 'TalepKontrol.zip':
        raise ValueError('GitHub manifest.package yolu geçersiz.')
    if not re.fullmatch(r'[a-f0-9]{64}', sha):
        raise ValueError('GitHub manifest.sha256 geçersiz.')
    if type(size) is not int or size <= 0:
        raise ValueError('GitHub manifest.size_bytes geçersiz.')
    zip_path = stage_aktif / 'Paketler' / release_id / 'TalepKontrol.zip'
    if not zip_path.is_file():
        raise ValueError('Staged ZIP yok.')
    actual_size = zip_path.stat().st_size
    if actual_size != size:
        raise ValueError(f'ZIP boyutu uyuşmuyor (dosya={actual_size}, manifest={size}).')
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    if digest != sha:
        raise ValueError(f'ZIP SHA-256 uyuşmuyor (dosya={digest[:12]}…, manifest={sha[:12]}…).')
    return {
        'release_id': release_id,
        'package': package,
        'sha256': sha,
        'size_bytes': size,
        'published_utc': str(data.get('published_utc') or data.get('published_at') or ''),
        'zip_path': zip_path,
        'manifest_path': stage_aktif / 'manifest.json',
        'raw': data,
    }


def sync_stage_to_unc(
    stage_aktif: Path,
    destination_aktif: Path,
    *,
    prune_old_packages: bool = True,
) -> dict:
    """Python port of Sync-AktifToUnc.ps1 — zip first, then manifest; optional prune."""
    meta = _load_staged_manifest(stage_aktif)
    dest_root = Path(destination_aktif)
    if not dest_root.exists():
        raise OSError(f'UNC Aktif erişilemiyor: {dest_root}')
    dest_pkg = dest_root / 'Paketler' / meta['release_id']
    dest_zip = dest_pkg / 'TalepKontrol.zip'
    dest_manifest = dest_root / 'manifest.json'
    dest_pkg.mkdir(parents=True, exist_ok=True)

    tmp_zip = dest_pkg / ('.TalepKontrol.' + uuid.uuid4().hex + '.tmp')
    try:
        shutil.copy2(meta['zip_path'], tmp_zip)
        os.replace(tmp_zip, dest_zip)
    finally:
        tmp_zip.unlink(missing_ok=True)

    tmp_man = dest_root / ('.manifest.' + uuid.uuid4().hex + '.tmp')
    try:
        shutil.copy2(meta['manifest_path'], tmp_man)
        os.replace(tmp_man, dest_manifest)
    finally:
        tmp_man.unlink(missing_ok=True)

    removed: list[str] = []
    if prune_old_packages:
        packages_root = dest_root / 'Paketler'
        if packages_root.is_dir():
            for entry in packages_root.iterdir():
                if entry.is_dir() and entry.name != meta['release_id']:
                    shutil.rmtree(entry, ignore_errors=True)
                    removed.append(entry.name)
    return {
        'releaseId': meta['release_id'],
        'sha256': meta['sha256'],
        'sizeBytes': meta['size_bytes'],
        'destinationAktif': str(dest_root),
        'packagePath': str(dest_zip),
        'pruned': removed,
    }


def download_release_to_stage(
    github: dict,
    *,
    token: str,
    work_dir: Path | None = None,
) -> Path:
    """Download manifest + zip into a temp Aktif tree; return stage Aktif path."""
    if not github.get('manifestAssetUrl') or not github.get('zipAssetUrl'):
        raise ValueError('GitHub asset URL eksik.')
    base = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix='talep-aktif-gh-'))
    stage = base / 'Aktif'
    # release_id from tag; confirm after reading manifest
    release_guess = str(github.get('releaseId') or 'pending')
    pkg_dir = stage / 'Paketler' / release_guess
    pkg_dir.mkdir(parents=True, exist_ok=True)
    dest_manifest = stage / 'manifest.json'
    dest_zip = pkg_dir / 'TalepKontrol.zip'
    _download_asset(str(github['manifestAssetUrl']), dest_manifest, token=token)
    _download_asset(str(github['zipAssetUrl']), dest_zip, token=token)

    # If manifest release_id differs from tag suffix, move zip into correct folder.
    data = json.loads(dest_manifest.read_text(encoding='utf-8-sig'))
    release_id = str(data.get('release_id') or '').strip()
    if release_id and release_id != release_guess:
        final_dir = stage / 'Paketler' / release_id
        final_dir.mkdir(parents=True, exist_ok=True)
        final_zip = final_dir / 'TalepKontrol.zip'
        if dest_zip.is_file():
            os.replace(dest_zip, final_zip)
        try:
            pkg_dir.rmdir()
        except OSError:
            pass
    return stage


def enrich_github_from_stage(github: dict, stage_aktif: Path) -> dict:
    meta = _load_staged_manifest(stage_aktif)
    out = dict(github)
    out['releaseId'] = meta['release_id']
    out['sha256'] = meta['sha256']
    out['sizeBytes'] = meta['size_bytes']
    out['package'] = meta['package']
    if meta['published_utc']:
        out['publishedAt'] = meta['published_utc']
    out['reachable'] = True
    out['error'] = ''
    return out


def compare_sources(
    *,
    aktif_root: Path | None,
    root: Path | None = None,
    token: str | None = None,
    transport: Callable | None = None,
    download_for_compare: bool = False,
) -> dict:
    """Compare UNC vs GitHub without writing UNC (unless download_for_compare for sha)."""
    profile = load_profile(root)
    unc = read_unc_candidate(aktif_root)
    secret = token if token is not None else read_secret(root)
    github: dict
    stage: Path | None = None
    if not secret:
        github = _candidate(source='github', error='Kayıtlı GitHub jetonu yok.')
    else:
        github = fetch_latest_aktif_release(repo=profile['repo'], token=secret, transport=transport)
        if github.get('reachable') and download_for_compare and github.get('manifestAssetUrl'):
            try:
                stage = download_release_to_stage(github, token=secret)
                github = enrich_github_from_stage(github, stage)
            except Exception as exc:
                github = _candidate(
                    source='github',
                    release_id=github.get('releaseId') or '',
                    published_at=github.get('publishedAt') or '',
                    tag=github.get('tag') or '',
                    reachable=False,
                    error=f'İndirme/doğrulama: {exc}',
                    extra={k: github.get(k) for k in (
                        'htmlUrl', 'name', 'manifestAssetUrl', 'zipAssetUrl',
                        'manifestAssetName', 'zipAssetName', 'prerelease',
                    ) if github.get(k) is not None},
                )
    decision = pick_newer(unc, github)
    result = {
        'unc': unc,
        'github': {k: v for k, v in github.items() if k not in ('manifestAssetUrl', 'zipAssetUrl') or True},
        # Keep URLs server-side only in sync path; strip from public compare below.
        'decision': decision,
        'repo': profile.get('repo') or DEFAULT_REPO,
        'hasSecret': bool(secret),
        'comparedUtc': datetime.now(timezone.utc).isoformat(),
        '_stage': str(stage) if stage else '',
        '_token_present': bool(secret),
    }
    return result


def public_compare(result: dict) -> dict:
    """Strip download URLs / secrets from a compare/sync result for API/UI."""
    def scrub(side: dict | None) -> dict:
        if not isinstance(side, dict):
            return {}
        keep = {
            'source', 'releaseId', 'sha256', 'publishedAt', 'sizeBytes', 'package',
            'tag', 'reachable', 'error', 'htmlUrl', 'name', 'prerelease', 'manifestPath',
        }
        return {k: side.get(k) for k in keep if k in side}

    decision = result.get('decision') or {}
    return {
        'unc': scrub(result.get('unc')),
        'github': scrub(result.get('github')),
        'preferred': decision.get('preferred'),
        'reason': decision.get('reason'),
        'applySource': decision.get('applySource'),
        'repo': result.get('repo') or DEFAULT_REPO,
        'hasSecret': bool(result.get('hasSecret')),
        'comparedUtc': result.get('comparedUtc') or '',
        'synced': bool(result.get('synced')),
        'sync': result.get('sync'),
        'message': result.get('message') or '',
        'forced': bool(result.get('forced')),
    }


def check_and_sync(
    *,
    aktif_root: Path | None,
    root: Path | None = None,
    force_github: bool = False,
    prune_old_packages: bool | None = None,
    transport: Callable | None = None,
    dry_run: bool = False,
) -> dict:
    """Compare UNC vs GitHub; if GitHub newer (or force), publish to UNC.

    Does not install locally — caller uses package_update_status / apply.
    """
    profile = load_profile(root)
    if prune_old_packages is None:
        prune_old_packages = bool(profile.get('pruneOldPackages', True))
    secret = read_secret(root)
    if not secret:
        raise ValueError('GitHub jetonu kayıtlı değil. Önce Veri Merkezi → Aktif Paket’ten PAT kaydedin.')
    if aktif_root is None:
        raise ValueError('update_share / Aktif kökü yapılandırılmamış.')

    unc = read_unc_candidate(aktif_root)
    github = fetch_latest_aktif_release(repo=profile['repo'], token=secret, transport=transport)
    if not github.get('reachable'):
        raise RuntimeError(github.get('error') or 'GitHub Release okunamadı.')

    stage = download_release_to_stage(github, token=secret)
    try:
        github = enrich_github_from_stage(github, stage)
        decision = pick_newer(unc, github)
        preferred = decision.get('preferred')
        apply_source = decision.get('applySource')
        synced = False
        sync_info = None
        message = ''

        should_write = False
        if force_github:
            should_write = True
            preferred = 'github'
            apply_source = 'github'
            decision = {**decision, 'preferred': 'github', 'reason': 'zorla_github', 'applySource': 'github'}
            message = 'Yönetici zorla GitHub → UNC istedi.'
        elif preferred == 'github' and apply_source == 'github':
            should_write = True
            message = 'GitHub daha yeni; UNC güncelleniyor.'
        elif preferred == 'unc':
            message = 'UNC daha yeni veya eşit sayıldı; GitHub yazılmadı.'
        elif preferred == 'equal':
            message = 'UNC ve GitHub aynı (sha/release); yazma yok.'
        elif preferred == 'ambiguous':
            message = (
                'UNC ile GitHub karşılaştırılamadı (published_at yok, farklı release_id). '
                'Gerekirse «GitHub’ı zorla yaz» kullanın.'
            )
        else:
            message = f'Karar: {preferred} ({decision.get("reason")}).'

        if should_write and not dry_run:
            sync_info = sync_stage_to_unc(
                stage,
                Path(aktif_root),
                prune_old_packages=prune_old_packages,
            )
            synced = True
            message = (
                f'UNC’ye yazıldı: {sync_info["releaseId"]} '
                f'(sha {sync_info["sha256"][:12]}…). '
                'Yerel kurulum için mevcut package-update / banner yolunu kullanın.'
            )
        elif should_write and dry_run:
            message = 'Dry-run: GitHub UNC’ye yazılacaktı.'
            sync_info = {
                'releaseId': github.get('releaseId'),
                'sha256': github.get('sha256'),
                'dryRun': True,
            }

        compared_utc = datetime.now(timezone.utc).isoformat()
        # Persist non-secret summary
        profile_update = load_profile(root)
        profile_update['lastCompareUtc'] = compared_utc
        profile_update['lastPreferred'] = preferred or ''
        profile_update['lastMessage'] = message[:480]
        if synced and sync_info:
            profile_update['lastSyncedReleaseId'] = sync_info.get('releaseId') or ''
            profile_update['lastSyncedSha256'] = sync_info.get('sha256') or ''
        profile_update['updatedUtc'] = compared_utc
        profile_update['hasSecret'] = secret_blob_path(root).is_file()
        _atomic_write_json(profile_path(root), {k: profile_update.get(k, default_profile()[k]) for k in default_profile()})

        result = {
            'unc': unc,
            'github': github,
            'decision': decision,
            'repo': profile['repo'],
            'hasSecret': True,
            'comparedUtc': compared_utc,
            'synced': synced,
            'sync': sync_info,
            'message': message,
            'forced': bool(force_github),
            'dryRun': bool(dry_run),
        }
        _atomic_write_json(last_result_path(root), public_compare(result))
        return result
    finally:
        # Best-effort cleanup of staging tree (parent of Aktif).
        try:
            parent = stage.parent if stage.name == 'Aktif' else stage
            shutil.rmtree(parent, ignore_errors=True)
        except Exception:
            pass

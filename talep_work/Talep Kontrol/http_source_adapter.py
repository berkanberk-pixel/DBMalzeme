# -*- coding: utf-8 -*-
"""Client-side external HTTP API → source CSV adapter.

Halit kilit (2026-11-30): uzak API verisi istemciden çekilir; ayrı uygulama
sunucusu yok; ortak yazılabilir SQLite yok. Sonuç yerel inbox CSV +
pending_source_overrides üzerinden mevcut ACTIVE → 0-Database/KAYNAK_VERILERI
→ indeks hattına girer.
"""
from __future__ import annotations

import csv
import io
import json
import os
import threading
import time
import uuid
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

ALLOWED_LOGICAL = frozenset({
    'MB51', 'MB52', 'ZMM048', 'ZMM098', 'TANIMLAR', 'TESIS', 'KET', 'BAKIM', 'LED',
})
UNDERLYING = {
    'TESIS': 'KESIFLER', 'KET': 'KESIFLER', 'BAKIM': 'KESIFLER', 'LED': 'KESIFLER',
}

_SYNC_LOCK = threading.Lock()
_LAST_SYNC: Dict[str, Any] = {'at': 0.0, 'results': []}


def enabled(cfg: Optional[Dict[str, Any]]) -> bool:
    cfg = cfg or {}
    if cfg.get('http_sources_enabled') is False:
        return False
    entries = cfg.get('http_sources')
    return bool(isinstance(entries, list) and any(_entry_enabled(e) for e in entries))


def on_refresh_enabled(cfg: Optional[Dict[str, Any]]) -> bool:
    cfg = cfg or {}
    if not enabled(cfg):
        return False
    return cfg.get('http_sources_on_refresh', True) is not False


def configured_entries(cfg: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    cfg = cfg or {}
    raw = cfg.get('http_sources') or []
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        if not _entry_enabled(item):
            continue
        logical = str(item.get('logical') or item.get('source') or '').upper().strip()
        url = str(item.get('url') or '').strip()
        if logical not in ALLOWED_LOGICAL or not url:
            continue
        out.append(dict(item, logical=logical, url=url))
    return out


def _entry_enabled(entry: Dict[str, Any]) -> bool:
    if entry.get('enabled') is False:
        return False
    return True


def _default_timeout(cfg: Dict[str, Any], entry: Dict[str, Any]) -> float:
    try:
        return float(entry.get('timeout_sec') or cfg.get('http_sources_timeout_sec') or 30)
    except (TypeError, ValueError):
        return 30.0


def fetch_url(
    url: str,
    *,
    method: str = 'GET',
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 30.0,
    body: Optional[bytes] = None,
    opener: Optional[Callable[..., Any]] = None,
) -> Tuple[bytes, str]:
    """GET/POST remote payload. Returns (body, content_type). Stdlib only."""
    if not str(url).lower().startswith(('http://', 'https://')):
        raise ValueError('Yalnız http/https API URL kabul edilir.')
    req_headers = {'Accept': 'application/json,text/csv,text/plain,*/*', 'User-Agent': 'TalepKontrol-HttpSource/1.0'}
    if headers:
        for key, value in headers.items():
            if value is None:
                continue
            req_headers[str(key)] = str(value)
    data = body
    req = urllib.request.Request(url, data=data, headers=req_headers, method=(method or 'GET').upper())
    open_fn = opener or urllib.request.urlopen
    with open_fn(req, timeout=timeout) as resp:
        content_type = ''
        try:
            content_type = str(resp.headers.get('Content-Type') or '')
        except Exception:
            content_type = ''
        payload = resp.read()
    return payload, content_type


def _json_path_get(data: Any, path: str) -> Any:
    if not path:
        return data
    cur = data
    for part in str(path).split('.'):
        part = part.strip()
        if not part:
            continue
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit():
            cur = cur[int(part)]
        else:
            raise ValueError(f'JSON yolu bulunamadı: {path}')
    return cur


def _detect_format(entry: Dict[str, Any], content_type: str, body: bytes) -> str:
    fmt = str(entry.get('format') or '').strip().lower()
    if fmt in ('csv', 'json'):
        return fmt
    ct = (content_type or '').lower()
    if 'json' in ct:
        return 'json'
    if 'csv' in ct or 'text/plain' in ct:
        return 'csv'
    text = body[:256].lstrip()
    if text.startswith(b'{') or text.startswith(b'['):
        return 'json'
    return 'csv'


def _apply_field_map(row: Dict[str, Any], field_map: Dict[str, str]) -> Dict[str, Any]:
    """Map API keys → CSV column headers. Unmapped keys pass through."""
    if not field_map:
        return {str(k): row.get(k) for k in row}
    out: Dict[str, Any] = {}
    reverse = {str(v): str(k) for k, v in field_map.items()}
    # Prefer explicit api_key → csv_header mapping.
    for api_key, csv_header in field_map.items():
        if api_key in row:
            out[str(csv_header)] = row.get(api_key)
        elif csv_header in row:
            out[str(csv_header)] = row.get(csv_header)
    for key, value in row.items():
        sk = str(key)
        if sk in field_map:
            continue
        if sk in reverse:
            continue
        if sk not in out:
            out[sk] = value
    return out


def json_rows_to_csv_text(
    rows: List[Dict[str, Any]],
    *,
    field_map: Optional[Dict[str, str]] = None,
    delimiter: str = ';',
    columns: Optional[List[str]] = None,
) -> str:
    mapped = [_apply_field_map(r, field_map or {}) for r in rows if isinstance(r, dict)]
    if columns:
        headers = list(columns)
    else:
        headers = []
        seen = set()
        for row in mapped:
            for key in row:
                if key not in seen:
                    seen.add(key)
                    headers.append(key)
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=delimiter, lineterminator='\n', quoting=csv.QUOTE_MINIMAL)
    writer.writerow(headers)
    for row in mapped:
        writer.writerow([ '' if row.get(h) is None else str(row.get(h)) for h in headers ])
    return buf.getvalue()


def materialize_payload(
    body: bytes,
    *,
    entry: Dict[str, Any],
    content_type: str = '',
) -> str:
    """Return CSV text (utf-8) from remote payload."""
    fmt = _detect_format(entry, content_type, body)
    delimiter = str(entry.get('delimiter') or ';')
    field_map = entry.get('field_map') if isinstance(entry.get('field_map'), dict) else {}
    columns = entry.get('columns') if isinstance(entry.get('columns'), list) else None
    if fmt == 'csv':
        text = body.decode(str(entry.get('encoding') or 'utf-8-sig'), errors='replace')
        if field_map or columns:
            # Optional remap of CSV headers.
            reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
            rows = [dict(r) for r in reader]
            return json_rows_to_csv_text(rows, field_map=field_map, delimiter=delimiter, columns=columns)
        return text if text.endswith('\n') else text + '\n'
    data = json.loads(body.decode(str(entry.get('encoding') or 'utf-8'), errors='replace'))
    rows_raw = _json_path_get(data, str(entry.get('json_path') or entry.get('json_rows_path') or ''))
    if isinstance(rows_raw, dict):
        rows_raw = [rows_raw]
    if not isinstance(rows_raw, list):
        raise ValueError('JSON yanıt satır listesi değil (json_path kontrol edin).')
    rows = [r for r in rows_raw if isinstance(r, dict)]
    return json_rows_to_csv_text(rows, field_map=field_map, delimiter=delimiter, columns=columns)


def _underlying(logical: str) -> str:
    return UNDERLYING.get(logical, logical)


def stage_csv(
    app_dir: Path,
    logical: str,
    csv_text: str,
    *,
    url: str = '',
    actor: str = 'HTTP_API',
    override_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Write inbox CSV + pending_source_overrides entry (same shape as stage_source_file)."""
    logical = str(logical or '').upper().strip()
    if logical not in ALLOWED_LOGICAL:
        raise ValueError(f'Desteklenmeyen kaynak: {logical}')
    underlying = _underlying(logical)
    inbox = Path(app_dir) / 'data_v2' / '00_INBOX' / underlying
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    stage_dir = inbox / f'HTTP_{logical}_{stamp}_{uuid.uuid4().hex[:8]}'
    stage_dir.mkdir(parents=True, exist_ok=True)
    target = stage_dir / f'{logical}.csv'
    raw = csv_text.encode('utf-8')
    target.write_bytes(raw)
    ov_path = Path(override_path) if override_path else (
        Path(app_dir) / 'data_v2' / '07_AUDIT' / 'pending_source_overrides.json'
    )
    overrides = {}
    if ov_path.exists():
        try:
            overrides = json.loads(ov_path.read_text(encoding='utf-8-sig'))
        except Exception:
            overrides = {}
    if not isinstance(overrides, dict):
        overrides = {}
    overrides[logical] = {
        'path': str(target),
        'selectedFrom': str(url or 'http-api'),
        'selectedAt': datetime.now().astimezone().isoformat(),
        'actor': actor,
        'httpApi': True,
        'sourceOrigin': 'http-api',
    }
    ov_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = ov_path.with_suffix(ov_path.suffix + '.next')
    tmp.write_text(json.dumps(overrides, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(tmp, ov_path)
    return {
        'logical': logical,
        'underlying': underlying,
        'staged': str(target),
        'bytes': len(raw),
        'overridePath': str(ov_path),
    }


def sync_entry(
    app_dir: Path,
    cfg: Dict[str, Any],
    entry: Dict[str, Any],
    *,
    opener: Optional[Callable[..., Any]] = None,
    override_path: Optional[Path] = None,
) -> Dict[str, Any]:
    logical = str(entry.get('logical') or '').upper()
    url = str(entry.get('url') or '')
    timeout = _default_timeout(cfg, entry)
    headers = entry.get('headers') if isinstance(entry.get('headers'), dict) else {}
    method = str(entry.get('method') or 'GET')
    body = None
    if entry.get('body') is not None:
        raw_body = entry.get('body')
        body = raw_body if isinstance(raw_body, (bytes, bytearray)) else str(raw_body).encode('utf-8')
    started = time.time()
    payload, content_type = fetch_url(
        url, method=method, headers=headers, timeout=timeout, body=body, opener=opener
    )
    csv_text = materialize_payload(payload, entry=entry, content_type=content_type)
    staged = stage_csv(
        app_dir, logical, csv_text, url=url, actor='HTTP_API', override_path=override_path
    )
    staged.update({
        'ok': True,
        'url': url,
        'elapsedMs': int((time.time() - started) * 1000),
        'contentType': content_type,
        'fetchedBytes': len(payload),
    })
    return staged


def sync_sources(
    app_dir: Path,
    cfg: Optional[Dict[str, Any]] = None,
    *,
    opener: Optional[Callable[..., Any]] = None,
    override_path: Optional[Path] = None,
    force: bool = False,
) -> Dict[str, Any]:
    """Fetch all enabled http_sources and stage as candidate overrides.

    Safe to call from background refresh. Does not touch shared SQLite.
    """
    cfg = cfg or {}
    if not enabled(cfg) and not force:
        return {'ok': True, 'skipped': True, 'reason': 'disabled', 'results': []}
    entries = configured_entries(cfg)
    if not entries:
        return {'ok': True, 'skipped': True, 'reason': 'empty', 'results': []}
    results: List[Dict[str, Any]] = []
    with _SYNC_LOCK:
        for entry in entries:
            try:
                results.append(sync_entry(
                    app_dir, cfg, entry, opener=opener, override_path=override_path
                ))
            except Exception as exc:
                results.append({
                    'ok': False,
                    'logical': str(entry.get('logical') or ''),
                    'url': str(entry.get('url') or ''),
                    'error': str(exc),
                })
        _LAST_SYNC['at'] = time.time()
        _LAST_SYNC['results'] = list(results)
    ok = all(r.get('ok') for r in results) if results else True
    return {
        'ok': ok,
        'skipped': False,
        'count': len(results),
        'staged': sum(1 for r in results if r.get('ok')),
        'failed': sum(1 for r in results if not r.get('ok')),
        'results': results,
        'writableSharedSqlite': False,
        'appServer': False,
    }


def last_sync_status() -> Dict[str, Any]:
    return {
        'at': _LAST_SYNC.get('at') or 0,
        'results': list(_LAST_SYNC.get('results') or []),
    }

# -*- coding: utf-8 -*-
"""Hermes AI API connection profile (machine-local secrets).

Dilim C: admin configures an OpenAI-compatible (or custom) inference endpoint.
API keys stay on this PC — DPAPI on Windows, local Secrets blob otherwise.
Never write keys to config.json, UNC shares, logs, or UI responses (hint only).
No chat assistant / business-rule bypass in this module.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

PRODUCT = 'Talep Kontrol'
SECRET_NAME = 'hermes_api_key'
HINT_RE = re.compile(r'[A-Za-z0-9_\-]{4}\Z')


def userdata_root() -> Path:
    local = os.environ.get('LOCALAPPDATA') or ''
    if local:
        return Path(local) / 'TalepKontrol'
    return Path.home() / 'TalepKontrol'


def hermes_dir(root: Path | None = None) -> Path:
    base = root or userdata_root()
    return base / 'Hermes'


def secrets_dir(root: Path | None = None) -> Path:
    base = root or userdata_root()
    return base / 'Secrets'


def profile_path(root: Path | None = None) -> Path:
    return hermes_dir(root) / 'profile.json'


def secret_blob_path(root: Path | None = None) -> Path:
    return secrets_dir(root) / f'{SECRET_NAME}.dpapi'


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


def _dpapi_data_blob_type(ctypes_mod):
    from ctypes import wintypes

    class DATA_BLOB(ctypes_mod.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes_mod.POINTER(ctypes_mod.c_char))]

    return DATA_BLOB


def _load_crypt32(ctypes_mod):
    """Load crypt32.dll — CryptProtectData lives here, never in advapi32."""
    last_err: Exception | None = None
    for name in ('crypt32.dll', 'crypt32'):
        try:
            return ctypes_mod.WinDLL(name, use_last_error=True)
        except OSError as exc:
            last_err = exc
    # Cached CDLL handle used by ctypes.windll (same exports).
    windll = getattr(ctypes_mod, 'windll', None)
    crypt = getattr(windll, 'crypt32', None) if windll is not None else None
    if crypt is not None:
        return crypt
    raise OSError(f'crypt32.dll yüklenemedi: {last_err}')


def _resolve_crypt_proc(ctypes_mod, crypt32, export_name: str):
    """Resolve CryptProtectData / CryptUnprotectData with argtypes.

    Prefer WinDLL attribute, then GetProcAddress — some embeddable Python
    builds raise AttributeError: function 'CryptProtectData' not found on a
    bare attribute lookup even when the export exists.
    """
    from ctypes import wintypes

    DATA_BLOB = _dpapi_data_blob_type(ctypes_mod)
    if export_name == 'CryptProtectData':
        argtypes = [
            ctypes_mod.POINTER(DATA_BLOB), wintypes.LPCWSTR, ctypes_mod.POINTER(DATA_BLOB),
            ctypes_mod.c_void_p, ctypes_mod.c_void_p, wintypes.DWORD, ctypes_mod.POINTER(DATA_BLOB),
        ]
    elif export_name == 'CryptUnprotectData':
        argtypes = [
            ctypes_mod.POINTER(DATA_BLOB), ctypes_mod.POINTER(wintypes.LPWSTR),
            ctypes_mod.POINTER(DATA_BLOB), ctypes_mod.c_void_p, ctypes_mod.c_void_p,
            wintypes.DWORD, ctypes_mod.POINTER(DATA_BLOB),
        ]
    else:
        raise ValueError(f'DPAPI export desteklenmiyor: {export_name}')

    proto = ctypes_mod.WINFUNCTYPE(wintypes.BOOL, *argtypes)
    fn = getattr(crypt32, export_name, None)
    if fn is not None:
        try:
            fn.argtypes = argtypes
            fn.restype = wintypes.BOOL
            return fn, DATA_BLOB
        except Exception:
            fn = None

    kernel = ctypes_mod.WinDLL('kernel32', use_last_error=True)
    get_proc = kernel.GetProcAddress
    get_proc.argtypes = [wintypes.HMODULE, ctypes_mod.c_char_p]
    get_proc.restype = ctypes_mod.c_void_p
    handle = getattr(crypt32, '_handle', None)
    if not handle:
        raise AttributeError(f"function '{export_name}' not found")
    addr = get_proc(handle, export_name.encode('ascii'))
    if not addr:
        raise AttributeError(f"function '{export_name}' not found")
    return proto(addr), DATA_BLOB


def _dpapi_local_free(ctypes_mod):
    kernel = ctypes_mod.WinDLL('kernel32', use_last_error=True)
    local_free = kernel.LocalFree
    local_free.argtypes = [ctypes_mod.c_void_p]
    local_free.restype = ctypes_mod.c_void_p
    return local_free


def _is_dpapi_binding_error(exc: BaseException) -> bool:
    msg = str(exc or '').casefold()
    if isinstance(exc, AttributeError):
        return True
    return 'cryptprotectdata' in msg or 'cryptunprotectdata' in msg or 'crypt32' in msg


def _dpapi_protect(plain: bytes) -> bytes:
    # CryptProtectData / CryptUnprotectData live in crypt32.dll (not advapi32).
    import ctypes

    crypt32 = _load_crypt32(ctypes)
    crypt_protect, DATA_BLOB = _resolve_crypt_proc(ctypes, crypt32, 'CryptProtectData')
    local_free = _dpapi_local_free(ctypes)

    buf = ctypes.create_string_buffer(plain)
    inp = DATA_BLOB(len(plain), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = DATA_BLOB()
    if not crypt_protect(ctypes.byref(inp), 'TalepKontrolHermes', None, None, None, 0, ctypes.byref(out)):
        raise OSError('CryptProtectData başarısız')
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        local_free(out.pbData)


def _dpapi_unprotect(blob: bytes) -> bytes:
    # CryptProtectData / CryptUnprotectData live in crypt32.dll (not advapi32).
    import ctypes

    crypt32 = _load_crypt32(ctypes)
    crypt_unprotect, DATA_BLOB = _resolve_crypt_proc(ctypes, crypt32, 'CryptUnprotectData')
    local_free = _dpapi_local_free(ctypes)

    buf = ctypes.create_string_buffer(blob)
    inp = DATA_BLOB(len(blob), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = DATA_BLOB()
    if not crypt_unprotect(ctypes.byref(inp), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError('CryptUnprotectData başarısız')
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        local_free(out.pbData)


def _local_pad_key() -> bytes:
    # Non-Windows / test only: machine-local pad — not for shared storage.
    material = f'talep-hermes|{uuid.getnode()}|{os.environ.get("USERNAME","")}|{os.environ.get("USER","")}'.encode('utf-8')
    return hashlib.sha256(material).digest()


def _local_protect(plain: bytes) -> bytes:
    key = _local_pad_key()
    nonce = os.urandom(16)
    out = bytearray()
    for i, b in enumerate(plain):
        out.append(b ^ key[i % len(key)] ^ nonce[i % len(nonce)])
    return b'LOC1' + nonce + bytes(out)


def _local_unprotect(blob: bytes) -> bytes:
    if not blob.startswith(b'LOC1') or len(blob) < 20:
        raise ValueError('Yerel sır biçimi geçersiz')
    nonce = blob[4:20]
    data = blob[20:]
    key = _local_pad_key()
    out = bytearray()
    for i, b in enumerate(data):
        out.append(b ^ key[i % len(key)] ^ nonce[i % len(nonce)])
    return bytes(out)


def protect_secret(plain: str) -> bytes:
    raw = plain.encode('utf-8')
    if sys.platform == 'win32':
        try:
            return b'DPAPI' + _dpapi_protect(raw)
        except Exception as exc:
            # Binding/export failures must not block GitHub PAT / Hermes key save.
            # Fall back to machine-local pad (still never written to UNC/config).
            if _is_dpapi_binding_error(exc):
                return _local_protect(raw)
            raise
    return _local_protect(raw)


def unprotect_secret(blob: bytes) -> str:
    if blob.startswith(b'DPAPI'):
        if sys.platform != 'win32':
            raise OSError('DPAPI sır yalnız Windows oturumunda açılır')
        return _dpapi_unprotect(blob[5:]).decode('utf-8')
    return _local_unprotect(blob).decode('utf-8')


def secret_store_for_blob(blob: bytes | None = None) -> str:
    """Report which on-disk scheme a secret uses (or the platform default)."""
    if blob:
        if blob.startswith(b'DPAPI'):
            return 'dpapi'
        if blob.startswith(b'LOC1'):
            return 'local_secrets'
    return 'dpapi' if sys.platform == 'win32' else 'local_secrets'


def read_secret_store(root: Path | None = None) -> str:
    path = secret_blob_path(root)
    if not path.is_file():
        return secret_store_for_blob(None)
    try:
        return secret_store_for_blob(path.read_bytes()[:8])
    except OSError:
        return secret_store_for_blob(None)


def secret_hint(plain: str) -> str:
    text = str(plain or '').strip()
    if len(text) < 4:
        return ''
    tail = text[-4:]
    return tail if HINT_RE.fullmatch(tail) else ''


def default_profile() -> dict:
    return {
        'schema': 1,
        'product': PRODUCT,
        'enabled': False,
        'provider': 'openai_compatible',
        'baseUrl': '',
        'model': '',
        'timeoutSec': 20,
        'hasSecret': False,
        'secretHint': '',
        'secretStore': secret_store_for_blob(None),
        'lastTestUtc': '',
        'lastTestOk': None,
        'lastTestMessage': '',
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
    # Never trust/persist a raw key field if an older buggy writer left one.
    out.pop('apiKey', None)
    out.pop('api_key', None)
    out['hasSecret'] = secret_blob_path(root).is_file()
    out['secretStore'] = read_secret_store(root)
    out['timeoutSec'] = max(5, min(120, int(out.get('timeoutSec') or 20)))
    return out


def save_secret(plain: str, root: Path | None = None) -> str:
    text = str(plain or '').strip()
    if not text:
        raise ValueError('API anahtarı boş olamaz.')
    if len(text) > 8192:
        raise ValueError('API anahtarı çok uzun.')
    blob = protect_secret(text)
    _atomic_write_bytes(secret_blob_path(root), blob)
    return secret_hint(text)


def clear_secret(root: Path | None = None) -> None:
    path = secret_blob_path(root)
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        raise OSError(f'Sır silinemedi: {exc}') from exc


def read_secret(root: Path | None = None) -> str:
    path = secret_blob_path(root)
    if not path.is_file():
        return ''
    return unprotect_secret(path.read_bytes())


def save_profile(payload: dict, *, root: Path | None = None, api_key: str | None = None) -> dict:
    current = load_profile(root)
    provider = str((payload or {}).get('provider') or current.get('provider') or 'openai_compatible').strip()
    if provider not in ('openai_compatible', 'custom'):
        raise ValueError('Sağlayıcı openai_compatible veya custom olmalı.')
    base_url = str((payload or {}).get('baseUrl') or (payload or {}).get('base_url') or '').strip()
    model = str((payload or {}).get('model') or '').strip()
    enabled = bool((payload or {}).get('enabled'))
    timeout = max(5, min(120, int((payload or {}).get('timeoutSec') or (payload or {}).get('timeout_sec') or 20)))
    if enabled and not base_url:
        raise ValueError('Hermes açıkken base URL zorunludur.')
    if base_url and not (base_url.lower().startswith('http://') or base_url.lower().startswith('https://')):
        raise ValueError('Base URL http/https olmalı.')

    hint = str(current.get('secretHint') or '')
    has_secret = secret_blob_path(root).is_file()
    if api_key is not None:
        key = str(api_key).strip()
        if key:
            hint = save_secret(key, root)
            has_secret = True
        # Empty api_key in payload means "leave existing" unless clearSecret requested.
    if (payload or {}).get('clearSecret') is True:
        clear_secret(root)
        hint = ''
        has_secret = False

    profile = {
        'schema': 1,
        'product': PRODUCT,
        'enabled': enabled,
        'provider': provider,
        'baseUrl': base_url.rstrip('/'),
        'model': model,
        'timeoutSec': timeout,
        'hasSecret': has_secret,
        'secretHint': hint if has_secret else '',
        'secretStore': read_secret_store(root),
        'lastTestUtc': current.get('lastTestUtc') or '',
        'lastTestOk': current.get('lastTestOk'),
        'lastTestMessage': current.get('lastTestMessage') or '',
        'updatedUtc': datetime.now(timezone.utc).isoformat(),
    }
    _atomic_write_json(profile_path(root), profile)
    return public_status(root)


def public_status(root: Path | None = None) -> dict:
    profile = load_profile(root)
    return {
        'enabled': bool(profile.get('enabled')),
        'provider': profile.get('provider') or 'openai_compatible',
        'baseUrl': profile.get('baseUrl') or '',
        'model': profile.get('model') or '',
        'timeoutSec': int(profile.get('timeoutSec') or 20),
        'hasSecret': bool(profile.get('hasSecret')),
        'secretHint': profile.get('secretHint') or '',
        'secretStore': profile.get('secretStore') or '',
        'lastTestUtc': profile.get('lastTestUtc') or '',
        'lastTestOk': profile.get('lastTestOk'),
        'lastTestMessage': profile.get('lastTestMessage') or '',
        'updatedUtc': profile.get('updatedUtc') or '',
        'chatAssistant': False,
        'appServer': False,
        'writableSharedSqlite': False,
        'note': 'Anahtar yalnız bu PC’de DPAPI/Secrets altındadır; sohbet asistanı henüz yok.',
    }


def _normalize_base(url: str) -> str:
    return str(url or '').strip().rstrip('/')


def _models_url(base_url: str) -> str:
    base = _normalize_base(base_url)
    if base.endswith('/v1'):
        return base + '/models'
    return base + '/v1/models'


def _chat_url(base_url: str) -> str:
    base = _normalize_base(base_url)
    if base.endswith('/v1'):
        return base + '/chat/completions'
    return base + '/v1/chat/completions'


def _http_json(url: str, *, method: str = 'GET', headers: dict | None = None, body: dict | None = None, timeout: float = 20.0):
    data = None
    req_headers = {'Accept': 'application/json', 'User-Agent': 'TalepKontrol-Hermes/1.0'}
    if headers:
        req_headers.update(headers)
    if body is not None:
        data = json.dumps(body).encode('utf-8')
        req_headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        if not raw:
            return {'ok': True, 'status': getattr(resp, 'status', 200)}
        try:
            return json.loads(raw.decode('utf-8'))
        except ValueError:
            return {'ok': True, 'status': getattr(resp, 'status', 200), 'raw': raw[:200].decode('utf-8', 'replace')}


def test_connection(root: Path | None = None, *, transport=_http_json) -> dict:
    profile = load_profile(root)
    if not profile.get('baseUrl'):
        raise ValueError('Base URL tanımlı değil.')
    secret = read_secret(root)
    if not secret:
        raise ValueError('Kayıtlı API anahtarı yok.')
    timeout = float(profile.get('timeoutSec') or 20)
    headers = {'Authorization': 'Bearer ' + secret}
    started = time.monotonic()
    message = ''
    ok = False
    detail = {}
    try:
        if profile.get('provider') == 'custom':
            # Custom: treat base URL as health endpoint.
            detail = transport(_normalize_base(profile['baseUrl']), method='GET', headers=headers, timeout=timeout)
            ok = True
            message = 'Özel uç yanıt verdi.'
        else:
            try:
                detail = transport(_models_url(profile['baseUrl']), method='GET', headers=headers, timeout=timeout)
                models = detail.get('data') if isinstance(detail, dict) else None
                count = len(models) if isinstance(models, list) else None
                ok = True
                message = f'Modeller listelendi{(" ("+str(count)+")" if count is not None else "")}.'
            except Exception:
                # Fallback probe without sending business data.
                model = str(profile.get('model') or 'gpt-4o-mini').strip() or 'gpt-4o-mini'
                detail = transport(
                    _chat_url(profile['baseUrl']),
                    method='POST',
                    headers=headers,
                    body={
                        'model': model,
                        'messages': [{'role': 'user', 'content': 'ping'}],
                        'max_tokens': 1,
                        'temperature': 0,
                    },
                    timeout=timeout,
                )
                ok = True
                message = 'Chat completions ping başarılı.'
    except urllib.error.HTTPError as exc:
        ok = False
        err_body = ''
        try:
            err_body = exc.read().decode('utf-8', 'replace')[:240]
        except Exception:
            err_body = ''
        message = f'HTTP {exc.code}: {err_body or exc.reason}'
    except Exception as exc:
        ok = False
        message = str(exc)
    elapsed_ms = int((time.monotonic() - started) * 1000)
    # Persist result without secrets.
    profile['lastTestUtc'] = datetime.now(timezone.utc).isoformat()
    profile['lastTestOk'] = ok
    profile['lastTestMessage'] = (message[:400] + (f' ({elapsed_ms} ms)' if elapsed_ms else ''))[:480]
    profile['hasSecret'] = secret_blob_path(root).is_file()
    profile['updatedUtc'] = profile.get('updatedUtc') or profile['lastTestUtc']
    _atomic_write_json(profile_path(root), {k: profile[k] for k in default_profile()})
    return {
        **public_status(root),
        'tested': True,
        'ok': ok,
        'message': profile['lastTestMessage'],
        'elapsedMs': elapsed_ms,
        # Intentionally omit response bodies that might echo auth headers.
        'probe': 'models_or_chat_ping' if profile.get('provider') != 'custom' else 'custom_get',
    }

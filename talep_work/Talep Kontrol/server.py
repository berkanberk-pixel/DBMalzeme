from __future__ import annotations
import sys

import base64
import itertools
import csv
import hashlib
import hmac
import tempfile
import form_excel
import codecs
from collections import Counter, defaultdict
from functools import lru_cache
from datetime import datetime, timedelta, timezone
import json
import uuid
import mimetypes
import re
import unicodedata
import os
import sqlite3
import socket
import subprocess
import shutil
import threading
import time
import urllib.parse
import webbrowser
import zipfile
import xml.etree.ElementTree as ET
import indexed_engine as indexed_engine
import control_read_index as control_read_index
import f604_summary as f604_summary
import project_ids28r as project_ids28r
from data_architecture_v2 import DataArchitectureV2
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import central_security
import central_index_snapshot
import mb51_reconciliation
import commitment_balances
import capacity_projection
import capacity_source_facts
import source_row_diff
import revision_runtime
import http_source_adapter
import hermes_ai
import github_aktif_pull
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / 'config.json'
DATA_ROOT_PATH = APP_DIR / 'VERI_KLASORU.txt'
RECORD_ROOT_PATH = APP_DIR / 'KAYIT_KLASORU.txt'
BUNDLED_ROOT = APP_DIR / 'csv'
EXEMPTION_PATH = BUNDLED_ROOT / 'MUAF_LISTESI.csv'
DEFAULT_RECORD_ROOT = APP_DIR / 'kayitlar'
INDEX_DB_PATH = APP_DIR / 'cache' / 'talep_index.sqlite'
INDEX_MANIFEST_PATH = APP_DIR / 'cache' / 'INDEX_MANIFEST.json'
PARQUET_ROOT = APP_DIR / 'parquet' / 'ACTIVE'
SOURCE_ACTIVE_STATE_PATH = APP_DIR / 'data_v2' / '07_AUDIT' / 'active_source_state.json'
SOURCE_PENDING_OVERRIDE_PATH = APP_DIR / 'data_v2' / '07_AUDIT' / 'pending_source_overrides.json'
SOURCE_UPDATE_PREF_PATH = APP_DIR / 'data_v2' / '07_AUDIT' / 'source_update_preferences.json'
SOURCE_ACTIVE_SHADOW_ROOT = APP_DIR / 'data_v2' / '03_ACTIVE' / '_SOURCE_FILES'
SMALL_SHADOW_SOURCES = {'ZMM048','MB51','MB52','ZMM098','TANIMLAR','KESIFLER'}
_ENGINE_BUILD_LOCK = threading.RLock()
_ENGINE_LAST_ERROR = ''
_ENGINE_LAST_BUILD = None
HOST = '127.0.0.1'
PORT = int(os.environ.get('TALEP_PORT', '8765'))
APP_VERSION = '1.0.4'
RELEASE_ID = ''
try:
    RELEASE_ID = str(json.loads(CONFIG_PATH.read_text(encoding='utf-8-sig')).get('release_id') or '').strip()
except (OSError, ValueError, TypeError):
    RELEASE_ID = ''
# FIX28H: Tek build otoritesi config.json. Launcher ve /api/health ayni ID'yi okur.
try:
    APP_BUILD = str(json.loads(CONFIG_PATH.read_text(encoding='utf-8-sig')).get('build') or '').strip()
except (OSError, ValueError, TypeError):
    APP_BUILD = ''

DEFAULT_CORPORATE_DOCUMENT_ROOT = (
    '\\\\cedas.com\\paylasim\\GM_Planlama_Tesis_Direktorlugu'
    '\\MALZEME YÖNETİMİ MÜDÜRLÜĞÜ\\3 - Müdürlük Ortak Alan\\1-Ortak Döküman Alanı'
)
DEFAULT_EXTERNAL_ROOT = DEFAULT_CORPORATE_DOCUMENT_ROOT + '\\8-Talep Kontrol'
# 8-Talep Kontrol içi uygulama kaynak klasörleri
APP_SOURCE_FOLDERS = {
    '1-ZMM048': 'ZMM048',
    '2-MB51': 'MB51',
    '3-MB52': 'MB52',
    '4-Keşifler': 'KESIFLER',
    '5-Tanımlar': 'TANIMLAR',
    '6-ZMM098': 'ZMM098',
}
# 8-Talep Kontrol altında kaynak taramasına ASLA eklenmeyen klasörler
# (0-Database / 9-Uygulama / 9-TestSAP / 10-Referans).
NON_SOURCE_APP_FOLDERS = frozenset({
    '0-Database', '9-Uygulama', '9-TestSAP', '10-Referans',
})
REFERENCE_FOLDER_NAME = '10-Referans'
HANDBOOK_FOLDER_NAME = 'Elektrik-Dagitim-Teknik-El-Kitabi'
TEDAS_SARTNAME_URL = (
    'https://www.tedas.gov.tr/A/1/sartnameler/RoutePage/63c658e3d27de36b22f9cef6#'
)
# 1-Ortak Döküman Alanı üst klasöründeki kurumsal SAP klasörleri
PARENT_SOURCE_FOLDERS = {
    '2-MB51': 'MB51',
    '3-MB52': 'MB52',
    '5-ZMM98': 'ZMM098',
    '7-ZMM048': 'ZMM048',
}
SOURCE_NAMES = ('ZMM048','MB51','MB52','ZMM098','TANIMLAR','KESIFLER')
DATA_ARCH_V2 = DataArchitectureV2(APP_DIR)
USER_RESP_PATH = APP_DIR / 'data_v2' / '07_AUDIT' / 'user_responsibilities.json'
NOTIFICATION_PATH = APP_DIR / 'data_v2' / '07_AUDIT' / 'notifications.json'
MANUAL_TESIS_PROJECT_PATH = APP_DIR / 'data_v2' / '07_AUDIT' / 'tesis_manual_projects.json'
PROJECT_IDS28R_PATH = APP_DIR / 'data_v2' / '07_AUDIT' / 'tesis_auto_project_ids28r.json'
SESSION_STARTED_AT = datetime.now().astimezone().isoformat()
_SESSION_AUDITED = False
DATA_PREP_ROOT = APP_DIR / 'data_v2' / '02_STANDARD' / 'VERI_HAZIRLA'
FORM_IMPORT_STAGING_ROOT = APP_DIR / 'data_v2' / '02_STANDARD' / 'FORM_IMPORT_STAGING'
_FORM_IMPORT_STAGING_LOCK = threading.RLock()
DATA_PREP_HISTORY_PATH = APP_DIR / 'data_v2' / '07_AUDIT' / 'data_prep_history.json'
_DATA_PREP_SELECTIONS = {}
_DATA_PREP_TEMPLATE_CACHE = {}
_DATA_PREP_LOCK = threading.RLock()

DATA_PREP_TEMPLATES = {
    'MB51': {'label':'Stok Hareketleri (MB51)','filename':'MB51.csv','logical':'MB51'},
    'MB52': {'label':'Stok Bilgileri (MB52)','filename':'MB52.csv','logical':'MB52'},
    'ZMM048': {'label':'Rezervasyon (ZMM048)','filename':'ZMM048.csv','logical':'ZMM048'},
    'ZMM098': {'label':'Teminat (ZMM098)','filename':'ZMM098.csv','logical':'ZMM098'},
    'TESIS': {'label':'TESİS Keşif','filename':'Tesis_Verileri.csv','logical':'TESIS'},
    'KET': {'label':'KET&YB Keşif','filename':'KET_Verileri.csv','logical':'KET'},
    'BAKIM': {'label':'BAKIM Keşif','filename':'BAKIM_Verileri.csv','logical':'BAKIM'},
    'LED': {'label':'LED Keşif','filename':'LED_Verileri.csv','logical':'LED'},
    'DEPO_KODLARI': {'label':'Depo Kodları','filename':'TB_Depo_Kodlari.csv','logical':''},
    'SITE_PROJELER': {'label':'Proje Ana Verisi','filename':'SITE_PROJELER.csv','logical':''},
    'SITE_MALZEMELER': {'label':'Malzeme Ana Verisi','filename':'SITE_MALZEMELER.csv','logical':''},
    'ISLEM_TURU': {'label':'İşlem Türü','filename':'TB_Islem_Turu.csv','logical':''},
    'TEDAS_KOD': {'label':'TEDAŞ Kodları','filename':'TB_Tedas_Kod.csv','logical':''},
}

DEFAULT_CONFIG = {
    'external_root': DEFAULT_EXTERNAL_ROOT,
    'corporate_document_root': DEFAULT_CORPORATE_DOCUMENT_ROOT,
    # Opsiyonel override; boşsa external_root\10-Referans\Elektrik-Dagitim-Teknik-El-Kitabi
    'reference_handbook_root': '',
    'reference_root': '',
    'recursive': False,
    'scan_max_depth': revision_runtime.DEFAULT_SCAN_MAX_DEPTH,
    'csv_only': False,
    'csv_detection_min_confidence': 0.72,
    'silent_active_accept': True,
    'auto_final_record': True,
    'freshness_warn_hours': revision_runtime.SOURCE_FRESHNESS_WARN_HOURS,
    'http_sources_enabled': False,
    'http_sources': [],
    'http_sources_on_refresh': True,
    'http_sources_timeout_sec': 30,
}

# CSV klasör taraması pahalı olabilir. Aynı açılışta /api/files ve her /api/file
# isteğinde tekrar taramak yerine tek bir snapshot paylaşılır. Kullanıcı yenile dediğinde
# veya veri klasörü değiştiğinde cache açıkça geçersiz kılınır.
_SNAPSHOT_CACHE = {'value': None, 'created': 0.0}
_SNAPSHOT_LOCK = threading.RLock()
_SNAPSHOT_REFRESH_LOCK = threading.Lock()
_SNAPSHOT_MANAGED_LOCK = threading.Lock()
_SNAPSHOT_REFRESH_STARTED = False
_CENTRAL_SEED_STATE = {'result': None}


def _ensure_central_index_seed(force=False):
    """0-Database/KAYNAK_INDEKS → local Index once for fast boot (no shared writable SQLite)."""
    cfg = load_config()
    if not central_index_snapshot.enabled(cfg):
        return {'seeded': False, 'reason': 'disabled'}
    root = Path(str(cfg.get('shared_record_root') or ''))
    if not root.is_absolute():
        return {'seeded': False, 'reason': 'no-shared-root'}
    rel = str(cfg.get('central_index_rel') or central_index_snapshot.REL_DIR)
    try:
        result = central_index_snapshot.ensure_seeded_once(APP_DIR, root, rel=rel, force=force)
    except Exception as exc:
        result = {'seeded': False, 'reason': 'seed-exception', 'error': str(exc)}
    _CENTRAL_SEED_STATE['result'] = result
    if result.get('seeded'):
        try:
            DATA_ARCH_V2.audit('INDEX', 'CENTRAL_SEED', 'SYSTEM', 'INDEX', 'SEED', {
                'buildId': result.get('build_id'), 'sourceDigest': result.get('source_digest'),
                'fastBoot': True, 'writableSharedSqlite': False,
            })
        except Exception:
            pass
    elif result.get('error') or result.get('reason') in ('seed-exception', 'integrity-failed', 'central-index-hash-mismatch'):
        try:
            DATA_ARCH_V2.audit('INDEX', 'CENTRAL_SEED_SKIP', 'SYSTEM', 'INDEX', 'SEED', result)
        except Exception:
            pass
    return result


def invalidate_source_snapshot():
    with _SNAPSHOT_LOCK:
        _SNAPSHOT_CACHE['value'] = None
        _SNAPSHOT_CACHE['created'] = 0.0

def _path_is_unc(path) -> bool:
    s = str(path or '')
    return s.startswith('\\\\') or s.startswith('//')

def _active_only_light_snapshot(previous_candidates=None):
    """Boot/light path: ACTIVE disk state only — no UNC candidate scan.

    Slow corporate shares must not block first paint; full managed snapshot
    runs in the background and fills _SNAPSHOT_CACHE.
    Never Path.exists()/stat() on UNC paths (hangs → client BOOT_TIMEOUT).

    previous_candidates: last known managed scan result. Light refresh must not
    wipe that map — empty candidates falsely surface as «ağ adayı eksik» for
    every SOURCE_NAMES entry while ACTIVE/central copies remain usable.
    """
    cfg = load_config()
    state = _json_load(SOURCE_ACTIVE_STATE_PATH, {})
    if not isinstance(state, dict):
        state = {}
    active = {}
    missing = []
    for source in SOURCE_NAMES:
        info = _deserialize_source_info(source, state.get(source), light=True)
        active[source] = info
        if not info:
            missing.append(source)
    cfg['_pending_source_updates'] = []
    prior = previous_candidates if isinstance(previous_candidates, dict) else {}
    cfg['_candidate_sources'] = dict(prior)
    cfg['_candidate_scan_pending'] = not bool(prior)
    cfg.setdefault('_scan_diagnostics', []).append({
        'level': 'warn',
        'text': 'Açılış hafif mod: ağ aday taraması arka planda. Yerel ACTIVE kopya kullanılıyor.',
    })
    cfg['_light_snapshot'] = True
    return cfg, active, missing

def _schedule_managed_snapshot_refresh(with_accepts=False, with_rebuild=False):
    """UNC managed scan off the request thread.

    with_accepts/with_rebuild: Halit force/monitor path — never block HTTP on UNC
    or silent-accept rebuild (was causing “Yerel servis yanıt vermedi” timeouts).
    """
    global _SNAPSHOT_REFRESH_STARTED
    with _SNAPSHOT_REFRESH_LOCK:
        if _SNAPSHOT_REFRESH_STARTED:
            return False
        _SNAPSHOT_REFRESH_STARTED = True

    def worker():
        global _SNAPSHOT_REFRESH_STARTED
        try:
            # Client HTTP API → inbox/override (no app server; shared writable SQLite yok).
            # Runs before UNC managed scan so candidates include remote payloads.
            try:
                cfg0 = load_config()
                if http_source_adapter.on_refresh_enabled(cfg0):
                    http_source_adapter.sync_sources(APP_DIR, cfg0)
                    invalidate_source_snapshot()
            except Exception as http_exc:
                try:
                    print('Arka plan HTTP kaynak: '+str(http_exc), flush=True)
                except Exception:
                    pass
            # Never hold _SNAPSHOT_LOCK during UNC managed scan — light boot must stay free.
            with _SNAPSHOT_MANAGED_LOCK:
                value = managed_source_snapshot()
            with _SNAPSHOT_LOCK:
                _SNAPSHOT_CACHE['value'] = value
                _SNAPSHOT_CACHE['created'] = time.time()
            cfg, sources, missing = value
            if with_accepts and revision_runtime.pending_auto_accept_enabled(cfg):
                pending = list(cfg.get('_pending_source_updates') or [])
                if pending:
                    try:
                        auto_accept_pending_sources(cfg, pending)
                    except Exception as acc_exc:
                        try:
                            print('Arka plan sessiz accept: '+str(acc_exc), flush=True)
                        except Exception:
                            pass
                    # Refresh snapshot after accepts so ACTIVE is current.
                    try:
                        with _SNAPSHOT_MANAGED_LOCK:
                            value2 = managed_source_snapshot()
                        with _SNAPSHOT_LOCK:
                            _SNAPSHOT_CACHE['value'] = value2
                            _SNAPSHOT_CACHE['created'] = time.time()
                        cfg, sources, missing = value2
                    except Exception:
                        pass
            if with_rebuild and not missing:
                engine = _engine_snapshot(sources)
                if not engine.get('ready'):
                    _start_engine_rebuild_background(sources)
        except Exception as exc:
            try:
                print('Arka plan kaynak taraması: '+str(exc), flush=True)
            except Exception:
                pass
        finally:
            with _SNAPSHOT_REFRESH_LOCK:
                _SNAPSHOT_REFRESH_STARTED = False
            _schedule_silent_accept_drain(delay_sec=0.3)

    threading.Thread(target=worker, name='talep-snapshot-refresh', daemon=True).start()
    return True


def _async_force_snapshot_response():
    """Immediate ACTIVE/light answer while UNC+accept+rebuild run in background."""
    with _SNAPSHOT_LOCK:
        # Prefer keeping a fresher non-light cache if present.
        cached = _SNAPSHOT_CACHE.get('value')
        if cached is not None:
            cfg0 = cached[0] if isinstance(cached, tuple) else {}
            if not (isinstance(cfg0, dict) and cfg0.get('_light_snapshot')):
                cfg_c, sources_c, missing_c = cached
                cfg_c = dict(cfg_c or {})
                cfg_c['_async_refresh'] = True
                cfg_c.setdefault('_scan_diagnostics', []).append({
                    'level': 'info',
                    'text': 'Önbellek damgası döndü; arka planda taze UNC taraması sürüyor.',
                })
                _schedule_managed_snapshot_refresh(with_accepts=True, with_rebuild=True)
                return cfg_c, sources_c, missing_c
        prior_candidates = None
        if cached is not None:
            cfg_prev = cached[0] if isinstance(cached, tuple) and cached else {}
            if isinstance(cfg_prev, dict):
                prior_candidates = cfg_prev.get('_candidate_sources') or None
    cfg, sources, missing = _active_only_light_snapshot(previous_candidates=prior_candidates)
    cfg = dict(cfg)
    cfg['_async_refresh'] = True
    cfg['_light_snapshot'] = True
    cfg.setdefault('_scan_diagnostics', []).append({
        'level': 'warn',
        'text': 'Ağ taraması / sessiz accept arka planda. HTTP yanıtı ACTIVE light meta ile döndü (askıda kalmaz).',
    })
    with _SNAPSHOT_LOCK:
        _SNAPSHOT_CACHE['value'] = (cfg, sources, missing)
        _SNAPSHOT_CACHE['created'] = time.time()
    _schedule_managed_snapshot_refresh(with_accepts=True, with_rebuild=True)
    return cfg, sources, missing

def source_snapshot_cached(force=False, light=False):
    """Return managed/ACTIVE snapshot.

    light=True never waits on UNC managed scan and never holds the cache lock
    across network I/O — boot /api/files?light=1 must answer in milliseconds.

    force=True alone used to block on managed UNC; callers that need a forced
    network rescan must use _async_force_snapshot_response() so HTTP/UI never
    waits on the share. This helper treats force+light as light+async schedule.
    """
    with _SNAPSHOT_LOCK:
        cached = _SNAPSHOT_CACHE.get('value')
        created = float(_SNAPSHOT_CACHE.get('created') or 0)
        fresh = cached is not None and (time.time() - created) < 30
        if not force and fresh:
            return cached
        if light:
            # force+light: ACTIVE meta now, UNC in background (UI never blocked).
            # Keep prior managed candidates across light TTL refresh so UI does
            # not invent «ağ adayı eksik» after a successful background scan.
            prior_candidates = None
            if cached is not None:
                cfg_prev = cached[0] if isinstance(cached, tuple) and cached else {}
                if isinstance(cfg_prev, dict):
                    prior_candidates = cfg_prev.get('_candidate_sources') or None
            value = _active_only_light_snapshot(previous_candidates=prior_candidates)
            _SNAPSHOT_CACHE['value'] = value
            _SNAPSHOT_CACHE['created'] = time.time()
            _schedule_managed_snapshot_refresh(with_accepts=bool(force), with_rebuild=bool(force))
            return value

    # Full managed path: serialize UNC work, but do not hold _SNAPSHOT_LOCK while scanning.
    # force=True without light still sync-scans (maintenance / background workers only).
    with _SNAPSHOT_MANAGED_LOCK:
        if not force:
            with _SNAPSHOT_LOCK:
                cached = _SNAPSHOT_CACHE.get('value')
                created = float(_SNAPSHOT_CACHE.get('created') or 0)
                if cached is not None and (time.time() - created) < 30:
                    cfg0 = cached[0] if isinstance(cached, tuple) and cached else {}
                    if not (isinstance(cfg0, dict) and cfg0.get('_light_snapshot')):
                        return cached
        value = managed_source_snapshot()
        with _SNAPSHOT_LOCK:
            _SNAPSHOT_CACHE['value'] = value
            _SNAPSHOT_CACHE['created'] = time.time()
            return value



def _bool_text(value, default=False):
    s=str(value if value is not None else '').strip().lower()
    if s in ('1','true','evet','e','x','yes','aktif','on'): return True
    if s in ('0','false','hayir','hayır','h','no','pasif','off'): return False
    return bool(default)


def load_exemptions():
    if not EXEMPTION_PATH.exists():
        return []
    raw=EXEMPTION_PATH.read_bytes()
    decoded=None
    for enc in ('utf-8-sig','utf-8','cp1254','cp1252','latin-1'):
        try:
            decoded=raw.decode(enc);break
        except UnicodeDecodeError:
            continue
    if decoded is None:
        decoded=raw.decode('utf-8',errors='replace')
    sample=decoded[:4096]
    delimiter=';'
    try:
        delimiter=csv.Sniffer().sniff(sample,delimiters=';,\t|').delimiter
    except Exception:
        if '\t' in sample: delimiter='\t'
        elif ';' in sample: delimiter=';'
        else: delimiter=','
    rows=[]
    reader=csv.DictReader(decoded.splitlines(),delimiter=delimiter)
    for row in reader:
        if not isinstance(row,dict): continue
        code=str(row.get('Malzeme Kodu') or row.get('Malzeme_Kodu') or row.get('materialCode') or '').strip().replace('.0','')
        if not code: continue
        rows.append({
            'materialCode':code,
            'discoveryExempt':_bool_text(row.get('Keşif Muaf') if 'Keşif Muaf' in row else row.get('Kesif Muaf') if 'Kesif Muaf' in row else row.get('Kesif_Muaf')),
            'guaranteeExempt':_bool_text(row.get('Teminat Muaf') if 'Teminat Muaf' in row else row.get('Teminat_Muaf')),
            'active':_bool_text(row.get('Aktif'),True),
            'description':str(row.get('Açıklama') or row.get('Aciklama') or '').strip(),
        })
    # Son kayıt aynı malzeme kodu için geçerlidir.
    merged={}
    for item in rows: merged[item['materialCode']]=item
    return list(merged.values())


def save_exemptions(items):
    if not isinstance(items,list):
        raise ValueError('Muaf listesi dizi biçiminde olmalıdır.')
    cleaned=[];seen=set()
    for raw in items:
        if not isinstance(raw,dict): continue
        code=str(raw.get('materialCode') or raw.get('Malzeme Kodu') or '').strip().replace('.0','')
        if not code: continue
        if code in seen: continue
        seen.add(code)
        cleaned.append({
            'materialCode':code,
            'discoveryExempt':_bool_text(raw.get('discoveryExempt')),
            'guaranteeExempt':_bool_text(raw.get('guaranteeExempt')),
            'active':_bool_text(raw.get('active'),True),
            'description':str(raw.get('description') or '').strip()[:500],
        })
    BUNDLED_ROOT.mkdir(parents=True,exist_ok=True)
    with EXEMPTION_PATH.open('w',encoding='utf-8-sig',newline='') as fh:
        w=csv.writer(fh,delimiter=';',lineterminator='\n')
        w.writerow(['Malzeme Kodu','Keşif Muaf','Teminat Muaf','Aktif','Açıklama'])
        for item in cleaned:
            w.writerow([item['materialCode'],'Evet' if item['discoveryExempt'] else 'Hayır','Evet' if item['guaranteeExempt'] else 'Hayır','Evet' if item['active'] else 'Hayır',item['description']])
    return cleaned

def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG, ensure_ascii=False))
    config_error = ''
    if CONFIG_PATH.exists():
        try:
            disk = json.loads(CONFIG_PATH.read_text(encoding='utf-8-sig'))
            if isinstance(disk, dict):
                cfg.update(disk)
        except Exception as exc:
            config_error = f'config.json okunamadı: {exc}'

    locked=bool(cfg.get('enforce_source_root')) and os.environ.get('TALEP_TEST_MODE','')!='1'
    external = str(cfg.get('external_root') or DEFAULT_EXTERNAL_ROOT) if locked else os.environ.get('TALEP_DATA_ROOT', '').strip()
    if not external and DATA_ROOT_PATH.exists() and not locked:
        try:
            external = DATA_ROOT_PATH.read_text(encoding='utf-8-sig').splitlines()[0].strip()
        except Exception:
            external = ''
    if not external:
        external = str(cfg.get('external_root') or DEFAULT_EXTERNAL_ROOT)

    cfg['external_root'] = external
    cfg['roots'] = [external] if cfg.get('strict_external_sources') else [external, str(BUNDLED_ROOT)]
    cfg.setdefault('recursive', False)
    cfg.setdefault('scan_max_depth', revision_runtime.DEFAULT_SCAN_MAX_DEPTH)
    cfg.setdefault('csv_only', False)
    cfg.setdefault('csv_detection_min_confidence', 0.72)
    cfg.setdefault('silent_active_accept', True)
    cfg.setdefault('auto_final_record', True)
    cfg.setdefault('freshness_warn_hours', revision_runtime.SOURCE_FRESHNESS_WARN_HOURS)
    cfg['_config_error'] = config_error
    return cfg


def iter_candidates(root: Path, recursive: bool, max_depth=None):
    """[10] recursive olsa bile max_depth ile sınırlı tarama (varsayılan 1)."""
    depth = revision_runtime.DEFAULT_SCAN_MAX_DEPTH if max_depth is None else int(max_depth)
    return revision_runtime.iter_candidates_limited(root, recursive, depth)


def _corporate_document_root(cfg, external_root: Path) -> Path:
    configured = str((cfg or {}).get('corporate_document_root') or '').strip()
    if configured:
        return Path(configured)
    # Varsayılan: ...\1-Ortak Döküman Alanı (8-Talep Kontrol'ün bir üstü)
    if external_root.name.casefold() == '8-talep kontrol':
        return external_root.parent
    return Path(DEFAULT_CORPORATE_DOCUMENT_ROOT)


def _normalize_folder_map(raw, default_dirname_to_logical):
    """Hem {klasör: kaynak} hem {kaynak: klasör} biçimini destekler."""
    if not raw:
        return dict(default_dirname_to_logical)
    mapping = {str(k): str(v) for k, v in dict(raw).items()}
    if mapping and all(k in SOURCE_NAMES for k in mapping.keys()):
        return {v: k for k, v in mapping.items()}
    return mapping


def _scan_mapped_folders(all_scan, folders, root: Path, recursive: bool, min_conf: float, lane: str, max_depth=None):
    """Belirli klasör→kaynak eşlemesiyle tarar; lane çakışma seçiminde kullanılır."""
    depth = revision_runtime.scan_max_depth({'scan_max_depth': max_depth}) if max_depth is not None else None
    for dirname, expected in folders.items():
        directory = root / dirname
        for path in iter_candidates(directory, recursive, depth if depth is not None else revision_runtime.DEFAULT_SCAN_MAX_DEPTH):
            for meta in _source_scan_candidate(path, 'external', min_conf, expected):
                detected = meta.get('source')
                if meta.get('classified') and detected not in (expected, 'ZMM098'):
                    meta = {'path': path, 'origin': 'external', 'classified': False,
                            'reason': f'Klasör kaynak türü uyumsuz: beklenen {expected}, dosya {detected}',
                            'source_lane': lane, 'source_folder': dirname}
                else:
                    meta = dict(meta)
                    meta['source_lane'] = lane
                    meta['source_folder'] = dirname
                all_scan.append(meta)


def _norm_header(value):
    text=str(value or '').strip().lower().replace('ı','i')
    text=unicodedata.normalize('NFD',text)
    text=''.join(ch for ch in text if unicodedata.category(ch)!='Mn')
    return re.sub(r'[^a-z0-9]+','',text)


def _aset(*items):
    return {_norm_header(x) for x in items if x}

FIELD_ALIASES={
    'reservation':_aset('Rezervasyon','Rezervasyon No','Rezervasyon Numarası'),
    'material':_aset('Malzeme','Malzeme Kodu'),
    'material_code_exact':_aset('Malzeme Kodu','Malzeme_Kodu'),
    'material_desc':_aset('Malzeme kısa metni','Malzeme Tanımı','Malzeme_Tanimi','Malzeme Açıklaması'),
    'qty':_aset('Miktar','Rezervasyon Miktarı','Talep Miktarı'),
    'uom':_aset('Birim','Ölçü','Giriş ölçü birimi'),
    'source_uy':_aset('TESLİM EDEN ÜY','Kaynak ÜY'),
    'source_dy':_aset('TESLİM EDEN DY','Kaynak Depo'),
    'target_uy':_aset('TESLİM ALAN ÜY','Hedef ÜY'),
    'target_dy':_aset('Teslim alan DY','Hedef Depo'),
    'plant':_aset('Üretim yeri','UY'),
    'storage':_aset('Depo yeri','DY','Depo Kodu','Depo_Yeri'),
    'depot_code':_aset('Depo Kodu'),
    'unrestricted':_aset('Tahditsiz klnb.','Tahditsiz kullanılabilir','Tahditsiz'),
    'total_value':_aset('Toplam değer','Toplam Değer'),
    'unrestricted_value':_aset('Değer thd.s.klnb.','Değer thd.s.klnb','Değer thd.s.kullanılabilir'),
    'movement':_aset('İşlem türü','Hareket türü'),
    'material_doc':_aset('Malzeme belgesi','Malzeme Belgesi'),
    'guarantee_main':_aset('Güvence Teminat Tutarı','Mlz Teminat','Malzeme Teminatı'),
    'guarantee_cash':_aset('Nakdi Teminat Tutarı','Ek Teminat'),
    'guarantee_manual':_aset('Manuel Artış Tutarı','Olur Artışı'),
    'project_id':_aset('Proje ID','Proje_ID'),
    'project_name':_aset('Proje','Proje Adı','Proje_Adi'),
    'work_type':_aset('İş Türü','İş Türü Kodu','Is_Turu','Is_Turu_Kodu'),
    'depot_type':_aset('Depo Türü','Depo_Turu'),
    'company':_aset('Firma Adı','Firma_Adi','Yüklenici'),
    'contract':_aset('Sözleşme Adı','Sozlesme_Adi'),
    'active':_aset('Aktif'),
    'planned':_aset('Teslim Edilen','Keşif','Kesif','Keşif Miktarı','Kesif Miktari','İhale Keşfi','Ihale Kesfi','Planlanan','Planlanan Miktar'),
    'given':_aset('Verilen Malzeme Toplamı'),
    'remaining':_aset('Teslim Edilen - Verilen Fark'),
    'group_no':_aset('Grup No'),
    'group_desc':_aset('Grup Tanımı'),
    'storage_desc':_aset('Depo Yeri Tanımı','Depo_Yeri_Tanimi','Depo Tanımı','Depo Tanimi'),
    'material_group':_aset('Mal grubu','Mal Grubu','Malzeme grubu','Malzeme Grubu'),
    'material_group_desc':_aset('Mal grubu tanımı','Mal Grubu Tanımı','Malzeme grubu tanımı','Malzeme Grubu Tanımı'),
    'doc_date':_aset('Belge tarihi','Belge Tarihi','Kayıt Tarihi','Giriş Tarihi'),
    'valuation_type':_aset('Parti','Değerleme türü','Değerleme Türü'),
    'z98_stock_value':_aset('Depo Stok Tutarı Toplam','Depo stok tutarı toplam'),
    'z98_available':_aset('Rezervasyon Yapılabilir Tutar','Rezervasyon yapılabilir tutar','Rez.Yapılabilir Tutar (Açık Rez.Dahil)'),
    'islem_master_code':_aset('Islem_Turu','İşlem Türü'),
    'islem_master_desc':_aset('Islem_Tanimi','İşlem Tanımı'),
    'tds_code':_aset('TDS_Kod','TDS Kod'),
    'tds_desc':_aset('TDS_Tanim','TDS Tanım','TDS Tanimi')
}

SIGNATURES=[
    # Kurumsal keşif: Depo Kodu;Grup No;Grup Tanımı;Yüklenici;Proje;Malzeme Kodu;Keşif
    # Verilen/Kalan sütunları okunmaz; miktar yalnız Keşif alanındadır.
    {'source':'KESIFLER','role':'KESIF_DATA','required':['depot_code','material_code_exact','planned'],'optional':['project_name','company','group_no','group_desc','work_type']},
    {'source':'ZMM048','role':'ZMM048','required':['reservation','material','source_uy','source_dy','target_uy','target_dy'],'optional':['qty','uom']},
    {'source':'MB52','role':'MB52','required':['material','plant','storage','unrestricted'],'optional':['total_value','unrestricted_value','material_desc','uom','depot_type']},
    {'source':'ZMM098','role':'ZMM098','required':['plant','storage','guarantee_main'],'optional':['guarantee_cash','guarantee_manual']},
    {'source':'MB51','role':'MB51','required':['material','movement','qty'],'optional':['material_doc','reservation','plant','storage']},
    {'source':'TANIMLAR','role':'SITE_PROJELER','required':['project_id','project_name','storage'],'optional':['plant','work_type','active']},
    {'source':'TANIMLAR','role':'SITE_DEPOLAR','required':['plant','storage'],'optional':['depot_type','work_type','company','contract','active'],'min_optional':1},
    {'source':'TANIMLAR','role':'SITE_MALZEMELER','required':['material_code_exact','material_desc','uom'],'optional':['active']},
    {'source':'TANIMLAR','role':'TB_ISLEM_TURU','required':['islem_master_code','islem_master_desc'],'optional':[]},
    {'source':'TANIMLAR','role':'TB_TEDAS_KOD','required':['tds_code','tds_desc'],'optional':[]}
]


def _has_group(headers, group):
    return bool(headers & FIELD_ALIASES[group])


def _signature_score(headers, sig):
    req=sig['required']; opt=sig.get('optional',[])
    req_hits=sum(1 for g in req if _has_group(headers,g))
    if req_hits < len(req):
        return 0.0
    opt_hits=sum(1 for g in opt if _has_group(headers,g))
    if opt_hits < int(sig.get('min_optional',0)):
        return 0.0
    opt_ratio=(opt_hits/len(opt)) if opt else 1.0
    return min(1.0,0.88+0.12*opt_ratio)


def _detect_encoding_bytes(raw: bytes):
    # Örnek blok UTF-8 çok baytlı bir karakterin ortasında bitebilir. Incremental
    # decoder final=False ile yalnız kesilmiş son karakteri tolere eder; dosyanın
    # geri kalanındaki gerçek kodlama hatalarını gizlemez.
    if raw.startswith((codecs.BOM_UTF32_LE,codecs.BOM_UTF32_BE)):return 'utf-32'
    if raw.startswith((codecs.BOM_UTF16_LE,codecs.BOM_UTF16_BE)):return 'utf-16'
    for enc in ('utf-8-sig','utf-8','cp1254','cp1252','latin-1'):
        try:
            dec=codecs.getincrementaldecoder(enc)(errors='strict')
            dec.decode(raw,final=False)
            return enc
        except UnicodeDecodeError:
            continue
    return 'utf-8'


def _decode_sample(path: Path, max_bytes=512*1024):
    # Büyük CSV'nin tamamını belleğe alma; sınıflandırma için yalnız ilk örnek blok yeterlidir.
    with path.open('rb') as fh:
        raw=fh.read(max_bytes)
    enc=_detect_encoding_bytes(raw)
    try:
        dec=codecs.getincrementaldecoder(enc)(errors='strict')
        return dec.decode(raw,final=False),enc
    except Exception:
        return raw.decode(enc,errors='replace'),enc


def _detect_delimiter(text):
    sample=text[:65536]
    try:
        return csv.Sniffer().sniff(sample,delimiters=';,\t|').delimiter
    except Exception:
        lines=[ln for ln in sample.splitlines() if ln.strip()][:8]
        if not lines:return ';'
        candidates=[';',',','\t','|']
        return max(candidates,key=lambda d:sum(line.count(d) for line in lines))


def _sample_rows(text, delimiter, limit=80):
    rows=[]
    try:
        for row in csv.reader(text.splitlines(),delimiter=delimiter):
            rows.append(row)
            if len(rows)>=limit:break
    except Exception:
        return []
    return rows


def _best_header(rows):
    best=None
    for idx,row in enumerate(rows[:20]):
        headers={_norm_header(v) for v in row if str(v or '').strip()}
        if len(headers)<2:continue
        scored=[]
        for sig in SIGNATURES:
            score=_signature_score(headers,sig)
            if score:
                # Daha fazla zorunlu alan isteyen imza daha özgüldür. Örn. gerçek MB52
                # dosyasında 'Depo Türü' bulunsa bile genel SITE_DEPOLAR imzasına yenilmez.
                scored.append((len(sig.get('required',[])),score,sig))
        if not scored:continue
        scored.sort(key=lambda x:(x[0],x[1]),reverse=True)
        specificity,score,sig=scored[0]
        second=0.0
        for sp,sc,other in scored[1:]:
            if sp!=specificity:
                break
            if other['source']!=sig['source']:
                second=sc
                break
        cand={'header_row':idx,'headers':headers,'score':score,'second':second,'specificity':specificity,'signature':sig}
        if best is None or cand['score']>best['score'] or (cand['score']==best['score'] and idx<best['header_row']):best=cand
    return best


def _header_set_from_row(row):
    return {_norm_header(v) for v in (row or []) if str(v or '').strip()}


def _missing_required_groups(header_set, sig):
    return [g for g in sig.get('required',[]) if not _has_group(header_set,g)]


def _expected_signatures(expected):
    exp=str(expected or '').upper()
    if not exp:
        return list(SIGNATURES)
    return [s for s in SIGNATURES if s['source']==exp] or list(SIGNATURES)


def _best_header_for_expected(rows, expected=None):
    """Genel tarama; expected verilirse yalnız o kaynak imzaları denenir."""
    expected_sigs=_expected_signatures(expected)
    best=None
    for idx,row in enumerate(rows[:40]):
        headers=_header_set_from_row(row)
        if len(headers)<2:continue
        scored=[]
        for sig in expected_sigs:
            score=_signature_score(headers,sig)
            if score:
                scored.append((len(sig.get('required',[])),score,sig))
        if not scored:continue
        scored.sort(key=lambda x:(x[0],x[1]),reverse=True)
        specificity,score,sig=scored[0]
        second=0.0
        for sp,sc,other in scored[1:]:
            if sp!=specificity:break
            if other['source']!=sig['source']:
                second=sc;break
        cand={'header_row':idx,'headers':headers,'score':score,'second':second,'specificity':specificity,'signature':sig,'raw':row}
        if best is None or cand['score']>best['score'] or (cand['score']==best['score'] and idx<best['header_row']):
            best=cand
    return best


def _scan_csv(path: Path, origin: str, min_conf: float, expected=None):
    try:
        text,encoding=_decode_sample(path)
        delimiter=_detect_delimiter(text)
        rows=_sample_rows(text,delimiter)
        best=_best_header_for_expected(rows,expected) if expected else _best_header(rows)
        if not best:
            for alternative in (';',',','\t','|'):
                if alternative==delimiter:continue
                candidate_rows=_sample_rows(text,alternative)
                candidate=_best_header_for_expected(candidate_rows,expected) if expected else _best_header(candidate_rows)
                if candidate:
                    delimiter,rows,best=alternative,candidate_rows,candidate
                    break
        if not best:
            # Manuel seçimde hangi zorunlu alanların eksik olduğunu açıkça söyle.
            probe_row=None
            for row in rows[:40]:
                if sum(1 for v in row if str(v or '').strip())>=2:
                    probe_row=row;break
            if expected and probe_row is not None:
                header_set=_header_set_from_row(probe_row)
                for sig in _expected_signatures(expected):
                    missing=_missing_required_groups(header_set,sig)
                    if missing:
                        labels={'depot_code':'Depo Kodu','material_code_exact':'Malzeme Kodu','planned':'Keşif'}
                        need=', '.join(labels.get(g,g) for g in missing)
                        found=', '.join(str(v).strip() for v in probe_row if str(v or '').strip())
                        return {'path':path,'origin':origin,'classified':False,
                                'reason':f'Tanımlayıcı sütun başlığı bulunamadı. Eksik: {need}. Dosyadaki başlıklar: {found}'}
            return {'path':path,'origin':origin,'classified':False,'reason':'Tanımlayıcı sütun başlığı bulunamadı.'}
        score=float(best['score']); second=float(best['second'])
        if score<min_conf:
            return {'path':path,'origin':origin,'classified':False,'reason':f'Eşleşme güveni düşük (%{round(score*100)}).'}
        if (not expected) and second and score-second<0.05:
            return {'path':path,'origin':origin,'classified':False,'reason':'Birden fazla kaynak yapısına benzer bulundu.'}
        st=path.stat();sig=best['signature']
        return {
            'path':path,'origin':origin,'classified':True,'source':sig['source'],'role':sig['role'],
            'score':score,'confidence':round(score*100),'headerRow':best['header_row'],'headers':best['headers'],
            'delimiter':delimiter,'encoding':encoding,'sampleRows':rows,'size':st.st_size,'mtime':st.st_mtime,'mtime_ns':st.st_mtime_ns
        }
    except Exception as exc:
        return {'path':path,'origin':origin,'classified':False,'reason':f'CSV okunamadı: {exc}'}


# Source Excel files are materialized as validated local CSV cache files.
# Original corporate workbooks remain unmodified and are never opened for writing.
_EXCEL_SOURCE_CACHE_ROOT = Path(os.environ.get('LOCALAPPDATA') or tempfile.gettempdir()) / 'TalepKontrol' / 'ExcelSourceCache'

def _excel_safe_name(text):
    return re.sub(r'[^a-zA-Z0-9_\-]+', '_', unicodedata.normalize('NFKD', str(text or 'Sheet')))[:48] or 'Sheet'

def _legacy_excel_to_xlsx(path, temp_dir):
    if os.name != 'nt':
        raise ValueError('Eski Excel .xls/.xlsb için Windows ve Microsoft Excel gereklidir.')
    ps = APP_DIR / 'EXCEL_ESKI_DONUSTUR.ps1'
    if not ps.is_file():
        raise ValueError('Eski Excel dönüşüm bileşeni kurulu değil.')
    target=temp_dir / 'legacy_source.xlsx'
    env=os.environ.copy();env['TALEP_EXCEL_SOURCE']=str(path);env['TALEP_EXCEL_TARGET']=str(target)
    cmd=['powershell.exe','-NoLogo','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(ps)]
    proc=subprocess.run(cmd,capture_output=True,text=True,timeout=240,env=env,
         creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if proc.returncode or not target.is_file():
        raise ValueError('Microsoft Excel dönüşümü başarısız (Excel kurulu olmalıdır): '+(proc.stderr or proc.stdout)[-500:])
    return target

def _excel_scan(path, origin, min_conf, expected=None):
    # Cache key changes whenever the original file size or modification timestamp changes.
    # Concurrent file edits are rejected instead of exposing a partial import.
    workpath=None
    try:
        stat_before=path.stat()
        import hashlib as _hashlib
        import contextlib
        with tempfile.TemporaryDirectory(prefix='talep_excel_') as td:
            workpath=path
            if path.suffix.lower() in ('.xls','.xlsb'):
                workpath=_legacy_excel_to_xlsx(path,Path(td))
            sheets,_=_xlsx_workbook_info(workpath)
            if not sheets:
                raise ValueError('Excel çalışma sayfası bulunamadı.')
            out=[]
            _EXCEL_SOURCE_CACHE_ROOT.mkdir(parents=True,exist_ok=True)
            for sh in sheets[:60]:
                name=sh.get('name','Sheet')
                try:
                    sample=list(_xlsx_rows(workpath,name,limit=40))
                    best=_best_header(sample)
                    if not best:
                        continue
                    group=best['signature']['source']
                    if expected and group not in (expected, 'ZMM098'):
                        continue
                    key=_hashlib.sha256((str(path).lower()+'|'+name+'|'+str(stat_before.st_size)+'|'+str(stat_before.st_mtime_ns)).encode('utf-8')).hexdigest()[:24]
                    cache=_EXCEL_SOURCE_CACHE_ROOT / (_excel_safe_name(path.stem)+'__'+_excel_safe_name(name)+'__'+key+'.csv')
                    if not cache.is_file() or cache.stat().st_size==0:
                        stage=cache.with_name(cache.name + '.' + uuid.uuid4().hex + '.partial')
                        try:
                            with stage.open('w',encoding='utf-8-sig',newline='') as f:
                                writer=csv.writer(f,delimiter=';',lineterminator='\n')
                                for row in _xlsx_rows(workpath,name):writer.writerow(row)
                            if (path.stat().st_size,path.stat().st_mtime_ns)!=(stat_before.st_size,stat_before.st_mtime_ns):
                                raise RuntimeError('Excel dosyası okuma sırasında değişti; veri alınmadı.')
                            if stage.stat().st_size<4:raise ValueError('Boş Excel sayfası')
                            os.replace(stage,cache)
                            os.utime(cache,ns=(stat_before.st_atime_ns,stat_before.st_mtime_ns))
                        finally:
                            stage.unlink(missing_ok=True)
                    meta=_scan_csv(cache,origin,min_conf)
                    if meta.get('classified'):
                        meta.update({'originOriginal':str(path),'originalName':path.name+' / '+name,
                                     'sourceFormat':path.suffix.lower().lstrip('.'),
                                     'mtime':stat_before.st_mtime,'mtime_ns':stat_before.st_mtime_ns})
                        out.append(meta)
                except Exception as sh_exc:
                    out.append({'path':path,'origin':origin,'classified':False,'reason':f'Excel sayfası {name}: {sh_exc}'})
            if not out:
                return [{'path':path,'origin':origin,'classified':False,'reason':'Excel sayfalarında tanınan kaynak başlığı bulunamadı.'}]
            return out
    except Exception as exc:
        return [{'path':path,'origin':origin,'classified':False,'reason':f'Excel okunamadı: {exc}'}]

def _source_scan_candidate(path, origin, min_conf, expected=None):
    try:
        revision = _source_file_revision(path)
        return [dict(meta) for meta in _scan_source_revision(path, revision, origin, min_conf, expected)]
    except OSError as exc:
        return [{'path': path, 'origin': origin, 'classified': False, 'reason': str(exc)}]


@lru_cache(maxsize=512)
def _scan_source_revision(path, revision, origin, min_conf, expected):
    if path.suffix.lower() == '.csv':
        return [_scan_csv(path, origin, min_conf, expected)]
    return _excel_scan(path, origin, min_conf, expected)

def _work_code(value):
    n=_norm_header(value)
    if n=='t' or 'tesis' in n:return 'T'
    if n=='b' or 'bakim' in n:return 'B'
    if n=='k' or 'ket' in n:return 'K'
    if n=='l' or 'led' in n:return 'L'
    return ''


def _column_index(headers, group):
    for i,v in enumerate(headers):
        if _norm_header(v) in FIELD_ALIASES[group]:return i
    return -1


def _read_rows_for_meta(meta, max_rows=1500):
    path=meta['path'];encoding=meta['encoding'];delimiter=meta['delimiter']
    try:
        with path.open('r',encoding=encoding,errors='replace',newline='') as fh:
            reader=csv.reader(fh,delimiter=delimiter)
            out=[]
            for i,row in enumerate(reader):
                if i<meta['headerRow']:continue
                out.append(row)
                if len(out)>=max_rows:break
            return out
    except Exception:return []


def _build_depot_work_map(candidates):
    dep=[c for c in candidates if c.get('classified') and c.get('source')=='TANIMLAR' and c.get('role')=='SITE_DEPOLAR']
    if not dep:return {}
    preferred=[c for c in dep if c['origin']=='external'] or dep
    meta=max(preferred,key=lambda x:x['mtime_ns'])
    rows=_read_rows_for_meta(meta,100000)
    if not rows:return {}
    header=rows[0];dy_i=_column_index(header,'storage');wt_i=_column_index(header,'work_type')
    if dy_i<0 or wt_i<0:return {}
    out={}
    for row in rows[1:]:
        if dy_i>=len(row) or wt_i>=len(row):continue
        dy=str(row[dy_i] or '').strip();code=_work_code(row[wt_i])
        if dy and code:out[dy]=code
    return out


def _kesif_role_from_text(value):
    n=_norm_header(value)
    if not n:return ''
    # En ayırt edici ifadeler önce kontrol edilir. Dört keşif CSV'si aynı
    # kolon şemasını kullandığı için yalnız kolon adına bakarak tür seçilemez.
    if 'led' in n or 'armaturdonusum' in n:return 'L'
    if 'bakim' in n:return 'B'
    if 'ket' in n or 'yapibaglanti' in n or re.search(r'(^|[^a-z])yb([^a-z]|$)', str(value or '').lower()):return 'K'
    if 'tesis' in n:return 'T'
    return ''


def _infer_kesif_role(meta,depot_work):
    rows=meta.get('sampleRows') or []
    if not rows:return 'UNKNOWN'
    header=rows[meta['headerRow']] if meta['headerRow']<len(rows) else []
    wt_i=_column_index(header,'work_type');dy_i=_column_index(header,'depot_code')
    # Grup Tanımı ve Proje tüm güncel keşif CSV'lerinde vardır ve iş türünü
    # dosya adından bağımsız ayırmak için en güvenilir içerik alanlarıdır.
    text_indexes=[]
    for group in ('group_desc','project_name'):
        idx=_column_index(header,group)
        if idx>=0:text_indexes.append(idx)
    counts=Counter()
    for row in rows[meta['headerRow']+1:]:
        code=''
        if wt_i>=0 and wt_i<len(row):
            c=_work_code(row[wt_i])
            if c in ('T','K','B','L'):code=c
        if not code:
            for idx in text_indexes:
                if idx<len(row):
                    code=_kesif_role_from_text(row[idx])
                    if code:break
        if not code and dy_i>=0 and dy_i<len(row):
            dy=str(row[dy_i] or '').strip()
            # Bxxx depolar bakım için güçlü bir içerik göstergesidir.
            if dy.upper().startswith('B') and len(dy)>=2:code='B'
            if not code:code=depot_work.get(dy,'')
        if code:counts[code]+=1
    if counts:
        total=sum(counts.values());code,n=counts.most_common(1)[0]
        if len(counts)==1 or n/max(1,total)>=0.70:return code
        return 'MIXED'
    # İçerikten tür çıkmazsa dosya adından (Tesis_Verileri / KET_Verileri …) tahmin et.
    try:
        stem=_kesif_role_from_text(Path(meta.get('path') or '').stem)
        if stem:return stem
    except Exception:
        pass
    return 'UNKNOWN'


def _choose_latest(cands):
    """En güncel, yüksek güvenli ve mümkünse üst klasör (kurumsal) kaynağı seç."""
    if not cands:
        return None
    preferred = [c for c in cands if c.get('origin') == 'external'] or list(cands)

    def rank(c):
        lane = 1 if c.get('source_lane') == 'corporate-parent' else 0
        return (int(c.get('mtime_ns') or 0),
                int(c.get('confidence') or 0),
                int(c.get('size') or 0),
                lane)

    return max(preferred, key=rank)


def _sheet_name(source,role,path):
    if source=='TANIMLAR':return role
    if source=='KESIFLER':
        return {'T':'Tesis_Verileri','K':'KET_Verileri','B':'BAKIM_Verileri','L':'LED_Verileri','MIXED':'KESIF_KARMA','UNKNOWN':'KESIF_TANIMSIZ'}.get(role,'KESIF_TANIMSIZ')
    return source


def _public_file(meta,source,index):
    p=meta['path'];st=p.stat();role=meta.get('role') or source
    return {
        'name':meta.get('originalName') or p.name,'format':meta.get('sourceFormat') or 'csv','sourceOriginal':meta.get('originOriginal') or str(p),'path':str(p),'size':st.st_size,'lastModified':int(st.st_mtime*1000),
        'modifiedIso':time.strftime('%Y-%m-%dT%H:%M:%S',time.localtime(st.st_mtime)),
        'origin':meta['origin'],'role':role,'sheet':_sheet_name(source,role,p),
        'confidence':meta.get('confidence',0),'delimiter':meta.get('delimiter',';'),'encoding':meta.get('encoding') or 'utf-8',
        'headerRow':int(meta.get('headerRow',0)),
        'sourceLane':meta.get('source_lane') or '','sourceFolder':meta.get('source_folder') or '',
        'url':'/api/file?source='+urllib.parse.quote(source)+'&index='+str(index)
    }


def source_snapshot():
    cfg=load_config();min_conf=float(cfg.get('csv_detection_min_confidence',0.72) or 0.72)
    recursive=bool(cfg.get('recursive',False));max_depth=revision_runtime.scan_max_depth(cfg);all_scan=[]
    external_raw=str(cfg.get('external_root') or '').strip()
    external_root=_resolve_setting_path(external_raw,BUNDLED_ROOT) if external_raw else BUNDLED_ROOT.resolve()
    corporate_root=_corporate_document_root(cfg, external_root)
    if cfg.get('strict_external_sources'):
        # 8-Talep Kontrol altı + 1-Ortak Döküman Alanı üst klasör SAP kaynakları.
        # 0-Database / 9-Uygulama / 9-TestSAP / 10-Referans asla kaynak olarak taranmaz
        # (yalnız APP_SOURCE_FOLDERS / PARENT_SOURCE_FOLDERS taranır).
        # [10] recursive max derinlik 1 (scan_max_depth).
        app_folders=_normalize_folder_map(cfg.get('source_subfolders'), APP_SOURCE_FOLDERS)
        parent_folders=_normalize_folder_map(cfg.get('parent_source_folders'), PARENT_SOURCE_FOLDERS)
        _scan_mapped_folders(all_scan, app_folders, external_root, recursive, min_conf, 'talep-kontrol', max_depth)
        if str(corporate_root).rstrip('\\/').casefold() != str(external_root).rstrip('\\/').casefold():
            _scan_mapped_folders(all_scan, parent_folders, corporate_root, recursive, min_conf, 'corporate-parent', max_depth)
    else:
        roots=[external_root,BUNDLED_ROOT.resolve()]
        for idx,root in enumerate(roots):
            root=root.resolve()
            origin='bundled' if root==BUNDLED_ROOT.resolve() else 'external'
            if idx and roots[0].resolve()==root:continue
            for path in iter_candidates(root, recursive if origin=='external' else False, max_depth if origin=='external' else 0):
                for meta in _source_scan_candidate(path,origin,min_conf):
                    meta=dict(meta);meta['source_lane']='talep-kontrol' if origin=='external' else 'bundled'
                    all_scan.append(meta)
    classified=[c for c in all_scan if c.get('classified')]
    depot_work=_build_depot_work_map(classified)
    for c in classified:
        if c.get('source')=='KESIFLER':c['role']=_infer_kesif_role(c,depot_work)

    selected={k:[] for k in SOURCE_NAMES};ignored=[]
    for source in ('ZMM048','MB51','MB52','ZMM098'):
        cs=[c for c in classified if c.get('source')==source]
        pick=_choose_latest(cs)
        if pick:selected[source]=[pick]
        for c in cs:
            if pick is not None and c is not pick:
                lane=c.get('source_lane') or '?'
                winner=pick.get('source_lane') or '?'
                ignored.append((c,f'{source}: daha güncel/sağlıklı aday seçildi ({winner} > {lane}).'))

    for role in ('SITE_DEPOLAR','SITE_PROJELER','SITE_MALZEMELER','TB_ISLEM_TURU','TB_TEDAS_KOD'):
        cs=[c for c in classified if c.get('source')=='TANIMLAR' and c.get('role')==role]
        pick=_choose_latest(cs)
        if pick:selected['TANIMLAR'].append(pick)
        for c in cs:
            if pick is not None and c is not pick:ignored.append((c,f'TANIMLAR/{role} için daha güncel içerik bulundu.'))

    for role in ('T','K','B','L','MIXED','UNKNOWN'):
        cs=[c for c in classified if c.get('source')=='KESIFLER' and c.get('role')==role]
        pick=_choose_latest(cs)
        if pick:selected['KESIFLER'].append(pick)
        for c in cs:
            if pick is not None and c is not pick:ignored.append((c,f'KESIFLER/{role} için daha güncel içerik bulundu.'))

    result={};missing=[]
    for source in SOURCE_NAMES:
        chosen=sorted(selected[source],key=lambda x:(x['mtime_ns'],x['path'].name.lower()))
        if not chosen:
            result[source]=None;missing.append(source);continue
        files=[_public_file(meta,source,i) for i,meta in enumerate(chosen)]
        size=sum(x['size'] for x in files);lm=max(x['lastModified'] for x in files)
        origins={x['origin'] for x in files};origin='external' if 'external' in origins else 'bundled'
        conf=round(sum(x['confidence'] for x in files)/len(files))
        lanes={str(x.get('source_lane') or '') for x in chosen}
        result[source]={
            'name':files[0]['name'] if len(files)==1 else f'{len(files)} kaynak dosyası',
            'path':files[0]['path'] if len(files)==1 else ' | '.join(x['name'] for x in files),
            'size':size,'lastModified':lm,'modifiedIso':time.strftime('%Y-%m-%dT%H:%M:%S',time.localtime(lm/1000)),
            'origin':origin,'confidence':conf,'detection':'content','files':files,
            'sourceLane':next(iter(lanes)) if len(lanes)==1 else 'mixed'
        }

    diagnostics=[]
    if cfg.get('strict_external_sources'):
        if not external_root.is_dir():
            diagnostics.append({'level':'bad','text':'Kurumsal Talep Kontrol klasörüne erişilemiyor: '+str(external_root)})
        else:
            for dirname in APP_SOURCE_FOLDERS:
                if not (external_root/dirname).is_dir():
                    diagnostics.append({'level':'warn','text':'Talep Kontrol kaynak alt klasörü yok: '+dirname})
        if not corporate_root.is_dir():
            diagnostics.append({'level':'warn','text':'Üst ortak belge alanına erişilemiyor: '+str(corporate_root)})
        else:
            for dirname in PARENT_SOURCE_FOLDERS:
                if not (corporate_root/dirname).is_dir():
                    diagnostics.append({'level':'warn','text':'Üst klasör kaynak yolu yok: '+dirname})
    for c in all_scan:
        if not c.get('classified'):
            diagnostics.append({'level':'warn','text':f"Kaynak tanınamadı: {c['path'].name} — {c.get('reason','yapı eşleşmedi')}"})
    for c,reason in ignored:
        diagnostics.append({'level':'warn','text':f"Kaynak yedek/eskimiş olarak atlandı: {c['path'].name} — {reason}"})
    unknown=[x for x in selected['KESIFLER'] if x.get('role')=='UNKNOWN']
    if unknown:
        diagnostics.append({'level':'warn','text':'Bazı keşif CSV dosyaları TESİS/KET/BAKIM/LED alt türüne kesin ayrılamadı; satırlar TANIMLAR depo iş türü üzerinden değerlendirilecek.'})
    cfg['_scan_diagnostics']=diagnostics;cfg['_scan_count']=len(all_scan)
    cfg['_corporate_document_root']=str(corporate_root)
    return cfg,result,missing



def _source_digest(info):
    if not info:return ''
    rows=[]
    for f in (info.get('files') or []):
        path=Path(f.get('path') or '')
        try:
            st=path.stat(); qh=indexed_engine.quick_hash(path) if hasattr(indexed_engine,'quick_hash') else ''
        except Exception:
            st=None; qh=''
        rows.append({'name':str(f.get('name') or path.name),'role':str(f.get('role') or ''),'size':int(st.st_size if st else f.get('size') or 0),'mtime':int(st.st_mtime_ns if st else 0),'quick':qh})
    rows.sort(key=lambda x:(x['role'],x['name']))
    import hashlib
    return hashlib.sha256(json.dumps(rows,ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest()


def _file_quick_hash(path):
    try:return indexed_engine.quick_hash(Path(path))
    except Exception:
        try:
            import hashlib
            h=hashlib.sha256(); p=Path(path); h.update(str(p.stat().st_size).encode())
            with p.open('rb') as fh:
                h.update(fh.read(1024*1024))
            return h.hexdigest()
        except Exception:return ''


def _json_load(path, default):
    try:return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except Exception:return default


def _json_save(path, obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.next')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(tmp,path)


def _current_windows_identity():
    user=(os.environ.get('USERNAME') or os.environ.get('USER') or 'unknown').strip()
    domain=(os.environ.get('USERDOMAIN') or '').strip()
    computer=(os.environ.get('COMPUTERNAME') or socket.gethostname() or '').strip()
    login=(f'{domain}\\{user}' if domain and '\\' not in user else user) or 'unknown'
    ip=''
    try: ip=socket.gethostbyname(socket.gethostname())
    except Exception: pass
    return {'login':login,'username':user,'domain':domain,'computerName':computer,'ip':ip,'sessionStartedAt':SESSION_STARTED_AT,'appVersion':APP_VERSION,'appBuild':APP_BUILD}

def load_user_responsibilities():
    data=_json_load(USER_RESP_PATH,{'users':{}})
    if not isinstance(data,dict): data={'users':{}}
    if not isinstance(data.get('users'),dict): data['users']={}
    return data

def save_user_responsibilities(payload, actor='ADMIN'):
    users=payload.get('users') if isinstance(payload,dict) else None
    if not isinstance(users,dict): raise ValueError('Kullanıcı sorumluluk listesi geçersiz.')
    clean={}
    for k,v in users.items():
        login=str(k or '').strip()
        if not login or not isinstance(v,dict): continue
        role=str(v.get('role') or 'NORMAL_USER').strip().upper()
        admin_role=role in ('ADMIN','ADMINISTRATOR')
        nav_dc=v.get('navDataCenter'); nav_mgmt=v.get('navManagement')
        if nav_dc is None: nav_dc=admin_role
        if nav_mgmt is None: nav_mgmt=admin_role
        clean[login.lower()]={
            'login':login,
            'displayName':str(v.get('displayName') or '').strip(),
            'role':role,
            'primaryProvinces':[str(x).strip() for x in (v.get('primaryProvinces') or []) if str(x).strip()],
            'backupProvinces':[str(x).strip() for x in (v.get('backupProvinces') or []) if str(x).strip()],
            'workTypes':[str(x).strip().upper() for x in (v.get('workTypes') or []) if str(x).strip()],
            'depots':[str(x).strip() for x in (v.get('depots') or []) if str(x).strip()],
            'navDataCenter':bool(nav_dc),
            'navManagement':bool(nav_mgmt),
            'active':bool(v.get('active',True))
        }
    out={'users':clean,'updatedAt':datetime.now().astimezone().isoformat(),'updatedBy':actor}
    _json_save(USER_RESP_PATH,out)
    DATA_ARCH_V2.audit('USER','RESPONSIBILITIES_UPDATED',actor,'USER_RESPONSIBILITIES','ALL',{'count':len(clean)})
    return out

def user_context(audit=False):
    global _SESSION_AUDITED
    ident=_current_windows_identity(); users=load_user_responsibilities().get('users',{})
    resp=users.get(ident['login'].lower()) or users.get(ident['username'].lower()) or {
        'login':ident['login'],'displayName':'','role':'NORMAL_USER','primaryProvinces':[],'backupProvinces':[],'workTypes':[],'depots':[],'navDataCenter':False,'navManagement':False,'active':True
    }
    if central_security.is_designated_administrator():
        resp={**resp,'role':'ADMINISTRATOR','active':True,'navDataCenter':True,'navManagement':True}
    role_u=str(resp.get('role') or '').upper()
    admin_role=role_u in ('ADMIN','ADMINISTRATOR')
    nav_dc=resp.get('navDataCenter'); nav_mgmt=resp.get('navManagement')
    if nav_dc is None: nav_dc=admin_role
    if nav_mgmt is None: nav_mgmt=admin_role
    if aktif_admin_allowed():
        nav_dc=True; nav_mgmt=True
    resp={**resp,'navDataCenter':bool(nav_dc),'navManagement':bool(nav_mgmt)}
    result={**ident,'responsibility':resp,'aktifAdminAllowed':aktif_admin_allowed(),'hermesAdminAllowed':aktif_admin_allowed(),'navDataCenter':bool(nav_dc),'navManagement':bool(nav_mgmt)}
    if audit and not _SESSION_AUDITED:
        try: DATA_ARCH_V2.audit('SESSION','SESSION_OPENED',ident['login'],'COMPUTER',ident['computerName'],result)
        except Exception: pass
        _SESSION_AUDITED=True
    return result

def _notif_state():
    d=_json_load(NOTIFICATION_PATH,{'items':{}})
    if not isinstance(d,dict): d={'items':{}}
    if not isinstance(d.get('items'),dict): d['items']={}
    return d

def _save_notif_state(d): _json_save(NOTIFICATION_PATH,d)

def _notif_signature(title,message,severity,category,meta):
    raw=json.dumps({'title':title,'message':message,'severity':severity,'category':category,'meta':meta or {}},ensure_ascii=False,sort_keys=True,default=str).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()[:24]

def _notif_upsert(d,nid,title,message,severity='INFO',category='SYSTEM',meta=None,actions=None):
    now=datetime.now().astimezone().isoformat(); old=d['items'].get(nid) or {}; sig=_notif_signature(title,message,severity,category,meta)
    status=old.get('status') or 'OPEN'; read=bool(old.get('read',False))
    # Kullanıcı tarafından temizlenen aynı olay tekrar görünmez; olayın içeriği değişirse yeni olay gibi yeniden açılır.
    if status=='CLEARED' and str(old.get('signature') or '')!=sig:
        status='OPEN'; read=False
    item={
        'id':nid,'title':title,'message':message,'severity':severity,'category':category,
        'meta':meta or {},'actions':actions or [],'createdAt':old.get('createdAt') or now,'updatedAt':now,
        'status':status,'read':read,'signature':sig
    }
    for k in ('resolvedAt','resolvedBy','clearedAt','clearedBy'):
        if old.get(k): item[k]=old.get(k)
    d['items'][nid]=item; return item

def _mb51_reconcile(reservation_no, material_code, approved_qty=0, scope=None):
    res=str(reservation_no or '').strip();mat=str(material_code or '').strip()
    if not res or not mat:return mb51_reconciliation.unknown('Rezervasyon ve malzeme zorunludur.')
    try:
        with indexed_engine.connect(_active_index_db()) as c:
            return mb51_reconciliation.reconcile_connection(c,res,mat,approved_qty,scope)
    except Exception as exc:return mb51_reconciliation.unknown(str(exc))

def load_manual_tesis_projects():
    d=_json_load(MANUAL_TESIS_PROJECT_PATH,{'projects':[]})
    if not isinstance(d,dict): d={'projects':[]}
    if not isinstance(d.get('projects'),list): d['projects']=[]
    return d

def add_manual_tesis_project(payload, actor=None):
    actor=actor or user_context().get('login') or 'USER'
    depot=str(payload.get('depot') or '').strip().upper(); code=str(payload.get('projectCode') or '').strip(); name=str(payload.get('projectName') or '').strip()
    rows=payload.get('discoveryRows') or []
    if not depot or not name: raise ValueError('Depo ve proje adı zorunludur.')
    # Pull all current TESIS rows; allocates missing *local* IDs before previewing next number.
    known=operations_work_snapshot('T').get('projects') or []
    if any(str(r.get('dy') or '')==depot and str(r.get('projectNorm') or '')==indexed_engine.norm(name) for r in known):
        raise ValueError('Bu depoda aynı isimde bir proje zaten mevcut; mükerrer kayıt oluşturulmadı.')
    with indexed_engine.connect(_active_index_db()) as dbc:
        master=[dict(r) for r in dbc.execute('SELECT dy,project_id,project_norm FROM projects').fetchall()]
    existing=load_manual_tesis_projects().get('projects') or []
    if not code:code=project_ids28r.preview_next(depot,master,existing,PROJECT_IDS28R_PATH)
    if any(str(r.get('projectCode') or '')==code and str(r.get('dy') or r.get('depot') or '')==depot for r in known+existing):
        raise ValueError('Proje kodu başka bir projede kullanılıyor.')
    if not isinstance(rows,list) or not rows: raise ValueError('Yeni TESİS projesi için en az bir keşif malzeme satırı girilmelidir.')
    clean=[]
    for r in rows:
        mc=str((r or {}).get('materialCode') or '').strip(); qty=float((r or {}).get('planned') or 0); uom=str((r or {}).get('uom') or '').strip(); desc=str((r or {}).get('materialDesc') or '').strip()
        if not mc or qty<=0: raise ValueError('Keşif satırlarında malzeme kodu ve sıfırdan büyük keşif miktarı zorunludur.')
        clean.append({'materialCode':mc,'materialDesc':desc,'uom':uom,'planned':qty,'given':0.0,'remaining':qty})
    data=load_manual_tesis_projects(); pid='TMP-'+datetime.now().strftime('%Y%m%d%H%M%S')+'-'+uuid.uuid4().hex[:5].upper(); now=datetime.now().astimezone().isoformat()
    item={'id':pid,'depot':depot,'projectCode':code,'projectName':name,'projectNorm':indexed_engine.norm(name or code),'discoveryRows':clean,'status':'AKTIF','createdAt':now,'createdBy':actor}
    data['projects'].append(item); _json_save(MANUAL_TESIS_PROJECT_PATH,data)
    DATA_ARCH_V2.audit('PROJECT','TESIS_PROJECT_CREATED',actor,'TESIS_PROJECT',pid,item)
    d=_notif_state();_notif_upsert(d,'NEWPROJ-'+pid,'Yeni TESİS projesi eklendi',f'{depot} deposuna {name or code} projesi ve {len(clean)} keşif kalemi eklendi.','INFO','PROJE',{'depot':depot,'projectCode':code,'projectName':name},[{'label':'TESİS ekranına git','action':'OPEN_TESIS','depot':depot}]);_save_notif_state(d)
    return item

def _manual_project_rows(depot,project_norm):
    out=[]
    for p in load_manual_tesis_projects().get('projects',[]):
        if str(p.get('depot') or '')!=str(depot or ''):continue
        if str(p.get('projectNorm') or '')!=str(project_norm or ''):continue
        for r in p.get('discoveryRows') or []:
            out.append({'dy':depot,'projectNorm':p.get('projectNorm'),'projectName':p.get('projectName'),'projectCode':p.get('projectCode'),'materialCode':r.get('materialCode'),'materialDesc':r.get('materialDesc'),'uom':r.get('uom'),'planned':r.get('planned',0),'given':r.get('given',0),'remaining':r.get('remaining',0),'negativeRows':1 if float(r.get('remaining') or 0)<0 else 0,'issueRows':0,'manualProject':True})
    return out

def build_notifications(force_mb51=False):
    d=_notif_state()
    # Kaynak değişiklikleri — [5] sessiz accept: "onay bekliyor" yerine otomatik kabul metni
    try:
        cfg,_,missing=source_snapshot_cached(force=False)
        for p in cfg.get('_pending_source_updates',[]) or []:
            src=str(p.get('source') or 'KAYNAK')
            msg='Yeni kaynak sessiz ACTIVE kabul ile işlenecek.' if revision_runtime.pending_auto_accept_enabled(cfg) else 'Yeni kaynak verisi inceleme bekliyor.'
            _notif_upsert(d,'SRC-'+src,f'Yeni {src} kaynak verisi',msg,'INFO','VERI_KAYNAKLARI',p,[{'label':'Veri Merkezi','action':'OPEN_DATA_CENTER'}])
        for src in missing or []:_notif_upsert(d,'MISS-'+str(src),f'{src} eksik','Zorunlu kaynak yok.','CRITICAL','VERI_KAYNAKLARI',{'source':src},[{'label':'Veri Merkezi','action':'OPEN_DATA_CENTER'}])
        # [2] 24s tazelik uyarısı (bildirim; kilit değil)
        try:
            engine=_engine_snapshot(); health=DATA_ARCH_V2.health(engine,engine.get('quality') or {}, None)
            warn_h=float(cfg.get('freshness_warn_hours') or revision_runtime.SOURCE_FRESHNESS_WARN_HOURS)
            for w in revision_runtime.freshness_warnings(health, warn_h):
                _notif_upsert(d,'FRESH-'+str(w.get('source')),f"{w.get('source')} güncelliği",w.get('message'),'WARNING','VERI_KAYNAKLARI',w,[{'label':'Verileri Yenile','action':'OPEN_DATA_CENTER'}])
        except Exception:
            pass
    except Exception: pass
    # Veri kalitesi ve keşif — minimal
    try:
        eng=_engine_snapshot(); q=eng.get('quality') or {}
        for f in (q.get('findings') or [])[:30]:
            cnt=int(f.get('count') or 0)
            if cnt<=0:continue
            sev=str(f.get('severity') or 'WARNING').upper(); code=str(f.get('code') or 'QUALITY'); src=str(f.get('source') or '')
            _notif_upsert(d,'Q-'+code,f'{src}: {code}',str(f.get('message') or f.get('description') or 'Kalite bulgusu'),sev,'VERI_KALITESI',f,[{'label':'Veri Merkezi','action':'OPEN_DATA_CENTER'}])
        with indexed_engine.connect(_active_index_db()) as c:
            for wc,label in [('T','TESİS'),('K','KET&YB'),('B','BAKIM'),('L','LED')]:
                r=c.execute('SELECT COUNT(*) c FROM kesif WHERE work_code=? AND (remaining<0 OR issue=1)',[wc]).fetchone(); cnt=int(r['c'] or 0)
                if cnt:_notif_upsert(d,'KESIF-'+wc,f'{label} keşif',f'{cnt} satırda sorun.','WARNING','KESIF',{'workCode':wc,'count':cnt},[{'label':label,'action':'OPEN_WORK','workCode':wc}])
    except Exception: pass
    # [16] / hız paketi adım 2: MB51 reconcile her tick full değil — TTL + digest cache
    try:
        root=load_record_root()
        material_paths=sorted(record_visible_paths('materials',root),key=lambda x:x.stat().st_mtime,reverse=True)[:80]
        materials_stamp='|'.join(
            f"{p.name}:{p.stat().st_size}:{p.stat().st_mtime_ns}" for p in material_paths
        )
        eng_for_mb51=_engine_snapshot()
        index_digest=str(
            eng_for_mb51.get('indexSourceDigest')
            or eng_for_mb51.get('sourceDigest')
            or eng_for_mb51.get('buildId')
            or ''
        )
        scan_digest=revision_runtime.notification_mb51_scan_digest(index_digest, materials_stamp)
    except Exception:
        material_paths=[]; index_digest=''; scan_digest=''
    if revision_runtime.should_run_mb51_notification_scan(force=force_mb51, scan_digest=scan_digest):
        try:
            for path in material_paths:
                try:
                    rows=_read_csv_dict(path)
                except Exception: continue
                for group in mb51_reconciliation.group_control_rows(rows):
                    r=group['rows'][0];res=str(r.get('RezervasyonNo') or '').strip();mat=group['materialCode'];approved=group['approvedQty']
                    decision='ONAYLA' if approved>0 else 'ONAYLAMA'
                    if not res or not mat:continue
                    cid=str(r.get('KontrolID') or path.stem)
                    scope=mb51_reconciliation.header_scope(r,group['uom'])
                    item_key=revision_runtime.notification_mb51_item_key(cid, mat)
                    item_digest=revision_runtime.notification_mb51_item_digest(
                        cid, mat, approved, decision, scope, index_digest)
                    rec=revision_runtime.get_mb51_reconcile_cache(item_key, item_digest)
                    if rec is None:
                        rec=_mb51_reconcile(res,mat,approved,scope)
                        revision_runtime.put_mb51_reconcile_cache(item_key, item_digest, rec)
                    if not rec.get('verified'):
                        _notif_upsert(d,f'MB51-UNVERIFIED-{cid}-{mat}','MB51 doğrulanamadı',str(rec.get('error') or ''),'CRITICAL','MB51',{'controlId':cid,'reservationNo':res,'materialCode':mat,**rec},[
                            {'label':'Rezervasyonu aç · kesin kayıt','action':'OPEN_RESERVATION','reservationNo':res,'materialCode':mat},
                            {'label':'Kontrol kayıtları (geçmiş)','action':'OPEN_RECORDS'},
                        ])
                        continue
                    if decision!='ONAYLA' and rec.get('found') and float(rec.get('actualQty') or 0)>0:
                        _notif_upsert(
                            d,f'UNAPPROVED-{cid}-{mat}','Onaysız kalemde MB51',
                            f'{res} / {mat}: MB51’de fiili hareket var ama kalem ONAYLA değil. '
                            f'Kesin kayıt: Rezervasyonu aç → kalemi ONAYLA → Kontrol Et → «Kesin Kayıt (CSV)». '
                            f'«Kontrol Kayıtları» yalnız geçmiş görüntüler.',
                            'CRITICAL','MB51',{'controlId':cid,'reservationNo':res,'materialCode':mat,**rec},
                            [
                                {'label':'Rezervasyonu aç · kesin kayıt','action':'OPEN_RESERVATION','reservationNo':res,'materialCode':mat},
                                {'label':'Kontrol kayıtları (geçmiş)','action':'OPEN_RECORDS'},
                            ])
                    elif decision=='ONAYLA' and rec.get('found') and rec.get('status')=='FIILI_MIKTAR_FARKI':
                        is_tesis=revision_runtime.is_tesis_work(r.get('IsTuru'))
                        target=str(r.get('HedefDepo') or '').strip()
                        if is_tesis:
                            # [7] Tesis → proje dağılımı balonu; otomatik yazma yok
                            _notif_upsert(d,f'MISMATCH-{cid}-{mat}','TESİS: proje dağılımı gerekli',f'{mat}: onay {approved:g}, fiili {float(rec.get("actualQty") or 0):g}. Dağıtın.','WARNING','MB51',{'controlId':cid,'reservationNo':res,'materialCode':mat,'depot':target,'approvedQty':approved,'requiresProjectRedistribution':True,**rec},[
                                {'label':'Proje dağılımı','action':'OPEN_TESIS','depot':target,'reservationNo':res},
                                {'label':'Rezervasyonu aç · kesin kayıt','action':'OPEN_RESERVATION','reservationNo':res,'materialCode':mat},
                                {'label':'Kontrol kayıtları (geçmiş)','action':'OPEN_RECORDS'}])
                        elif revision_runtime.auto_final_eligible(False, rec):
                            # [3] MB51 mutlak — farkta MB51 kazanır → otomatik kesin kayıt adayı
                            _notif_upsert(d,f'AUTO-FINAL-{cid}-{mat}','MB51 mutlak — otomatik kesin kayıt',f'{res} / {mat}: onay {approved:g}, fiili {float(rec.get("actualQty") or 0):g}; MB51 kazanır.','INFO','MB51',{'controlId':cid,'reservationNo':res,'materialCode':mat,'autoFinalCandidate':True,'mb51Absolute':True,'approvedQty':approved,**rec},[
                                {'label':'Rezervasyonu aç','action':'OPEN_RESERVATION','reservationNo':res,'materialCode':mat},
                                {'label':'Kontrol kayıtları (geçmiş)','action':'OPEN_RECORDS'},
                            ])
                    elif decision=='ONAYLA' and revision_runtime.auto_final_eligible(revision_runtime.is_tesis_work(r.get('IsTuru')), rec):
                        # [3] Tesis dışı gerçekleşme adayı bildirimi
                        _notif_upsert(d,f'AUTO-FINAL-{cid}-{mat}','MB51 gerçekleşti — otomatik kesin kayıt',f'{res} / {mat}: önceki karar + MB51 fiili doğrulandı.','INFO','MB51',{'controlId':cid,'reservationNo':res,'materialCode':mat,'autoFinalCandidate':True,**rec},[
                            {'label':'Rezervasyonu aç','action':'OPEN_RESERVATION','reservationNo':res,'materialCode':mat},
                            {'label':'Kontrol kayıtları (geçmiş)','action':'OPEN_RECORDS'},
                        ])
        except Exception: pass
    _save_notif_state(d)
    items=list(d['items'].values());items.sort(key=lambda x:(x.get('status')!='OPEN',x.get('read',False),x.get('updatedAt','')),reverse=False)
    return items

def notification_action(payload, actor=None):
    actor=actor or user_context().get('login') or 'USER'; nid=str(payload.get('id') or '').strip(); action=str(payload.get('action') or '').upper().strip()
    d=_notif_state(); item=d['items'].get(nid)
    if not item: raise ValueError('Bildirim bulunamadı.')
    if action=='READ': item['read']=True
    elif action=='RESOLVE': item['status']='RESOLVED';item['read']=True;item['resolvedAt']=datetime.now().astimezone().isoformat();item['resolvedBy']=actor
    elif action=='REOPEN': item['status']='OPEN'
    else: raise ValueError('Geçersiz bildirim işlemi.')
    item['updatedAt']=datetime.now().astimezone().isoformat(); d['items'][nid]=item; _save_notif_state(d);DATA_ARCH_V2.audit('NOTIFICATION',action,actor,'NOTIFICATION',nid,item);return item

def clear_notifications(payload=None, actor=None):
    actor=actor or user_context().get('login') or 'USER'; payload=payload or {}; mode=str(payload.get('mode') or 'SAFE').upper().strip()
    if mode!='SAFE': raise ValueError('Geçersiz temizleme modu.')
    d=_notif_state(); now=datetime.now().astimezone().isoformat(); cleared=[]; protected=[]
    for nid,item in list(d.get('items',{}).items()):
        sev=str(item.get('severity') or 'INFO').upper(); status=str(item.get('status') or 'OPEN').upper()
        if status=='OPEN' and sev in ('CRITICAL','WARNING'):
            protected.append(nid); continue
        if status=='CLEARED': continue
        item['status']='CLEARED'; item['read']=True; item['clearedAt']=now; item['clearedBy']=actor; item['updatedAt']=now
        d['items'][nid]=item; cleared.append(nid)
    _save_notif_state(d)
    DATA_ARCH_V2.audit('NOTIFICATION','BULK_CLEAR',actor,'NOTIFICATION','SAFE',{'clearedCount':len(cleared),'protectedCount':len(protected),'clearedIds':cleared[:100],'protectedIds':protected[:100]})
    return {'cleared':len(cleared),'protected':len(protected)}


def _source_info_from_files(source, files, origin='active'):
    files=[dict(x) for x in (files or []) if x and Path(x.get('path') or '').exists()]
    if not files:return None
    for i,f in enumerate(files):
        path=Path(f['path']);st=path.stat();f['name']=f.get('name') or path.name;f['size']=st.st_size;f['lastModified']=int(st.st_mtime*1000);f['modifiedIso']=time.strftime('%Y-%m-%dT%H:%M:%S',time.localtime(st.st_mtime));f['origin']=origin;f['url']='/api/file?source='+urllib.parse.quote(source)+'&index='+str(i)
    size=sum(int(x.get('size') or 0) for x in files);lm=max(int(x.get('lastModified') or 0) for x in files)
    return {'name':files[0]['name'] if len(files)==1 else f'{len(files)} CSV dosyası','path':files[0]['path'] if len(files)==1 else ' | '.join(x['name'] for x in files),'size':size,'lastModified':lm,'modifiedIso':time.strftime('%Y-%m-%dT%H:%M:%S',time.localtime(lm/1000)),'origin':origin,'confidence':100,'detection':'managed','files':files}


def _source_info_from_files_meta(source, files, origin='active'):
    """ACTIVE meta without Path.exists/stat — light boot must not touch UNC."""
    out=[]
    for i,f in enumerate(files or []):
        if not f or not f.get('path'):continue
        nf=dict(f);path=Path(nf['path'])
        nf['name']=nf.get('name') or path.name
        nf['size']=int(nf.get('size') or 0)
        nf['lastModified']=int(nf.get('lastModified') or 0)
        if not nf.get('modifiedIso') and nf['lastModified']:
            try:nf['modifiedIso']=time.strftime('%Y-%m-%dT%H:%M:%S',time.localtime(nf['lastModified']/1000))
            except Exception:nf['modifiedIso']=''
        nf['origin']=origin
        nf['url']='/api/file?source='+urllib.parse.quote(source)+'&index='+str(i)
        out.append(nf)
    if not out:return None
    size=sum(int(x.get('size') or 0) for x in out)
    lm=max(int(x.get('lastModified') or 0) for x in out)
    return {'name':out[0]['name'] if len(out)==1 else f'{len(out)} CSV dosyası','path':out[0]['path'] if len(out)==1 else ' | '.join(x['name'] for x in out),'size':size,'lastModified':lm,'modifiedIso':time.strftime('%Y-%m-%dT%H:%M:%S',time.localtime(lm/1000)) if lm else '','origin':origin,'confidence':100,'detection':'managed','files':out}


def _shadow_small_source(source, info):
    if source not in SMALL_SHADOW_SOURCES or not info:return info
    target_dir=SOURCE_ACTIVE_SHADOW_ROOT/source;target_dir.mkdir(parents=True,exist_ok=True);out=[]
    # Tek seferlik ACTIVE kaynak gölgesi: eski veriyle devam seçeneği kaynak dosya üstüne yazılsa bile korunur.
    for i,f in enumerate(info.get('files') or []):
        src=Path(f.get('path') or '')
        if not src.exists():continue
        role=str(f.get('role') or source)
        # Kaynak motoru imzası dosya adını da kullanıyor. Gölge kopyada orijinal adı koru.
        dst=target_dir/src.name
        if not dst.exists() or dst.stat().st_size!=src.stat().st_size or _file_quick_hash(dst)!=_file_quick_hash(src):
            shutil.copy2(src,dst)
        nf=dict(f);nf['path']=str(dst);nf['origin']='active-shadow';out.append(nf)
    return _source_info_from_files(source,out,'active-shadow') or info


def _serialize_source_info(info):
    if not info:return None
    keep=[]
    for f in info.get('files') or []:
        keep.append({k:f.get(k) for k in ('name','path','role','sheet','delimiter','encoding','headerRow','origin','format',
                                             'sha256','cachedRevision','inputPath','inputRevision')})
    return {'files':keep,'acceptedDigest':_source_digest(info),'acceptedAt':datetime.now().astimezone().isoformat()}


def _normalize_kesif_roles_in_sources(sources):
    """Ensure KESIFLER files expose T/K/B/L so ops/grid health sees TESIS/KET/BAKIM/LED."""
    if not sources:return sources
    info=(sources or {}).get('KESIFLER')
    if not info:return sources
    files=[]
    changed=False
    for f in info.get('files') or []:
        nf=dict(f)
        role=indexed_engine.kesif_file_role(nf)
        if role and str(nf.get('role') or '').upper()!=role:
            nf['role']=role;changed=True
        if role:
            sheet=str(nf.get('sheet') or '')
            if sheet.upper() in ('','KESIFLER','KESIF_DATA','KESIF_TANIMSIZ','KESIF_KARMA'):
                nf['sheet']=_sheet_name('KESIFLER',role,Path(nf.get('path') or ''));changed=True
        files.append(nf)
    if not changed:
        return sources
    out=dict(sources)
    out['KESIFLER']={**info,'files':files}
    return out


def _deserialize_source_info(source, rec, *, light=False):
    if not rec:return None
    files=[];relocated=False
    for raw in rec.get('files') or []:
        f=dict(raw or {});path=Path(f.get('path') or '')
        name=str(f.get('name') or path.name)
        local=SOURCE_ACTIVE_SHADOW_ROOT/str(source)/name
        if light:
            # Prefer local shadow; never Path.exists() on UNC (boot hang → BOOT_TIMEOUT).
            if local.exists():
                f['path']=str(local);f['origin']='active-shadow-relocated';relocated=True
                files.append(f)
            elif _path_is_unc(path):
                files.append(f)  # keep ACTIVE meta; no UNC probe
            elif str(path) and path.exists():
                files.append(f)
            continue
        if not path.exists():
            # Paket farklı bilgisayara/klasöre taşındığında eski mutlak yol geçersiz olabilir.
            # ACTIVE gölge dosyası paket içinde kaynak + dosya adıyla yeniden çözülür.
            if local.exists():f['path']=str(local);f['origin']='active-shadow-relocated';relocated=True
        files.append(f)
    if not files:return None
    origin = 'active-shadow-relocated' if relocated else (files[0].get('origin') if files else None) or 'active'
    if light:
        local_files=[];meta_files=[]
        for f in files:
            p=Path(f.get('path') or '')
            if _path_is_unc(p):meta_files.append(f)
            elif p.exists():local_files.append(f)
            else:meta_files.append(f)
        merged=[]
        if local_files:
            st=_source_info_from_files(source, local_files, origin)
            if st:merged.extend(st['files'])
        if meta_files:
            mt=_source_info_from_files_meta(source, meta_files, origin)
            if mt:merged.extend(mt['files'])
        info=_source_info_from_files_meta(source, merged, origin) if merged else None
    else:
        info = _source_info_from_files(source, files, origin)
        if not (info and len(info['files']) == len(files)):
            info=None
    if info and source=='KESIFLER':
        normalized=_normalize_kesif_roles_in_sources({'KESIFLER':info}).get('KESIFLER')
        return normalized or info
    return info


def _source_file_revision(path):
    stat = path.stat()
    return stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


@lru_cache(maxsize=512)
def _source_sha256(path, revision):
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if _source_file_revision(path) != revision:
        raise OSError(f'Kaynak okunurken değişti: {path.name}')
    return digest


def _source_content_digest(info, known_inputs=None):
    if not info:
        return ''
    rows = []
    for entry in info['files']:
        path = Path(entry['path'])
        revision = _source_file_revision(path)
        digest = (known_inputs or {}).get((str(path), revision))
        if not digest and tuple(entry.get('cachedRevision') or ()) == revision:
            digest = entry.get('sha256')
        rows.append((str(entry.get('role') or ''), str(entry.get('sheet') or ''),
                     digest or _source_sha256(path, revision)))
    return hashlib.sha256(json.dumps(sorted(rows)).encode('utf-8')).hexdigest()


def _central_source_root(cfg):
    if not cfg.get('enforce_shared_record_root'):
        return None
    configured = Path(str(cfg.get('shared_record_root') or ''))
    if configured.is_absolute():
        return configured / 'KAYNAK_VERILERI'
    return None


def _win_long_path(path):
    """Windows MAX_PATH (260) sınırını aşan UNC/yerel yollar için \\?\\ öneki."""
    text = str(path)
    if os.name != 'nt' or text.startswith('\\\\?\\'):
        return Path(text)
    if text.startswith('\\\\'):
        return Path('\\\\?\\UNC\\' + text[2:])
    return Path('\\\\?\\' + text)


def _native_path(path):
    text = str(path)
    if text.startswith('\\\\?\\UNC\\'):
        return Path('\\\\' + text[8:])
    if text.startswith('\\\\?\\'):
        return Path(text[4:])
    return Path(text)


def _central_blob_suffix(name):
    suffix = Path(str(name or '')).suffix.lower()
    return suffix if suffix in {'.csv', '.xlsx', '.xlsm', '.txt'} else '.bin'


def _central_blob_rel(digest, name):
    """Kısa içerik adresli göreli yol — derin UNC paylaşımlarında WinError 206 önler.

    Eski düzen: dosyalar/<64hex>/<orijinal_ad>
    Yeni düzen: dosyalar/<16hex><uzanti>  (tam sha256 active.json'da kalır)
    """
    short = str(digest)[:16]
    return Path('dosyalar') / f'{short}{_central_blob_suffix(name)}'


def _central_blob_candidates(directory, digest, name):
    safe = Path(str(name or '')).name
    short = str(digest)[:16]
    return [
        directory / _central_blob_rel(digest, safe),
        directory / 'dosyalar' / short / safe,
        directory / 'dosyalar' / digest / safe,
    ]


def _resolve_central_blob(directory, digest, name, size=None):
    for path in _central_blob_candidates(directory, digest, name):
        try:
            if path.is_file() and (size is None or path.stat().st_size == size):
                return path
        except OSError:
            continue
    return _central_blob_candidates(directory, digest, name)[0]


def _central_source_info(root, source):
    if root is None:
        return None
    directory = root / source
    record = _json_load(directory / 'active.json', {})
    entries = record.get('files', []) if isinstance(record, dict) else []
    files = []
    try:
        for entry in entries:
            digest = entry['sha256']
            name = entry['name']
            if not re.fullmatch(r'[0-9a-f]{64}', digest) or Path(name).name != name or name in ('', '.', '..'):
                return None
            path = _resolve_central_blob(directory, digest, name, entry.get('size'))
            if not path.is_file() or path.stat().st_size != entry['size']:
                return None
            files.append({**entry, 'path': str(path)})
        return _source_info_from_files(source, files, 'central-source-cache')
    except (KeyError, OSError, TypeError):
        return None


def _cache_central_source(root, source, info):
    directory = root / source
    files = []
    for entry in info['files']:
        path = Path(entry['path'])
        revision = _source_file_revision(path)
        digest = _source_sha256(path, revision)
        target = directory / _central_blob_rel(digest, path.name)
        if target != path:
            have = False
            if target.is_file():
                try:
                    have = _source_sha256(target, _source_file_revision(target)) == digest
                except OSError:
                    have = False
            if not have:
                copy_from = path
                for legacy in _central_blob_candidates(directory, digest, path.name)[1:]:
                    try:
                        if legacy.is_file() and _source_sha256(legacy, _source_file_revision(legacy)) == digest:
                            copy_from = legacy
                            break
                    except OSError:
                        pass
                long_parent = _win_long_path(target.parent)
                long_parent.mkdir(parents=True, exist_ok=True)
                long_target = _win_long_path(target)
                tmp = _win_long_path(target.parent / (uuid.uuid4().hex[:16] + '.next'))
                try:
                    shutil.copy2(copy_from, tmp)
                    if _source_sha256(_native_path(tmp), _source_file_revision(_native_path(tmp))) != digest:
                        raise OSError(f'Kaynak kopyalanırken değişti: {path.name}')
                    os.replace(tmp, long_target)
                except OSError as exc:
                    try:
                        _native_path(tmp).unlink(missing_ok=True)
                    except OSError:
                        pass
                    err = str(exc)
                    if getattr(exc, 'winerror', None) == 206 or '206' in err:
                        raise OSError(
                            'Merkezi yol Windows dosya adı sınırını aşıyor (WinError 206). '
                            f'Kısa kopya yolu: {target}. Ayrıntı: {exc}'
                        ) from exc
                    raise
                finally:
                    try:
                        _native_path(tmp).unlink(missing_ok=True)
                    except OSError:
                        pass
                target = _native_path(long_target)
        files.append({**entry, 'path': str(target), 'name': path.name,
                      'size': revision[0], 'sha256': digest,
                      'cachedRevision': _source_file_revision(target),
                      'inputPath': str(path) if target != path else entry.get('inputPath'),
                      'inputRevision': revision if target != path else entry.get('inputRevision')})
    cached = _source_info_from_files(source, files, 'central-source-cache')
    if not cached or len(cached['files']) != len(files):
        raise OSError('Merkezi kaynak kopyası tamamlanamadı.')
    return cached


def _publish_central_source(root, source, info):
    directory = root / source
    entries = [{key: entry.get(key) for key in
                ('name', 'size', 'sha256', 'role', 'sheet', 'delimiter', 'encoding', 'headerRow', 'format',
                 'cachedRevision', 'inputPath', 'inputRevision')}
               for entry in info['files']]
    long_dir = _win_long_path(directory)
    long_dir.mkdir(parents=True, exist_ok=True)
    tmp = long_dir / (uuid.uuid4().hex[:16] + '.next')
    final = long_dir / 'active.json'
    try:
        tmp.write_text(json.dumps({'files': entries}, ensure_ascii=False), encoding='utf-8')
        os.replace(tmp, final)
    finally:
        try:
            _native_path(tmp).unlink(missing_ok=True)
        except OSError:
            pass


def _logical_to_underlying(logical):
    u=str(logical or '').upper()
    return ('KESIFLER',{'TESIS':'T','KET':'K','BAKIM':'B','LED':'L'}.get(u)) if u in ('TESIS','KET','BAKIM','LED') else (u,None)


def _candidate_with_overrides():
    cfg,candidates,missing=source_snapshot()
    overrides=_json_load(SOURCE_PENDING_OVERRIDE_PATH,{})
    if not isinstance(overrides,dict):overrides={}
    for logical,odata in list(overrides.items()):
        path=Path((odata or {}).get('path') or '')
        if not path.exists():continue
        source,role=_logical_to_underlying(logical)
        meta=_scan_csv(path,'external',float(cfg.get('csv_detection_min_confidence',0.72) or 0.72))
        if not meta.get('classified'):continue
        meta['source']=source
        if source=='KESIFLER' and role:meta['role']=role
        f=_public_file(meta,source,0)
        if source=='KESIFLER' and role:
            base=candidates.get('KESIFLER') or {'files':[]}
            files=[dict(x) for x in base.get('files') or [] if str(x.get('role') or '').upper()!=role]
            f['role']=role;f['sheet']=_sheet_name(source,role,path);files.append(f);files.sort(key=lambda x:str(x.get('role') or ''))
            candidates['KESIFLER']=_source_info_from_files('KESIFLER',files,'candidate')
        else:
            candidates[source]=_source_info_from_files(source,[f],'candidate')
    return cfg,candidates,missing


def _active_state_init(candidates, cfg=None):
    state = _json_load(SOURCE_ACTIVE_STATE_PATH, {})
    if not isinstance(state, dict):
        state = {}
    cfg = cfg if cfg is not None else {}
    root = _central_source_root(cfg)
    if root is None and cfg.get('enforce_shared_record_root'):
        cfg.setdefault('_scan_diagnostics', []).append({
            'level': 'warn', 'text': 'Merkezi kaynak kopyası için geçerli mutlak kayıt yolu bulunamadı: '
                + str(cfg.get('shared_record_root') or 'yol boş')})
    changed = False
    for source in SOURCE_NAMES:
        saved = _deserialize_source_info(source, state.get(source))
        candidate = (candidates or {}).get(source)
        central = _central_source_info(root, source)
        if central and (not saved or not candidate):
            if not saved or [f['path'] for f in saved['files']] != [f['path'] for f in central['files']]:
                state[source] = _serialize_source_info(central)
                changed = True
            continue
        if central or (saved and root is None):
            continue
        info = saved or candidate
        if not info:
            if root is not None:
                cfg.setdefault('_scan_diagnostics', []).append({
                    'level': 'warn', 'text': f'{source}: merkezi kopya yok ve kopyalanabilecek kaynak bulunamadı. Hedef: {root / source}'})
            continue
        if root is not None:
            try:
                central = _cache_central_source(root, source, info)
                _publish_central_source(root, source, central)
                state[source] = _serialize_source_info(central)
                changed = True
                continue
            except OSError as exc:
                cfg.setdefault('_scan_diagnostics', []).append({
                    'level': 'warn', 'text': f'{source} merkezi kaynak kopyası yazılamadı. Hedef: {root / source}. Ayrıntı: {exc}'})
        if not saved:
            try:
                state[source] = _serialize_source_info(_shadow_small_source(source, info))
                changed = True
            except OSError as exc:
                cfg.setdefault('_scan_diagnostics', []).append({
                    'level': 'warn', 'text': f'{source} yerel kaynak kopyası yazılamadı: {exc}'})
    if changed:
        _json_save(SOURCE_ACTIVE_STATE_PATH, state)
    return state


def _source_quick_fingerprint(info):
    """Boyut + mtime ile hızlı aday karşılaştırması (içerik SHA öncesi)."""
    if not info:
        return ''
    rows=[]
    for entry in info.get('files') or []:
        path=Path(entry.get('path') or '')
        try:
            rev=_source_file_revision(path)
        except OSError:
            rev=tuple(entry.get('cachedRevision') or entry.get('inputRevision') or ())
        # Ağ adayı ile merkezi kopya yolu farklıdır; inputRevision varsa onu tercih et.
        input_rev=tuple(entry.get('inputRevision') or ())
        rows.append((str(entry.get('role') or ''), str(entry.get('name') or path.name),
                     input_rev or rev, int(entry.get('size') or (rev[0] if rev else 0))))
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()


def _source_info_total_size(info):
    if not info:
        return 0
    total = 0
    for entry in info.get('files') or []:
        try:
            total += int(entry.get('size') or 0) or Path(entry.get('path') or '').stat().st_size
        except OSError:
            total += int(entry.get('size') or 0)
    return total or int(info.get('size') or 0)


def _source_sparse_content_digest(info):
    """Pending taraması için örneklemeli içerik özeti (büyük MB51/MB52)."""
    if not info:
        return ''
    rows = []
    for entry in info.get('files') or []:
        path = Path(entry.get('path') or '')
        revision = _source_file_revision(path)
        digest = revision_runtime.sparse_file_sha256(path)
        if _source_file_revision(path) != revision:
            raise OSError(f'Kaynak okunurken değişti: {path.name}')
        rows.append((str(entry.get('role') or ''), str(entry.get('sheet') or ''), digest))
    return hashlib.sha256(json.dumps(sorted(rows)).encode('utf-8')).hexdigest()


def _pending_source_updates(active_sources,candidates):
    prefs=_json_load(SOURCE_UPDATE_PREF_PATH,{})
    out=[]
    logicals=['MB51','MB52','ZMM048','ZMM098','TANIMLAR','TESIS','KET','BAKIM','LED']
    for logical in logicals:
        source,role=_logical_to_underlying(logical)
        ai=(active_sources or {}).get(source);ci=(candidates or {}).get(source);active_origin=str((ai or {}).get('origin') or 'active')
        if role:
            af=[x for x in (ai or {}).get('files') or [] if str(x.get('role') or '').upper()==role]
            cf=[x for x in (ci or {}).get('files') or [] if str(x.get('role') or '').upper()==role]
            ai=_source_info_from_files(source,af,active_origin) if af else None;ci=_source_info_from_files(source,cf,'candidate') if cf else None
        if not ci:continue
        # Hız paketi adım 1 / [11]: mtime/size önce; büyük MB51/MB52'de tam SHA yok.
        try:
            if ai and _source_quick_fingerprint(ai)==_source_quick_fingerprint(ci):
                continue
            total = max(_source_info_total_size(ai), _source_info_total_size(ci))
            if revision_runtime.use_pending_sparse_sha(logical, total):
                ad = _source_sparse_content_digest(ai)
                cd = _source_sparse_content_digest(ci)
            else:
                ad = _source_content_digest(ai)
                known = {(f.get('inputPath'), tuple(f.get('inputRevision') or ())): f.get('sha256')
                         for f in (ai or {}).get('files', [])}
                cd = _source_content_digest(ci, known)
        except OSError:
            continue
        if ad == cd:
            continue
        old_size=int((ai or {}).get('size') or 0);new_size=int(ci.get('size') or 0)
        item={'source':logical,'underlyingSource':source,'role':role or '','activeDigest':ad,'candidateDigest':cd,'oldName':(ai or {}).get('name') or '—','newName':ci.get('name') or '—','oldSize':old_size,'newSize':new_size,'oldModified':(ai or {}).get('modifiedIso') or '','newModified':ci.get('modifiedIso') or '','oldFileCount':len((ai or {}).get('files') or []),'newFileCount':len(ci.get('files') or []),'deferred':str((prefs.get(logical) or {}).get('deferredDigest') or '')==cd,'digestMode':'sparse' if revision_runtime.use_pending_sparse_sha(logical, total) else 'full'}
        out.append(item)
    return out


def managed_source_snapshot():
    cfg,candidates,_=_candidate_with_overrides();state=_active_state_init(candidates,cfg);active={};missing=[]
    for source in SOURCE_NAMES:
        info=_deserialize_source_info(source,state.get(source))
        if not info:
            info=(candidates or {}).get(source)
        active[source]=info
        if not info:missing.append(source)
    pending=_pending_source_updates(active,candidates)
    cfg['_pending_source_updates']=pending
    cfg['_candidate_sources']=candidates
    return cfg,active,missing


def sync_http_api_sources(force=False):
    """Client HTTP API → inbox override → existing ACTIVE/central pipeline.

    No new app server; does not open shared writable SQLite. Central publish still
    happens only via source_update_choice / silent accept → KAYNAK_VERILERI.
    """
    cfg = load_config()
    result = http_source_adapter.sync_sources(APP_DIR, cfg, force=force)
    if result.get('staged'):
        invalidate_source_snapshot()
    return result


def package_update_status(*, write_marker: bool = False):
    """Compare local install receipt/config to network Aktif manifest (read-only).

    Does not swap files while the GUI/service is running. When an update is
    available and write_marker=True, sets paket_kontrolu.json for next launch.
    Clears the marker when already current. Reports broken ZIP/path instead of
    an endless «kapatıp açın» loop when apply cannot succeed.
    """
    cfg = load_config()
    local_appdata = os.environ.get('LOCALAPPDATA') or ''
    userdata = Path(local_appdata) / 'TalepKontrol' if local_appdata else (APP_DIR.parent / 'TalepKontrol')
    receipt_path = userdata / 'Guncelleme' / 'son_kurulum.json'
    marker_path = userdata / 'Guncelleme' / 'paket_kontrolu.json'
    local = {}
    try:
        if receipt_path.is_file():
            local = json.loads(receipt_path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        local = {}
    # Running bits win over a stale receipt (prevents forever-restart banner).
    installed_release = str(RELEASE_ID or cfg.get('release_id') or '').strip()
    local_sha = str(local.get('sha256') or '')
    local_release = installed_release or str(local.get('release_id') or '')
    share = str(cfg.get('update_share') or '').strip()
    out = {
        'autoInstallUpdates': cfg.get('auto_install_updates') is True,
        'updateShare': share,
        'localReleaseId': local_release,
        'localSha256': local_sha,
        'receiptReleaseId': str(local.get('release_id') or ''),
        'receiptSha256': local_sha,
        'remoteReleaseId': '',
        'remoteSha256': '',
        'packagePath': '',
        'updateAvailable': False,
        'reachable': False,
        'reason': '',
        'applyOnNextLaunch': False,
        'error': '',
    }
    if cfg.get('auto_install_updates') is not True:
        out['reason'] = 'otomatik_kapali'
        return out
    if not share:
        out['reason'] = 'update_share_yok'
        return out
    try:
        share_path = Path(share)
        # update_share points at ...\Aktif
        aktif_root = share_path
        manifest_path = share_path / 'manifest.json'
        if not manifest_path.is_file() and (share_path / 'Aktif' / 'manifest.json').is_file():
            aktif_root = share_path / 'Aktif'
            manifest_path = aktif_root / 'manifest.json'
        if not manifest_path.is_file():
            out['reason'] = 'yayin_yok'
            return out
        remote = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
        out['reachable'] = True
        out['remoteReleaseId'] = str(remote.get('release_id') or '').strip()
        out['remoteSha256'] = str(remote.get('sha256') or '').strip()
        if remote.get('schema') != 1 or remote.get('product') != 'Talep Kontrol':
            out['reason'] = 'manifest_gecersiz'
            return out
        pkg_rel = str(remote.get('package') or '').replace('\\', '/').strip()
        package_path = aktif_root.joinpath(*pkg_rel.split('/')) if pkg_rel else None
        if package_path is not None:
            out['packagePath'] = str(package_path)
        # Current if running release matches Aktif (heal receipt silently).
        if out['remoteReleaseId'] and installed_release and out['remoteReleaseId'] == installed_release:
            out['reason'] = 'guncel'
            out['localSha256'] = out['remoteSha256'] or local_sha
            if write_marker or (local.get('sha256') != out['remoteSha256']
                                or str(local.get('release_id') or '') != out['remoteReleaseId']):
                try:
                    receipt_path.parent.mkdir(parents=True, exist_ok=True)
                    payload = {
                        'product': 'Talep Kontrol',
                        'sha256': out['remoteSha256'],
                        'release_id': out['remoteReleaseId'],
                        'installed_utc': datetime.now(timezone.utc).isoformat(),
                        'install_dir': str(APP_DIR),
                        'healed': True,
                    }
                    tmp = receipt_path.with_name('.' + receipt_path.name + '.' + uuid.uuid4().hex + '.tmp')
                    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
                    os.replace(tmp, receipt_path)
                    out['localSha256'] = out['remoteSha256']
                    out['receiptSha256'] = out['remoteSha256']
                    out['receiptReleaseId'] = out['remoteReleaseId']
                except OSError:
                    pass
            try:
                marker_path.unlink(missing_ok=True)
            except OSError:
                pass
            return out
        sha_differs = bool(out['remoteSha256']) and out['remoteSha256'] != local_sha
        release_differs = bool(out['remoteReleaseId']) and out['remoteReleaseId'] != local_release
        if not sha_differs and not release_differs:
            out['reason'] = 'guncel'
            try:
                marker_path.unlink(missing_ok=True)
            except OSError:
                pass
            return out
        # Update needed — verify ZIP before telling the user to restart forever.
        pkg_error = ''
        if package_path is None or not package_path.is_file():
            pkg_error = 'Aktif ZIP bulunamadı' + (f': {package_path}' if package_path else '')
        else:
            size = package_path.stat().st_size
            expected = remote.get('size_bytes')
            if type(expected) is int and size != expected:
                pkg_error = f'ZIP boyutu uyuşmuyor (dosya={size}, manifest={expected})'
            else:
                try:
                    import otomatik_guncelleyici as _ug
                    digest = _ug.sha256(package_path)
                    if out['remoteSha256'] and digest != out['remoteSha256']:
                        pkg_error = (
                            f'ZIP SHA-256 uyuşmuyor (dosya={digest[:12]}…, '
                            f'manifest={out["remoteSha256"][:12]}…)'
                        )
                except Exception as exc:
                    pkg_error = f'ZIP doğrulanamadı: {exc}'
        out['updateAvailable'] = True
        if pkg_error:
            out['reason'] = 'paket_bozuk'
            out['error'] = pkg_error
            out['applyOnNextLaunch'] = False
            if write_marker:
                marker_path.parent.mkdir(parents=True, exist_ok=True)
                tmp = marker_path.with_name('.' + marker_path.name + '.' + uuid.uuid4().hex + '.tmp')
                payload = {
                    'result': 'paket_bozuk',
                    'error': pkg_error,
                    'remoteReleaseId': out['remoteReleaseId'],
                    'remoteSha256': out['remoteSha256'],
                    'packagePath': out['packagePath'],
                    'checked_utc': datetime.now(timezone.utc).isoformat(),
                }
                tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
                os.replace(tmp, marker_path)
            return out
        out['reason'] = 'guncelleme_hazir'
        out['applyOnNextLaunch'] = True
        if write_marker:
            marker_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = marker_path.with_name('.' + marker_path.name + '.' + uuid.uuid4().hex + '.tmp')
            payload = {
                'result': 'guncelleme_hazir',
                'remoteReleaseId': out['remoteReleaseId'],
                'remoteSha256': out['remoteSha256'],
                'localReleaseId': local_release,
                'localSha256': local_sha,
                'checked_utc': datetime.now(timezone.utc).isoformat(),
            }
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            os.replace(tmp, marker_path)
        return out
    except Exception as exc:
        out['reason'] = 'kontrol_basarisiz'
        out['error'] = str(exc)
        return out


def aktif_admin_allowed() -> bool:
    """Dilim B/C: Aktif + Hermes admin panelleri — AD administrator veya kayıtlı Halit hesabı."""
    try:
        if central_security.is_designated_administrator():
            return True
        return bool(central_security.role_allowed(load_config(), 'administrator'))
    except Exception:
        return False


def hermes_admin_allowed() -> bool:
    return aktif_admin_allowed()


def hermes_require_admin():
    if not hermes_admin_allowed():
        raise PermissionError('Hermes AI paneli yalnız yönetici hesabına açıktır.')


def aktif_github_require_admin():
    if not aktif_admin_allowed():
        raise PermissionError('Aktif GitHub çekme paneli yalnız yönetici hesabına açıktır.')


def _aktif_share_roots(cfg=None):
    cfg = cfg if isinstance(cfg, dict) else load_config()
    share = str(cfg.get('update_share') or '').strip()
    if not share:
        return '', None, None
    share_path = Path(share)
    aktif_root = share_path
    if not (share_path / 'manifest.json').is_file() and (share_path / 'Aktif' / 'manifest.json').is_file():
        aktif_root = share_path / 'Aktif'
    # Parent of ...\Aktif is usually 9-Uygulama (UNC copy target root).
    publish_root = aktif_root.parent if aktif_root.name.casefold() == 'aktif' else aktif_root
    return share, aktif_root, publish_root


def aktif_admin_snapshot(*, verify_zip: bool = False):
    """Read-only Aktif / son_kurulum görünümü (yazma / UNC yayın yok).

    Dilim B: yönetici Veri Merkezi kartları. Canlı paket swap ve UNC yayın GUI yok.
    """
    if not aktif_admin_allowed():
        raise PermissionError('Aktif paket paneli yalnız yönetici hesabına açıktır.')
    cfg = load_config()
    local_appdata = os.environ.get('LOCALAPPDATA') or ''
    userdata = Path(local_appdata) / 'TalepKontrol' if local_appdata else (APP_DIR.parent / 'TalepKontrol')
    receipt_path = userdata / 'Guncelleme' / 'son_kurulum.json'
    receipt = {}
    try:
        if receipt_path.is_file():
            receipt = json.loads(receipt_path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        receipt = {}
    share, aktif_root, publish_root = _aktif_share_roots(cfg)
    out = {
        'allowed': True,
        'updateShare': share,
        'aktifRoot': str(aktif_root) if aktif_root else '',
        'publishRoot': str(publish_root) if publish_root else '',
        'localReleaseId': str(RELEASE_ID or cfg.get('release_id') or '').strip(),
        'localBuild': str(APP_BUILD or cfg.get('build') or '').strip(),
        'localInstallDir': str(APP_DIR),
        'receiptPath': str(receipt_path),
        'receipt': {
            'releaseId': str(receipt.get('release_id') or ''),
            'sha256': str(receipt.get('sha256') or ''),
            'installedUtc': str(receipt.get('installed_utc') or ''),
            'installDir': str(receipt.get('install_dir') or ''),
            'healed': bool(receipt.get('healed')),
        },
        'manifest': None,
        'packages': [],
        'verify': None,
        'reachable': False,
        'copyInstructions': [],
        'githubPull': github_aktif_pull.public_status(),
        'notes': [
            '«GitHub’dan çek» UNC ↔ GitHub aktif-* Release karşılaştırır; daha yeni olan UNC’ye yazılır.',
            'Yerel kurulum mevcut package-update / banner yolunu kullanır (canlı swap yok).',
            'Ana menüde ayrı «Yönetim» grubu yoktur.',
        ],
    }
    out['copyInstructions'] = [
        '1) (Tercih) Bu panelde GitHub PAT kaydedip «Kontrol et / çek» — UNC ve GitHub’dan yenisi seçilir.',
        '2) Elle: TalepKontrol.zip → `...\\9-Uygulama\\Aktif\\Paketler\\<release_id>\\TalepKontrol.zip`.',
        '3) Elle: `Aktif\\manifest.json` release_id, package, sha256, size_bytes güncelleyin.',
        '4) «ZIP doğrula» ile SHA/boyut okuyun; istemciler açılışta veya banner’dan kurar.',
        '5) Ortak yazılabilir SQLite ve ayrı uygulama sunucusu kullanılmaz.',
    ]
    if publish_root:
        out['copyInstructions'].insert(
            0,
            'Hedef UNC (okuma): ' + str(aktif_root) + ' · yayın kökü: ' + str(publish_root),
        )
    if not aktif_root:
        out['error'] = 'update_share yapılandırılmamış.'
        return out
    try:
        manifest_path = aktif_root / 'manifest.json'
        if not manifest_path.is_file():
            out['error'] = 'Aktif manifest.json bulunamadı.'
            return out
        remote = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
        out['reachable'] = True
        out['manifest'] = {
            'releaseId': str(remote.get('release_id') or ''),
            'sha256': str(remote.get('sha256') or ''),
            'sizeBytes': remote.get('size_bytes'),
            'package': str(remote.get('package') or ''),
            'publishedUtc': str(remote.get('published_utc') or ''),
            'notes': str(remote.get('notes') or ''),
            'schema': remote.get('schema'),
            'product': str(remote.get('product') or ''),
        }
        packages_root = aktif_root / 'Paketler'
        packages = []
        if packages_root.is_dir():
            for folder in sorted(packages_root.iterdir(), key=lambda p: p.name.casefold(), reverse=True):
                if not folder.is_dir() or not folder.name.lower().startswith('talep-'):
                    continue
                zip_path = folder / 'TalepKontrol.zip'
                size = zip_path.stat().st_size if zip_path.is_file() else None
                packages.append({
                    'releaseId': folder.name,
                    'path': str(zip_path),
                    'exists': zip_path.is_file(),
                    'sizeBytes': size,
                    'isCurrent': folder.name == out['manifest']['releaseId'],
                    'sizeMatchesManifest': (
                        type(out['manifest']['sizeBytes']) is int
                        and size == out['manifest']['sizeBytes']
                        if folder.name == out['manifest']['releaseId'] and size is not None
                        else None
                    ),
                })
        out['packages'] = packages
        if verify_zip:
            pkg_rel = str(remote.get('package') or '').replace('\\', '/').strip()
            package_path = aktif_root.joinpath(*pkg_rel.split('/')) if pkg_rel else None
            verify = {
                'packagePath': str(package_path) if package_path else '',
                'exists': bool(package_path and package_path.is_file()),
                'ok': False,
                'error': '',
                'sha256': '',
                'sizeBytes': None,
            }
            if package_path is None or not package_path.is_file():
                verify['error'] = 'Aktif ZIP bulunamadı' + (f': {package_path}' if package_path else '')
            else:
                size = package_path.stat().st_size
                verify['sizeBytes'] = size
                expected = remote.get('size_bytes')
                if type(expected) is int and size != expected:
                    verify['error'] = f'ZIP boyutu uyuşmuyor (dosya={size}, manifest={expected})'
                else:
                    try:
                        import otomatik_guncelleyici as _ug
                        digest = _ug.sha256(package_path)
                        verify['sha256'] = digest
                        if out['manifest']['sha256'] and digest != out['manifest']['sha256']:
                            verify['error'] = (
                                f'ZIP SHA-256 uyuşmuyor (dosya={digest[:12]}…, '
                                f'manifest={out["manifest"]["sha256"][:12]}…)'
                            )
                        else:
                            verify['ok'] = True
                    except Exception as exc:
                        verify['error'] = f'ZIP doğrulanamadı: {exc}'
            out['verify'] = verify
        # Attach last dual-source compare summary if present (no network call here).
        try:
            last_path = github_aktif_pull.last_result_path()
            if last_path.is_file():
                out['githubLastCompare'] = json.loads(last_path.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            out['githubLastCompare'] = None
        return out
    except PermissionError:
        raise
    except Exception as exc:
        out['error'] = str(exc)
        return out


def aktif_github_compare_only():
    """Role-gated: compare UNC Aktif vs latest GitHub aktif-* (no UNC write)."""
    aktif_github_require_admin()
    share, aktif_root, _publish = _aktif_share_roots()
    result = github_aktif_pull.compare_sources(aktif_root=aktif_root, download_for_compare=False)
    return {
        **github_aktif_pull.public_status(),
        'compare': github_aktif_pull.public_compare(result),
    }


def aktif_github_pull_and_prepare(*, force_github: bool = False, dry_run: bool = False):
    """Compare UNC vs GitHub, sync newer (or forced GitHub) onto UNC, then report package-update status.

    Local file swap is not performed here — returns packageUpdate so UI can call existing apply.
    """
    aktif_github_require_admin()
    share, aktif_root, _publish = _aktif_share_roots()
    sync_result = github_aktif_pull.check_and_sync(
        aktif_root=aktif_root,
        force_github=force_github,
        dry_run=dry_run,
    )
    # Re-read UNC-facing update status after optional sync.
    update = package_update_status(write_marker=True)
    return {
        **github_aktif_pull.public_status(),
        'compare': github_aktif_pull.public_compare(sync_result),
        'packageUpdate': update,
        'message': sync_result.get('message') or '',
        'synced': bool(sync_result.get('synced')),
    }


def uygulama_guncelleme_kontrol(*, apply_github_if_newer: bool = True, dry_run: bool = False):
    """Explicit dual-source update check (Veri Merkezi button).

    Always compares UNC Aktif manifest vs local son_kurulum / running release.
    Also probes GitHub Latest aktif-* when a PAT exists. Prefers the newer of
    UNC vs GitHub (published_utc / sha / release_id) — never skips a newer
    GitHub merely because UNC is reachable. DNS/11001 is soft: still use UNC
    if newer than local. When GitHub is newer and reachable, syncs to UNC then
    returns the existing package-update apply path (no new server).
    """
    aktif_github_require_admin()
    _share, aktif_root, _publish = _aktif_share_roots()
    profile = github_aktif_pull.public_status()
    github_dns_failed = False
    github_soft_note = ''
    synced = False
    sync_message = ''
    compare_public = None

    # 1) Soft dual compare (no UNC write yet).
    try:
        raw = github_aktif_pull.compare_sources(
            aktif_root=aktif_root,
            download_for_compare=False,
        )
        compare_public = github_aktif_pull.public_compare(raw)
    except Exception as exc:
        compare_public = {
            'unc': github_aktif_pull.read_unc_candidate(aktif_root),
            'github': {
                'source': 'github',
                'reachable': False,
                'error': str(exc),
                'releaseId': '',
            },
            'preferred': 'unc' if aktif_root else 'none',
            'reason': 'compare_exception',
            'applySource': 'unc' if aktif_root else None,
            'message': str(exc),
            'hasSecret': bool(profile.get('hasSecret')),
            'repo': profile.get('repo') or github_aktif_pull.DEFAULT_REPO,
        }

    gh_side = (compare_public or {}).get('github') or {}
    unc_side = (compare_public or {}).get('unc') or {}
    gh_err = str(gh_side.get('error') or '')
    if github_aktif_pull.is_dns_or_name_resolution_error(gh_err):
        github_dns_failed = True
        github_soft_note = (
            'GitHub erişilemedi (DNS/ad çözümleme). UNC Aktif ↔ yerel karşılaştırma sürdürüldü.'
        )
    elif gh_err and not gh_side.get('reachable'):
        if 'jeton' in gh_err.casefold() or 'token' in gh_err.casefold() or not profile.get('hasSecret'):
            github_soft_note = 'GitHub jetonu yok veya okunamadı; yalnız UNC Aktif ↔ yerel karşılaştırıldı.'
        else:
            github_soft_note = 'GitHub erişilemedi: ' + gh_err[:220]

    preferred = (compare_public or {}).get('preferred')
    apply_source = (compare_public or {}).get('applySource')

    # 2) If GitHub is newer and reachable → pull onto UNC (prefer newer; do not skip GH).
    if (
        apply_github_if_newer
        and preferred == 'github'
        and apply_source == 'github'
        and gh_side.get('reachable')
        and not gh_err
        and profile.get('hasSecret')
        and aktif_root is not None
    ):
        try:
            sync_result = github_aktif_pull.check_and_sync(
                aktif_root=aktif_root,
                force_github=False,
                dry_run=dry_run,
            )
            compare_public = github_aktif_pull.public_compare(sync_result)
            synced = bool(sync_result.get('synced'))
            sync_message = str(sync_result.get('message') or '')
            preferred = (compare_public or {}).get('preferred') or preferred
            apply_source = (compare_public or {}).get('applySource') or apply_source
        except Exception as exc:
            sync_message = 'GitHub → UNC çekme başarısız: ' + str(exc)
            # Fall through: still report UNC vs local so the admin is not stuck.

    # 3) Local package-update path (UNC manifest vs son_kurulum / running bits).
    update = package_update_status(write_marker=True)
    local_rel = str(update.get('localReleaseId') or '')
    unc_rel = str(update.get('remoteReleaseId') or unc_side.get('releaseId') or '')
    gh_rel = str(gh_side.get('releaseId') or '')

    can_apply = bool(
        update.get('updateAvailable')
        and update.get('reason') == 'guncelleme_hazir'
        and update.get('applyOnNextLaunch') is not False
        and not update.get('error')
    )

    status = 'hata'
    status_tr = ''
    if update.get('reason') == 'guncel' and not synced:
        status = 'guncel'
        status_tr = 'Uygulama güncel' + (f' ({unc_rel}).' if unc_rel else '.')
        if github_dns_failed:
            status_tr += ' ' + github_soft_note
        elif github_soft_note and not gh_side.get('reachable'):
            status_tr += ' ' + github_soft_note
    elif can_apply and github_dns_failed:
        status = 'github_dns_unc_yeni'
        status_tr = (
            f'GitHub erişilemedi (DNS) ama UNC’de yeni paket var ({unc_rel}). '
            'Yerel kurulum için «Güncelle & yeniden başlat» veya uygulamayı kapatıp AUTO_BASLAT ile açın.'
        )
    elif can_apply and synced:
        status = 'github_yeni_cekildi'
        status_tr = (
            f'GitHub daha yeniydi; UNC’ye çekildi ({unc_rel or gh_rel}). '
            'Yerel kurulum hazır — «Güncelle & yeniden başlat» veya kapatıp AUTO_BASLAT.'
        )
    elif can_apply and (
        preferred in ('unc', 'yalniz_unc', 'equal')
        or apply_source == 'unc'
        or (not gh_side.get('reachable') and bool(unc_rel))
    ):
        # Halit: «Kontrol et/çek» yalnız GitHub→UNC; ağ > yerel iken UNC→yerel şart.
        status = 'unc_yerel_yeni'
        status_tr = (
            f'Ağ Aktif yerelden yeni ({unc_rel}'
            + (f'; yerel {local_rel}' if local_rel else '')
            + '). GitHub→UNC yazılmadı (UNC tercih/eşit veya GH eski). '
            'UNC→yerel kurulum hazır — «Güncelle & yeniden başlat» veya kapatıp AUTO_BASLAT.'
        )
        if github_soft_note:
            status_tr += ' ' + github_soft_note
    elif can_apply:
        status = 'yeni_paket'
        src = 'GitHub→UNC' if synced else 'Aktif'
        if preferred == 'github' and not synced and gh_side.get('reachable'):
            src = 'GitHub (UNC’ye yazılamadı; ağ paketi yine de yeni)'
        status_tr = (
            f'Yeni paket var ({unc_rel or gh_rel}). Kaynak: {src}. '
            'Yerel kurulum için «Güncelle & yeniden başlat» veya kapatıp AUTO_BASLAT.'
        )
    elif update.get('reason') == 'paket_bozuk':
        status = 'hata'
        status_tr = 'UNC’de yeni sürüm görünüyor ama ZIP bozuk/eksik: ' + str(update.get('error') or '')
    elif update.get('reason') in ('yayin_yok', 'update_share_yok', 'otomatik_kapali', 'manifest_gecersiz'):
        status = 'hata'
        reason_tr = {
            'yayin_yok': 'Aktif yayın / manifest bulunamadı.',
            'update_share_yok': 'update_share yapılandırılmamış.',
            'otomatik_kapali': 'Otomatik güncelleme kapalı (config).',
            'manifest_gecersiz': 'Aktif manifest geçersiz.',
        }.get(update.get('reason'), update.get('reason') or 'bilinmiyor')
        status_tr = 'Güncelleme kontrolü: ' + reason_tr
        if github_soft_note:
            status_tr += ' ' + github_soft_note
    elif update.get('reason') == 'kontrol_basarisiz':
        status = 'hata'
        status_tr = 'Güncelleme kontrolü başarısız: ' + str(update.get('error') or '')
    else:
        # Local already matches UNC after optional GH sync, or no apply needed.
        if update.get('reason') == 'guncel':
            status = 'guncel'
            status_tr = 'Uygulama güncel' + (f' ({unc_rel}).' if unc_rel else '.')
            if synced:
                status_tr = f'UNC GitHub ile hizalandı; yerel zaten güncel ({unc_rel or local_rel}).'
        else:
            status = 'hata'
            status_tr = 'Güncelleme durumu: ' + str(update.get('reason') or 'bilinmiyor')
            if update.get('error'):
                status_tr += ' — ' + str(update['error'])

    if sync_message and status in ('github_yeni_cekildi', 'yeni_paket', 'hata') and sync_message not in status_tr:
        # Keep sync detail for the detail pane; do not drown the short status.
        pass

    return {
        **profile,
        'status': status,
        'statusTr': status_tr,
        'githubDnsFailed': github_dns_failed,
        'githubSoftNote': github_soft_note,
        'synced': synced,
        'syncMessage': sync_message,
        'preferred': preferred,
        'applySource': apply_source,
        'compare': compare_public,
        'packageUpdate': update,
        'canApply': can_apply,
        'localReleaseId': local_rel,
        'uncReleaseId': unc_rel,
        'githubReleaseId': gh_rel,
        'message': status_tr,
    }


def package_update_schedule_apply(*, shutdown_callback=None):
    """Dilim A fallback: host WebView yoksa arka planda shutdown→apply→AUTO_BASLAT.

    Canlı dosya swap yapmaz. Önce durum ``guncelleme_hazir`` olmalı. Asıl yol
    START_GUI ``talep-package-apply`` postMessage'dır; bu API tarayıcı/host-yok
    yedekidir. Windows dışı ortamda yalnızca doğrulama + isteğe bağlı shutdown.
    """
    status = package_update_status(write_marker=True)
    if status.get('reason') != 'guncelleme_hazir' or not status.get('updateAvailable'):
        raise ValueError(
            'Uygulanacak güncelleme yok (' + str(status.get('reason') or 'bilinmiyor') + ').'
            + ((' ' + status['error']) if status.get('error') else '')
        )
    cfg = load_config()
    share = str(cfg.get('update_share') or '').strip()
    share_root = str(Path(share).parent) if share else ''
    local_appdata = os.environ.get('LOCALAPPDATA') or ''
    userdata = Path(local_appdata) / 'TalepKontrol' if local_appdata else (APP_DIR.parent / 'TalepKontrol')
    work = userdata / 'Temp'
    auto = APP_DIR / 'AUTO_BASLAT.ps1'
    updater = APP_DIR / 'otomatik_guncelleyici.py'
    spawned = False
    helper_path = ''
    if os.name == 'nt' and share_root and updater.is_file() and auto.is_file():
        work.mkdir(parents=True, exist_ok=True)
        helper_path = str(work / ('apply-api-' + uuid.uuid4().hex + '.ps1'))
        status_file = str(work / ('apply-api-status-' + uuid.uuid4().hex + '.json'))
        log_path = str(userdata / 'Guncelleme' / 'guncelleme.log')
        # Paths embedded for the detached helper; keep quoting simple for PowerShell.
        body = (
            "$ErrorActionPreference='Continue'\n"
            f"$log={json.dumps(log_path)}\n"
            "function W($t){ try { Add-Content -LiteralPath $log -Value ((Get-Date -Format s)+' | APPLY-API | '+$t) -Encoding UTF8 } catch {} }\n"
            "W 'API apply: servis kapanisi bekleniyor'\n"
            "Start-Sleep -Seconds 2\n"
            "$deadline=(Get-Date).AddSeconds(45)\n"
            "while((Get-Date) -lt $deadline){\n"
            "  $busy=$false\n"
            "  foreach($p in 8765..8769){ try { $c=New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1',$p); $c.Close(); $busy=$true; break } catch {} }\n"
            "  if(-not $busy){ break }\n"
            "  Start-Sleep -Milliseconds 400\n"
            "}\n"
            f"$py={json.dumps(sys.executable)}\n"
            f"$updater={json.dumps(str(updater))}\n"
            f"$share={json.dumps(share_root)}\n"
            f"$install={json.dumps(str(APP_DIR))}\n"
            f"$userData={json.dumps(str(userdata))}\n"
            f"$status={json.dumps(status_file)}\n"
            f"$auto={json.dumps(str(auto))}\n"
            "try {\n"
            "  W ('API apply: kurulum basliyor share='+$share)\n"
            "  $args=@('\"'+$updater+'\"','--share-root','\"'+$share+'\"','--install-dir','\"'+$install+'\"','--user-data','\"'+$userData+'\"','--status-file','\"'+$status+'\"')\n"
            "  $p=Start-Process -FilePath $py -ArgumentList $args -WorkingDirectory (Split-Path -Parent $status) -WindowStyle Hidden -Wait -PassThru\n"
            "  W ('API apply: updater exit='+$p.ExitCode)\n"
            "} catch { W ('API apply hata: '+$_.Exception.Message) }\n"
            "W 'API apply: AUTO_BASLAT yeniden aciliyor'\n"
            "Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -ArgumentList @('-NoLogo','-NoProfile','-ExecutionPolicy','Bypass','-File',('\"'+$auto+'\"')) -WorkingDirectory (Split-Path -Parent $auto) -WindowStyle Hidden\n"
        )
        Path(helper_path).write_text(body, encoding='utf-8')
        creation = getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0) | getattr(subprocess, 'DETACHED_PROCESS', 0)
        subprocess.Popen(
            [
                os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe'),
                '-NoLogo', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', helper_path,
            ],
            cwd=str(work),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            close_fds=True,
            creationflags=creation,
        )
        spawned = True
    if callable(shutdown_callback):
        threading.Thread(target=shutdown_callback, daemon=True).start()
    return {
        'applying': True,
        'spawnedHelper': spawned,
        'helperPath': helper_path,
        'remoteReleaseId': status.get('remoteReleaseId') or '',
        'localReleaseId': status.get('localReleaseId') or '',
        'relaunch': 'AUTO_BASLAT',
        'note': 'Kurulum arka planda; servis kapanır, ardından AUTO_BASLAT açılır.' if spawned
                else 'Host yok / Windows dışı: yalnız servis kapanışı planlandı; uygulamayı kısayoldan yeniden açın.',
    }


def http_sources_status():
    cfg = load_config()
    last = http_source_adapter.last_sync_status()
    raw = cfg.get('http_sources') if isinstance(cfg.get('http_sources'), list) else []
    entries = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        logical = str(item.get('logical') or item.get('source') or '').upper().strip()
        url = str(item.get('url') or '').strip()
        if not logical and not url:
            continue
        entries.append({
            'logical': logical,
            'url': url,
            'format': str(item.get('format') or 'json'),
            'json_path': str(item.get('json_path') or ''),
            'field_map': item.get('field_map') if isinstance(item.get('field_map'), dict) else {},
            'headers': item.get('headers') if isinstance(item.get('headers'), dict) else {},
            'enabled': item.get('enabled') is not False,
        })
    return {
        'enabled': bool(cfg.get('http_sources_enabled')),
        'active': http_source_adapter.enabled(cfg),
        'onRefresh': cfg.get('http_sources_on_refresh', True) is not False,
        'timeoutSec': cfg.get('http_sources_timeout_sec', 30),
        'entries': entries,
        'configured': [
            {'logical': e.get('logical'), 'url': e.get('url'), 'format': e.get('format') or '', 'enabled': e.get('enabled') is not False}
            for e in entries if e.get('enabled') is not False and e.get('logical') and e.get('url')
        ],
        'lastSyncAt': last.get('at') or 0,
        'lastResults': last.get('results') or [],
        'writableSharedSqlite': False,
        'appServer': False,
    }


def save_http_sources_config(payload):
    """Persist only HTTP API adapter keys into local config.json (no path unlock)."""
    if not isinstance(payload, dict):
        raise ValueError('HTTP API ayar gövdesi geçersiz.')
    enabled = payload.get('enabled')
    if enabled is None:
        enabled = payload.get('http_sources_enabled')
    on_refresh = payload.get('onRefresh')
    if on_refresh is None:
        on_refresh = payload.get('http_sources_on_refresh', True)
    timeout = payload.get('timeoutSec')
    if timeout is None:
        timeout = payload.get('http_sources_timeout_sec', 30)
    try:
        timeout_sec = int(timeout)
    except (TypeError, ValueError) as exc:
        raise ValueError('Zaman aşımı sayı olmalıdır.') from exc
    if not 5 <= timeout_sec <= 300:
        raise ValueError('Zaman aşımı 5–300 saniye olmalıdır.')
    raw_entries = payload.get('entries')
    if raw_entries is None:
        raw_entries = payload.get('http_sources')
    if raw_entries is None:
        raw_entries = []
    if not isinstance(raw_entries, list):
        raise ValueError('http_sources listesi beklenir.')
    cleaned = []
    for item in raw_entries:
        if not isinstance(item, dict):
            raise ValueError('Her HTTP kaynağı nesne olmalıdır.')
        logical = str(item.get('logical') or item.get('source') or '').upper().strip()
        url = str(item.get('url') or '').strip()
        if logical not in http_source_adapter.ALLOWED_LOGICAL:
            raise ValueError('Geçersiz logical kaynak: ' + logical)
        if not url.lower().startswith(('http://', 'https://')):
            raise ValueError('URL yalnız http/https olabilir: ' + logical)
        fmt = str(item.get('format') or 'json').strip().lower() or 'json'
        if fmt not in ('json', 'csv'):
            raise ValueError('format json veya csv olmalıdır.')
        entry = {
            'logical': logical,
            'url': url,
            'format': fmt,
            'enabled': item.get('enabled') is not False,
        }
        json_path = str(item.get('json_path') or '').strip()
        if json_path:
            entry['json_path'] = json_path
        field_map = item.get('field_map')
        if isinstance(field_map, dict) and field_map:
            entry['field_map'] = {str(k): str(v) for k, v in field_map.items()}
        headers = item.get('headers')
        if isinstance(headers, dict) and headers:
            entry['headers'] = {str(k): str(v) for k, v in headers.items() if v is not None}
        cleaned.append(entry)
    disk = {}
    if CONFIG_PATH.exists():
        disk = json.loads(CONFIG_PATH.read_text(encoding='utf-8-sig'))
        if not isinstance(disk, dict):
            raise ValueError('config.json geçersiz.')
    disk['http_sources_enabled'] = bool(enabled)
    disk['http_sources_on_refresh'] = bool(on_refresh)
    disk['http_sources_timeout_sec'] = timeout_sec
    disk['http_sources'] = cleaned
    _write_text_atomic(CONFIG_PATH, json.dumps(disk, indent=2, ensure_ascii=False) + '\n')
    return http_sources_status()


_RECORD_SECURITY_CACHE={'at':0.0,'value':None}
_RECORD_SECURITY_CACHE_LOCK=threading.RLock()
_RECORD_SECURITY_TTL_SEC=45.0

def record_security_status(*, force:bool=False):
    """Cached — panel_approval may read UNC PANEL_YETKILERI.json (hangs → health soft timeout)."""
    now=time.time()
    with _RECORD_SECURITY_CACHE_LOCK:
        cached=_RECORD_SECURITY_CACHE.get('value')
        if (not force) and cached is not None and (now-float(_RECORD_SECURITY_CACHE.get('at') or 0))<_RECORD_SECURITY_TTL_SEC:
            return dict(cached)
    cfg=load_config()
    allowed=central_security.final_record_allowed_here(cfg) is True
    value={'sharedWritesEnabled':allowed,'mode':str(cfg.get('shared_write_mode','')),
        'reason':'' if allowed else 'Kesin kayıt için yetkili Windows oturumu ve merkezi kayıt klasörü gerekir.'}
    with _RECORD_SECURITY_CACHE_LOCK:
        _RECORD_SECURITY_CACHE['value']=dict(value)
        _RECORD_SECURITY_CACHE['at']=now
    return value


def source_access_state(cfg, sources, engine):
    """Erişim, ağ adayına değil 0-Database / ACTIVE merkezi kopyaya dayanır.

    Kullanılabilir yerel indeks varken (READY veya STALE) uygulama yazılabilir kalır.
    Arka plan yeniden indeksleme veya aday güncelleme salt okunur kilidi koymaz.
    Light/ACTIVE CSV meta eksikliği usable indeksi salt-okunur yapmaz (merkez seed).
    İlk indeks (building, henüz usable değil) ama ACTIVE satırlar varken sahte
    salt-okunur uygulanmaz — CSV/kitap ile devam; indeks arka planda biter.

    Progressive/light boot intentionally leaves `_candidate_sources` empty until
    the background UNC scan finishes — that must not surface as «ağ adayı eksik».
    """
    cfg=cfg or {}
    candidates=cfg.get('_candidate_sources') or {}
    light_snapshot=bool(cfg.get('_light_snapshot') or cfg.get('_async_refresh'))
    candidate_scan_pending=bool(cfg.get('_candidate_scan_pending')) or (
        light_snapshot and not candidates)
    active_missing=[name for name in SOURCE_NAMES if not (sources or {}).get(name)]
    candidate_missing=[] if candidate_scan_pending else [
        name for name in SOURCE_NAMES if not candidates.get(name)]
    per_source={}
    for name in SOURCE_NAMES:
        active=bool((sources or {}).get(name))
        candidate=bool(candidates.get(name))
        per_source[name]={
            'active':active,
            'candidate':candidate,
            'origin':str(((sources or {}).get(name) or {}).get('origin') or ''),
            'usable':active,
        }
    usable=bool(engine.get('usable'))
    ready=bool(engine.get('ready'))
    building=bool(engine.get('building'))
    status=str(engine.get('status') or '')
    has_active_rows=any(bool((sources or {}).get(name)) for name in SOURCE_NAMES)
    notes=[]
    if status=='CORRUPT':
        current=False
        reason='Yerel veri bütünlüğü doğrulanamadı: '+str(engine.get('lastError') or 'İndeks yeniden hazırlanmalı.')
    elif not usable and has_active_rows and (building or status in ('MISSING','REBUILDING','UNKNOWN','')):
        # İlk indeks / MISSING: light OK + ACTIVE satırlar → sahte salt-okunur yok.
        current=True
        reason=''
        if building or status in ('REBUILDING','MISSING',''):
            notes.append('Yerel indeks henüz hazır değil ('+(status or 'MISSING')+'); ACTIVE CSV/kitap ile devam (salt-okunur değil).')
        if active_missing:
            notes.append('ACTIVE CSV meta eksik (senkron sürüyor): '+', '.join(active_missing))
    elif not usable:
        current=False
        if building:
            reason='Yerel indeks ilk kez hazırlanıyor. Tamamlanınca Verileri Yenile.'
        elif status=='FAILED':
            reason='Yerel indeks hazırlanamadı: '+str(engine.get('error') or engine.get('lastError') or 'Verileri Yenile ile tekrar deneyin.')
        elif active_missing:
            reason='Merkezi/yerel kaynak eksik: '+', '.join(active_missing)
        else:
            reason='Yerel indeks henüz yok. Verileri Yenile ile oluşturun.'
    else:
        # usable READY veya STALE — yerel veriyle çalışmaya devam.
        current=True
        reason=''
        if building:
            notes.append('İndeks arka planda güncelleniyor; mevcut yerel veri kullanılıyor.')
        elif not ready:
            notes.append('Yerel indeks önceki kaynaklarla çalışıyor; yeni kaynak varsa onay bekleniyor olabilir.')
        if active_missing:
            notes.append('ACTIVE CSV meta eksik (senkron sürüyor): '+', '.join(active_missing))
    # Only after a completed candidate scan; light/async boot is not «missing».
    if current and candidate_missing and not candidate_scan_pending:
        notes.append('Merkezi kayıt kullanılıyor; ağ adayı eksik: '+', '.join(candidate_missing))
    network_note=' '.join(notes)
    access={'current':current,'readOnly':not current,'missing':active_missing,
        'candidateMissing':candidate_missing,'candidateScanPending':candidate_scan_pending,
        'perSource':per_source,'networkNote':network_note,
        'localDataAvailable':usable or bool((sources or {}) and not active_missing),
        'snapshotId':str(engine.get('buildId') or '')+'|'+str(engine.get('indexSourceDigest') or ''),
        'checkedAt':datetime.now().astimezone().isoformat(),'reason':reason}
    # [6] reason + missing + dataEngine + release_id teşhis
    return revision_runtime.diagnose_source_access(
        access, engine or {}, cfg, release_id=RELEASE_ID or str((cfg or {}).get('release_id') or ''),
        app_version=APP_VERSION, app_build=APP_BUILD)


def source_pending_updates(force=True):
    if force:invalidate_source_snapshot()
    cfg,active,missing=source_snapshot_cached(force=force)
    return cfg.get('_pending_source_updates') or []


def _source_state_proposed(logical):
    cfg,candidates,_=_candidate_with_overrides();state=_active_state_init(candidates,cfg)
    source,role=_logical_to_underlying(logical);candidate=candidates.get(source)
    if not candidate:raise ValueError(f'{logical} için yeni kaynak adayı bulunamadı.')
    active={s:_deserialize_source_info(s,state.get(s)) or candidates.get(s) for s in SOURCE_NAMES}
    if role:
        cfiles=[dict(x) for x in candidate.get('files') or [] if str(x.get('role') or '').upper()==role]
        if not cfiles:raise ValueError(f'{logical} keşif dosyası bulunamadı.')
        afiles=[dict(x) for x in (active.get('KESIFLER') or {}).get('files') or [] if str(x.get('role') or '').upper()!=role]
        afiles.extend(cfiles);active['KESIFLER']=_source_info_from_files('KESIFLER',afiles,'candidate')
    else:active[source]=candidate
    return active,state,candidate,source,role


_SILENT_ACCEPT_QUEUE=[]
_SILENT_ACCEPT_QUEUE_LOCK=threading.Lock()
_SILENT_ACCEPT_DRAIN_LOCK=threading.Lock()
_SILENT_ACCEPT_DRAIN_STARTED=False

def _enqueue_silent_accept(logical, reason='rebuild'):
    logical=str(logical or '').upper()
    if not logical:
        return {'source':logical,'status':'QUEUED','message':'Kaynak adı boş.','queued':True}
    with _SILENT_ACCEPT_QUEUE_LOCK:
        if logical not in _SILENT_ACCEPT_QUEUE:
            _SILENT_ACCEPT_QUEUE.append(logical)
    return {
        'source':logical,'status':'QUEUED','queued':True,
        'message':f'Sessiz ACTIVE accept kuyruğa alındı (bekleyen: {reason}). İndeks/kaynak işlemi bitince uygulanacak.',
    }

def _schedule_silent_accept_drain(delay_sec=0.4):
    """Rebuild/lock bitince kuyruktaki sessiz accept’leri sırayla uygula."""
    global _SILENT_ACCEPT_DRAIN_STARTED
    with _SILENT_ACCEPT_DRAIN_LOCK:
        if _SILENT_ACCEPT_DRAIN_STARTED:
            return
        _SILENT_ACCEPT_DRAIN_STARTED=True

    def worker():
        global _SILENT_ACCEPT_DRAIN_STARTED
        try:
            if delay_sec:
                time.sleep(delay_sec)
            while True:
                if _engine_build_state().get('building'):
                    time.sleep(0.6)
                    continue
                with _SILENT_ACCEPT_QUEUE_LOCK:
                    if not _SILENT_ACCEPT_QUEUE:
                        return
                    logical=_SILENT_ACCEPT_QUEUE.pop(0)
                try:
                    source_update_choice(logical,'accept','SYSTEM_AUTO_ACCEPT')
                except Exception as exc:
                    msg=str(exc)
                    if 'Başka bir kaynak işlemi' in msg or 'sürüyor' in msg:
                        _enqueue_silent_accept(logical,'retry-busy')
                        time.sleep(0.8)
                        continue
                    try:
                        print('Sessiz accept kuyruk hatası '+logical+': '+msg, flush=True)
                    except Exception:
                        pass
        finally:
            with _SILENT_ACCEPT_DRAIN_LOCK:
                _SILENT_ACCEPT_DRAIN_STARTED=False
            with _SILENT_ACCEPT_QUEUE_LOCK:
                leftover=bool(_SILENT_ACCEPT_QUEUE)
            if leftover and not _engine_build_state().get('building'):
                _schedule_silent_accept_drain(delay_sec=0.5)

    threading.Thread(target=worker,name='talep-silent-accept-drain',daemon=True).start()


def source_update_choice(logical,choice,actor='DATA_MANAGER'):
    logical=str(logical or '').upper();choice=str(choice or '').lower()
    actor=str(actor or 'DATA_MANAGER')
    auto=actor.startswith('SYSTEM_AUTO')
    # Rebuild sürerken sessiz accept’i hata olarak düşürme — kuyruğa al.
    if auto and choice=='accept' and _engine_build_state().get('building'):
        queued=_enqueue_silent_accept(logical,'INDEX_BUILDING')
        _schedule_silent_accept_drain()
        return queued
    if not _ENGINE_BUILD_LOCK.acquire(blocking=False):
        if auto and choice=='accept':
            queued=_enqueue_silent_accept(logical,'engine-lock')
            _schedule_silent_accept_drain()
            return queued
        raise ValueError('Başka bir kaynak işlemi sürüyor. Tamamlanınca yeniden deneyin.')
    try:
        return _source_update_choice_locked(logical,choice,actor)
    finally:
        _ENGINE_BUILD_LOCK.release()
        if auto:
            _schedule_silent_accept_drain(delay_sec=0.2)


def _source_update_choice_locked(logical,choice,actor):
    logical=str(logical or '').upper();choice=str(choice or '').lower()
    pending=source_pending_updates(force=True);item=next((x for x in pending if x.get('source')==logical),None)
    if not item:return {'source':logical,'status':'NO_PENDING','message':'Bu kaynak için bekleyen yeni veri yok.'}
    prefs=_json_load(SOURCE_UPDATE_PREF_PATH,{})
    if choice=='keep':
        prefs[logical]={'deferredDigest':item.get('candidateDigest'),'deferredAt':datetime.now().astimezone().isoformat()};_json_save(SOURCE_UPDATE_PREF_PATH,prefs)
        DATA_ARCH_V2.audit('SOURCE','UPDATE_DEFERRED',actor,'SOURCE',logical,item)
        return {'source':logical,'status':'DEFERRED','message':'Mevcut sağlıklı ACTIVE veri kullanılmaya devam edecek.','pending':item}
    if choice!='accept':raise ValueError('Geçersiz kaynak güncelleme seçeneği.')
    proposed,state,candidate,source,role=_source_state_proposed(logical)
    previous_info=_deserialize_source_info(source, state.get(source)) or (None)
    # Satır bazlı fark: yalnızca değişen / yeni / eksilen iş anahtarları.
    row_diff=source_row_diff.diff_source_infos(previous_info, proposed.get(source), source)
    row_diff['acceptedAt']=datetime.now().astimezone().isoformat()
    row_diff['logical']=logical
    row_diff_public=source_row_diff.strip_delta_keys(row_diff)
    root = _central_source_root(load_config())
    central = None
    central_warning = ''
    if root is not None:
        try:
            central = _cache_central_source(root, source, proposed[source])
            proposed[source] = central
            try:
                source_row_diff.write_diff_record(root / source / 'gecmis', source, row_diff, actor=actor)
            except OSError as exc:
                central_warning = str(exc)
        except OSError as exc:
            central_warning = str(exc)
    if not row_diff.get('hasChanges'):
        # F-002: satır aynı olsa da fiziksel imza değiştiyse STALE olmasın — digest retarget.
        new_info = proposed[source]
        if central:
            try:
                _publish_central_source(root, source, central)
            except OSError as exc:
                central_warning = str(exc)
        else:
            new_info = _shadow_small_source(source, new_info)
        state[source] = _serialize_source_info(new_info)
        _json_save(SOURCE_ACTIVE_STATE_PATH,state)
        if logical in prefs:prefs.pop(logical,None);_json_save(SOURCE_UPDATE_PREF_PATH,prefs)
        overrides=_json_load(SOURCE_PENDING_OVERRIDE_PATH,{})
        if logical in overrides:overrides.pop(logical,None);_json_save(SOURCE_PENDING_OVERRIDE_PATH,overrides)
        invalidate_source_snapshot()
        retarget={'retargeted':False,'build_id':''}
        try:
            retarget=indexed_engine.retarget_active_signature(APP_DIR, proposed)
        except Exception as retarget_exc:
            # İndeks yok/bozuksa sessiz geç; sonraki rebuild toparlar. STALE riski audit'e yazılır.
            try:
                print('İmza hizalama atlandı: '+str(retarget_exc), flush=True)
            except Exception:
                pass
            retarget={'retargeted':False,'build_id':'','error':str(retarget_exc)}
        # UNC force yok — ACTIVE disk + light; ağ taraması arka plan.
        try:
            cfg,active,_=source_snapshot_cached(force=False, light=True)
            DATA_ARCH_V2.observe_sources(active or {})
        except Exception:
            pass
        _schedule_managed_snapshot_refresh(with_accepts=False, with_rebuild=False)
        DATA_ARCH_V2.audit('SOURCE','UPDATE_ACCEPTED_NO_ROW_CHANGE',actor,'SOURCE',logical,{**item,'rowDiff':row_diff_public,'retarget':retarget})
        return {'source':logical,'status':'ACTIVE','message':'Kaynak kabul edildi; satır değişikliği yok, indeks imzası hizalandı.' if retarget.get('retargeted') else 'Kaynak kabul edildi; satır değişikliği yok, mevcut indeks korundu.','buildId':retarget.get('build_id') or '','pending':item,'rowDiff':row_diff_public,'centralSourceWarning':central_warning,'incremental':False,'retargeted':bool(retarget.get('retargeted'))}
    result = _rebuild_engine(proposed, changed_sources={source}, row_diffs={source: row_diff})
    new_info = proposed[source]
    if central:
        try:
            _publish_central_source(root, source, central)
        except OSError as exc:
            central_warning = str(exc)
    else:
        new_info = _shadow_small_source(source, new_info)
    state[source] = _serialize_source_info(new_info)
    _json_save(SOURCE_ACTIVE_STATE_PATH,state)
    if logical in prefs:prefs.pop(logical,None);_json_save(SOURCE_UPDATE_PREF_PATH,prefs)
    # Kullanıcı dosya seçiciden bir kaynak belirlediyse, kabulden sonra da o dosya
    # izlenen kaynak olarak kalır. Böylece sonraki içerik değişiklikleri tekrar algılanır.
    overrides=_json_load(SOURCE_PENDING_OVERRIDE_PATH,{})
    accepted_override=overrides.get(logical) if isinstance(overrides,dict) else None
    selected_from=Path((accepted_override or {}).get('selectedFrom') or '') if accepted_override else None
    if selected_from and str(selected_from) not in ('','.') and selected_from.exists():
        overrides[logical]={**accepted_override,'path':str(selected_from),'acceptedAt':datetime.now().astimezone().isoformat(),'accepted':True}
    elif logical in overrides:
        overrides.pop(logical,None)
    _json_save(SOURCE_PENDING_OVERRIDE_PATH,overrides)
    # Accept sonrası UNC force YOK — HTTP/UI kilitlemesin; light + async refresh.
    invalidate_source_snapshot()
    try:
        cfg,active,_=source_snapshot_cached(force=False, light=True)
        DATA_ARCH_V2.observe_sources(active or {})
    except Exception:
        pass
    _schedule_managed_snapshot_refresh(with_accepts=False, with_rebuild=False)
    DATA_ARCH_V2.audit('SOURCE','UPDATE_ACCEPTED',actor,'SOURCE',logical,{**item,'buildId':result.get('build_id'),'rowDiff':row_diff_public,'incremental':result.get('incremental'),'rowDelta':result.get('rowDelta')})
    return {'source':logical,'status':'ACTIVE','message':'Yeni kaynak kalite ve bütünlük kontrollerinden geçerek ACTIVE yapıldı.','buildId':result.get('build_id'),'pending':item,'rowDiff':row_diff_public,'incremental':bool(result.get('incremental')),'rowDelta':bool(result.get('rowDelta')),'retainedMb51':result.get('retainedMb51',0),'centralSourceWarning':central_warning}


def auto_accept_pending_sources(cfg=None, pending=None):
    """[5] Sessiz ACTIVE accept — deferred olmayan tüm adaylar."""
    cfg = cfg or load_config()
    if not revision_runtime.pending_auto_accept_enabled(cfg):
        return []
    items = pending if pending is not None else (cfg.get('_pending_source_updates') or source_pending_updates(force=False))
    if not items:
        return []
    return revision_runtime.run_silent_active_accepts(
        items, lambda logical, choice, actor: source_update_choice(logical, choice, actor),
        actor='SYSTEM_AUTO_ACCEPT')


def _control_bundle_csvs(control_id):
    root = load_record_root()
    header = materials = projects = None
    for kind in ('header', 'materials', 'projects'):
        path = record_visible_file(kind, control_id, root)
        if not path or not path.is_file():
            continue
        try:
            rows = _read_csv_dict(path)
        except Exception:
            continue
        if kind == 'header':
            header = rows[0] if rows else None
        elif kind == 'materials':
            materials = rows
        else:
            projects = rows
    return header, materials, projects


def _depot_work_type(uy, dy):
    """TANIMLAR depo iş türü; yoksa boş (Tesis sayılmaz)."""
    uy, dy = str(uy or '').strip(), str(dy or '').strip()
    if not (uy and dy):
        return ''
    try:
        with indexed_engine.connect(_active_index_db()) as c:
            row = c.execute('SELECT work_type FROM depots WHERE uy=? AND dy=? LIMIT 1', (uy, dy)).fetchone()
            return str((row['work_type'] if row else '') or '').strip()
    except Exception:
        return ''


def _resolve_mb51_row_uom(connection, material_code, source_uy, target_uy, mb51_uom):
    """Talep birimi: dolu MB51 → tekil MB52; boş/çoklu → '' (fail-closed)."""
    uom = mb51_reconciliation.unit(mb51_uom)
    if uom:
        return uom
    code = mb51_reconciliation.text(material_code)
    plants = [p for p in (mb51_reconciliation.text(source_uy), mb51_reconciliation.text(target_uy)) if p]
    if not code or not plants:
        return ''
    placeholders = ','.join('?' for _ in plants)
    rows = connection.execute(
        f'SELECT DISTINCT uom FROM mb52 WHERE material_code=? AND plant IN ({placeholders})',
        [code, *plants]).fetchall()
    units = {mb51_reconciliation.unit(r[0]) for r in rows if mb51_reconciliation.text(r[0])}
    return units.pop() if len(units) == 1 else ''


def _reservation_latest_onayla(res):
    """Son COMMITTED pakette ONAYLA kalemleri; geçmiş yoksa (None, [], history)."""
    history = reservation_control_history(res, force=False)
    if not history.get('controlled'):
        return None, [], history
    cid = str((history.get('latest') or {}).get('KontrolID') or '').strip()
    if not cid:
        return None, [], history
    header0, materials0, _projects = _control_bundle_csvs(cid)
    if not header0 or not materials0:
        return cid, [], history
    onayla = [r for r in materials0 if str(r.get('KalemKarari') or '').upper() == 'ONAYLA'
              and float(r.get('OnaylananMiktar') or r.get('Miktar') or 0) > 0]
    return cid, onayla, history


def _material_qty_fingerprint(rows):
    """Malzeme kodu + onay miktarı + birim; gereksiz Tekrar karşılaştırması."""
    items = []
    for r in rows or []:
        code = str(r.get('MalzemeKodu') or '').strip()
        if not code:
            continue
        try:
            qty = float(r.get('OnaylananMiktar') or r.get('Miktar') or 0)
        except (TypeError, ValueError):
            qty = 0.0
        if qty <= 0:
            continue
        items.append((code, round(qty, 6), mb51_reconciliation.unit(r.get('Birim'))))
    return tuple(sorted(items))


def _auto_final_already_settled(realized):
    """True: tüm fiili satırlar MUTABIK ve Onaylanan == actual → yeni COMMITTED yazma.

    In-memory AUTO_FINAL_DONE process restart'ta silinir; MB51MutabakatOzeti digest
    taşımaz. Bu kontrol COMMITTED içeriğine dayanır (Halit: gereksiz Tekrar yok).
    """
    if not realized:
        return False
    for row, rec in realized:
        if not isinstance(rec, dict):
            return False
        if str(rec.get('status') or '').upper() != 'MUTABIK':
            return False
        if not rec.get('verified') or not rec.get('found'):
            return False
        try:
            approved = float(row.get('OnaylananMiktar') or row.get('Miktar') or 0)
            actual = float(rec.get('actualQty') or 0)
        except (TypeError, ValueError):
            return False
        if abs(approved - actual) > 1e-9:
            return False
    return True


def _build_mb51_direct_control_payload(res, rows, work_type):
    """MB51 hydrate satırlarından ilk kesin kayıt payload'u (Tesis dışı)."""
    if not rows:
        raise ValueError('MB51 satırı yok.')
    first = rows[0]
    source_uy = str(first.get('sourceUY') or '').strip()
    source_dy = str(first.get('sourceDY') or '').strip()
    target_uy = str(first.get('recvUY') or '').strip()
    target_dy = str(first.get('recvDY') or '').strip()
    if not all((source_uy, source_dy, target_uy, target_dy)) or (source_uy, source_dy) == (target_uy, target_dy):
        raise ValueError('MB51 kaynak/hedef depo eksik veya aynı.')
    materials = []
    with indexed_engine.connect(_active_index_db()) as c:
        for i, r in enumerate(rows, start=1):
            code = str(r.get('materialCode') or '').strip()
            qty = float(r.get('qty') or 0)
            if not code or qty <= 0:
                continue
            uom = _resolve_mb51_row_uom(c, code, r.get('sourceUY') or source_uy, r.get('recvUY') or target_uy, r.get('uom'))
            if not uom:
                raise ValueError(code + ': MB51/MB52 ölçü birimi doğrulanamadı.')
            materials.append({
                'SiraNo': str(i),
                'RezervasyonKalemNo': str(r.get('itemNo') or i),
                'KaynakSatirNo': str(r.get('rowNo') or i),
                'MalzemeKodu': code,
                'MalzemeTanimi': str(r.get('materialDesc') or '').strip(),
                'Miktar': qty,
                'OnaylananMiktar': qty,
                'Birim': uom,
                'KaynakSatirSayisi': '1',
                'KalemKarari': 'ONAYLA',
                'KararGerekcesi': 'MB51_FIILI',
                'KararAciklamasi': 'Tesis hariç: Kaydedilmiş Kontrol olmadan MB51 fiili kesin kayıt',
                'KontrolNotu': 'AUTO_FINAL_MB51_DIREKT',
                'MB51FiiliMiktar': qty,
                'MB51MutabakatDurumu': 'MUTABIK',
            })
    if not materials:
        raise ValueError('MB51 net miktarı pozitif malzeme yok.')
    header = {
        'KontrolTuru': 'REZERVASYON',
        'RezervasyonNo': res,
        'KaynakUY': source_uy,
        'KaynakDepo': source_dy,
        'KaynakDepoTanimi': str(first.get('sourceDYDesc') or '').strip(),
        'HedefUY': target_uy,
        'HedefDepo': target_dy,
        'HedefDepoTanimi': str(first.get('recvUYDesc') or '').strip(),
        'IsTuru': work_type or '',
        'Firma': '',
        'Sozlesme': '',
        'ToplamListeSatiri': str(len(materials)),
        'FarkliMalzemeSayisi': str(len({m['MalzemeKodu'] for m in materials})),
        'OnaylananKalemSayisi': str(len(materials)),
        'OnaylanmayanKalemSayisi': '0',
        'BekletilenKalemSayisi': '0',
        'KararVerilmemisKalemSayisi': '0',
        'KalemKararModeli': 'MB51_DIREKT',
        'GenelSonuc': 'MB51_DIREKT_KESIN',
        'TeminatSonucu': 'MB51_DIREKT',
        'KesifSonucu': 'MB51_DIREKT',
        'ProjeDagilimSonucu': 'GEREKMEZ',
        'KayitIslemi': 'OTOMATIK_KESIN_KAYIT_MB51_DIREKT',
        'SAPOnayiDegildir': 'EVET',
        'Uyarilar': 'Halit: Tesis hariç MB51 fiili → kesin kayıt (önceki ONAYLA COMMITTED yok)',
    }
    return {'header': header, 'materials': materials, 'projects': []}


def _try_auto_final_mb51_direct(limit=20, exclude_reservations=None):
    """Geçmiş ONAYLA COMMITTED yokken Tesis dışı MB51 → ilk/revizyon kesin kayıt.

    Kapasite ve ortak bakiye doğrulanamazsa yazmaz (fail-closed). Ortak yazılabilir SQLite yok.
    """
    written, errors = [], []
    exclude = set(exclude_reservations or ())
    if not _engine_ready_now():
        return written, [{'reservationNo': '', 'error': 'index_not_ready'}]
    try:
        database = _active_index_db()
        with indexed_engine.connect(database) as c:
            mb51_res = c.execute(
                "SELECT reservation FROM mb51 WHERE TRIM(COALESCE(reservation,''))<>'' "
                "GROUP BY reservation ORDER BY MAX(posting_date) DESC, reservation DESC LIMIT 120"
            ).fetchall()
            candidates = [str(r['reservation'] or '').strip() for r in mb51_res]
    except Exception as exc:
        return written, [{'reservationNo': '', 'error': str(exc)}]
    for res in candidates:
        if len(written) >= limit:
            break
        if not res or res in exclude:
            continue
        cid, onayla, history = _reservation_latest_onayla(res)
        if onayla:
            # Ön onaylı yol try_auto_final_records içinde işlenir.
            continue
        try:
            with indexed_engine.connect(_active_index_db()) as c:
                rows = _hydrate_rows_from_mb51(c, res)
            if not rows:
                continue
            target_uy = str(rows[0].get('recvUY') or '').strip()
            target_dy = str(rows[0].get('recvDY') or '').strip()
            work_type = _depot_work_type(target_uy, target_dy)
            if revision_runtime.is_tesis_work(work_type):
                continue
            payload = _build_mb51_direct_control_payload(res, rows, work_type)
            header0 = payload['header']
            materials0 = payload['materials']
            # Fiili doğrula — her malzeme için MB51 reconcile
            realized = []
            for row in materials0:
                mat = str(row.get('MalzemeKodu') or '').strip()
                approved = float(row.get('OnaylananMiktar') or 0)
                rec = _mb51_reconcile(res, mat, approved, mb51_reconciliation.header_scope(header0, str(row.get('Birim') or '')))
                if not revision_runtime.auto_final_eligible(False, rec):
                    raise ValueError(mat + ': MB51 fiili doğrulanamadı (' + str(rec.get('error') or rec.get('status') or '') + ')')
                realized.append((row, rec))
            digest = hashlib.sha256('|'.join(
                f"{r.get('MalzemeKodu')}:{rec.get('actualQty')}:{rec.get('status')}" for r, rec in realized
            ).encode()).hexdigest()[:16]
            prev_key = cid or 'NONE'
            key = revision_runtime.build_auto_final_key(res, 'MB51_DIREKT|' + prev_key, digest)
            if revision_runtime.auto_final_already_done(key):
                continue
            # Geçmiş paket aynı MB51 miktarlarını taşıyorsa Tekrar yazma (process restart dahil).
            if history.get('controlled') and cid:
                _hdr_l, mats_l, _ = _control_bundle_csvs(cid)
                kayit_l = str((_hdr_l or {}).get('KayitIslemi') or '')
                if ('OTOMATIK_KESIN' in kayit_l or 'MB51_DIREKT' in kayit_l
                        or 'AUTO_FINAL' in kayit_l):
                    if _material_qty_fingerprint(mats_l) == _material_qty_fingerprint(materials0):
                        revision_runtime.mark_auto_final_done(key)
                        continue
            balances = commitment_context(header0.get('HedefUY'), header0.get('HedefDepo'))
            if not balances.get('verified'):
                errors.append({'reservationNo': res, 'error': 'balance_unverified'})
                continue
            payload_header = dict(header0)
            payload_header['BalanceDigest'] = balances.get('balanceDigest')
            materials_payload = []
            for row, rec in realized:
                m = revision_runtime.apply_mb51_absolute(row, rec)
                m['KontrolNotu'] = (str(m.get('KontrolNotu') or '') + ' AUTO_FINAL_MB51_DIREKT').strip()
                materials_payload.append(m)
            capacity_request = capacity_request_from_control(
                {'header': payload_header, 'materials': materials_payload, 'projects': []})
            if capacity_request:
                checked = capacity_context(capacity_request)
                payload_header['CapacityRequestDigest'] = checked.get('requestDigest')
                payload_header['SourceCoverageDigest'] = checked.get('coverageDigest')
                if not checked.get('eligible'):
                    errors.append({'reservationNo': res, 'error': 'capacity_ineligible'})
                    continue
            allow_repeat = bool(history.get('controlled') and cid)
            result = save_control_payload(
                {'header': payload_header, 'materials': materials_payload, 'projects': []},
                allow_repeat=allow_repeat,
                expected_previous_control_id=cid if allow_repeat else None,
            )
            revision_runtime.mark_auto_final_done(key)
            DATA_ARCH_V2.audit('CONTROL', 'AUTO_FINAL_MB51_DIREKT', user_context().get('login') or 'SYSTEM', 'CONTROL',
                              result.get('controlId'), {
                                  'reservationNo': res, 'previousControlId': cid or '', 'digest': digest,
                                  'mb51Direct': True, 'historyControlled': bool(history.get('controlled')),
                              })
            written.append(result)
            exclude.add(res)
            d = _notif_state()
            _notif_upsert(d, 'AUTO-FINAL-DIRECT-' + str(result.get('controlId')),
                          'MB51 direkt kesin kayıt',
                          f"{res}: önceki ONAYLA yok; MB51 fiili → {result.get('controlId')}.",
                          'INFO', 'MB51',
                          {'reservationNo': res, 'controlId': result.get('controlId'), 'mb51Direct': True},
                          [{'label': 'Kayıtlar', 'action': 'OPEN_RECORDS'}])
            _save_notif_state(d)
        except Exception as exc:
            errors.append({'reservationNo': res, 'error': str(exc)})
            try:
                DATA_ARCH_V2.audit('CONTROL', 'AUTO_FINAL_MB51_DIREKT_FAILED', 'SYSTEM', 'CONTROL', res,
                                  {'reservationNo': res, 'error': str(exc)})
            except Exception:
                pass
    return written, errors


def try_auto_final_records(limit=20):
    """[3] Tesis dışı: MB51 fiili → otomatik kesin kayıt (yetkili+audit).

    1) Önceki ONAYLA COMMITTED varsa: MB51 mutlak (OnaylananMiktar ← actualQty).
    2) ONAYLA geçmişi yoksa (Halit 2026-12-01): MB51 hydrate ile direkt COMMITTED.
    Tesis: otomatik yazma yok. Ortak yazılabilir SQLite yok — COMMITTED bundle.
    """
    cfg = load_config()
    if not revision_runtime.auto_final_record_enabled(cfg):
        return {'ok': True, 'skipped': 'disabled', 'written': []}
    if not central_security.final_record_allowed_here(cfg):
        return {'ok': False, 'skipped': 'not_authorized', 'written': []}
    written = []
    errors = []
    with revision_runtime._AUTO_FINAL_LOCK:
        try:
            headers = record_header_rows(force=False)[:80]
        except Exception as exc:
            return {'ok': False, 'error': str(exc), 'written': []}
        seen_res = set()
        written_res = set()
        for h in headers:
            if len(written) >= limit:
                break
            if revision_runtime.is_tesis_work(h.get('IsTuru')):
                continue
            res = str(h.get('RezervasyonNo') or '').strip()
            cid = str(h.get('KontrolID') or '').strip()
            if not res or not cid or res in seen_res:
                continue
            seen_res.add(res)
            header0, materials0, projects0 = _control_bundle_csvs(cid)
            if not header0 or not materials0:
                continue
            approved_rows = [r for r in materials0 if str(r.get('KalemKarari') or '').upper() == 'ONAYLA'
                             and float(r.get('OnaylananMiktar') or r.get('Miktar') or 0) > 0]
            if not approved_rows:
                continue
            realized = []
            for row in approved_rows:
                mat = str(row.get('MalzemeKodu') or '').strip()
                approved = float(row.get('OnaylananMiktar') or row.get('Miktar') or 0)
                rec = _mb51_reconcile(res, mat, approved, mb51_reconciliation.header_scope(header0, str(row.get('Birim') or '')))
                if revision_runtime.auto_final_eligible(False, rec):
                    realized.append((row, rec))
            if not realized or len(realized) < len(approved_rows):
                # Tüm onaylı kalemler gerçekleşmeden otomatik yazma yok (güvenlik).
                continue
            digest = hashlib.sha256('|'.join(f"{r.get('MalzemeKodu')}:{rec.get('actualQty')}:{rec.get('status')}" for r, rec in realized).encode()).hexdigest()[:16]
            key = revision_runtime.build_auto_final_key(res, cid, digest)
            if revision_runtime.auto_final_already_done(key):
                continue
            # MUTABIK + miktar eşleşmesi: poll/restart'ta gereksiz Tekrar COMMITTED yazma.
            # (Eski kontrol: KayitIslemi'de AUTO_FINAL + digest∈özet — MB51_DIREKT ve özet formatı kaçırıyordu.)
            if _auto_final_already_settled(realized):
                revision_runtime.mark_auto_final_done(key)
                continue
            try:
                balances = commitment_context(header0.get('HedefUY'), header0.get('HedefDepo'))
                if not balances.get('verified'):
                    errors.append({'reservationNo': res, 'error': 'balance_unverified'})
                    continue
                payload_header = dict(header0)
                payload_header['BalanceDigest'] = balances.get('balanceDigest')
                # Capacity digests: MB51 mutlak miktarlarla yeniden hesapla
                materials_payload = []
                mb51_overrides = []
                for row, rec in realized:
                    m = revision_runtime.apply_mb51_absolute(row, rec)
                    m['KontrolNotu'] = (str(m.get('KontrolNotu') or '') + ' AUTO_FINAL').strip()
                    if m.get('MB51MutlakUygulandi'):
                        mb51_overrides.append(f"{m.get('MalzemeKodu')}:{rec.get('actualQty')}")
                    materials_payload.append(m)
                # Diğer kalemler (onaylama/beklet) korunur
                other = [dict(r) for r in materials0 if str(r.get('MalzemeKodu') or '').strip() not in {str(x.get('MalzemeKodu')) for x, _ in realized}]
                materials_payload.extend(other)
                payload_header['KayitIslemi'] = 'OTOMATIK_KESIN_KAYIT_MB51_MUTLAK' if mb51_overrides else 'OTOMATIK_KESIN_KAYIT_MB51'
                payload_header['SAPOnayiDegildir'] = 'EVET'
                warn = 'Otomatik kesin kayıt (MB51 gerçekleşme' + ('; MB51 mutlak)' if mb51_overrides else ')')
                if mb51_overrides:
                    warn += ' · fark MB51: ' + ', '.join(mb51_overrides[:8])
                payload_header['Uyarilar'] = (str(payload_header.get('Uyarilar') or '') + ' | ' + warn).strip(' |')
                capacity_request = capacity_request_from_control({'header': payload_header, 'materials': materials_payload, 'projects': projects0 or []})
                if capacity_request:
                    checked = capacity_context(capacity_request)
                    payload_header['CapacityRequestDigest'] = checked.get('requestDigest')
                    payload_header['SourceCoverageDigest'] = checked.get('coverageDigest')
                    if not checked.get('eligible'):
                        errors.append({'reservationNo': res, 'error': 'capacity_ineligible'})
                        continue
                result = save_control_payload(
                    {'header': payload_header, 'materials': materials_payload, 'projects': projects0 or []},
                    allow_repeat=True,
                    expected_previous_control_id=cid,
                )
                revision_runtime.mark_auto_final_done(key)
                DATA_ARCH_V2.audit('CONTROL', 'AUTO_FINAL_RECORD', user_context().get('login') or 'SYSTEM', 'CONTROL',
                                  result.get('controlId'), {
                                      'reservationNo': res, 'previousControlId': cid, 'digest': digest,
                                      'mb51Absolute': bool(mb51_overrides), 'mb51Overrides': mb51_overrides,
                                  })
                written.append(result)
                written_res.add(res)
                d = _notif_state()
                _notif_upsert(d, 'AUTO-FINAL-DONE-' + str(result.get('controlId')),
                              'Otomatik kesin kayıt yazıldı',
                              f"{res}: MB51{' mutlak' if mb51_overrides else ''} sonrası {result.get('controlId')} oluşturuldu.",
                              'INFO', 'MB51',
                              {'reservationNo': res, 'controlId': result.get('controlId'), 'previousControlId': cid, 'mb51Absolute': bool(mb51_overrides)},
                              [{'label': 'Kayıtlar', 'action': 'OPEN_RECORDS'}])
                _save_notif_state(d)
            except Exception as exc:
                errors.append({'reservationNo': res, 'error': str(exc)})
                try:
                    DATA_ARCH_V2.audit('CONTROL', 'AUTO_FINAL_RECORD_FAILED', 'SYSTEM', 'CONTROL', cid, {'reservationNo': res, 'error': str(exc)})
                except Exception:
                    pass
        # Halit: ONAYLA geçmişi olmayan MB51 rezervasyonları → direkt kesin (Tesis hariç)
        if len(written) < limit:
            direct_written, direct_errors = _try_auto_final_mb51_direct(
                limit=limit - len(written), exclude_reservations=written_res)
            written.extend(direct_written)
            errors.extend(direct_errors)
    return {'ok': True, 'written': written, 'errors': errors}


def _read_text_auto(path: Path):
    raw=path.read_bytes()
    enc=_detect_encoding_bytes(raw[:512*1024])
    try:return raw.decode(enc),enc
    except Exception:return raw.decode(enc,errors='replace'),enc


def _data_prep_template(source_key):
    key=str(source_key or '').upper().strip()
    cached=_DATA_PREP_TEMPLATE_CACHE.get(key)
    if cached:return key,dict(cached)
    cfg=DATA_PREP_TEMPLATES.get(key)
    if not cfg:raise ValueError('Geçersiz kaynak CSV şablonu.')
    path=BUNDLED_ROOT/cfg['filename']
    if not path.is_file():
        path=APP_DIR/'templates'/'data_prep'/cfg['filename']
    if not path.is_file():
        raise FileNotFoundError(f'Kaynak CSV şablonu bulunamadı: {cfg["filename"]}')
    text,_=_decode_sample(path,max_bytes=512*1024);delim=_detect_delimiter(text)
    first=next(csv.reader(text.splitlines(),delimiter=delim),[])
    headers=[str(x or '').strip() for x in first]
    if not headers:raise ValueError(f'{cfg["filename"]} başlık satırı okunamadı.')
    result={**cfg,'headers':headers,'headerCount':len(headers),'bundledSchema':path.parent!=BUNDLED_ROOT};_DATA_PREP_TEMPLATE_CACHE[key]=dict(result)
    return key,result


def _data_prep_templates_public():
    out=[]
    for key in DATA_PREP_TEMPLATES:
        try:
            k,cfg=_data_prep_template(key);out.append({'key':k,'label':cfg['label'],'filename':cfg['filename'],'logical':cfg['logical'],'headerCount':cfg['headerCount']})
        except Exception as exc:out.append({'key':key,'label':DATA_PREP_TEMPLATES[key]['label'],'filename':DATA_PREP_TEMPLATES[key]['filename'],'logical':DATA_PREP_TEMPLATES[key].get('logical',''),'headerCount':0,'error':str(exc)})
    return out


def _xlsx_col_index(ref):
    letters=''.join(ch for ch in str(ref or '') if ch.isalpha()).upper();n=0
    for ch in letters:n=n*26+(ord(ch)-64)
    return max(0,n-1)


def _xlsx_shared_strings(zf):
    name='xl/sharedStrings.xml'
    if name not in zf.namelist():return []
    out=[]
    try:
        for _,el in ET.iterparse(zf.open(name),events=('end',)):
            if el.tag.endswith('}si'):
                out.append(''.join((x.text or '') for x in el.iter() if x.tag.endswith('}t')));el.clear()
    except Exception:return out
    return out


def _xlsx_date_styles(zf):
    name='xl/styles.xml'
    if name not in zf.namelist():return set()
    built={14,15,16,17,18,19,20,21,22,45,46,47};custom={};date_styles=set()
    try:
        root=ET.fromstring(zf.read(name))
        for el in root.iter():
            if el.tag.endswith('}numFmt'):
                try:custom[int(el.attrib.get('numFmtId','0'))]=el.attrib.get('formatCode','')
                except Exception:pass
        xfs=next((x for x in root.iter() if x.tag.endswith('}cellXfs')),None)
        if xfs is not None:
            for idx,xf in enumerate(list(xfs)):
                try:n=int(xf.attrib.get('numFmtId','0'))
                except Exception:n=0
                fmt=custom.get(n,'').lower();clean=re.sub(r'"[^"]*"|\\.|\[[^\]]*\]','',fmt)
                if n in built or (clean and any(ch in clean for ch in ('y','d','h','s')) and '0.00' not in clean):date_styles.add(idx)
    except Exception:pass
    return date_styles


def _xlsx_serial_text(value):
    try:
        n=float(value);dt=datetime(1899,12,30)+timedelta(days=n)
        if abs(n-round(n))<1e-10:return dt.strftime('%d.%m.%Y')
        return dt.strftime('%d.%m.%Y %H:%M:%S')
    except Exception:return str(value or '')


def _xlsx_workbook_info(path: Path):
    if path.suffix.lower() not in ('.xlsx','.xlsm'):raise ValueError('Yalnız .xlsx ve .xlsm Excel dosyaları desteklenir.')
    with zipfile.ZipFile(path,'r') as zf:
        wb=ET.fromstring(zf.read('xl/workbook.xml'));rels=ET.fromstring(zf.read('xl/_rels/workbook.xml.rels'))
        rmap={r.attrib.get('Id'):r.attrib.get('Target') for r in rels}
        date1904=False
        pr=next((x for x in wb.iter() if x.tag.endswith('}workbookPr')),None)
        if pr is not None:date1904=str(pr.attrib.get('date1904','')).lower() in ('1','true')
        sheets=[]
        for sh in wb.iter():
            if not sh.tag.endswith('}sheet'):continue
            rid=sh.attrib.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id');target=rmap.get(rid,'')
            if not target:continue
            target=target.lstrip('/')
            if not target.startswith('xl/'):target='xl/'+target.lstrip('./')
            target=re.sub(r'/+','/',target)
            sheets.append({'name':sh.attrib.get('name','Sheet'),'path':target})
        return sheets,date1904


def _xlsx_rows(path: Path, sheet_name: str, limit=None):
    with zipfile.ZipFile(path,'r') as zf:
        sheets,date1904=_xlsx_workbook_info(path);sh=next((x for x in sheets if x['name']==sheet_name),None)
        if not sh:raise ValueError(f'Excel sayfası bulunamadı: {sheet_name}')
        shared=_xlsx_shared_strings(zf);date_styles=_xlsx_date_styles(zf);ns='}'
        count=0
        with zf.open(sh['path']) as fh:
            for _,row in ET.iterparse(fh,events=('end',)):
                if not row.tag.endswith('}row'):continue
                values={};max_col=-1
                for c in list(row):
                    if not c.tag.endswith('}c'):continue
                    idx=_xlsx_col_index(c.attrib.get('r',''));max_col=max(max_col,idx);typ=c.attrib.get('t','');style=int(c.attrib.get('s','0') or 0);val=''
                    if typ=='inlineStr':val=''.join((x.text or '') for x in c.iter() if x.tag.endswith('}t'))
                    else:
                        v=next((x for x in c if x.tag.endswith('}v')),None);raw=(v.text if v is not None and v.text is not None else '')
                        if typ=='s':
                            try:val=shared[int(raw)]
                            except Exception:val=raw
                        elif typ=='b':val='TRUE' if raw=='1' else 'FALSE'
                        elif style in date_styles and raw:
                            if date1904:
                                try:
                                    n=float(raw);dt=datetime(1904,1,1)+timedelta(days=n);val=dt.strftime('%d.%m.%Y') if abs(n-round(n))<1e-10 else dt.strftime('%d.%m.%Y %H:%M:%S')
                                except Exception:val=raw
                            else:val=_xlsx_serial_text(raw)
                        else:
                            if raw:
                                try:
                                    f=float(raw);val=str(int(f)) if f.is_integer() else format(f,'.15g')
                                except Exception:val=raw
                    values[idx]=str(val or '').replace('\r\n','\n').replace('\r','\n')
                if max_col>=0:
                    arr=['']*(max_col+1)
                    for idx,val in values.items():arr[idx]=val
                    yield arr;count+=1
                    if limit is not None and count>=limit:return
                row.clear()


_DATA_PREP_SIGNATURE_ROLES = {'TESIS': 'KESIF_DATA', 'KET': 'KESIF_DATA', 'BAKIM': 'KESIF_DATA', 'LED': 'KESIF_DATA', 'DEPO_KODLARI': 'SITE_DEPOLAR', 'ISLEM_TURU': 'TB_ISLEM_TURU', 'TEDAS_KOD': 'TB_TEDAS_KOD'}
_DATA_PREP_SIGNATURES = {sig['role']:sig for sig in SIGNATURES}
_DATA_PREP_KESIF_TYPES = {'T':'TESIS','K':'KET','B':'BAKIM','L':'LED'}


_DATA_PREP_KESIF_HEADERS = {
    'planned': ('Teslim Edilen','Keşif','İhale Keşfi'),
    'depot_code': ('Depo Kodu','Depo yeri'),
}
_DATA_PREP_KESIF_BALANCE_FIELDS = {'given','remaining'}

def _data_prep_input_score(headers, signature):
    if signature['role']!='KESIF_DATA':
        return _signature_score(headers,signature)
    equivalent=set(headers)
    for group,aliases in _DATA_PREP_KESIF_HEADERS.items():
        if headers & _aset(*aliases):
            equivalent.update(FIELD_ALIASES[group])
    required=[g for g in signature['required'] if g not in _DATA_PREP_KESIF_BALANCE_FIELDS]
    return _signature_score(equivalent,{**signature,'required':required})


def _data_prep_signature(source_key):
    return _DATA_PREP_SIGNATURES[_DATA_PREP_SIGNATURE_ROLES.get(source_key,source_key)]


def _data_prep_detect_header(rows, source_key):
    _,cfg=_data_prep_template(source_key)
    signature=_data_prep_signature(source_key)
    wanted={_norm_header(h) for h in cfg['headers'] if _norm_header(h)}
    best={'rowIndex':-1,'matches':0,'ratio':0.0,'score':0.0,'inputHeaders':[]}
    for idx,row in enumerate(rows[:35]):
        headers={_norm_header(value) for value in row if str(value or '').strip()}
        score=_data_prep_input_score(headers,signature)
        if not score:
            continue
        hits=len(headers & wanted)
        ratio=hits/len(wanted) if wanted else 0
        if (hits,score)>(best['matches'],best['score']):
            best={'rowIndex':idx,'matches':hits,'ratio':ratio,'score':score,'inputHeaders':list(row)}
    return best


def _data_prep_detect_source(rows, file_name='', sheet_name=''):
    scores=[]
    for key in DATA_PREP_TEMPLATES:
        if key in ('KET','BAKIM','LED'):
            continue
        try:d=_data_prep_detect_header(rows,key)
        except FileNotFoundError:continue
        if d['rowIndex']<0:
            continue
        signature=_data_prep_signature(key)
        scores.append(((len(signature['required']),d['score'],d['ratio']),key,d))
    scores.sort(reverse=True,key=lambda x:x[0])
    if not scores or (len(scores)>1 and scores[0][0]==scores[1][0]):
        return {'source':'','confidence':0.0,'headerRow':0,'matches':0}
    _,key,d=scores[0]
    if key=='TESIS':
        inferred=_infer_kesif_role({'sampleRows':rows,'headerRow':d['rowIndex']},{})
        hints={code for text in (file_name,sheet_name) if (code:=_kesif_role_from_text(text))}
        if inferred=='UNKNOWN' and len(hints)==1:
            inferred=hints.pop()
        key=_DATA_PREP_KESIF_TYPES.get(inferred,'')
    return {'source':key,'confidence':round(d['score'],3) if key else 0.0,
            'headerRow':d['rowIndex']+1,'matches':d['matches']}


def _data_prep_sheet_info(path: Path, sheet):
    rows=list(_xlsx_rows(path,sheet['name'],limit=35));det=_data_prep_detect_source(rows,path.name,sheet['name'])
    dim_rows=0;dim_cols=0
    try:
        with zipfile.ZipFile(path,'r') as zf:
            root=ET.fromstring(zf.read(sheet['path']));dim=next((x for x in root.iter() if x.tag.endswith('}dimension')),None);ref=(dim.attrib.get('ref','') if dim is not None else '')
            tail=ref.split(':')[-1];letters=''.join(x for x in tail if x.isalpha());nums=''.join(x for x in tail if x.isdigit());dim_rows=int(nums or 0);dim_cols=_xlsx_col_index(letters)+1 if letters else 0
    except Exception:pass
    preview=[r[:20] for r in rows[:12]]
    return {'name':sheet['name'],'estimatedRows':dim_rows,'estimatedCols':dim_cols,'detectedSource':det['source'],'confidence':det['confidence'],'headerRow':det['headerRow'],'preview':preview}


def _pick_excel_files_windows(initial: Path, title: str):
    if os.name!='nt':raise RuntimeError('Excel seçim penceresi yalnız Windows yerel çalıştırmada kullanılabilir.')
    ps=shutil.which('powershell.exe') or shutil.which('powershell')
    if not ps:raise RuntimeError('Windows PowerShell bulunamadı.')
    env=os.environ.copy();env['TALEP_PICKER_INITIAL']=str(initial);env['TALEP_PICKER_TITLE']=title
    script="$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Windows.Forms; [Console]::OutputEncoding=[System.Text.Encoding]::UTF8; $owner=New-Object System.Windows.Forms.Form; $owner.TopMost=$true; $owner.ShowInTaskbar=$false; $owner.Opacity=0; $d=New-Object System.Windows.Forms.OpenFileDialog; $d.Title=$env:TALEP_PICKER_TITLE; $d.Filter='Excel dosyaları (*.xlsx;*.xlsm)|*.xlsx;*.xlsm|Excel çalışma kitabı (*.xlsx)|*.xlsx|Excel makrolu çalışma kitabı (*.xlsm)|*.xlsm'; $d.Multiselect=$true; if(Test-Path -LiteralPath $env:TALEP_PICKER_INITIAL -PathType Container){$d.InitialDirectory=$env:TALEP_PICKER_INITIAL}; $owner.Show(); $owner.Activate(); $r=$d.ShowDialog($owner); $owner.Close(); if($r -eq [System.Windows.Forms.DialogResult]::OK){$d.FileNames | ForEach-Object { Write-Output $_ }}"
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0);res=subprocess.run([ps,'-NoProfile','-STA','-WindowStyle','Hidden','-Command',script],capture_output=True,text=True,encoding='utf-8',errors='replace',env=env,creationflags=flags,timeout=300)
    if res.returncode!=0:raise RuntimeError((res.stderr or res.stdout or 'Excel seçim penceresi açılamadı.').strip())
    out=[]
    for line in (res.stdout or '').splitlines():
        line=line.strip().lstrip('\ufeff')
        if line:out.append(Path(line))
    return out


def data_prep_select_excel():
    initial=_settings_folder_path('data');paths=_pick_excel_files_windows(initial,'Kaynak CSV oluşturulacak Excel dosyalarını seçin')
    if not paths:return {'cancelled':True,'items':[],'templates':_data_prep_templates_public()}
    items=[]
    with _DATA_PREP_LOCK:
        # Eski seçim tokenlarını sınırlı tut.
        if len(_DATA_PREP_SELECTIONS)>100:_DATA_PREP_SELECTIONS.clear()
        for path in paths:
            if not path.exists():continue
            sheets,_=_xlsx_workbook_info(path);infos=[_data_prep_sheet_info(path,sh) for sh in sheets];best=max(infos,key=lambda x:(x.get('confidence',0),x.get('estimatedRows',0)),default={})
            token=uuid.uuid4().hex;_DATA_PREP_SELECTIONS[token]={'path':str(path),'selectedAt':time.time()}
            items.append({'token':token,'fileName':path.name,'path':str(path),'size':path.stat().st_size,'sheets':infos,'suggestedSheet':best.get('name',''),'detectedSource':best.get('detectedSource',''),'confidence':best.get('confidence',0),'headerRow':best.get('headerRow',0)})
    actor=user_context().get('login') or 'DATA_MANAGER';DATA_ARCH_V2.audit('DATA_PREP','EXCEL_SELECTED',actor,'DATA_PREP','BATCH',{'files':[x['fileName'] for x in items],'count':len(items)})
    return {'cancelled':False,'items':items,'templates':_data_prep_templates_public(),'outputRoot':str(DATA_PREP_ROOT)}


def _data_prep_selected_path(token):
    with _DATA_PREP_LOCK:item=_DATA_PREP_SELECTIONS.get(str(token or ''))
    if not item:raise ValueError('Excel seçim oturumu bulunamadı. Dosyaları yeniden seçin.')
    path=Path(item.get('path') or '')
    if not path.exists():raise ValueError('Seçilen Excel dosyası artık bulunamıyor.')
    return path


def _data_prep_history():
    raw=_json_load(DATA_PREP_HISTORY_PATH,[]);return raw if isinstance(raw,list) else []


def _data_prep_save_history(item):
    hist=_data_prep_history();hist.insert(0,item);_json_save(DATA_PREP_HISTORY_PATH,hist[:100]);return hist[:100]


def _data_prep_convert_one(path: Path, sheet_name: str, source_key: str, out_path: Path):
    source_key,cfg=_data_prep_template(source_key);sample=list(_xlsx_rows(path,sheet_name,limit=35));best=_data_prep_detect_header(sample,source_key)
    signature=_data_prep_signature(source_key)
    if best['rowIndex']<0:
        if signature['role']=='KESIF_DATA':
            required='Depo Kodu, Malzeme Kodu, Keşif (veya Teslim Edilen / İhale Keşfi); önerilen: Grup No, Grup Tanımı, Yüklenici, Proje'
        else:
            required=', '.join('/'.join(sorted(FIELD_ALIASES[group])) for group in signature['required'])
        raise ValueError(f'{path.name} / {sheet_name}: {cfg["label"]} için zorunlu başlıklar eşleşmedi. Beklenen alanlar: {required}.')
    input_headers=best['inputHeaders'];norm_to_cols=defaultdict(list)
    for i,h in enumerate(input_headers):
        n=_norm_header(h)
        if n:norm_to_cols[n].append(i)
    seen=defaultdict(int);mapping=[]
    groups=signature['required']+signature['optional']
    for h in cfg['headers']:
        n=_norm_header(h);pos=seen[n];cols=norm_to_cols.get(n) or []
        if not cols:
            group=next((g for g in groups if n in FIELD_ALIASES[g]),None)
            aliases=_DATA_PREP_KESIF_HEADERS.get(group,()) if signature['role']=='KESIF_DATA' else ()
            if aliases:
                for alias in aliases:
                    cols=norm_to_cols.get(_norm_header(alias),[])
                    if cols:break
            elif group and cfg['bundledSchema']:
                cols=sorted(i for alias in FIELD_ALIASES[group] for i in norm_to_cols.get(alias,[]))
        mapping.append(cols[pos] if pos<len(cols) else (cols[0] if cols else None))
        seen[n]+=1
    missing=[h for h,i in zip(cfg['headers'],mapping) if str(h or '').strip() and i is None]
    template_norm={_norm_header(h) for h in cfg['headers']};extra=[h for h in input_headers if h and _norm_header(h) not in template_norm]
    # Missing balances must remain absent so the CSV cannot be staged as an operational source.
    columns=[(h,i) for h,i in zip(cfg['headers'],mapping)
             if not (signature['role']=='KESIF_DATA' and i is None and
                     any(_norm_header(h) in FIELD_ALIASES[g] for g in _DATA_PREP_KESIF_BALANCE_FIELDS))]
    output_headers=[h for h,_ in columns]
    output_mapping=[i for _,i in columns]
    if cfg['bundledSchema']:
        for i,h in enumerate(input_headers):
            if h and i not in mapping and _norm_header(h) not in template_norm:
                output_headers.append(h)
                output_mapping.append(i)
    out_path.parent.mkdir(parents=True,exist_ok=True);tmp=out_path.with_suffix(out_path.suffix+'.tmp');written=0
    with tmp.open('w',encoding='utf-8-sig',newline='') as fh:
        w=csv.writer(fh,delimiter=';',quoting=csv.QUOTE_MINIMAL,lineterminator='\n');w.writerow(output_headers)
        for ridx,row in enumerate(_xlsx_rows(path,sheet_name),start=0):
            if ridx<=best['rowIndex']:continue
            vals=[];nonempty=False
            for ci in output_mapping:
                v=(row[ci] if ci is not None and ci<len(row) else '');v=str(v or '').strip();vals.append(v);nonempty=nonempty or bool(v)
            if not nonempty:continue
            w.writerow(vals);written+=1
    os.replace(tmp,out_path)
    meta=_scan_csv(out_path,'prepared',float(load_config().get('csv_detection_min_confidence',0.72) or 0.72));underlying,role=_logical_to_underlying(cfg.get('logical') or source_key)
    expected_underlying=underlying if cfg.get('logical') else ('TANIMLAR' if source_key in ('DEPO_KODLARI','SITE_PROJELER','SITE_MALZEMELER','ISLEM_TURU','TEDAS_KOD') else '')
    valid=bool(meta.get('classified')) and (not expected_underlying or str(meta.get('source') or '').upper()==expected_underlying)
    if expected_underlying=='TANIMLAR' and valid:
        valid=meta.get('role')==signature['role']
    if source_key in ('TESIS','KET','BAKIM','LED') and valid:
        inferred=_infer_kesif_role(meta,{})
        expected={'TESIS':'T','KET':'K','BAKIM':'B','LED':'L'}[source_key]
        valid=inferred in (expected,'UNKNOWN')
    return {'source':source_key,'label':cfg['label'],'outputFile':out_path.name,'outputPath':str(out_path),'rows':written,'headerRow':best['rowIndex']+1,'matchedColumns':sum(1 for h,i in zip(cfg['headers'],mapping) if str(h or '').strip() and i is not None),'templateColumns':sum(1 for h in cfg['headers'] if str(h or '').strip()),'missingColumns':missing,'extraColumns':extra,'validation':'OK' if valid else 'UYUMSUZ','classifiedAs':meta.get('source',''),'logical':cfg.get('logical','')}


def data_prep_convert(payload):
    items=payload.get('items') if isinstance(payload,dict) else None
    if not isinstance(items,list) or not items:raise ValueError('Dönüştürülecek Excel dosyası bulunamadı.')
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S');batch_id=f'PREP-{stamp}-{uuid.uuid4().hex[:6].upper()}';batch_dir=DATA_PREP_ROOT/batch_id;batch_dir.mkdir(parents=True,exist_ok=True)
    outputs=[];used={}
    for raw in items:
        path=_data_prep_selected_path(raw.get('token'));sheet=str(raw.get('sheet') or '').strip();source=str(raw.get('source') or '').upper().strip()
        if not sheet:raise ValueError(f'{path.name}: Excel sayfası seçilmedi.')
        key,cfg=_data_prep_template(source);base=cfg['filename'];count=used.get(base,0)+1;used[base]=count
        name=base if count==1 else f'{Path(base).stem}_{count}{Path(base).suffix}'
        result=_data_prep_convert_one(path,sheet,key,batch_dir/name);result.update({'inputFile':path.name,'sheet':sheet,'batchId':batch_id});outputs.append(result)
    actor=user_context().get('login') or 'DATA_MANAGER';record={'batchId':batch_id,'createdAt':datetime.now().astimezone().isoformat(),'actor':actor,'outputDir':str(batch_dir),'files':outputs}
    _data_prep_save_history(record);DATA_ARCH_V2.audit('DATA_PREP','CSV_CREATED',actor,'DATA_PREP',batch_id,{'outputDir':str(batch_dir),'files':[{'source':x['source'],'file':x['outputFile'],'rows':x['rows'],'validation':x['validation']} for x in outputs]})
    return record


def _data_prep_find_output(batch_id,file_name):
    batch=str(batch_id or '').strip();name=Path(str(file_name or '')).name
    if not batch or not name:raise ValueError('Çıktı dosyası bilgisi eksik.')
    path=(DATA_PREP_ROOT/batch/name).resolve();base=(DATA_PREP_ROOT/batch).resolve()
    try:path.relative_to(base)
    except Exception:raise ValueError('Geçersiz çıktı yolu.')
    if not path.exists():raise ValueError('Hazırlanan CSV bulunamadı.')
    return path


def data_prep_stage_source(payload):
    logical=str(payload.get('source') or '').upper().strip();allowed={'MB51','MB52','ZMM048','ZMM098','TESIS','KET','BAKIM','LED'}
    if logical not in allowed:raise ValueError('Bu çıktı doğrudan operasyonel kaynak olarak kullanılamaz.')
    selected=_data_prep_find_output(payload.get('batchId'),payload.get('fileName'));cfg=load_config();meta=_scan_csv(selected,'prepared',float(cfg.get('csv_detection_min_confidence',0.72) or 0.72));underlying,role=_logical_to_underlying(logical)
    if not meta.get('classified') or str(meta.get('source') or '').upper()!=underlying:raise ValueError(f'Hazırlanan CSV {logical} olarak doğrulanamadı. Algılanan: {meta.get("source") or "TANIMSIZ"}.')
    if underlying=='KESIFLER':
        inferred=_infer_kesif_role(meta,{})
        if inferred not in (role,'UNKNOWN'):raise ValueError(f'Hazırlanan keşif CSV {logical} yerine {inferred} olarak algılandı.')
    inbox=APP_DIR/'data_v2'/'00_INBOX'/underlying;stamp=datetime.now().strftime('%Y%m%d_%H%M%S');stage_dir=inbox/f'{logical}_{stamp}';stage_dir.mkdir(parents=True,exist_ok=True);target=stage_dir/selected.name;shutil.copy2(selected,target)
    actor=user_context().get('login') or 'DATA_MANAGER';overrides=_json_load(SOURCE_PENDING_OVERRIDE_PATH,{});overrides[logical]={'path':str(target),'selectedFrom':str(selected),'selectedAt':datetime.now().astimezone().isoformat(),'actor':actor,'preparedCsv':True};_json_save(SOURCE_PENDING_OVERRIDE_PATH,overrides)
    prefs=_json_load(SOURCE_UPDATE_PREF_PATH,{});prefs.pop(logical,None);_json_save(SOURCE_UPDATE_PREF_PATH,prefs);invalidate_source_snapshot();DATA_ARCH_V2.audit('DATA_PREP','PREPARED_SOURCE_STAGED',actor,'SOURCE',logical,{'prepared':str(selected),'staged':str(target)})
    pending=source_pending_updates(force=True);return {'source':logical,'selected':str(selected),'staged':str(target),'pending':next((x for x in pending if x.get('source')==logical),None)}


def data_prep_open_folder():
    DATA_PREP_ROOT.mkdir(parents=True,exist_ok=True)
    if os.name=='nt':os.startfile(str(DATA_PREP_ROOT))
    else:
        opener=shutil.which('xdg-open') or shutil.which('open')
        if opener:subprocess.Popen([opener,str(DATA_PREP_ROOT)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return {'path':str(DATA_PREP_ROOT)}

def _pick_file_windows(initial: Path, title: str):
    if os.name!='nt':raise RuntimeError('Dosya seçim penceresi yalnız Windows yerel çalıştırmada kullanılabilir.')
    ps=shutil.which('powershell.exe') or shutil.which('powershell')
    if not ps:raise RuntimeError('Windows PowerShell bulunamadı.')
    env=os.environ.copy();env['TALEP_PICKER_INITIAL']=str(initial);env['TALEP_PICKER_TITLE']=title
    script="$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Windows.Forms; [Console]::OutputEncoding=[System.Text.Encoding]::UTF8; $owner=New-Object System.Windows.Forms.Form; $owner.TopMost=$true; $owner.ShowInTaskbar=$false; $owner.Opacity=0; $d=New-Object System.Windows.Forms.OpenFileDialog; $d.Title=$env:TALEP_PICKER_TITLE; $d.Filter='Kaynak dosyaları (*.csv;*.xlsx;*.xlsm)|*.csv;*.xlsx;*.xlsm|Tüm dosyalar (*.*)|*.*'; if(Test-Path -LiteralPath $env:TALEP_PICKER_INITIAL -PathType Container){$d.InitialDirectory=$env:TALEP_PICKER_INITIAL}; $owner.Show(); $owner.Activate(); $r=$d.ShowDialog($owner); $owner.Close(); if($r -eq [System.Windows.Forms.DialogResult]::OK){Write-Output $d.FileName}"
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0);result=subprocess.run([ps,'-NoProfile','-STA','-WindowStyle','Hidden','-Command',script],capture_output=True,text=True,encoding='utf-8',errors='replace',env=env,creationflags=flags,timeout=300)
    if result.returncode!=0:raise RuntimeError((result.stderr or result.stdout or 'Dosya seçim penceresi açılamadı.').strip())
    selected=(result.stdout or '').strip().lstrip('\ufeff');return Path(selected) if selected else None


def stage_source_file(logical,actor='DATA_MANAGER'):
    logical=str(logical or '').upper();allowed={'MB51','MB52','ZMM048','ZMM098','TESIS','KET','BAKIM','LED'}
    if logical not in allowed:raise ValueError('Bu kaynak bu ekrandan değiştirilemez.')
    current=_settings_folder_path('data');selected=_pick_file_windows(current,f'{logical} için kaynak CSV veya Excel dosyasını seçin')
    if selected is None:return {'cancelled':True,'source':logical}
    cfg=load_config()
    underlying,role=_logical_to_underlying(logical)
    scanned=_source_scan_candidate(selected,'external',float(cfg.get('csv_detection_min_confidence',0.72) or 0.72),underlying)
    matches=[item for item in scanned if item.get('classified') and item.get('source')==underlying]
    if len(matches)>1:
        raise ValueError(f'{selected.name} birden fazla {logical} sayfası içeriyor. Veri Hazırla ekranında tek sayfa seçin.')
    if not matches:
        detail='; '.join(dict.fromkeys(str(item.get('reason') or item.get('source') or 'TANIMSIZ') for item in scanned))
        raise ValueError(f'{selected.name} dosyası {logical} kaynağı olarak doğrulanamadı. {detail}')
    meta=matches[0]
    selected_csv=Path(meta['path'])
    if underlying=='KESIFLER':
        inferred=_infer_kesif_role(meta,{})
        if inferred not in (role,'UNKNOWN'):
            raise ValueError(f'Seçilen keşif dosyası {logical} yerine {inferred} türü olarak algılandı.')
    inbox=APP_DIR/'data_v2'/'00_INBOX'/underlying
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S')
    stage_dir=inbox/f'{logical}_{stamp}_{uuid.uuid4().hex[:8]}'
    stage_dir.mkdir(parents=True,exist_ok=True)
    target=stage_dir/(selected.name if selected.suffix.lower()=='.csv' else selected.stem+'.csv')
    shutil.copy2(selected_csv,target)
    overrides=_json_load(SOURCE_PENDING_OVERRIDE_PATH,{});overrides[logical]={'path':str(target),'selectedFrom':str(selected),'selectedAt':datetime.now().astimezone().isoformat(),'actor':actor};_json_save(SOURCE_PENDING_OVERRIDE_PATH,overrides)
    prefs=_json_load(SOURCE_UPDATE_PREF_PATH,{});prefs.pop(logical,None);_json_save(SOURCE_UPDATE_PREF_PATH,prefs);invalidate_source_snapshot()
    DATA_ARCH_V2.audit('SOURCE','NEW_SOURCE_FILE_STAGED',actor,'SOURCE',logical,{'selectedFrom':str(selected),'stagedPath':str(target)})
    pending=source_pending_updates(force=True);return {'cancelled':False,'source':logical,'selected':str(selected),'staged':str(target),'pending':next((x for x in pending if x.get('source')==logical),None)}


HEADER_FIELDS = [
    'KontrolID','KontrolZamani','KontrolTuru','RezervasyonNo','RezervasyonKontrolSira','TekrarKontrol','OncekiKontrolID','RezervasyonDurumu','RezervasyonOnayDurumu','KaynakUY','KaynakDepo','KaynakDepoTanimi','HedefUY','HedefDepo','HedefDepoTanimi','DepoTuru','IsTuru','Firma','Sozlesme','ToplamListeSatiri','FarkliMalzemeSayisi','OnaylananKalemSayisi','OnaylanmayanKalemSayisi','BekletilenKalemSayisi','KararVerilmemisKalemSayisi','KalemKararModeli','ToplamTeminat','MevcutDepoStokDegeri','TalepTeminatDegeri','TeminatKullanimOraniYuzde','TeminatSonrasiKalan','TeminatSonucu','KesifSonucu','ProjeDagilimSonucu','GenelSonuc','HataSayisi','UyariSayisi','Hatalar','Uyarilar','ZMM048Kaynak','ZMM048Degisim','MB52Kaynak','MB52Degisim','ZMM098Kaynak','ZMM098Degisim','KESIFLERKaynak','KESIFLERDegisim','TANIMLARKaynak','TANIMLARDegisim','UygulamaSurumu','KayitIslemi','SAPOnayiDegildir','RuleSetVersion','RuleSetHash','DataSourceDigest','IndexBuildID','IndexSourceDigest','IndexStatus','ZMM048SnapshotID','MB51SnapshotID','MB52SnapshotID','ZMM098SnapshotID','KESIFLERSnapshotID','TANIMLARSnapshotID','WindowsKullanici','BilgisayarAdi','OturumBaslangici','KullaniciRolu','BirincilSorumluIller','YedekSorumluIller','KullaniciOverride','OverrideNedenleri','OverrideDetayi','OverrideOnayZamani','MB51MutabakatOzeti','MB51OnKontrolUyarisi','MB51OnKontrolOnayi','BalanceDigest','KayitDurumu','SourceCoverageDigest','CapacityRequestDigest'
]
MATERIAL_FIELDS = ['KontrolID','KontrolZamani','KontrolTuru','RezervasyonNo','KaynakUY','KaynakDepo','HedefUY','HedefDepo','IsTuru','Firma','Sozlesme','SiraNo','RezervasyonKalemNo','KaynakSatirNo','MalzemeKodu','MalzemeTanimi','Miktar','OnaylananMiktar','Birim','KaynakSatirSayisi','KalemKarari','KararGerekcesi','KararAciklamasi','TaahhutDurumu','BirimFiyat','TalepTutari','MevcutHedefDepoStogu','KesifKontrolTipi','ToplamKesif','DahaOnceVerilen','MevcutKalanKesif','KullanilabilirKesif','KesifDurumu','TeminatDurumu','KontrolNotu','MB51FiiliMiktar','MB51MutabakatDurumu','MB51SonHareketTarihi','MB51OnayGrupMiktari','MB51BekleyenMiktar','MB51FazlaMiktar','KesifMuaf','TeminatMuaf','MuafAciklama']
PROJECT_FIELDS = ['KontrolID','KontrolZamani','KontrolTuru','RezervasyonNo','KaynakUY','KaynakDepo','HedefUY','HedefDepo','IsTuru','Firma','Sozlesme','SiraNo','MalzemeKodu','MalzemeTanimi','Birim','ProjeKodu','ProjeAdi','ProjeKesfi','DahaOnceVerilen','MevcutKalanKesif','DagitilanMiktar','DagitilmamisMiktar','ProjeKalani','MalzemeKalani','Durum']
RECORD_SUBDIRS = {'header':'KONTROL_BASLIK','materials':'KONTROL_MALZEME','projects':'KONTROL_PROJE'}

# FIX28: A final control is a validated, self-contained immutable bundle.
# STAGING is never visible. Only same-filesystem directory rename into
# COMMITTED makes the header/material/project set visible as one operation.
# Do not share a writable SQLite database across SMB clients.
BUNDLE_BASE_DIR = 'KAYIT'
BUNDLE_COMPONENTS = {'header':'H','materials':'M','projects':'P'}


def _control_bundle_root(root: Path) -> Path:
    return root / BUNDLE_BASE_DIR


def _bundle_final(root: Path, control_id: str) -> Path:
    return _control_bundle_root(root) / 'COMMITTED' / control_id


def _bundle_file(bundle: Path, kind: str, control_id: str) -> Path:
    # Backward-compatible legacy read; new packets use much shorter paths.
    old=bundle.parent.parent.name.upper()=='KONTROL_PAKETLERI'
    folder=RECORD_SUBDIRS[kind] if old else BUNDLE_COMPONENTS[kind]
    return bundle / folder / (control_id + '.csv')


def _bundle_verify(bundle: Path) -> bool:
    # A missing/altered manifest or data file is a hard read block.
    try:
        manifest_path = bundle / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        cid = bundle.name
        if manifest.get('schema') != 'TALEP_CONTROL_BUNDLE_V1' or manifest.get('controlId') != cid:
            return False
        entries = manifest.get('files')
        if not isinstance(entries, dict) or not {'header','materials'} <= set(entries):
            return False
        if not set(entries).issubset(BUNDLE_COMPONENTS):
            return False
        for kind, info in entries.items():
            if not isinstance(info,dict): return False
            path = _bundle_file(bundle, kind, cid)
            if not path.is_file(): return False
            raw = path.read_bytes()
            if len(raw) != info.get('bytes') or hashlib.sha256(raw).hexdigest() != info.get('sha256'):
                return False
        return True
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return False


def record_visible_paths(kind: str, root: Path | None = None) -> list[Path]:
    """Only complete legacy pairs or VERIFIED committed bundles are visible.

    Legacy 3-file records have no authoritative manifest: the caller should
    schedule their reconciliation/migration; do not treat their history as proof
    of transaction integrity. Staging and corrupted bundles never leak to UI.
    """
    if kind not in BUNDLE_COMPONENTS:raise ValueError('Geçersiz kayıt türü.')
    root = Path(root) if root is not None else load_record_root()
    legacy = root / RECORD_SUBDIRS[kind]
    paths=[]
    if legacy.is_dir():
        for p in legacy.glob('*.csv'):
            if (root/'KONTROL_BASLIK'/p.name).is_file() and (root/'KONTROL_MALZEME'/p.name).is_file():
                paths.append(p)
    for committed in (_control_bundle_root(root)/'COMMITTED', root/'KONTROL_PAKETLERI'/'COMMITTED'):
        if committed.is_dir():
            for bundle in committed.iterdir():
                if bundle.is_dir() and re.fullmatch(r'KD-[A-Za-z0-9-]+',bundle.name) and _bundle_verify(bundle):
                    path=_bundle_file(bundle,kind,bundle.name)
                    if path.is_file():paths.append(path)
    return paths


def record_visible_file(kind: str, control_id: str, root: Path | None = None) -> Path | None:
    root=Path(root) if root is not None else load_record_root()
    for bundle in (_bundle_final(root,control_id), root/'KONTROL_PAKETLERI'/'COMMITTED'/control_id):
        if bundle.is_dir():
            return _bundle_file(bundle,kind,control_id) if _bundle_verify(bundle) and _bundle_file(bundle,kind,control_id).is_file() else None
    legacy=root / RECORD_SUBDIRS[kind] / (control_id+'.csv')
    return legacy if legacy.is_file() and (root/'KONTROL_BASLIK'/(control_id+'.csv')).is_file() and (root/'KONTROL_MALZEME'/(control_id+'.csv')).is_file() else None


def publish_control_bundle(root: Path, control_id: str, targets, audit_actor: str) -> list[Path]:
    """One all-or-nothing commit marker: directory rename after checksums.

    All content is staged inside the same share/volume. SMB atomicity and ACL
    enforcement remain a mandatory test in the customer's actual UNC share.
    """
    base=_control_bundle_root(root)
    staging=base/'STAGING';committed=base/'COMMITTED'
    staging.mkdir(parents=True,exist_ok=True);committed.mkdir(parents=True,exist_ok=True)
    # FIX28M: Windows legacy MAX_PATH can reject long filename paths as Errno 2.
    # Keep staging's random *directory* short while preserving full ControlID in
    # the committed directory, CSV names and manifest. Same-volume rename is
    # still the single atomic commit point. Do not flatten the record bundle.
    stage=staging/('S-'+uuid.uuid4().hex[:12])
    stage.mkdir()
    info={}
    # Crash before rename intentionally leaves an invisible staged package.
    for kind, fields, rows in targets:
        dest=_bundle_file(stage,kind,control_id)
        dest.parent.mkdir(parents=True,exist_ok=True)
        write_csv_atomic(dest,fields,rows)
        raw=dest.read_bytes()
        info[kind]={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'rows':len(rows)}
    manifest={'schema':'TALEP_CONTROL_BUNDLE_V1','controlId':control_id,
        'committedBy':audit_actor,'preparedAt':datetime.now().astimezone().isoformat(),
        'files':info,'auditEvent':'CONTROL_BUNDLE_COMMIT'}
    mpath=stage/'manifest.json'
    with mpath.open('w',encoding='utf-8') as fh:
        json.dump(manifest,fh,ensure_ascii=False,sort_keys=True,indent=2)
        fh.flush();os.fsync(fh.fileno())
    for kind,info0 in info.items():
        data=_bundle_file(stage,kind,control_id).read_bytes()
        if hashlib.sha256(data).hexdigest()!=info0['sha256']:
            raise RuntimeError('Kayıt paketi bütünlük kontrolü başarısız.')
    final=committed/control_id
    if os.name=='nt' and any(len(str(_bundle_file(final,kind,control_id)))>=245 for kind in info):
        raise ValueError('Kesin kayıt yolu Windows için çok uzun. Ayarlar > CSV Kayıt Klasörü '
                         'bölümünden daha kısa bir klasör veya UNC paylaşım yolu seçin. '
                         'Hazırlanan paket yayınlanmadı.')
    if final.exists():raise FileExistsError('Kontrol paketi zaten kesinleşmiş: '+control_id)
    # Single rename is the commit point. No individual CSV is ever published.
    os.rename(stage,final)
    if not _bundle_verify(final):
        raise RuntimeError('Kesin kayıt dosyaları doğrulanamadı; paket kullanıma kapalı.')
    return [_bundle_file(final,kind,control_id) for kind in info]


def load_record_root():
    # The local client must not silently switch its authoritative record store.
    cfg=load_config()
    if cfg.get('enforce_shared_record_root') and os.environ.get('TALEP_TEST_MODE','')!='1':
        shared=str(cfg.get('shared_record_root') or '').strip()
        if not shared:raise RuntimeError('Merkezi kayıt yolu tanımlı değil.')
        return Path(shared).resolve()
    raw = os.environ.get('TALEP_RECORD_ROOT', '').strip()
    if not raw and RECORD_ROOT_PATH.exists():
        try:
            for line in RECORD_ROOT_PATH.read_text(encoding='utf-8-sig').splitlines():
                line=line.strip()
                if line:
                    raw=line;break
        except Exception:
            raw=''
    if not raw:return DEFAULT_RECORD_ROOT
    raw=os.path.expandvars(os.path.expanduser(raw));p=Path(raw)
    if not p.is_absolute():p=APP_DIR/p
    return p.resolve()

def record_dir_paths(root: Path):
    # Read operations must never mutate corporate SMB folders.
    return {key: root / folder for key,folder in RECORD_SUBDIRS.items()}

def ensure_record_dirs(root: Path):
    root.mkdir(parents=True,exist_ok=True);dirs={}
    for key_name,folder in RECORD_SUBDIRS.items():
        d=root/folder;d.mkdir(parents=True,exist_ok=True);dirs[key_name]=d
    return dirs

class MissingReservationNumberError(ValueError):
    """Final control records must carry a real reservation number."""
    code='RESERVATION_NO_REQUIRED'


def validate_final_reservation_number(payload):
    """FIX27: manual Excel analysis may be numberless; final CSV records may not.

    This is the server-side authority, not a frontend-only check. The caller
    must reject the request *before* creating a final control record.
    """
    if not isinstance(payload,dict):
        raise ValueError('Kayıt verisi geçersiz.')
    header=payload.get('header')
    if not isinstance(header,dict):
        raise ValueError('Kontrol başlık verisi bulunamadı.')
    control_type=_csv_cell(header.get('KontrolTuru')).strip().upper()
    # These are the two types created by the FIX26D decision interface.
    if control_type not in ('REZERVASYON','MANUEL'):
        raise ValueError('Kontrol türü REZERVASYON veya MANUEL olmalıdır.')
    reservation_no=_csv_cell(header.get('RezervasyonNo')).strip()
    if not reservation_no or reservation_no.casefold() in ('-', '--', 'null', 'none', 'undefined', 'yok'):
        raise MissingReservationNumberError(
            'Nihai kontrol kaydında Rezervasyon No zorunludur. '
            'Manuel/Excel listesini numarasız analiz edebilirsiniz; kayıt için numarayı girin.'
        )
    return reservation_no


class DuplicateReservationError(Exception):
    def __init__(self,reservation_no,history):
        self.reservation_no=str(reservation_no or '').strip();self.history=history or {}
        latest=(self.history.get('latest') or {}).get('KontrolID') or ''
        super().__init__(f'Rezervasyon {self.reservation_no} daha önce kontrol edilip kaydedilmiş'+(f' ({latest})' if latest else '')+'.')

_RECORD_HEADERS_CACHE={'signature':None,'rows':[]}

def _record_header_signature(folder: Path):
    try:
        items=[]
        for f in record_visible_paths('header',folder.parent):
            try:
                st=f.stat();items.append((f.name,st.st_size,st.st_mtime_ns))
            except OSError:pass
        return tuple(sorted(items))
    except Exception:return ()

def _control_index_rows(kind, control_ids=None, force=False, root=None):
    """FIX28N: disposable local SQLite read index; canonical CSV authority.

    Local corruption can be quarantined and rebuilt. Other index failures
    automatically fall back to the existing verified CSV read path.
    """
    root=Path(root) if root is not None else load_record_root()
    try:
        return control_read_index.query(APP_DIR, root, kind, _bundle_verify,
                                        control_ids=control_ids, force=force)
    except sqlite3.DatabaseError:
        # The index is only a derivative; quarantine and reconstruct it.
        try:
            control_read_index.repair_local_index(APP_DIR)
            return control_read_index.query(APP_DIR, root, kind, _bundle_verify,
                                            control_ids=control_ids, force=force)
        except (OSError, ValueError, RuntimeError, sqlite3.DatabaseError):pass
    except (OSError, ValueError, RuntimeError):pass
    # Verified source fallback: no cache corruption may hide a real record.
    rows=[]
    paths=record_visible_paths(kind,root)
    targets=None if control_ids is None else set(str(x) for x in control_ids)
    for path in sorted(paths):
        if targets is not None and path.stem not in targets:continue
        try:
            with path.open('r',encoding='utf-8-sig',newline='') as fh:
                for r in csv.DictReader(fh,delimiter=';'):
                    row=dict(r)
                    if kind=='header':
                        row['_file']=path.name
                        row['_mtime_ns']=path.stat().st_mtime_ns
                    rows.append(row)
        except (OSError, UnicodeError, csv.Error):pass
    return rows

def record_header_rows(force=False):
    rows=_control_index_rows('header',force=force)
    rows.sort(key=lambda r:(str(r.get('KontrolZamani') or ''),int(r.get('_mtime_ns') or 0),str(r.get('KontrolID') or '')),reverse=True)
    return rows

def reservation_control_history(reservation_no,force=False):
    no=str(reservation_no or '').strip()
    if not no:return {'reservationNo':'','count':0,'controlled':False,'latest':None,'items':[]}
    items=[r for r in record_header_rows(force=force) if str(r.get('KontrolTuru') or '').strip().upper() in ('REZERVASYON','MANUEL') and str(r.get('RezervasyonNo') or '').strip()==no]
    items.sort(key=lambda r:(str(r.get('KontrolZamani') or ''),int(r.get('_mtime_ns') or 0),str(r.get('KontrolID') or '')),reverse=True)
    slim=[]
    for idx,r in enumerate(items):
        slim.append({
            'KontrolID':str(r.get('KontrolID') or ''),'KontrolZamani':str(r.get('KontrolZamani') or ''),'RezervasyonNo':no,
            'Firma':str(r.get('Firma') or ''),'HedefDepo':str(r.get('HedefDepo') or ''),'HedefDepoTanimi':str(r.get('HedefDepoTanimi') or ''),
            'IsTuru':str(r.get('IsTuru') or ''),'GenelSonuc':str(r.get('GenelSonuc') or ''),'TalepTeminatDegeri':str(r.get('TalepTeminatDegeri') or ''),
            'RezervasyonKontrolSira':str(max(1,len(items)-idx)),'TekrarKontrol':'EVET' if len(items)-idx>1 else 'HAYIR','KontrolTuru':str(r.get('KontrolTuru') or '')
        })
    return {'reservationNo':no,'count':len(slim),'controlled':bool(slim),'latest':slim[0] if slim else None,'items':slim}

def _committed_bundle_ids(root: Path | None = None) -> set[str]:
    """Verified COMMITTED package IDs (kesin kayıt). Legacy flat CSVs are excluded."""
    root=Path(root) if root is not None else load_record_root()
    ids=set()
    for committed in (_control_bundle_root(root)/'COMMITTED', root/'KONTROL_PAKETLERI'/'COMMITTED'):
        if not committed.is_dir():continue
        for bundle in committed.iterdir():
            if bundle.is_dir() and re.fullmatch(r'KD-[A-Za-z0-9-]+',bundle.name) and _bundle_verify(bundle):
                ids.add(bundle.name)
    return ids


def _normalize_final_filter(value) -> str:
    raw=str(value or '').strip().upper()
    if raw in ('','ALL','TUMU','HEPSI'):return ''
    if raw in ('COMMITTED','KESIN','YES','1','TRUE','EVET','FINAL'):return 'COMMITTED'
    if raw in ('LEGACY','NOT_COMMITTED','NO','0','FALSE','HAYIR','ESKI'):return 'LEGACY'
    return raw


def control_records_snapshot(query='',control_type='',result='',final='',page=1,page_size=50):
    q=str(query or '').strip().casefold();ctype=str(control_type or '').strip().upper();result=str(result or '').strip().upper()
    final_f=_normalize_final_filter(final)
    try:page=max(1,int(page))
    except Exception:page=1
    try:page_size=max(10,min(200,int(page_size)))
    except Exception:page_size=50
    root=load_record_root()
    committed_ids=_committed_bundle_ids(root)
    all_rows=record_header_rows()
    groups={}
    for r in all_rows:
        no=str(r.get('RezervasyonNo') or '').strip()
        if no and str(r.get('KontrolTuru') or '').strip().upper() in ('REZERVASYON','MANUEL'):groups.setdefault(no,[]).append(r)
    revision_map={};count_map={};latest_ids=set()
    for no,items0 in groups.items():
        ordered=sorted(items0,key=lambda r:(str(r.get('KontrolZamani') or ''),int(r.get('_mtime_ns') or 0),str(r.get('KontrolID') or '')))
        count_map[no]=len(ordered)
        for idx,r in enumerate(ordered,1):revision_map[str(r.get('KontrolID') or '')]=idx
        if ordered:latest_ids.add(str(ordered[-1].get('KontrolID') or ''))
    rows=list(all_rows)
    if ctype:rows=[r for r in rows if str(r.get('KontrolTuru') or '').strip().upper()==ctype]
    if result:rows=[r for r in rows if str(r.get('GenelSonuc') or '').strip().upper()==result]
    if final_f=='COMMITTED':
        rows=[r for r in rows if str(r.get('KontrolID') or '') in committed_ids]
    elif final_f=='LEGACY':
        rows=[r for r in rows if str(r.get('KontrolID') or '') not in committed_ids]
    if q:
        fields=('KontrolID','KontrolZamani','KontrolTuru','RezervasyonNo','Firma','Sozlesme','HedefDepo','HedefDepoTanimi','IsTuru','GenelSonuc','KayitIslemi')
        rows=[r for r in rows if q in ' '.join(str(r.get(f) or '') for f in fields).casefold()]
    total=len(rows);start=(page-1)*page_size;subset=rows[start:start+page_size]
    items=[]
    for r in subset:
        no=str(r.get('RezervasyonNo') or '').strip();cid=str(r.get('KontrolID') or '')
        rev=str(revision_map.get(cid) or r.get('RezervasyonKontrolSira') or '')
        repeat=('EVET' if revision_map[cid]>1 else 'HAYIR') if cid in revision_map else str(r.get('TekrarKontrol') or 'HAYIR')
        is_final=cid in committed_ids
        items.append({
            'controlId':cid,'time':str(r.get('KontrolZamani') or ''),'type':str(r.get('KontrolTuru') or ''),
            'reservationNo':no,'revision':rev,'repeat':repeat,
            'company':str(r.get('Firma') or ''),'contract':str(r.get('Sozlesme') or ''),'sourceDepot':str(r.get('KaynakDepo') or ''),
            'targetDepot':str(r.get('HedefDepo') or ''),'targetDepotDesc':str(r.get('HedefDepoTanimi') or ''),'workType':str(r.get('IsTuru') or ''),
            'generalResult':str(r.get('GenelSonuc') or ''),'guaranteeResult':str(r.get('TeminatSonucu') or ''),'discoveryResult':str(r.get('KesifSonucu') or ''),
            'projectResult':str(r.get('ProjeDagilimSonucu') or ''),'demandValue':str(r.get('TalepTeminatDegeri') or ''),'materialCount':str(r.get('FarkliMalzemeSayisi') or ''),'approvedItemCount':str(r.get('OnaylananKalemSayisi') or ''),'rejectedItemCount':str(r.get('OnaylanmayanKalemSayisi') or ''),'heldItemCount':str(r.get('BekletilenKalemSayisi') or ''),
            'errorCount':str(r.get('HataSayisi') or ''),'warningCount':str(r.get('UyariSayisi') or ''),
            'finalCommitted':is_final,'recordKind':'committed' if is_final else 'legacy',
            'kayitIslemi':str(r.get('KayitIslemi') or ''),'kayitDurumu':str(r.get('KayitDurumu') or 'AKTIF'),
            'isLatest':cid in latest_ids
        })
    committed_total=sum(1 for r in all_rows if str(r.get('KontrolID') or '') in committed_ids)
    return {'page':page,'pageSize':page_size,'total':total,'pages':max(1,(total+page_size-1)//page_size),'items':items,
            'recordRoot':str(root),'committedTotal':committed_total,'legacyTotal':max(0,len(all_rows)-committed_total),
            'finalFilter':final_f or ''}

def control_record_detail(control_id):
    cid=str(control_id or '').strip()
    if not cid or not re.fullmatch(r'KD-[A-Za-z0-9-]+',cid):raise ValueError('Kontrol ID geçersiz.')
    root=load_record_root();dirs=record_dir_paths(root)
    def read_one(folder):
        kind=next((k for k,v in dirs.items() if v==folder),None)
        path=record_visible_file(kind,cid,root) if kind else None
        if path is None:return []
        with path.open('r',encoding='utf-8-sig',newline='') as fh:return list(csv.DictReader(fh,delimiter=';'))
    headers=read_one(dirs['header'])
    if not headers:raise ValueError('Kontrol kaydı bulunamadı: '+cid)
    is_final=cid in _committed_bundle_ids(root)
    history=reservation_control_history(str(headers[0].get('RezervasyonNo') or ''),force=False)
    latest=str((history.get('latest') or {}).get('KontrolID') or '')
    return {'header':headers[0],'materials':read_one(dirs['materials']),'projects':read_one(dirs['projects']),
            'recordRoot':str(root),'finalCommitted':is_final,'recordKind':'committed' if is_final else 'legacy',
            'isLatest':bool(latest and latest==cid),'latestControlId':latest}


def delete_control_record(control_id, confirm_id=''):
    """Retire a visible control package into KAYIT/DELETED (same-volume rename).

    Only the latest revision of a reservation may be deleted so the OncekiKontrolID
    chain stays intact. COMMITTED bundles stay immutable until rename; legacy CSV
    triples move together. Requires the same Windows ACL gate as kesin kayıt.
    """
    cid=str(control_id or '').strip()
    if not cid or not re.fullmatch(r'KD-[A-Za-z0-9-]+',cid):
        raise ValueError('Kontrol ID geçersiz.')
    if str(confirm_id or '').strip()!=cid:
        raise ValueError('Silme onayı için Kontrol ID tekrar girilmelidir.')
    if not central_security.final_record_allowed_here(load_config()):
        raise PermissionError('Bu Windows oturumu kontrol kaydı silmek için yetkili değil.')
    detail=control_record_detail(cid)
    header=detail['header']
    reservation_no=str(header.get('RezervasyonNo') or '').strip()
    if reservation_no and not detail.get('isLatest'):
        raise ValueError(
            f'Sadece rezervasyonun son revizyonu silinebilir. Güncel: {detail.get("latestControlId") or "—"}. '
            'Ara revizyon zinciri bozulmaz.'
        )
    root=load_record_root()
    if not root.is_dir():
        raise PermissionError('Ortak kayıt klasörüne erişilemedi.')
    deleted_root=_control_bundle_root(root)/'DELETED'
    deleted_root.mkdir(parents=True,exist_ok=True)
    dest=deleted_root/cid
    if dest.exists():
        raise FileExistsError('Bu kontrol için DELETED arşivi zaten var: '+cid)
    moved_from=''
    for committed in (_bundle_final(root,cid), root/'KONTROL_PAKETLERI'/'COMMITTED'/cid):
        if committed.is_dir() and _bundle_verify(committed):
            os.rename(committed,dest)
            moved_from=str(committed)
            break
    if not moved_from:
        # Legacy flat CSV triple: move complete pair/triple into a DELETED bundle folder.
        paths=[]
        for kind in ('header','materials','projects'):
            p=root/RECORD_SUBDIRS[kind]/(cid+'.csv')
            if p.is_file():paths.append((kind,p))
        if not paths or not any(k=='header' for k,_ in paths) or not any(k=='materials' for k,_ in paths):
            raise ValueError('Silinecek görünür kontrol paketi bulunamadı: '+cid)
        stage=deleted_root/('S-'+uuid.uuid4().hex[:12])
        stage.mkdir()
        try:
            for kind,src in paths:
                folder=BUNDLE_COMPONENTS[kind]
                target=stage/folder/(cid+'.csv')
                target.parent.mkdir(parents=True,exist_ok=True)
                os.rename(src,target)
            meta={'schema':'TALEP_CONTROL_DELETED_LEGACY_V1','controlId':cid,
                  'deletedAt':datetime.now().astimezone().isoformat(),'files':[k for k,_ in paths]}
            (stage/'manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
            os.rename(stage,dest)
            moved_from='legacy:'+cid
        except Exception:
            if stage.exists():
                shutil.rmtree(stage,ignore_errors=True)
            raise
    _RECORD_HEADERS_CACHE['signature']=None
    actor=(user_context(audit=True) or {}).get('login') or 'USER'
    try:
        DATA_ARCH_V2.audit('CONTROL','CONTROL_RECORD_DELETED',actor,'CONTROL',cid,{
            'reservationNo':reservation_no,'movedFrom':moved_from,'deletedPath':str(dest),
            'kayitIslemi':str(header.get('KayitIslemi') or ''),'generalResult':str(header.get('GenelSonuc') or '')
        })
    except Exception:
        pass
    return {'controlId':cid,'reservationNo':reservation_no,'deletedPath':str(dest),
            'recordRoot':str(root),'finalCommitted':moved_from.startswith(str(_control_bundle_root(root))) or 'COMMITTED' in moved_from}


def _workspace_row_from_parts(reservation_no, material_code, material_desc, qty, uom,
                              source_uy, source_dy, target_uy, target_dy, *,
                              item_no='', row_no=1, status='', approval_status='', delivered_qty=0):
    """Normalize hydrate rows for the decision workspace (ZMM048-shaped)."""
    return {
        'rowNo': int(row_no or 1),
        'itemNo': str(item_no or row_no or ''),
        'reservationNo': str(reservation_no or '').strip(),
        'status': str(status or ''),
        'approvalStatus': str(approval_status or ''),
        'sourceUY': str(source_uy or '').strip(),
        'sourceDY': str(source_dy or '').strip(),
        'sourceDYDesc': '',
        'recvUY': str(target_uy or '').strip(),
        'recvDY': str(target_dy or '').strip(),
        'recvUYDesc': '',
        'movementType': '',
        'materialCode': str(material_code or '').strip(),
        'materialDesc': str(material_desc or '').strip(),
        'qty': float(qty or 0),
        'deliveredQty': float(delivered_qty or 0),
        'uom': str(uom or '').strip(),
    }


def _hydrate_rows_from_zmm048(connection, reservation_no):
    rows = []
    for i, r in enumerate(connection.execute(
            'SELECT reservation_no,material_code,material_desc,qty,uom,source_uy,source_dy,target_uy,target_dy '
            'FROM zmm048 WHERE reservation_no=? ORDER BY id', (reservation_no,)).fetchall(), start=1):
        rows.append(_workspace_row_from_parts(
            r['reservation_no'], r['material_code'], r['material_desc'], r['qty'], r['uom'],
            r['source_uy'], r['source_dy'], r['target_uy'], r['target_dy'],
            item_no=str(i), row_no=i))
    return rows


def _hydrate_rows_from_committed(reservation_no, history=None):
    history = history if history is not None else reservation_control_history(reservation_no)
    if not history.get('controlled'):
        return [], None, None
    cid = str((history.get('latest') or {}).get('KontrolID') or '').strip()
    if not cid:
        return [], None, None
    header, materials, _projects = _control_bundle_csvs(cid)
    if not header or not materials:
        return [], cid, header
    rows = []
    for i, m in enumerate(materials, start=1):
        qty = m.get('Miktar') or m.get('OnaylananMiktar') or 0
        rows.append(_workspace_row_from_parts(
            reservation_no,
            m.get('MalzemeKodu'), m.get('MalzemeTanimi'), qty, m.get('Birim'),
            header.get('KaynakUY') or m.get('KaynakUY'),
            header.get('KaynakDepo') or m.get('KaynakDepo'),
            header.get('HedefUY') or m.get('HedefUY'),
            header.get('HedefDepo') or m.get('HedefDepo'),
            item_no=str(m.get('RezervasyonKalemNo') or m.get('SiraNo') or i),
            row_no=i,
            status=str(header.get('RezervasyonDurumu') or ''),
            approval_status=str(header.get('RezervasyonOnayDurumu') or ''),
            delivered_qty=m.get('MB51FiiliMiktar') or 0,
        ))
    return rows, cid, header


def _mb51_row_transfer_scope(row):
    """Return (source_uy, source_dy, target_uy, target_dy) for one MB51 transfer row.

    Prefers explicit source_plant/source_dy + target_*; falls back to stock plant/dy
    as sender when explicit source is missing. 311/312 may omit target plant (same UY).
    Receiving-only mirrors without a usable route return None (not invented).
    """
    move = str(row.get('movement') or '').strip().upper()
    if move not in mb51_reconciliation.MOVEMENTS:
        return None
    stock = (str(row.get('plant') or '').strip(), str(row.get('dy') or '').strip())
    explicit_src = (str(row.get('source_plant') or '').strip(), str(row.get('source_dy') or '').strip())
    receiver = (str(row.get('target_plant') or '').strip(), str(row.get('target_dy') or '').strip())
    if move in ('311', '312') and not receiver[0] and stock[0]:
        receiver = (stock[0], receiver[1])
    sender = explicit_src if all(explicit_src) else stock
    # Stock leg on the receiving depot with empty/incomplete target → not a sender scope.
    if all(stock) and receiver[1] and stock == (receiver[0] or stock[0], receiver[1]) and not all(explicit_src):
        return None
    if not all(sender) or not receiver[1]:
        return None
    tgt_uy = receiver[0] or (sender[0] if move in ('311', '312') else '')
    if not tgt_uy:
        return None
    if sender == (tgt_uy, receiver[1]):
        return None
    return sender[0], sender[1], tgt_uy, receiver[1]


def _mb51_abs_qty(row):
    try:
        return abs(float(row.get('qty') or 0))
    except (TypeError, ValueError):
        return 0.0


def _mb51_infer_reservation_scope(raw_rows, prefer_senders=None):
    """Infer one (src_uy, src_dy, tgt_uy, tgt_dy) for Talep Edilen/Eden cards.

    Handles STOCK_LEDGER exports (no target_* columns): two distinct plant/dy
    stock legs on the same reservation → prefer_senders (or dominant) = source,
    other = receiver. Also aggregates explicit target_* / source_* votes.
    """
    prefer_senders = {tuple(s) for s in (prefer_senders or []) if s and len(s) == 2 and s[0] and s[1]}
    complete = {}
    senders = {}
    receivers = {}
    stock_legs = {}
    stock_earliest = {}
    for r in raw_rows or []:
        move = str(r.get('movement') or '').strip().upper()
        if move not in mb51_reconciliation.MOVEMENTS:
            continue
        qty = _mb51_abs_qty(r)
        if qty <= 0:
            continue
        posted = str(r.get('posting_date') or r.get('date') or '').strip()
        scope = _mb51_row_transfer_scope(r)
        if scope:
            complete[scope] = complete.get(scope, 0) + qty
            senders[scope[:2]] = senders.get(scope[:2], 0) + qty
            receivers[scope[2:]] = receivers.get(scope[2:], 0) + qty
            continue
        stock = (str(r.get('plant') or '').strip(), str(r.get('dy') or '').strip())
        explicit_src = (str(r.get('source_plant') or '').strip(), str(r.get('source_dy') or '').strip())
        receiver = (str(r.get('target_plant') or '').strip(), str(r.get('target_dy') or '').strip())
        if move in ('311', '312') and not receiver[0] and stock[0]:
            receiver = (stock[0], receiver[1])
        if all(explicit_src):
            senders[explicit_src] = senders.get(explicit_src, 0) + qty
        if receiver[1]:
            key = (receiver[0] or '', receiver[1])
            receivers[key] = receivers.get(key, 0) + qty
        if all(stock):
            stock_legs[stock] = stock_legs.get(stock, 0) + qty
            if posted and (stock not in stock_earliest or posted < stock_earliest[stock]):
                stock_earliest[stock] = posted
    if complete:
        if prefer_senders:
            preferred = [(s, w) for s, w in complete.items() if s[:2] in prefer_senders]
            if preferred:
                return max(preferred, key=lambda kv: kv[1])[0]
        return max(complete.items(), key=lambda kv: kv[1])[0]
    if senders and receivers:
        src_pool = [(k, w) for k, w in senders.items() if k in prefer_senders] if prefer_senders else list(senders.items())
        if not src_pool:
            src_pool = list(senders.items())
        src = max(src_pool, key=lambda kv: kv[1])[0]
        recv_candidates = [(k, w) for k, w in receivers.items() if k[1] and k != src and (k[0], k[1]) != src]
        if not recv_candidates:
            recv_candidates = [(k, w) for k, w in receivers.items() if k[1]]
        if recv_candidates:
            tgt = max(recv_candidates, key=lambda kv: kv[1])[0]
            tgt_uy = tgt[0] or src[0]
            if tgt_uy and (src[0], src[1]) != (tgt_uy, tgt[1]):
                return src[0], src[1], tgt_uy, tgt[1]
    # STOCK_LEDGER: two+ stock depots. Keep known Talep Edilen (prefer_senders) as source.
    # Tie-break: earlier posting_date ≈ issuing leg (Talep Edilen).
    distinct = [(k, w) for k, w in stock_legs.items() if all(k)]
    if len(distinct) >= 2:
        def _stock_rank(item):
            depot, weight = item
            earliest = stock_earliest.get(depot) or '9999-99-99'
            return (-weight, earliest, depot[0], depot[1])
        ordered = sorted(distinct, key=_stock_rank)
        src = None
        if prefer_senders:
            ranked = sorted(
                ((k, stock_legs.get(k, 0)) for k in prefer_senders if k in stock_legs),
                key=lambda kv: _stock_rank(kv))
            if ranked:
                src = ranked[0][0]
        if src is None:
            src = ordered[0][0]
        for cand, _weight in ordered:
            if cand != src:
                return src[0], src[1], cand[0], cand[1]
    return None


def _mb51_complete_scope(source_uy, source_dy, target_uy, target_dy, reservation_scope):
    """Fill missing legs from reservation-level MB51 inference (never swaps a known source)."""
    source_uy = str(source_uy or '').strip()
    source_dy = str(source_dy or '').strip()
    target_uy = str(target_uy or '').strip()
    target_dy = str(target_dy or '').strip()
    if reservation_scope:
        rs_uy, rs_dy, rt_uy, rt_dy = reservation_scope
        if not (source_uy and source_dy):
            source_uy = source_uy or rs_uy
            source_dy = source_dy or rs_dy
        if not target_dy:
            # If reservation source matches our source, take its target; else if our
            # source matches reservation target, swap interpretation carefully.
            if (source_uy, source_dy) == (rs_uy, rs_dy) or not source_uy:
                target_uy = target_uy or rt_uy
                target_dy = rt_dy
            elif (source_uy, source_dy) == (rt_uy, rt_dy):
                # Material fallback latched onto receiving stock leg — repair.
                source_uy, source_dy = rs_uy, rs_dy
                target_uy, target_dy = rt_uy, rt_dy
            else:
                target_uy = target_uy or rt_uy
                target_dy = target_dy or rt_dy
        elif not target_uy:
            target_uy = rt_uy or rs_uy
    return source_uy, source_dy, target_uy, target_dy


def _enrich_workspace_rows_depot_desc(connection, rows):
    """Fill sourceDYDesc/recvUYDesc from TANIMLAR depots when ÜY+DY known."""
    if not rows:
        return rows
    cache = {}
    for row in rows:
        for uy_key, dy_key, desc_key in (
            ('sourceUY', 'sourceDY', 'sourceDYDesc'),
            ('recvUY', 'recvDY', 'recvUYDesc'),
        ):
            uy = str(row.get(uy_key) or '').strip()
            dy = str(row.get(dy_key) or '').strip()
            if not uy or not dy or row.get(desc_key):
                continue
            key = (uy, dy)
            if key not in cache:
                try:
                    drow = connection.execute(
                        'SELECT dy_desc FROM depots WHERE uy=? AND dy=? LIMIT 1', key).fetchone()
                    cache[key] = str((drow['dy_desc'] if drow else '') or '').strip()
                except Exception:
                    cache[key] = ''
            if cache[key]:
                row[desc_key] = cache[key]
    return rows


def _apply_committed_header_scope(rows, header, *, prefer_header=False):
    """Fill Talep Edilen/Eden legs from COMMITTED Kaynak/Hedef.

    prefer_header=True overwrites incomplete/partial MB51 guesses when header is complete.
    """
    if not header or not rows:
        return rows
    src_uy = str(header.get('KaynakUY') or '').strip()
    src_dy = str(header.get('KaynakDepo') or '').strip()
    tgt_uy = str(header.get('HedefUY') or '').strip()
    tgt_dy = str(header.get('HedefDepo') or '').strip()
    header_complete = bool(src_uy and src_dy and tgt_uy and tgt_dy)
    for row in rows:
        incomplete = not (row.get('sourceUY') and row.get('sourceDY') and row.get('recvUY') and row.get('recvDY'))
        use_header = (prefer_header and header_complete) or incomplete
        if not use_header:
            continue
        overwrite = prefer_header and header_complete
        if overwrite or not row.get('sourceUY'):
            if src_uy:
                row['sourceUY'] = src_uy
        if overwrite or not row.get('sourceDY'):
            if src_dy:
                row['sourceDY'] = src_dy
        if overwrite or not row.get('recvUY'):
            if tgt_uy:
                row['recvUY'] = tgt_uy
        if overwrite or not row.get('recvDY'):
            if tgt_dy:
                row['recvDY'] = tgt_dy
        if not row.get('sourceDYDesc') and header.get('KaynakDepoTanimi'):
            row['sourceDYDesc'] = str(header.get('KaynakDepoTanimi') or '').strip()
        if not row.get('recvUYDesc') and header.get('HedefDepoTanimi'):
            row['recvUYDesc'] = str(header.get('HedefDepoTanimi') or '').strip()
    return rows


def _hydrate_rows_from_mb51(connection, reservation_no):
    """Build workspace rows from MB51 when ZMM048 (and optionally COMMITTED) is gone.

    Qty baseline = net realized transfer qty per material (absolute when net>0).
    Scope prefers the most common source/target pair among transfer movements.
    Fills Talep Edilen (source) / Talep Eden (recv) for decision cards — including
    STOCK_LEDGER files that only expose plant/dy on both legs (no target_* columns).
    """
    raw = [dict(r) for r in connection.execute(
        'SELECT material_code,material_desc,uom,plant,dy,target_plant,target_dy,'
        'source_plant,source_dy,movement,qty,reservation,route_layout,'
        'posting_date,date '
        'FROM mb51 WHERE reservation=? AND TRIM(COALESCE(material_code,\'\'))<>\'\' '
        'ORDER BY posting_date DESC,id DESC', (reservation_no,)).fetchall()]
    if not raw:
        return []
    by_mat = {}
    for r in raw:
        mat = str(r.get('material_code') or '').strip()
        if not mat:
            continue
        bucket = by_mat.setdefault(mat, {
            'materialCode': mat,
            'materialDesc': str(r.get('material_desc') or '').strip(),
            'uom': str(r.get('uom') or '').strip(),
            'net': 0.0,
            'scopes': {},
        })
        move = str(r.get('movement') or '').strip().upper()
        try:
            qty = float(r.get('qty') or 0)
        except (TypeError, ValueError):
            qty = 0.0
        sign = mb51_reconciliation.MOVEMENTS.get(move)
        if sign is None:
            continue
        bucket['net'] += sign * abs(qty)
        scope = _mb51_row_transfer_scope(r)
        if scope:
            bucket['scopes'][scope] = bucket['scopes'].get(scope, 0) + abs(qty)
        if not bucket['uom'] and r.get('uom'):
            bucket['uom'] = str(r.get('uom') or '').strip()
        if not bucket['materialDesc'] and r.get('material_desc'):
            bucket['materialDesc'] = str(r.get('material_desc') or '').strip()
    # Pass 1: per-material legs (may leave Talep Eden empty on STOCK_LEDGER).
    draft = []
    for mat in sorted(by_mat):
        b = by_mat[mat]
        net = float(b['net'] or 0)
        qty = abs(net) if abs(net) > 1e-9 else 0.0
        if qty <= 0 and b['scopes']:
            qty = max(b['scopes'].values())
        if qty <= 0:
            continue
        if b['scopes']:
            scope = max(b['scopes'].items(), key=lambda kv: kv[1])[0]
            source_uy, source_dy, target_uy, target_dy = scope
        else:
            source_uy = source_dy = target_uy = target_dy = ''
            for sample in raw:
                if str(sample.get('material_code') or '').strip() != mat:
                    continue
                resolved = _mb51_row_transfer_scope(sample)
                if resolved:
                    source_uy, source_dy, target_uy, target_dy = resolved
                    break
            if not (source_uy and source_dy):
                mat_rows = [
                    r for r in raw
                    if str(r.get('material_code') or '').strip() == mat
                    and str(r.get('movement') or '').strip().upper() in mb51_reconciliation.MOVEMENTS]
                leg_qty = {}
                leg_earliest = {}
                for r in mat_rows:
                    stock = (str(r.get('plant') or '').strip(), str(r.get('dy') or '').strip())
                    if not all(stock):
                        continue
                    qn = _mb51_abs_qty(r)
                    leg_qty[stock] = leg_qty.get(stock, 0) + qn
                    posted = str(r.get('posting_date') or r.get('date') or '').strip() or '9999-99-99'
                    if stock not in leg_earliest or posted < leg_earliest[stock]:
                        leg_earliest[stock] = posted
                    if not target_dy:
                        target_uy = target_uy or str(r.get('target_plant') or '').strip()
                        target_dy = target_dy or str(r.get('target_dy') or '').strip()
                if leg_qty:
                    # Issuing leg ≈ earlier posting; do not latch onto receiving mirror.
                    source_uy, source_dy = min(
                        leg_qty.keys(),
                        key=lambda d: (-leg_qty[d], leg_earliest.get(d, '9999-99-99'), d[0], d[1]))
                else:
                    sample = next((r for r in mat_rows), {})
                    source_uy = str(sample.get('source_plant') or sample.get('plant') or '').strip()
                    source_dy = str(sample.get('source_dy') or sample.get('dy') or '').strip()
                    target_uy = str(sample.get('target_plant') or '').strip()
                    target_dy = str(sample.get('target_dy') or '').strip()
        draft.append({
            'materialCode': mat, 'materialDesc': b['materialDesc'], 'qty': qty, 'uom': b['uom'],
            'sourceUY': source_uy, 'sourceDY': source_dy, 'recvUY': target_uy, 'recvDY': target_dy,
        })
    prefer_senders = [
        (d['sourceUY'], d['sourceDY']) for d in draft if d.get('sourceUY') and d.get('sourceDY')]
    reservation_scope = _mb51_infer_reservation_scope(raw, prefer_senders=prefer_senders)
    rows = []
    for i, d in enumerate(draft, start=1):
        source_uy, source_dy, target_uy, target_dy = _mb51_complete_scope(
            d['sourceUY'], d['sourceDY'], d['recvUY'], d['recvDY'], reservation_scope)
        rows.append(_workspace_row_from_parts(
            reservation_no, d['materialCode'], d['materialDesc'], d['qty'], d['uom'],
            source_uy, source_dy, target_uy, target_dy,
            item_no=str(i), row_no=i, status='MB51_KAYNAK', delivered_qty=d['qty']))
    # Align empty receiving legs from reservation scope / majority (multi-source OK).
    if rows and reservation_scope:
        for row in rows:
            if not (row.get('recvUY') and row.get('recvDY')):
                row['recvUY'] = reservation_scope[2]
                row['recvDY'] = reservation_scope[3]
            if not (row.get('sourceUY') and row.get('sourceDY')):
                row['sourceUY'] = reservation_scope[0]
                row['sourceDY'] = reservation_scope[1]
    elif rows:
        recv_votes = {}
        src_votes = {}
        for row in rows:
            rk = (str(row.get('recvUY') or ''), str(row.get('recvDY') or ''))
            sk = (str(row.get('sourceUY') or ''), str(row.get('sourceDY') or ''))
            if rk[1]:
                recv_votes[rk] = recv_votes.get(rk, 0) + 1
            if sk[1]:
                src_votes[sk] = src_votes.get(sk, 0) + 1
        majority_recv = max(recv_votes.items(), key=lambda kv: kv[1])[0] if recv_votes else ('', '')
        majority_src = max(src_votes.items(), key=lambda kv: kv[1])[0] if src_votes else ('', '')
        for row in rows:
            if not (row.get('recvUY') and row.get('recvDY')) and majority_recv[1]:
                row['recvUY'], row['recvDY'] = majority_recv
            if not (row.get('sourceUY') and row.get('sourceDY')) and majority_src[1]:
                row['sourceUY'], row['sourceDY'] = majority_src
    return _enrich_workspace_rows_depot_desc(connection, rows)


def hydrate_final_record_reservation(reservation_no):
    """Open a reservation for kesin kayıt without requiring live ZMM048.

    Priority: ZMM048 → latest COMMITTED materials → MB51 net movements.
    Depot cards (Talep Edilen/Eden) come from those rows' source*/recv* fields,
    then TANIMLAR descriptions. Does not write SAP.
    """
    res = str(reservation_no or '').strip()
    if not res:
        raise ValueError('Rezervasyon numarası zorunludur.')
    history = reservation_control_history(res, force=False)
    notes = []
    with indexed_engine.connect(_active_index_db()) as c:
        zmm_rows = _hydrate_rows_from_zmm048(c, res)
        zmm_present = bool(zmm_rows)
        if zmm_rows:
            source = 'ZMM048'
            rows = _enrich_workspace_rows_depot_desc(c, zmm_rows)
            control_id = None
            header = None
        else:
            notes.append('ZMM048 içinde rezervasyon yok; COMMITTED/MB51 ile açılıyor.')
            rows, control_id, header = _hydrate_rows_from_committed(res, history)
            if rows:
                source = 'COMMITTED'
                notes.append(f'Önceki kontrol paketi kullanıldı: {control_id}.')
                rows = _apply_committed_header_scope(rows, header, prefer_header=True)
                rows = _enrich_workspace_rows_depot_desc(c, rows)
            else:
                rows = _hydrate_rows_from_mb51(c, res)
                source = 'MB51'
                control_id = None
                header = None
                if rows:
                    notes.append('Malzeme satırları MB51 fiili hareketlerinden üretildi; miktarları ve depo kartlarını kontrol edin.')
        if not rows:
            raise ValueError(
                'Rezervasyon ZMM048, COMMITTED veya MB51 içinde bulunamadı. '
                'Yerel indeks usable değilse Verileri Yenile / indeks hazırlığını bekleyin.')
        # MB51 path: COMMITTED header fills/overrides incomplete depot legs for the cards.
        if source == 'MB51' and history.get('controlled'):
            _, cid2, header2 = _hydrate_rows_from_committed(res, history)
            if header2:
                # Prior COMMITTED Kaynak/Hedef is authoritative for Talep Edilen/Eden cards.
                rows = _apply_committed_header_scope(rows, header2, prefer_header=True)
                rows = _enrich_workspace_rows_depot_desc(c, rows)
                control_id = control_id or cid2
                header = header or header2
                notes.append('Depo kartları COMMITTED Kaynak/Hedef ile tamamlandı.')
        missing_target = [r for r in rows if not (r.get('recvUY') and r.get('recvDY'))]
        missing_source = [r for r in rows if not (r.get('sourceUY') and r.get('sourceDY'))]
        if missing_target or missing_source:
            notes.append(
                'Talep Edilen/Eden depo alanları eksik; MB51 rota veya COMMITTED başlığını doğrulayın. '
                'Gerekirse manuel modda depoları seçin.')
    work_type = ''
    if header:
        work_type = str(header.get('IsTuru') or '')
    elif rows:
        try:
            with indexed_engine.connect(_active_index_db()) as c2:
                drow = c2.execute(
                    "SELECT work_type FROM depots WHERE uy=? AND dy=? LIMIT 1",
                    (rows[0].get('recvUY') or '', rows[0].get('recvDY') or '')).fetchone()
                if drow:
                    work_type = str(drow['work_type'] or '')
        except Exception:
            pass
    return {
        'reservationNo': res,
        'source': source,
        'zmm048Present': zmm_present,
        'controlId': control_id,
        'workType': work_type,
        'rows': rows,
        'history': history,
        'notes': notes,
        'sapWrite': False,
    }


def final_record_candidates(query='', limit=80):
    """List MB51-realized / COMMITTED candidates that may need kesin kayıt without ZMM048 Getir."""
    q = str(query or '').strip().casefold()
    try:
        limit = max(10, min(200, int(limit)))
    except Exception:
        limit = 80
    items = []
    seen = set()
    header_rows = record_header_rows(force=False)
    history_by_res = {}
    for h in header_rows:
        no = str(h.get('RezervasyonNo') or '').strip()
        if not no or str(h.get('KontrolTuru') or '').strip().upper() not in ('REZERVASYON', 'MANUEL'):
            continue
        history_by_res.setdefault(no, []).append(h)
    for no, lst in history_by_res.items():
        lst.sort(key=lambda r: (str(r.get('KontrolZamani') or ''), int(r.get('_mtime_ns') or 0), str(r.get('KontrolID') or '')), reverse=True)

    def _history_for(res):
        lst = history_by_res.get(res) or []
        if not lst:
            return {'reservationNo': res, 'count': 0, 'controlled': False, 'latest': None, 'items': []}
        latest = lst[0]
        return {
            'reservationNo': res, 'count': len(lst), 'controlled': True, 'latest': latest,
            'items': [{'KontrolID': str(x.get('KontrolID') or '')} for x in lst],
        }

    with indexed_engine.connect(_active_index_db()) as c:
        mb51_res = c.execute(
            "SELECT reservation, COUNT(*) events, COUNT(DISTINCT material_code) materials, "
            "MAX(posting_date) lastDate "
            "FROM mb51 WHERE TRIM(COALESCE(reservation,''))<>'' "
            "GROUP BY reservation ORDER BY MAX(posting_date) DESC, reservation DESC LIMIT 250"
        ).fetchall()
        for r in mb51_res:
            res = str(r['reservation'] or '').strip()
            if not res or res in seen:
                continue
            zmm_n = c.execute(
                'SELECT COUNT(*) n FROM zmm048 WHERE reservation_no=?', (res,)).fetchone()['n']
            history = _history_for(res)
            zmm_missing = int(zmm_n or 0) == 0
            if not zmm_missing and not history.get('controlled') and not q:
                continue
            latest = history.get('latest') or {}
            if q and q not in res.casefold() and q not in str(r['lastDate'] or '').casefold():
                company = str(latest.get('Firma') or '').casefold()
                depot = str(latest.get('HedefDepo') or '').casefold()
                if q not in company and q not in depot:
                    continue
            seen.add(res)
            need = 'ZMM048_YOK_MB51_VAR' if zmm_missing else 'ZMM048_VAR'
            if history.get('controlled'):
                need = 'REVIZYON_ADAYI' if zmm_missing else 'KAYITLI'
            items.append({
                'reservationNo': res,
                'zmm048Present': not zmm_missing,
                'mb51Events': int(r['events'] or 0),
                'materialCount': int(r['materials'] or 0),
                'lastMb51Date': str(r['lastDate'] or ''),
                'controlled': bool(history.get('controlled')),
                'controlCount': int(history.get('count') or 0),
                'latestControlId': str(latest.get('KontrolID') or ''),
                'company': str(latest.get('Firma') or ''),
                'targetDepot': str(latest.get('HedefDepo') or ''),
                'workType': str(latest.get('IsTuru') or ''),
                'generalResult': str(latest.get('GenelSonuc') or ''),
                'status': need,
                'preferredSource': 'COMMITTED' if history.get('controlled') else ('MB51' if zmm_missing else 'ZMM048'),
            })
            if len(items) >= limit:
                break
        if len(items) < limit:
            for res, lst in history_by_res.items():
                if res in seen:
                    continue
                h = lst[0]
                if q and q not in res.casefold() and q not in str(h.get('Firma') or '').casefold() and q not in str(h.get('HedefDepo') or '').casefold():
                    continue
                zmm_n = c.execute('SELECT COUNT(*) n FROM zmm048 WHERE reservation_no=?', (res,)).fetchone()['n']
                zmm_missing = int(zmm_n or 0) == 0
                if not zmm_missing and not q:
                    continue
                seen.add(res)
                items.append({
                    'reservationNo': res,
                    'zmm048Present': not zmm_missing,
                    'mb51Events': 0,
                    'materialCount': int(float(h.get('FarkliMalzemeSayisi') or 0) or 0),
                    'lastMb51Date': '',
                    'controlled': True,
                    'controlCount': len(lst),
                    'latestControlId': str(h.get('KontrolID') or ''),
                    'company': str(h.get('Firma') or ''),
                    'targetDepot': str(h.get('HedefDepo') or ''),
                    'workType': str(h.get('IsTuru') or ''),
                    'generalResult': str(h.get('GenelSonuc') or ''),
                    'status': 'ZMM048_YOK_COMMITTED' if zmm_missing else 'KAYITLI',
                    'preferredSource': 'COMMITTED' if zmm_missing else 'ZMM048',
                })
                if len(items) >= limit:
                    break
    return {'items': items, 'total': len(items), 'query': query}


def _first_setting_line(path: Path, default=''):
    try:
        if path.exists():
            for line in path.read_text(encoding='utf-8-sig').splitlines():
                line=line.strip()
                if line:return line
    except Exception:
        pass
    return default

def _resolve_setting_path(raw: str, default_path: Path | None = None):
    raw=(raw or '').strip()
    if not raw and default_path is not None:return default_path.resolve()
    expanded=os.path.expandvars(os.path.expanduser(raw))
    p=Path(expanded)
    if not p.is_absolute():p=APP_DIR/p
    return p.resolve()

def _write_text_atomic(path: Path, value: str):
    tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        tmp.write_text(value.rstrip()+"\n",encoding='utf-8')
        os.replace(tmp,path)
    finally:
        try:
            if tmp.exists():tmp.unlink()
        except Exception:pass

def settings_snapshot():
    cfg=load_config()
    data_text=_first_setting_line(DATA_ROOT_PATH,str(cfg.get('external_root') or DEFAULT_EXTERNAL_ROOT))
    record_resolved=load_record_root()
    record_text=str(record_resolved) if cfg.get('enforce_shared_record_root') else _first_setting_line(RECORD_ROOT_PATH,'kayitlar')
    data_resolved=_resolve_setting_path(data_text)
    record_error=''
    dirs=record_dir_paths(record_resolved)
    folders={k:str(v) for k,v in dirs.items()}
    if not record_resolved.is_dir():
        record_error='Merkezi 0-Database klasörüne erişilemiyor; kesin kayıt devre dışı.'
    return {
        'dataRoot':data_text,'dataResolved':str(data_resolved),'dataExists':data_resolved.exists() and data_resolved.is_dir(),
        'recordRoot':record_text,'recordResolved':str(record_resolved),'recordReady':not bool(record_error),'recordError':record_error,
        'folders':folders,'bundledRoot':str(BUNDLED_ROOT),
        'dataEnvOverride':bool(os.environ.get('TALEP_DATA_ROOT','').strip()),
        'recordEnvOverride':bool(os.environ.get('TALEP_RECORD_ROOT','').strip())
    }

def save_settings_payload(payload):
    if load_config().get('enforce_shared_record_root'):
        raise PermissionError('Dağıtım kaynak ve kayıt yolları merkezi yapılandırmadan yönetilir; kullanıcı tarafından değiştirilemez.')
    if not isinstance(payload,dict):raise ValueError('Ayar verisi geçersiz.')
    data_raw=str(payload.get('dataRoot') or '').strip()
    record_raw=str(payload.get('recordRoot') or '').strip() or 'kayitlar'
    if not data_raw:raise ValueError('Veri kaynak klasörü boş bırakılamaz.')
    if any(ch in data_raw for ch in '\r\n') or any(ch in record_raw for ch in '\r\n'):
        raise ValueError('Klasör yolu tek satır olmalıdır.')
    data_path=_resolve_setting_path(data_raw)
    if not data_path.exists() or not data_path.is_dir():
        raise ValueError('Veri kaynak klasörü bulunamadı veya klasör değil: '+str(data_path))
    record_path=_resolve_setting_path(record_raw,DEFAULT_RECORD_ROOT)
    if load_config().get('enforce_shared_record_root') and str(record_path).casefold()!=str(load_record_root()).casefold():
        raise ValueError('Merkezi kayıt klasörü bu dağıtımda sabittir: 0-Database')
    try:
        ensure_record_dirs(record_path)
        test_file=record_path/('.write-test-'+uuid.uuid4().hex+'.tmp')
        test_file.write_text('ok',encoding='utf-8');test_file.unlink()
    except Exception as exc:
        raise ValueError('CSV kayıt klasörüne yazılamıyor: '+str(exc))
    _write_text_atomic(DATA_ROOT_PATH,data_raw)
    _write_text_atomic(RECORD_ROOT_PATH,record_raw)
    invalidate_source_snapshot()
    return settings_snapshot()

def _settings_folder_path(kind: str) -> Path:
    kind=(kind or '').strip().lower()
    snap=settings_snapshot()
    if kind=='data': return Path(snap['dataResolved'])
    if kind=='record': return Path(snap['recordResolved'])
    folders=snap.get('folders') or {}
    if kind in ('header','materials','projects') and folders.get(kind): return Path(folders[kind])
    if kind=='bundled': return BUNDLED_ROOT
    raise ValueError('Geçersiz klasör türü.')


def _pick_folder_windows(initial: Path, title: str):
    if os.name!='nt':
        raise RuntimeError('Klasör seçim penceresi yalnız Windows yerel çalıştırmada kullanılabilir.')
    ps=shutil.which('powershell.exe') or shutil.which('powershell')
    if not ps: raise RuntimeError('Windows PowerShell bulunamadı.')
    env=os.environ.copy()
    env['TALEP_PICKER_INITIAL']=str(initial)
    env['TALEP_PICKER_TITLE']=title
    script="$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Windows.Forms; [Console]::OutputEncoding=[System.Text.Encoding]::UTF8; $owner=New-Object System.Windows.Forms.Form; $owner.TopMost=$true; $owner.ShowInTaskbar=$false; $owner.Opacity=0; $owner.Width=1; $owner.Height=1; $owner.StartPosition='CenterScreen'; $d=New-Object System.Windows.Forms.FolderBrowserDialog; $d.Description=$env:TALEP_PICKER_TITLE; $d.ShowNewFolderButton=$true; if(Test-Path -LiteralPath $env:TALEP_PICKER_INITIAL -PathType Container){$d.SelectedPath=$env:TALEP_PICKER_INITIAL}; $owner.Show(); $owner.Activate(); $r=$d.ShowDialog($owner); $owner.Close(); if($r -eq [System.Windows.Forms.DialogResult]::OK){Write-Output $d.SelectedPath}"
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
    result=subprocess.run([ps,'-NoProfile','-STA','-WindowStyle','Hidden','-Command',script],capture_output=True,text=True,encoding='utf-8',errors='replace',env=env,creationflags=flags,timeout=300)
    if result.returncode!=0:
        raise RuntimeError((result.stderr or result.stdout or 'Klasör seçim penceresi açılamadı.').strip())
    selected=(result.stdout or '').strip().lstrip('\ufeff')
    return Path(selected) if selected else None


def select_settings_folder(kind: str):
    kind=(kind or '').strip().lower()
    if kind not in ('data','record'): raise ValueError('Yalnız veri veya CSV kayıt klasörü değiştirilebilir.')
    if load_config().get('enforce_shared_record_root'):
        raise ValueError('Merkezi veri ve kayıt klasörü dağıtımda kilitlidir.')
    if kind=='data' and os.environ.get('TALEP_DATA_ROOT','').strip():
        raise ValueError('TALEP_DATA_ROOT ortam değişkeni aktif olduğu için klasör bu ekrandan değiştirilemez.')
    if kind=='record' and os.environ.get('TALEP_RECORD_ROOT','').strip():
        raise ValueError('TALEP_RECORD_ROOT ortam değişkeni aktif olduğu için klasör bu ekrandan değiştirilemez.')
    current=_settings_folder_path(kind)
    if not current.exists(): current=APP_DIR
    title='CSV veri kaynak klasörünü seçin' if kind=='data' else 'CSV kontrol kayıtlarının saklanacağı klasörü seçin'
    selected=_pick_folder_windows(current,title)
    if selected is None: return {'cancelled':True,**settings_snapshot()}
    selected=selected.resolve()
    if not selected.exists() or not selected.is_dir(): raise ValueError('Seçilen yol geçerli bir klasör değil: '+str(selected))
    if kind=='record':
        try:
            ensure_record_dirs(selected)
            test_file=selected/('.write-test-'+uuid.uuid4().hex+'.tmp')
            test_file.write_text('ok',encoding='utf-8');test_file.unlink()
        except Exception as exc: raise ValueError('CSV kayıt klasörüne yazılamıyor: '+str(exc))
        _write_text_atomic(RECORD_ROOT_PATH,str(selected))
    else:
        _write_text_atomic(DATA_ROOT_PATH,str(selected))
        invalidate_source_snapshot()
    return {'cancelled':False,**settings_snapshot()}


def open_settings_folder(kind: str):
    path=_settings_folder_path(kind)
    if not path.exists() or not path.is_dir(): raise ValueError('Klasör bulunamadı: '+str(path))
    if os.name=='nt':
        os.startfile(str(path))
    else:
        opener=shutil.which('xdg-open') or shutil.which('open')
        if not opener: raise RuntimeError('Bu işletim sisteminde klasör açma komutu bulunamadı.')
        subprocess.Popen([opener,str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return {'path':str(path)}


def _external_root_path(cfg=None) -> Path:
    cfg = cfg or load_config()
    external_raw = str(cfg.get('external_root') or '').strip()
    if not external_raw and DATA_ROOT_PATH.exists():
        try:
            external_raw = DATA_ROOT_PATH.read_text(encoding='utf-8-sig').splitlines()[0].strip()
        except OSError:
            external_raw = ''
    if not external_raw:
        external_raw = str(cfg.get('external_root') or DEFAULT_EXTERNAL_ROOT)
    return _resolve_setting_path(external_raw, BUNDLED_ROOT) if external_raw else BUNDLED_ROOT.resolve()


def _reference_root_path(cfg=None, external_root: Path | None = None) -> Path:
    cfg = cfg or load_config()
    configured = str(cfg.get('reference_root') or '').strip()
    if configured:
        return Path(configured)
    root = external_root if external_root is not None else _external_root_path(cfg)
    return root / REFERENCE_FOLDER_NAME


def _handbook_path(cfg=None, external_root: Path | None = None) -> Path:
    cfg = cfg or load_config()
    configured = str(cfg.get('reference_handbook_root') or '').strip()
    if configured:
        return Path(configured)
    return _reference_root_path(cfg, external_root) / HANDBOOK_FOLDER_NAME


def _open_local_path_or_url(target: str):
    text = str(target or '').strip()
    if not text:
        raise ValueError('Açılacak yol veya URL boş.')
    if os.name == 'nt':
        os.startfile(text)  # type: ignore[attr-defined]
        return
    if text.lower().startswith(('http://', 'https://')):
        if not webbrowser.open(text):
            raise RuntimeError('Tarayıcı açılamadı.')
        return
    opener = shutil.which('xdg-open') or shutil.which('open')
    if not opener:
        raise RuntimeError('Bu işletim sisteminde klasör/dosya açma komutu bulunamadı.')
    subprocess.Popen([opener, text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


HANDBOOK_HTTP_PREFIX = '/api/tech-refs/handbook/'


def resolve_handbook_asset(rel_path: str, cfg=None) -> Path:
    """Serve only files under the UNC handbook root (path-traversal safe)."""
    rel = urllib.parse.unquote(str(rel_path or '')).replace('\\', '/').lstrip('/')
    if not rel or rel.endswith('/') or '..' in Path(rel).parts:
        raise ValueError('Geçersiz el kitabı yolu.')
    handbook = _handbook_path(cfg).resolve()
    if not handbook.is_dir():
        raise FileNotFoundError('El kitabı klasörü bulunamadı: ' + str(handbook))
    candidate = (handbook / rel).resolve()
    try:
        candidate.relative_to(handbook)
    except ValueError as exc:
        raise PermissionError('El kitabı kökü dışı yol.') from exc
    if not candidate.is_file():
        raise FileNotFoundError('Dosya bulunamadı: ' + rel)
    return candidate


def tech_refs_status():
    """Yardım → Teknik Referanslar: link + UNC el kitabı durumu (ACTIVE kaynak değil)."""
    cfg = load_config()
    external = _external_root_path(cfg)
    ref_root = _reference_root_path(cfg, external)
    handbook = _handbook_path(cfg, external)
    index = handbook / 'index.html'
    baslat = handbook / 'BASLAT.bat'
    surum = ref_root / 'SURUM.txt'
    overlap = bool(set(APP_SOURCE_FOLDERS) & NON_SOURCE_APP_FOLDERS)
    return {
        'sartnameUrl': TEDAS_SARTNAME_URL,
        'sartnameEmbedUrl': TEDAS_SARTNAME_URL,
        'handbookEmbedUrl': HANDBOOK_HTTP_PREFIX + 'index.html',
        'viewerMode': 'in-app',
        'referenceRoot': str(ref_root),
        'handbookPath': str(handbook),
        'handbookIndex': str(index),
        'baslatPath': str(baslat),
        'surumPath': str(surum),
        'referenceRootExists': ref_root.is_dir(),
        'handbookAvailable': index.is_file(),
        'baslatAvailable': baslat.is_file(),
        'surumAvailable': surum.is_file(),
        'excludedFromSourceScan': True,
        'sourceScanSafe': not overlap and REFERENCE_FOLDER_NAME not in APP_SOURCE_FOLDERS,
        'note': (
            'El kitabı resmi TEDAŞ şartnamesinin yerine geçmez; değerleri sitedeki '
            'yürürlük notlarıyla doğrulayın. Klasör Aktif ZIP ve karar motoruna bağlı değildir.'
        ),
    }


def open_tech_ref(kind: str, *, external: bool = False):
    """kind: sartname | handbook | handbook-index | reference-root

    Şartname ve el kitabı HTML varsayılan olarak uygulama içi gömülü görüntüleyici
    için URL döner (harici tarayıcı açılmaz). Klasör hedefleri OS Explorer ile açılır.
    external=True yalnızca bilinçli harici açılış için (yedek).
    """
    kind = str(kind or '').strip().lower().replace('_', '-')
    status = tech_refs_status()
    if kind in ('sartname', 'url', 'web'):
        if external:
            _open_local_path_or_url(status['sartnameUrl'])
        return {
            'opened': 'sartname',
            'mode': 'external' if external else 'in-app',
            'embedUrl': status['sartnameEmbedUrl'],
            'path': status['sartnameUrl'],
            **status,
        }
    if kind in ('reference', 'reference-root', 'folder-root'):
        path = Path(status['referenceRoot'])
        if not path.is_dir():
            raise ValueError('Referans klasörü bulunamadı: ' + str(path))
        _open_local_path_or_url(str(path))
        return {'opened': 'reference-root', 'mode': 'folder', 'path': str(path), **status}
    if kind in ('handbook-index', 'index', 'html'):
        path = Path(status['handbookIndex'])
        if not path.is_file():
            raise ValueError(
                'El kitabı index.html bulunamadı. UNC yolunu kontrol edin: ' + status['handbookPath']
            )
        if external:
            _open_local_path_or_url(str(path))
        return {
            'opened': 'handbook-index',
            'mode': 'external' if external else 'in-app',
            'embedUrl': status['handbookEmbedUrl'],
            'path': str(path),
            **status,
        }
    if kind in ('handbook', 'el-kitabi', 'kitap', 'folder'):
        path = Path(status['handbookPath'])
        if path.is_dir():
            _open_local_path_or_url(str(path))
            return {'opened': 'handbook', 'mode': 'folder', 'path': str(path), **status}
        raise ValueError(
            'El kitabı klasörü bulunamadı. Ops: '
            + status['referenceRoot']
            + '\\'
            + HANDBOOK_FOLDER_NAME
        )
    raise ValueError('Bilinmeyen referans hedefi: ' + kind)


def _csv_cell(value):
    if value is None:return ''
    return str(value).replace('\r',' ').replace('\n',' ').strip()

def write_csv_atomic(path: Path, fields, rows):
    # Distinct short sibling temp reduces MAX_PATH exposure on Windows.
    # The target .csv is never visible before os.replace succeeds.
    tmp=path.with_name(path.name+f'.{uuid.uuid4().hex[:12]}.tmp')
    if os.name=='nt' and len(str(tmp))>=245:
        raise ValueError('CSV kayıt klasörü dosya yolu Windows için çok uzun. '
                         'Ayarlar > CSV Kayıt Klasörü bölümünden daha kısa '
                         'bir klasör veya kısa UNC paylaşım yolu seçin. '
                         'Mevcut kayıtlar değiştirilmedi.')
    try:
        with tmp.open('w',encoding='utf-8-sig',newline='') as fh:
            writer=csv.DictWriter(fh,fieldnames=fields,delimiter=';',quoting=csv.QUOTE_MINIMAL,extrasaction='ignore',lineterminator='\n');writer.writeheader()
            for raw in rows:writer.writerow({field:_csv_cell((raw or {}).get(field,'')) for field in fields})
            fh.flush();os.fsync(fh.fileno())
        os.replace(tmp,path)
    finally:
        try:
            if tmp.exists():tmp.unlink()
        except Exception:pass

def save_control_payload(payload,allow_repeat=False,expected_previous_control_id=None):
    if not isinstance(payload,dict):raise ValueError('Kayıt verisi geçersiz.')
    header=payload.get('header');materials=payload.get('materials');projects=payload.get('projects') or []
    if not isinstance(header,dict):raise ValueError('Kontrol başlık verisi bulunamadı.')
    if not isinstance(materials,list) or not materials:raise ValueError('Kaydedilecek malzeme detayı bulunamadı.')
    if not isinstance(projects,list):raise ValueError('Proje dağılım verisi geçersiz.')
    # Revalidate inside the unlocked implementation as defense in depth.
    reservation_no=validate_final_reservation_number(payload)
    control_type=_csv_cell(header.get('KontrolTuru')).upper();history={'count':0,'latest':None,'items':[]}
    if reservation_no:
        history=reservation_control_history(reservation_no,force=True)
        if history.get('controlled'):
            if not allow_repeat:raise DuplicateReservationError(reservation_no,history)
            actual_previous=str((history.get('latest') or {}).get('KontrolID') or '')
            if not actual_previous or str(expected_previous_control_id or '')!=actual_previous:
                raise DuplicateReservationError(reservation_no,history)
        elif expected_previous_control_id:
            raise ValueError('Önceki kontrol kaydı artık doğrulanamıyor. Geçmişi yenileyip tekrar deneyin.')
    balances=commitment_context(header.get('HedefUY'),header.get('HedefDepo'))
    if not balances.get('verified'):raise ValueError('Güncel ortak onay bakiyesi doğrulanamadı; kayıt oluşturulmadı.')
    if not str(header.get('BalanceDigest') or '') or header.get('BalanceDigest')!=balances.get('balanceDigest'):
        raise ValueError('Ortak onay bakiyesi kontrol ekranından sonra değişmiş; kontrolü yeniden çalıştırın.')
    needs_coverage=any(item.get('pendingQty') is None or float(item.get('pendingQty') or 0)>0
                       or (item.get('reservationNo')==reservation_no and float(item.get('actualQty') or 0)>0)
                       for item in balances.get('items',[]))
    if needs_coverage and not (balances.get('coverage') or {}).get('verified'):
        raise ValueError('Bekleyen onayın keşif/ZMM098 snapshot kapsamı doğrulanmadan yeni kesin kayıt oluşturulamaz.')
    capacity_request=capacity_request_from_control(payload)
    if capacity_request:
        checked_capacity=capacity_context(capacity_request)
        if header.get('CapacityRequestDigest')!=checked_capacity.get('requestDigest') or header.get('SourceCoverageDigest')!=checked_capacity.get('coverageDigest'):
            raise ValueError('Kaydedilen talep veya kaynak kapsamı son hesapla eşleşmiyor; kontrolü yeniden çalıştırın.')
        if not checked_capacity.get('eligible'):
            override_requested=str(header.get('KullaniciOverride') or '').strip().upper()=='EVET'
            if not (override_requested and central_security.role_allowed(load_config(),'capacity_override')):
                raise PermissionError('Güncel keşif/teminat kapasitesi yetersiz; yetkili kapasite istisnası doğrulanamadı.')
    now=time.localtime();timestamp=time.strftime('%Y-%m-%d %H:%M:%S',now);stamp=time.strftime('%Y%m%d-%H%M%S',now);control_id=f'KD-{stamp}-{uuid.uuid4().hex[:6].upper()}'
    root=load_record_root();dirs=ensure_record_dirs(root)
    common={'KontrolID':control_id,'KontrolZamani':timestamp,'KontrolTuru':_csv_cell(header.get('KontrolTuru')),'RezervasyonNo':_csv_cell(header.get('RezervasyonNo')),'KaynakUY':_csv_cell(header.get('KaynakUY')),'KaynakDepo':_csv_cell(header.get('KaynakDepo')),'HedefUY':_csv_cell(header.get('HedefUY')),'HedefDepo':_csv_cell(header.get('HedefDepo')),'IsTuru':_csv_cell(header.get('IsTuru')),'Firma':_csv_cell(header.get('Firma')),'Sozlesme':_csv_cell(header.get('Sozlesme'))}
    previous_id=str((history.get('latest') or {}).get('KontrolID') or '')
    revision_no=(int(history.get('count') or 0)+1) if reservation_no else 1
    _,source_map,_=source_snapshot_cached(force=False)
    source_versions=DATA_ARCH_V2.observe_sources(source_map or {})
    engine_state=_engine_snapshot(source_map or {})
    rules=DATA_ARCH_V2.ruleset_info()
    trace={
        'RuleSetVersion':rules.get('version',''),'RuleSetHash':rules.get('hash',''),
        'DataSourceDigest':engine_state.get('sourceDigest',''),'IndexBuildID':engine_state.get('buildId',''),
        'IndexSourceDigest':engine_state.get('indexSourceDigest',''),'IndexStatus':engine_state.get('status',''),
        'ZMM048SnapshotID':(source_versions.get('ZMM048') or {}).get('versionId',''),
        'MB51SnapshotID':(source_versions.get('MB51') or {}).get('versionId',''),
        'MB52SnapshotID':(source_versions.get('MB52') or {}).get('versionId',''),
        'ZMM098SnapshotID':(source_versions.get('ZMM098') or {}).get('versionId',''),
        'KESIFLERSnapshotID':(source_versions.get('KESIFLER') or {}).get('versionId',''),
        'TANIMLARSnapshotID':(source_versions.get('TANIMLAR') or {}).get('versionId','')
    }
    session=user_context(audit=True);resp=session.get('responsibility') or {}
    trace.update({'WindowsKullanici':session.get('login',''),'BilgisayarAdi':session.get('computerName',''),'OturumBaslangici':session.get('sessionStartedAt',''),'KullaniciRolu':resp.get('role',''),'BirincilSorumluIller':', '.join(resp.get('primaryProvinces') or []),'YedekSorumluIller':', '.join(resp.get('backupProvinces') or [])})
    # TESIS: existing SAP movements and earlier approvals are a pre-save safety gate.
    # Revisions remain possible, but they never create a second local commitment.
    mb51_safety=[]
    mb51_groups=mb51_reconciliation.group_control_rows(materials)
    mb51_results={}
    for group in mb51_groups:
        scope=mb51_reconciliation.header_scope(header,group['uom'])
        rec=_mb51_reconcile(reservation_no,group['materialCode'],group['approvedQty'],scope)
        mb51_results[group['materialCode']]=rec
        if not rec.get('verified'):
            raise ValueError('MB51 mutabakatı doğrulanamadı: '+group['materialCode']+' / '+str(rec.get('error') or ''))
    if reservation_no and str(header.get('IsTuru') or '').strip().upper() in ('TESIS','TESİS','T'):
        for row in materials:
            mat=str((row or {}).get('MalzemeKodu') or '').strip()
            approved=_dashboard_num((row or {}).get('OnaylananMiktar'))
            if not mat or approved<=0:continue
            rec=mb51_results[mat]
            if rec.get('status')=='KONTROL_EDILEMEDI':
                raise ValueError('MB51 kontrol verisi okunamadı; TESİS kesin kayıt güvenle doğrulanamıyor: '+str(rec.get('error') or ''))
            if rec.get('found'):
                mb51_safety.append({'materialCode':mat,'actualQty':rec.get('actualQty'),'events':rec.get('events'),'status':rec.get('status')})
                row['TaahhutDurumu']='MB51_'+str(rec.get('state') or 'UNVERIFIED')
            elif history.get('controlled'):
                # Existing revision: do not allocate the same capacity again.
                row['TaahhutDurumu']='REVIZYON_ETKIN_ONAY_BAKIYESI_GEREKLI'
        if mb51_safety:
            header['MB51OnKontrolUyarisi']=' | '.join(f"{x['materialCode']}:{x['actualQty']}:{x['status']}" for x in mb51_safety)
            header['MB51OnKontrolOnayi']='MB51_OTOMATIK_DOGRULANDI'
        if history.get('controlled'):
            header['KayitIslemi']='YENIDEN_DEGERLENDIRME_TAAHHUT_TEKRAR_DUSULMEZ'
    mb51_notes=[]
    for row in materials:
        decision=str((row or {}).get('KalemKarari') or '').upper();approved=_dashboard_num((row or {}).get('OnaylananMiktar'));rec=mb51_results[str((row or {}).get('MalzemeKodu') or '').strip()]
        row['MB51OnayGrupMiktari']=rec.get('approvedQty');row['MB51BekleyenMiktar']=rec.get('pendingQty');row['MB51FazlaMiktar']=rec.get('excessQty');row['MB51FiiliMiktar']=rec.get('actualQty');row['MB51MutabakatDurumu']=rec.get('status','');row['MB51SonHareketTarihi']=rec.get('lastDate','')
        if decision=='ONAYLA': mb51_notes.append(f"{row.get('MalzemeKodu')}:{rec.get('status')}")
    trace['MB51MutabakatOzeti']=' | '.join(mb51_notes)
    header_row={**header,**trace,'KontrolID':control_id,'KontrolZamani':timestamp,'RezervasyonKontrolSira':str(revision_no) if reservation_no else '','TekrarKontrol':'EVET' if reservation_no and revision_no>1 else 'HAYIR','OncekiKontrolID':previous_id};material_rows=[{**common,**(row or {})} for row in materials];project_rows=[{**common,**(row or {})} for row in projects]
    # FIX28: the final control is ONE immutable bundle, not three loose CSVs.
    targets=[('header',HEADER_FIELDS,[header_row]),('materials',MATERIAL_FIELDS,material_rows)]
    if project_rows:targets.append(('projects',PROJECT_FIELDS,project_rows))
    written=publish_control_bundle(root,control_id,targets,session.get('login','USER'))
    _RECORD_HEADERS_CACHE['signature']=None
    try:
        decisions=[{'itemNo':_csv_cell(r.get('RezervasyonKalemNo')),'materialCode':_csv_cell(r.get('MalzemeKodu')),'quantity':_csv_cell(r.get('Miktar')),'decision':_csv_cell(r.get('KalemKarari')),'reason':_csv_cell(r.get('KararGerekcesi')),'note':_csv_cell(r.get('KararAciklamasi')),'commitment':_csv_cell(r.get('TaahhutDurumu'))} for r in materials]
        DATA_ARCH_V2.audit('CONTROL','ITEM_LEVEL_DECISION_SAVED',session.get('login','USER'),'CONTROL',control_id,{'reservationNo':reservation_no,'generalResult':_csv_cell(header.get('GenelSonuc')),'approved':sum(1 for x in decisions if x.get('decision')=='ONAYLA'),'rejected':sum(1 for x in decisions if x.get('decision')=='ONAYLAMA'),'held':sum(1 for x in decisions if x.get('decision')=='BEKLET'),'items':decisions})
        if mb51_safety:
            DATA_ARCH_V2.audit('CONTROL','MB51_PRE_SAVE_WARNING_ACK',session.get('login','USER'),'CONTROL',control_id,{'reservationNo':reservation_no,'items':mb51_safety,'confirmedByUser':True})
        if _csv_cell(header.get('KullaniciOverride')).upper()=='EVET':
            DATA_ARCH_V2.audit('CONTROL','USER_APPROVAL_OVERRIDE',session.get('login','USER'),'CONTROL',control_id,{'reservationNo':reservation_no,'reasons':_csv_cell(header.get('OverrideNedenleri')),'detail':_csv_cell(header.get('OverrideDetayi')),'confirmedAt':_csv_cell(header.get('OverrideOnayZamani')),'guaranteeResult':_csv_cell(header.get('TeminatSonucu')),'discoveryResult':_csv_cell(header.get('KesifSonucu'))})
    except Exception:
        pass
    return {'controlId':control_id,'timestamp':timestamp,'recordRoot':str(root),'files':[str(p) for p in written],'projectFileCreated':bool(project_rows),'revisionNo':revision_no if reservation_no else None,'repeatControl':bool(reservation_no and revision_no>1),'previousControlId':previous_id,'mb51Reconciliation':[{'materialCode':code,**rec} for code,rec in mb51_results.items()]}




# FIX26: central record writer lock. Atomic file creation serializes saves sharing
# a record root. If a stale lock exists, fail closed instead of risking duplicates.
_SAVE_LOCK_NAME='.fix26_control_write.lock'
_save_control_payload_unlocked=save_control_payload
def save_control_payload(payload,allow_repeat=False,expected_previous_control_id=None):
    if not central_security.final_record_allowed_here(load_config()):
        raise PermissionError('Bu Windows oturumu kesin kayıt için yetkili değil.')
    # Reject malformed final controls before creating any directory/lock/file.
    validate_final_reservation_number(payload)
    root=load_record_root()
    if not root.is_dir():
        raise PermissionError('Ortak kayıt klasörüne erişilemedi.')
    lock_path=root/_SAVE_LOCK_NAME
    descriptor=None
    for attempt in range(60):
        try:
            descriptor=os.open(str(lock_path),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            os.write(descriptor,(f'{socket.gethostname()}:{os.getpid()}:{datetime.now().astimezone().isoformat()}').encode('utf-8'))
            break
        except FileExistsError:
            if attempt==59:raise ValueError('Merkezi kayıt kilidi kullanımda; eşzamanlı/mükerrer kayıt önlemek için kayıt durduruldu. Kilit dosyasını doğrulamadan silmeyin.')
            time.sleep(.2)
    try:
        return _save_control_payload_unlocked(payload,allow_repeat=allow_repeat,expected_previous_control_id=expected_previous_control_id)
    finally:
        if descriptor is not None:
            os.close(descriptor)
            try:lock_path.unlink()
            except OSError:pass


def _coverage_fingerprints(sources):
    signature=indexed_engine.current_signature(sources)
    return {
        name:capacity_projection.digest([file for file in signature['files'] if file['source']==name])
        if sources.get(name) else ''
        for name in SOURCE_NAMES
    }


def commitment_context(target_uy,target_dy):
    target=(str(target_uy or '').strip(),str(target_dy or '').strip())
    if not all(target):raise ValueError('Hedef üretim yeri ve depo zorunludur.')
    root=load_record_root()
    if not root.is_dir():raise ValueError('Ortak kayıt alanına erişilemiyor; boş bakiye varsayılmadı.')
    # Validate authoritative bundles before the disposable read cache. A corrupt
    # newest bundle must not silently make an older revision effective again.
    committed_ids=set()
    for committed in (_control_bundle_root(root)/'COMMITTED',root/'KONTROL_PAKETLERI'/'COMMITTED'):
        if not committed.is_dir():continue
        for bundle in committed.iterdir():
            if not bundle.is_dir():continue
            if not _bundle_verify(bundle):raise ValueError('Ortak kayıt paketi doğrulanamadı: '+bundle.name)
            committed_ids.add(bundle.name)
    legacy_present=any(folder.is_dir() and any(folder.glob('*.csv')) for folder in (root/'KONTROL_BASLIK',root/'KONTROL_MALZEME',root/'KONTROL_PROJE'))
    if legacy_present:
        raise ValueError('Eski ortak CSV kayıtlarının bütünlüğü/birleştirilmesi doğrulanmadan onay bakiyesi hesaplanamaz.')
    headers=record_header_rows(force=True)
    if committed_ids!={str(h.get('KontrolID') or '') for h in headers}:
        raise ValueError('Ortak kayıt envanteri ve okunabilen başlıklar uyuşmuyor.')
    # Build entire revision chains before depot filtering, so a route change in
    # a revision cannot hide a previous outstanding approval.
    active=commitment_balances.effective_headers(headers)
    selected=[h for h in active if (str(h.get('HedefUY') or '').strip(),str(h.get('HedefDepo') or '').strip())==target]
    selected_reservations={h['RezervasyonNo'] for h in selected}
    chains=[h for h in headers if h.get('RezervasyonNo') in selected_reservations]
    result=commitment_balances.build_balances(chains,
        lambda cid:_control_index_rows('materials',control_ids=(cid,),force=True),
        lambda cid:_control_index_rows('projects',control_ids=(cid,),force=True),_mb51_reconcile)
    _,sources,_=source_snapshot_cached(force=False)
    fingerprints=_coverage_fingerprints(sources)
    coverage_path=central_security.PANEL_APPROVAL_POLICY.with_name('KAYNAK_KAPSAMI.json')
    coverage=capacity_projection.read_coverage(coverage_path,fingerprints,result.get('balanceDigest'),target)
    result.update(targetUY=target[0],targetDY=target[1],
        mb51Fingerprint=fingerprints['MB51'],discoveryFingerprint=fingerprints['KESIFLER'],
        guaranteeFingerprint=fingerprints['ZMM098'],coverage=coverage)
    return result

def capacity_request_from_control(payload):
    h=payload.get('header') or {};materials=[];allocations={}
    for row in payload.get('materials') or []:
        if str(row.get('KalemKarari') or '').strip().upper()!='ONAYLA':continue
        qty=commitment_balances.number(row.get('OnaylananMiktar'))
        if qty<=0:continue
        code=str(row.get('MalzemeKodu') or '').strip()
        materials.append({'materialCode':code,'qty':float(qty),'uom':str(row.get('Birim') or '').strip()})
        allocations.setdefault(code,[])
    if not materials:return None
    for row in payload.get('projects') or []:
        code=str(row.get('MalzemeKodu') or '').strip()
        if code in allocations and commitment_balances.number(row.get('DagitilanMiktar'))>0:
            allocations[code].append({'projectId':str(row.get('ProjeKodu') or '').strip(),
                                      'qty':float(commitment_balances.number(row['DagitilanMiktar']))})
    return {'reservationNo':str(h.get('RezervasyonNo') or '').strip(),
        'sourceUY':str(h.get('KaynakUY') or '').strip(),'sourceDY':str(h.get('KaynakDepo') or '').strip(),
        'targetUY':str(h.get('HedefUY') or '').strip(),'targetDY':str(h.get('HedefDepo') or '').strip(),
        'materials':materials,'allocations':allocations}


def _verify_open_reservation_guarantee(info, target):
    column = _norm_header('Rez.Yapılabilir Tutar (Açık Rez.Dahil)')
    found = 0
    for file in (info or {}).get('files', []):
        with _open_public_csv(file) as stream:
            reader = csv.reader(stream, delimiter=file.get('delimiter') or ';')
            header = next(itertools.islice(reader,max(0,int(file.get('headerRow') or 0)),None),[])
            columns = [i for i,h in enumerate(header) if _norm_header(h)==column]
            uy,dy = (_column_index(header,key) for key in ('plant','storage'))
            for row in reader:
                if uy<0 or dy<0 or max(uy,dy)>=len(row) or (row[uy].strip(),row[dy].strip())!=target:
                    continue
                found += 1
                if len(columns)!=1 or columns[0]>=len(row) or not re.fullmatch(
                        r'[+-]?(?:\d+(?:[.,]\d+)?|\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?)',
                        row[columns[0]].strip().replace(' ','').replace('\u00a0','')):
                    raise ValueError('Hedef depo için ZMM098 Açık Rezervasyonlar Dahil kullanılabilir tutarı eksik veya geçersiz.')
    if found!=1:
        raise ValueError('Hedef depo için ZMM098 Açık Rezervasyonlar Dahil tutarı tekil olarak doğrulanamadı.')


def capacity_context(request):
    if not isinstance(request,dict):raise ValueError('Kapasite kontrol isteği geçersiz.')
    if not str(request.get('reservationNo') or '').strip():raise ValueError('Teminat kontrolü için SAP rezervasyon numarası zorunludur.')
    cfg,sources,_=source_snapshot_cached(force=True)
    access=source_access_state(cfg,sources,_engine_snapshot(sources))
    if not access['current']:raise ValueError('Salt okunur veri: '+access['reason'])
    if not _engine_ready_now():raise ValueError('Güncel kaynak indeksi hazır değil; kapasite kontrolü ertelendi.')
    database=_active_index_db()
    ledger=commitment_context(request.get('targetUY'),request.get('targetDY'))
    fingerprints=_coverage_fingerprints(sources)
    coverage=ledger.get('coverage') or {}
    # A coverage assertion from the browser is never accepted here.
    capacity_projection.require_coverage(coverage,fingerprints,ledger.get('balanceDigest'),
        (str(request.get('targetUY') or '').strip(),str(request.get('targetDY') or '').strip()))
    with indexed_engine.connect(database) as c:
        facts=capacity_source_facts.read_facts(c,request,load_exemptions(),fingerprints)
        if any(not item.get('guaranteeExempt') for item in facts['materials'].values()):
            target=tuple(str(request.get(key) or '').strip() for key in ('targetUY','targetDY'))
            _verify_open_reservation_guarantee(sources.get('ZMM098'),target)
        result=capacity_projection.evaluate(request,ledger,facts,coverage,
            lambda res,mat,approved,scope:mb51_reconciliation.reconcile_connection(c,res,mat,approved,scope))
    _,current_sources,_=source_snapshot_cached(force=False)
    if database!=_active_index_db() or fingerprints!=_coverage_fingerprints(current_sources):
        raise ValueError('Kapasite hesabı sırasında kaynak snapshotı değişti. Kontrolü yeniden çalıştırın.')
    return result


def _read_csv_dict(path):
    raw=Path(path).read_bytes();text=None
    for enc in ('utf-8-sig','utf-8','cp1254','cp1252','latin-1'):
        try:text=raw.decode(enc);break
        except UnicodeDecodeError:continue
    text=text or raw.decode('utf-8',errors='replace')
    delim=';' if text.count(';')>=text.count(',') else ','
    return list(csv.DictReader(text.splitlines(),delimiter=delim))

def _dashboard_num(value):
    text=str(value or '').strip().replace(' ','')
    if not text:return 0.0
    # Kayıt CSV'leri Türkçe ondalık virgül kullanır. Binlik ayırıcı beklenmez.
    if ',' in text and '.' in text:
        if text.rfind(',')>text.rfind('.'):
            text=text.replace('.','').replace(',','.')
        else:
            text=text.replace(',','')
    else:
        text=text.replace(',','.')
    try:return float(text)
    except Exception:return 0.0

def _dashboard_time(value):
    text=str(value or '').strip()
    for fmt in ('%Y-%m-%d %H:%M:%S','%Y-%m-%dT%H:%M:%S','%d.%m.%Y %H:%M:%S','%d.%m.%Y'):
        try:return datetime.strptime(text,fmt)
        except Exception:pass
    return None

def _read_semicolon_csv(path: Path):
    with path.open('r',encoding='utf-8-sig',newline='') as fh:
        return list(csv.DictReader(fh,delimiter=';'))

def _dashboard_depot_key(row):
    return f"{str(row.get('HedefUY') or '').strip()}|{str(row.get('HedefDepo') or '').strip()}"

def _dashboard_depot_label(row):
    code=' / '.join(x for x in [str(row.get('HedefUY') or '').strip(),str(row.get('HedefDepo') or '').strip()] if x)
    desc=str(row.get('HedefDepoTanimi') or '').strip()
    return (code+(' — '+desc if desc else '')).strip(' —') or 'Tanımsız Depo'

def dashboard_snapshot(days=30, company='', depot='', work_type=''):
    try: days=int(days)
    except Exception: days=30
    if days not in (0,7,30,90,365):days=30
    company=str(company or '').strip();depot=str(depot or '').strip();work_type=str(work_type or '').strip()
    root=load_record_root();warnings=[]
    # FIX28N: reads only the local SQLite index for unchanged CSV bundles.
    # Source stat/manifest refresh and periodic checksum verification are in
    # control_read_index; the CSV fallback remains read-only and validated.
    headers=_control_index_rows('header',root=root)
    now=datetime.now();cutoff=(now-timedelta(days=days-1)).replace(hour=0,minute=0,second=0,microsecond=0) if days else None
    period=[]
    for row in headers:
        dt=_dashboard_time(row.get('KontrolZamani'))
        if cutoff and (not dt or dt<cutoff):continue
        period.append((row,dt))

    # Dönem bazındaki tüm filtre seçenekleri, seçili filtrelerden bağımsız korunur.
    companies=sorted({str(r.get('Firma') or '').strip() for r,_ in period if str(r.get('Firma') or '').strip()},key=str.casefold)
    work_types_all=sorted({str(r.get('IsTuru') or '').strip() for r,_ in period if str(r.get('IsTuru') or '').strip()},key=str.casefold)
    depot_map={}
    for r,_ in period:
        key=_dashboard_depot_key(r)
        if key=='|':continue
        firm=str(r.get('Firma') or '').strip();wt=str(r.get('IsTuru') or '').strip();sig=(firm,key)
        item=depot_map.get(sig)
        if not item:
            item={'key':key,'label':_dashboard_depot_label(r),'company':firm,'uy':str(r.get('HedefUY') or '').strip(),'depot':str(r.get('HedefDepo') or '').strip(),'desc':str(r.get('HedefDepoTanimi') or '').strip(),'workType':wt,'workTypes':[],'contract':str(r.get('Sozlesme') or '').strip()}
            depot_map[sig]=item
        if wt and wt not in item['workTypes']:item['workTypes'].append(wt)
        if not item['workType'] and wt:item['workType']=wt
        if not item['contract'] and str(r.get('Sozlesme') or '').strip():item['contract']=str(r.get('Sozlesme') or '').strip()
    depot_options=list(depot_map.values())
    for item in depot_options:item['workTypes'].sort(key=str.casefold)
    depot_options.sort(key=lambda x:(x['company'].casefold(),x['label'].casefold()))

    parsed=[]
    for row,dt in period:
        if company and str(row.get('Firma') or '').strip()!=company:continue
        if depot and _dashboard_depot_key(row)!=depot:continue
        if work_type and str(row.get('IsTuru') or '').strip()!=work_type:continue
        parsed.append((row,dt))
    ids={str(r.get('KontrolID') or '') for r,_ in parsed if r.get('KontrolID')}
    header_by_id={str(r.get('KontrolID') or ''):(r,dt) for r,dt in parsed if r.get('KontrolID')}
    controls=len(parsed)
    completed_results={'KARAR VERILEBILIR','KISMI ONAY','ONAY YOK'}
    okay=sum(1 for r,_ in parsed if str(r.get('GenelSonuc') or '').upper().strip() in completed_results)
    review=sum(1 for r,_ in parsed if str(r.get('GenelSonuc') or '').upper().strip() not in completed_results)
    today=now.date();today_count=sum(1 for _,dt in parsed if dt and dt.date()==today)
    demand=sum(_dashboard_num(r.get('TalepTeminatDegeri')) for r,_ in parsed)
    usages=[_dashboard_num(r.get('TeminatKullanimOraniYuzde')) for r,_ in parsed if str(r.get('TeminatKullanimOraniYuzde') or '').strip()]
    avg_usage=(sum(usages)/len(usages)) if usages else 0.0
    firms={str(r.get('Firma') or '').strip() for r,_ in parsed if str(r.get('Firma') or '').strip()}
    modes=Counter((str(r.get('KontrolTuru') or 'BELIRSIZ').strip() or 'BELIRSIZ') for r,_ in parsed)
    work_types=Counter((str(r.get('IsTuru') or 'BELIRSIZ').strip() or 'BELIRSIZ') for r,_ in parsed)
    firm_counts=Counter((str(r.get('Firma') or 'Tanımsız Firma').strip() or 'Tanımsız Firma') for r,_ in parsed)
    depot_counts=Counter(_dashboard_depot_label(r) for r,_ in parsed)
    daily=Counter(dt.strftime('%Y-%m-%d') for _,dt in parsed if dt)
    if days:
        daily_series=[]
        for i in range(days):
            d=(cutoff+timedelta(days=i)).date()
            if d>today:break
            key=d.isoformat();daily_series.append({'date':key,'count':daily.get(key,0)})
    else:daily_series=[{'date':k,'count':daily[k]} for k in sorted(daily)]

    mat_agg={};contractor_mat_agg={};material_row_count=0
    if ids:
        for r in _control_index_rows('materials', control_ids=ids, root=root):
            material_row_count+=1;cid=str(r.get('KontrolID') or '').strip();h,hdt=header_by_id.get(cid,({},None))
            line_decision=str(r.get('KalemKarari') or '').strip().upper()
            if line_decision and line_decision!='ONAYLA':continue
            code=str(r.get('MalzemeKodu') or '').strip() or 'Tanımsız';desc=str(r.get('MalzemeTanimi') or '').strip();unit=str(r.get('Birim') or '').strip();amount=_dashboard_num(r.get('TalepTutari'));qty=_dashboard_num(r.get('OnaylananMiktar') or r.get('Miktar'))
            key=(code,desc,unit);a=mat_agg.setdefault(key,{'code':code,'desc':desc,'unit':unit,'amount':0.0,'qty':0.0,'controls':set()});a['amount']+=amount;a['qty']+=qty
            if cid:a['controls'].add(cid)
            comp=str(r.get('Firma') or h.get('Firma') or '').strip() or 'Tanımsız Firma';target=_dashboard_depot_label(h if h else r)
            ckey=(comp,target,code,desc,unit);ca=contractor_mat_agg.setdefault(ckey,{'company':comp,'target':target,'code':code,'desc':desc,'unit':unit,'amount':0.0,'qty':0.0,'controls':set(),'lastDate':'','lastDt':None});ca['amount']+=amount;ca['qty']+=qty
            if cid:ca['controls'].add(cid)
            row_dt=hdt or _dashboard_time(r.get('KontrolZamani'))
            if row_dt and (ca['lastDt'] is None or row_dt>ca['lastDt']):ca['lastDt']=row_dt;ca['lastDate']=row_dt.strftime('%Y-%m-%d %H:%M:%S')
    materials=sorted(({'code':a['code'],'desc':a['desc'],'unit':a['unit'],'amount':a['amount'],'qty':a['qty'],'controls':len(a['controls'])} for a in mat_agg.values()),key=lambda x:(x['amount'],x['controls']),reverse=True)[:10]
    contractor_materials=[{'company':a['company'],'target':a['target'],'code':a['code'],'desc':a['desc'],'unit':a['unit'],'amount':a['amount'],'qty':a['qty'],'controls':len(a['controls']),'lastDate':a['lastDate']} for a in contractor_mat_agg.values()]
    contractor_materials.sort(key=lambda x:(x['company'].casefold(),x['target'].casefold(),-x['amount'],-x['qty'],x['code']))

    project_rows=[]
    if ids:
        for r in _control_index_rows('projects',control_ids=ids,root=root):
            cid=str(r.get('KontrolID') or '').strip();h,hdt=header_by_id.get(cid,({},None));comp=str(r.get('Firma') or h.get('Firma') or '').strip() or 'Tanımsız Firma';reservation=str(r.get('RezervasyonNo') or h.get('RezervasyonNo') or '').strip();row_dt=hdt or _dashboard_time(r.get('KontrolZamani'));target=_dashboard_depot_label(h if h else r)
            project_rows.append({'controlId':cid,'time':(row_dt.strftime('%Y-%m-%d %H:%M:%S') if row_dt else str(r.get('KontrolZamani') or '')),'company':comp,'target':target,'reservation':reservation,'projectCode':str(r.get('ProjeKodu') or '').strip(),'projectName':str(r.get('ProjeAdi') or '').strip(),'materialCode':str(r.get('MalzemeKodu') or '').strip(),'materialDesc':str(r.get('MalzemeTanimi') or '').strip(),'unit':str(r.get('Birim') or '').strip(),'projectDiscovery':_dashboard_num(r.get('ProjeKesfi')),'distributed':_dashboard_num(r.get('DagitilanMiktar')),'projectRemaining':_dashboard_num(r.get('ProjeKalani')),'materialRemaining':_dashboard_num(r.get('MalzemeKalani')),'status':str(r.get('Durum') or '').strip()})
    project_rows.sort(key=lambda x:(x['time'],x['company'],x['projectName'],x['materialCode']),reverse=True)
    latest=[]
    for r,dt in sorted(parsed,key=lambda x:x[1] or datetime.min,reverse=True)[:10]:latest.append({'id':r.get('KontrolID',''),'time':r.get('KontrolZamani',''),'mode':r.get('KontrolTuru',''),'reservation':r.get('RezervasyonNo',''),'company':r.get('Firma',''),'target':_dashboard_depot_label(r),'result':r.get('GenelSonuc',''),'demand':_dashboard_num(r.get('TalepTeminatDegeri'))})
    def top(counter,n=8):return [{'label':k,'value':v} for k,v in counter.most_common(n)]
    selected_depot=next((x for x in depot_options if x['key']==depot and (not company or x['company']==company)),None)
    return {'recordRoot':str(root),'days':days,'generatedAt':now.strftime('%Y-%m-%d %H:%M:%S'),'warnings':warnings[:20],'selectedFilters':{'company':company,'depot':depot,'depotLabel':selected_depot['label'] if selected_depot else '','workType':work_type},'filterOptions':{'companies':companies,'depots':depot_options,'workTypes':work_types_all},'metrics':{'totalControls':controls,'todayControls':today_count,'decisionReady':okay,'reviewRequired':review,'totalDemandValue':demand,'avgGuaranteeUsage':avg_usage,'uniqueFirms':len(firms),'materialRows':material_row_count,'contractorMaterialRows':len(contractor_materials),'projectRows':len(project_rows)},'decision':{'ready':okay,'review':review},'modes':top(modes),'workTypes':top(work_types),'firms':top(firm_counts),'depots':top(depot_counts),'daily':daily_series,'materials':materials,'contractorMaterials':contractor_materials,'projectDistributions':project_rows,'latest':latest}


def operations_snapshot(days=30, company='', depot='', work_type='', months=12):
    """Operasyon İzleme: kontrol kayıtları + ZMM098 + MB51 aylık harcama/akış özeti.
    Stok devir hızı, ortalama stok veya stokta kalma günü hesaplanmaz.
    """
    dash=dashboard_snapshot(days,company,depot,work_type)
    raw_depot=str(depot or '').strip();dy=raw_depot.split('|',1)[1] if '|' in raw_depot else raw_depot
    eligible=None
    if not dy and (company or work_type):
        eligible=[]
        for x in (dash.get('filterOptions') or {}).get('depots') or []:
            if company and str(x.get('company') or '').strip()!=str(company).strip():continue
            wts=x.get('workTypes') or ([x.get('workType')] if x.get('workType') else [])
            if work_type and str(work_type) not in [str(w) for w in wts]:continue
            code=str(x.get('depot') or '').strip()
            if code:eligible.append(str(x.get('key') or code))
    ops=indexed_engine.operations_metrics(_active_index_db(),raw_depot,months,eligible)
    # Depo/proje bazlı kontrol özeti: farklı birimlerde miktarlar toplanmaz; kontrol ve malzeme satırı sayısı izlenir.
    project_groups={}
    for r in dash.get('projectDistributions') or []:
        key=(str(r.get('target') or ''),str(r.get('projectCode') or ''),str(r.get('projectName') or ''))
        g=project_groups.setdefault(key,{'target':key[0],'projectCode':key[1],'projectName':key[2],'controls':set(),'materialRows':0,'lastControl':'','readyRows':0,'reviewRows':0})
        cid=str(r.get('controlId') or '')
        if cid:g['controls'].add(cid)
        g['materialRows']+=1
        if str(r.get('status') or '').strip().upper()=='UYGUN':g['readyRows']+=1
        else:g['reviewRows']+=1
        t=str(r.get('time') or '')
        if t>g['lastControl']:g['lastControl']=t
    project_summary=[]
    life=load_project_status_state().get('projects',{}) if 'load_project_status_state' in globals() else {}
    for g in project_groups.values():
        pk=project_key(g['target'],g['projectCode'],g['projectName']) if 'project_key' in globals() else ''
        ls=life.get(pk) or {}
        project_summary.append({'target':g['target'],'projectCode':g['projectCode'],'projectName':g['projectName'],'controls':len(g['controls']),'materialRows':g['materialRows'],'lastControl':g['lastControl'],'readyRows':g['readyRows'],'reviewRows':g['reviewRows'],'lifecycleStatus':ls.get('status') or 'AKTIF','lifecycleReason':ls.get('reason') or '','lifecycleRevision':ls.get('revision') or 0,'lifecycleUpdatedAt':ls.get('updatedAt') or ''})
    project_summary.sort(key=lambda x:(x['target'].casefold(),x['projectName'].casefold(),-x['controls']))
    # Current guarantee summary. Multiple rows are preserved so duplicate/master quality issues remain visible.
    grows=ops.get('guaranteeRows') or []
    guarantee=indexed_engine.operations_aggregation.guarantee_summary(grows)
    quality=[]
    if guarantee['ambiguous']:quality.append('Mükerrer ZMM098 depo kaydı nedeniyle teminat toplamı doğrulanamadı.')
    if any(r.get('unknownCount') for r in ops.get('monthlySpend') or []):quality.append('Eksik veya çelişen MB51 tutarı nedeniyle bazı harcama toplamları doğrulanamadı.')
    if any(r.get('unknownEvents') for r in (ops.get('flows') or {}).values()):quality.append('Yönü doğrulanamayan nakiller doğrulanmış hareket sayılarına eklenmedi.')
    latest_month=(ops.get('monthlySpend') or [{}])[-1] if ops.get('monthlySpend') else {}
    return {'generatedAt':datetime.now().strftime('%Y-%m-%d %H:%M:%S'),'filters':{'days':days,'company':company,'depot':depot,'workType':work_type,'dy':dy},'guarantee':guarantee,'monthlySpend':ops.get('monthlySpend') or [],'monthlyByDepot':ops.get('monthlyByDepot') or [],'currentMonth':ops.get('currentMonth') or '', 'currentMonthByDepot':ops.get('currentMonthByDepot') or [],'latestMonthSpend':latest_month,'flows':ops.get('flows') or {},'pypSpend':ops.get('pypSpend') or [],'projectSummary':project_summary,'controlMetrics':dash.get('metrics') or {},'warnings':(dash.get('warnings') or [])+quality,'note':'Stok devir hızı / ortalama stok / stokta kalma günü hesaplanmaz. Harcama MB51 Kayıt Tarihi ve 221/222/Z22 net etkisine göre raporlanır.'}


def operations_work_snapshot(code='T', months=12):
    """BAKIM/KET/LED/TESİS için ayrı operasyon sayfası snapshotı."""
    code=str(code or 'T').upper().strip()
    if code not in ('T','K','B','L'):
        raise ValueError('Geçersiz iş türü kodu.')
    try: months=max(1,min(36,int(months or 12)))
    except Exception: months=12
    data=indexed_engine.worktype_operations(_active_index_db(),code,months)
    if code=='T':
        for mp in load_manual_tesis_projects().get('projects',[]):
            rows=mp.get('discoveryRows') or []
            data.setdefault('projects',[]).append({'dy':mp.get('depot'),'projectNorm':mp.get('projectNorm'),'projectName':mp.get('projectName'),'projectCode':mp.get('projectCode'),'materialCount':len(rows),'positiveRows':sum(1 for x in rows if float(x.get('remaining') or 0)>0),'zeroRows':sum(1 for x in rows if float(x.get('remaining') or 0)==0),'negativeRows':sum(1 for x in rows if float(x.get('remaining') or 0)<0),'issueRows':0,'manualProject':True})
            if mp.get('depot') and mp.get('depot') not in data.setdefault('depotCodes',[]): data['depotCodes'].append(mp.get('depot'))
        with indexed_engine.connect(_active_index_db()) as dbc:
            master=[dict(r) for r in dbc.execute('SELECT dy,project_id,project_norm FROM projects').fetchall()]
        data['autoProjectIds']=project_ids28r.assign(data.get('projects') or [],master,load_manual_tesis_projects().get('projects') or [],PROJECT_IDS28R_PATH)
        life=load_project_status_state().get('projects',{}) if 'load_project_status_state' in globals() else {}
        values=list(life.values()) if isinstance(life,dict) else []
        def life_for(row):
            dy=str(row.get('dy') or '').strip();pc=str(row.get('projectCode') or '').strip();pn=str(row.get('projectName') or '').strip()
            direct=life.get(project_key(dy,pc,pn)) if 'project_key' in globals() else None
            if direct:return direct
            for x in values:
                xd=str(x.get('depot') or '')
                if dy and dy not in xd:continue
                if pc and str(x.get('projectCode') or '').strip()==pc:return x
                if pn and str(x.get('projectName') or '').strip()==pn:return x
            return {}
        for r in data.get('projects') or []:
            ls=life_for(r);r['lifecycleStatus']=ls.get('status') or 'AKTIF';r['lifecycleReason']=ls.get('reason') or '';r['lifecycleRevision']=ls.get('revision') or 0;r['lifecycleUpdatedAt']=ls.get('updatedAt') or ''
        for r in data.get('projectMaterials') or []:
            ls=life_for(r);r['lifecycleStatus']=ls.get('status') or 'AKTIF'
    labels={'T':'TESİS','K':'KET&YB','B':'BAKIM','L':'LED'}
    mats=data.get('materials') or [];depot_rows=data.get('depotDiscovery') or [];guar=data.get('guaranteeRows') or [];monthly=data.get('monthlySpend') or []
    data['workLabel']=labels[code]
    data['summary']={
        'depots':len(data.get('depotCodes') or []),
        'materialRows':sum(int(x.get('materialCount') or 0) for x in (data.get('projects') or [])) if code=='T' else len(mats),
        'discoveryRows':sum(int(x.get('sourceRows') or 0) for x in depot_rows),
        'positiveRows':sum(int(x.get('positiveRows') or 0) for x in depot_rows),
        'zeroRows':sum(int(x.get('zeroRows') or 0) for x in depot_rows),
        'negativeRows':sum(int(x.get('negativeRows') or 0) for x in depot_rows),
        'issueRows':sum(int(x.get('issueRows') or 0) for x in depot_rows),
        'guaranteeAvailable':indexed_engine.operations_aggregation.guarantee_summary(guar)['available'],
        'lastMonth':(monthly[-1].get('month') if monthly else ''),
        'lastMonthSpend':(monthly[-1].get('netSpend') if monthly else None)
    }
    data['generatedAt']=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    data['note']='Stok devir hızı / ortalama stok / stokta kalma günü hesaplanmaz.'
    return data




def tesis_control_preflight(reservation_no):
    res=str(reservation_no or '').strip()
    if not res:raise ValueError('Rezervasyon numarası zorunludur.')
    history=reservation_control_history(res)
    with indexed_engine.connect(_active_index_db()) as c:
        source=[dict(r) for r in c.execute("""SELECT material_code materialCode,SUM(qty) sourceQty,COUNT(*) sourceRows,
          MAX(source_uy) sourceUY,MAX(source_dy) sourceDY,MAX(target_uy) targetUY,MAX(target_dy) targetDY
          FROM zmm048 WHERE reservation_no=? GROUP BY material_code""",(res,)).fetchall()]
        for row in source:
            rec=mb51_reconciliation.reconcile_connection(c,res,row['materialCode'],0)
            row.update(mb51Found=rec.get('found',False),mb51Qty=rec.get('actualQty'),
                       mb51Events=rec.get('events',0),mb51Status=rec.get('status'),
                       mb51Verified=rec.get('verified',False),mb51Error=rec.get('error',''),
                       reservationConfirmation='KESINLESME_DOGRULANMADI')
    errors=[r['materialCode']+': '+r['mb51Error'] for r in source if not r['mb51Verified']]
    if errors:raise ValueError('MB51 ön kontrolü doğrulanamadı: '+' | '.join(errors))
    return {'reservationNo':res,'previousControlCount':history.get('count',0),
            'previousControlId':(history.get('latest') or {}).get('KontrolID',''),'items':source,
            'note':'Fiili miktar kaynak/hedef ÜY-depo ve birim kapsamında doğrulanır. ZMM048 varlığı gerçekleşme kanıtı değildir.'}

# FIX26: Read-only TESIS reservation / MB51 history. ZMM048 presence is NOT proof
# of a confirmed reservation; a separate certified publication is required.
def _fix26_csv_for_control(control_id, kind):
    if not re.fullmatch(r'KD-[A-Za-z0-9-]+', str(control_id or '')):return []
    if kind not in ('header','materials','projects'):return []
    return _control_index_rows(kind,control_ids=(control_id,))

def _fix26_pair_mb51(c,res,mat,scope=None,approved=0):
    rows=[dict(r) for r in c.execute("""SELECT * FROM mb51 WHERE reservation=? AND material_code=?
        ORDER BY posting_date DESC,id DESC LIMIT 350""",(res,mat)).fetchall()]
    rec=mb51_reconciliation.reconcile_connection(c,res,mat,approved,scope)
    if not rec.get('verified'):raise ValueError('MB51 eşleştirmesi doğrulanamadı: '+str(rec.get('error') or ''))
    return rows,rec['actualQty'],rec['events']

def tesis_control_history_snapshot(query='', status='', depot='', page=1, page_size=35):
    query=str(query or '').strip().casefold();status=str(status or '').strip().upper();depot=str(depot or '').strip()
    page=max(1,int(page or 1));page_size=max(1,min(100,int(page_size or 35)))
    output=[]
    with indexed_engine.connect(_active_index_db()) as c:
        for h in record_header_rows():
            if str(h.get('IsTuru') or '').strip().upper() not in ('TESIS','TESİS','T'):continue
            if depot and str(h.get('HedefDepo') or '')!=depot:continue
            res=str(h.get('RezervasyonNo') or '').strip();cid=str(h.get('KontrolID') or '')
            if not res:continue
            for group in mb51_reconciliation.group_control_rows(_fix26_csv_for_control(cid,'materials')):
                mat=group['materialCode'];first=group['rows'][0]
                hay=' '.join([res,mat,cid,str(first.get('MalzemeTanimi') or ''),str(h.get('Firma') or ''),str(h.get('HedefDepo') or '')]).casefold()
                if query and query not in hay:continue
                scope=mb51_reconciliation.header_scope(h,group['uom'])
                rec=mb51_reconciliation.reconcile_connection(c,res,mat,group['approvedQty'],scope)
                if status and rec['status']!=status:continue
                z=c.execute("""SELECT COUNT(*) n,SUM(qty) qty FROM zmm048 WHERE reservation_no=? AND material_code=?
                       AND source_uy=? AND source_dy=? AND target_uy=? AND target_dy=?""",
                       (res,mat,scope['source_uy'],scope['source_dy'],scope['target_uy'],scope['target_dy'])).fetchone()
                present=int(z['n'] or 0)>0
                output.append({'controlId':cid,'controlTime':h.get('KontrolZamani',''),'revision':h.get('RezervasyonKontrolSira',''),
                    'reservationNo':res,'materialCode':mat,'materialDesc':first.get('MalzemeTanimi',''),'unit':group['uom'],
                    'depot':h.get('HedefDepo',''),'targetPlant':h.get('HedefUY',''),'company':h.get('Firma',''),
                    'approvedQty':group['approvedQty'],'requestQty':sum(_dashboard_num(r.get('Miktar')) for r in group['rows']),
                    'itemDecision':'ONAYLA' if group['approvedQty']>0 else 'ONAYLAMA','appResult':h.get('GenelSonuc',''),
                    'override':h.get('KullaniciOverride',''),'mb51SnapshotId':h.get('MB51SnapshotID',''),
                    'mb51Qty':rec.get('actualQty'),'mb51Events':rec.get('events',0),'mb51Status':rec['status'],
                    'mb51Verified':rec.get('verified',False),'mb51Error':rec.get('error',''),'lastPostingDate':rec.get('lastDate',''),
                    'pendingQty':rec.get('pendingQty'),'excessQty':rec.get('excessQty'),'realizationState':rec.get('state'),
                    'reservationSource':'ZMM048_KAYDI_VAR' if present else 'ZMM048_KAYDI_YOK',
                    'reservationConfirmation':'KESINLESME_DOGRULANMADI','zmm048Qty':float(z['qty'] or 0) if present else None})
    total=len(output);lo=(page-1)*page_size
    return {'items':output[lo:lo+page_size],'total':total,'page':page,'pageSize':page_size,'pages':max(1,(total+page_size-1)//page_size),
        'summary':{'mb51Waiting':sum(x['mb51Status']=='MB51_BEKLENIYOR' for x in output),
                   'matched':sum(x['mb51Status']=='MUTABIK' for x in output),'different':sum(x['mb51Status']=='FIILI_MIKTAR_FARKI' for x in output),
                   'unverified':sum(not x['mb51Verified'] for x in output)},
        'note':'Onay ve fiili miktar aynı rezervasyon, malzeme, kaynak/hedef depo ve birim kapsamında karşılaştırılır. Revizyonlar ayrı gösterilir.'}

def tesis_control_history_detail(control_id, reservation_no, material_code):
    cid=str(control_id or '').strip();res=str(reservation_no or '').strip();mat=str(material_code or '').strip()
    if not res or not mat:raise ValueError('Rezervasyon ve malzeme kodu zorunludur.')
    h=next((x for x in record_header_rows() if x.get('KontrolID')==cid and str(x.get('RezervasyonNo'))==res),None)
    if not h or str(h.get('IsTuru') or '').upper() not in ('TESIS','TESİS','T'):raise ValueError('TESİS kontrol kaydı bulunamadı.')
    materials=[r for r in _fix26_csv_for_control(cid,'materials') if str(r.get('MalzemeKodu') or '')==mat]
    projects=[r for r in _fix26_csv_for_control(cid,'projects') if str(r.get('MalzemeKodu') or '')==mat]
    with indexed_engine.connect(_active_index_db()) as c:
        groups=mb51_reconciliation.group_control_rows(materials)
        group=next((g for g in groups if g['materialCode']==mat),None)
        if not group:raise ValueError('Kontrol malzeme satırı bulunamadı.')
        rec=mb51_reconciliation.reconcile_connection(c,res,mat,group['approvedQty'],mb51_reconciliation.header_scope(h,group['uom']))
        movements=[dict(r) for r in c.execute('SELECT * FROM mb51 WHERE reservation=? AND material_code=? ORDER BY posting_date DESC,id DESC LIMIT 350',(res,mat)).fetchall()]
        actual=rec.get('actualQty');events=rec.get('events',0)
        zmm=[dict(r) for r in c.execute('''SELECT reservation_no,material_code,qty,uom,source_uy,source_dy,target_uy,target_dy
           FROM zmm048 WHERE reservation_no=? AND material_code=? LIMIT 60''',(res,mat)).fetchall()]
    revisions=[{'controlId':x.get('KontrolID',''),'controlTime':x.get('KontrolZamani',''),'result':x.get('GenelSonuc',''),'revision':x.get('RezervasyonKontrolSira','')}
          for x in record_header_rows() if str(x.get('RezervasyonNo') or '')==res and str(x.get('IsTuru') or '').upper() in ('TESIS','TESİS','T')]
    return {'header':h,'materials':materials,'projects':projects,'movements':movements,'zmm048':zmm,'revisions':revisions,'actualQty':round(actual,3) if actual is not None else None,'givenEvents':events,'reconciliation':rec,
       'reservationConfirmation':'KESINLESME_DOGRULANMADI','explanation':'ZMM048 kaydı ve uygulama kontrolü tek başına kesin rezervasyon kanıtı değildir.'}

# FIX26D: bundled material master is a read-only fallback, never an editable source.
_WORK_MATERIAL_MASTER_CACHE={'mtime':None,'rows':{},'uoms':{}}
def _work_material_master_tables():
    """Return (desc_by_code, uom_by_code) from bundled/external SITE_MALZEMELER.csv."""
    path=BUNDLED_ROOT/'SITE_MALZEMELER.csv'
    try:stamp=path.stat().st_mtime_ns
    except OSError:return {},{}
    if _WORK_MATERIAL_MASTER_CACHE['mtime']==stamp:
        return _WORK_MATERIAL_MASTER_CACHE['rows'],_WORK_MATERIAL_MASTER_CACHE['uoms']
    rows={};uoms={}
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f,delimiter=';'):
            code=str(row.get('Malzeme_Kodu') or row.get('Malzeme Kodu') or row.get('Malzeme') or '').strip()
            desc=str(row.get('Malzeme_Tanimi') or row.get('Malzeme Tanımı') or row.get('Malzeme kısa metni') or '').strip()
            uom=str(row.get('Birim') or row.get('Ölçü') or row.get('Temel ölçü birimi') or row.get('Giriş ölçü birimi') or '').strip()
            if code and desc:rows[code]=desc
            if code and uom:uoms[code]=mb51_reconciliation.unit(uom) or uom
    _WORK_MATERIAL_MASTER_CACHE.update(mtime=stamp,rows=rows,uoms=uoms)
    return rows,uoms

def _work_material_master():
    return _work_material_master_tables()[0]

def _work_material_uoms():
    return _work_material_master_tables()[1]

def _resolve_consumption_unit(connection, material_code, raw_uom='', *, cache=None):
    """MB51 UOM first; empty/MASTER_BASE → MB52 / SITE_MALZEMELER / keşif."""
    unit=str(raw_uom or '').strip()
    if unit and unit!='Birim Belirsiz':
        return mb51_reconciliation.unit(unit) or unit
    code=str(material_code or '').strip()
    if not code:
        return 'Birim Belirsiz'
    if cache is not None and code in cache:
        return cache[code]
    resolved=''
    try:
        found=connection.execute(
            "SELECT uom FROM mb52 WHERE material_code=? AND TRIM(COALESCE(uom,''))<>'' "
            "ORDER BY id DESC LIMIT 1",(code,)).fetchone()
        if found:resolved=str(found['uom'] or '').strip()
    except Exception:
        resolved=''
    if not resolved:
        resolved=str(_work_material_uoms().get(code) or '').strip()
    if not resolved:
        try:
            found=connection.execute(
                "SELECT uom FROM kesif WHERE material_code=? AND TRIM(COALESCE(uom,''))<>'' "
                "LIMIT 1",(code,)).fetchone()
            if found:resolved=str(found['uom'] or '').strip()
        except Exception:
            resolved=''
    resolved=(mb51_reconciliation.unit(resolved) if resolved else '') or resolved or 'Birim Belirsiz'
    if cache is not None:
        cache[code]=resolved
    return resolved

# FIX28R: Reservation-first view. One row per reservation, lazy material detail.
# No quantities are calculated here: units and movement directions stay in children.
def worktype_reservation_snapshot(code,depot='',plant='',query='',page=1,page_size=100,column_filters=None,sort_by='',sort_dir='desc'):
    code=str(code or '').strip().upper()
    if code not in ('B','K','L','T'):raise ValueError('İş türü geçersiz')
    depot=str(depot or '').strip();plant=str(plant or '').strip();query=str(query or '').strip().lower()[:120]
    page=max(1,int(page or 1));size=max(1,min(250,int(page_size or 100)))
    allowed="SELECT DISTINCT dy FROM kesif WHERE work_code=? AND dy<>''"
    clauses=["m.movement IN ('301','302','311','312')",f'(m.dy IN ({allowed}) OR m.target_dy IN ({allowed}))']
    args=[code,code]
    if depot:clauses.append('(m.dy=? OR m.target_dy=?)');args.extend([depot,depot])
    if plant:clauses.append('(m.plant=? OR m.target_plant=?)');args.extend([plant,plant])
    if query:
        clauses.append('(lower(m.material_code) LIKE ? OR lower(m.material_desc) LIKE ? OR lower(m.reservation) LIKE ? OR lower(m.doc) LIKE ?)')
        args.extend(['%'+query+'%']*4)
    fields={'reservationNo':'m.reservation','materialCode':'m.material_code','materialDesc':'m.material_desc','documentNo':'m.doc','postingDate':'m.posting_date','unit':'m.uom'}
    filters=column_filters if isinstance(column_filters,dict) else {}
    if len(filters)>8:raise ValueError('En fazla 8 sütun filtresi')
    having=[];hargs=[]
    for key,rule in filters.items():
        if not isinstance(rule,dict):raise ValueError('Geçersiz sütun filtresi')
        op=str(rule.get('op') or 'contains');value=str(rule.get('value') or '').strip()[:120]
        if not value:continue
        if key in ('materialCount','documentCount'):
            col='COUNT(DISTINCT m.material_code)' if key=='materialCount' else 'COUNT(DISTINCT m.doc)'
            if op not in ('equals','gt','lt'):raise ValueError('Sayısal filtre geçersiz')
            try:val=float(value.replace(',','.'))
            except ValueError:raise ValueError('Filtre değeri sayısal olmalı')
            having.append(col+{'equals':'=?','gt':'>?','lt':'<?'}[op]);hargs.append(val);continue
        if key not in fields:raise ValueError('Desteklenmeyen sütun filtresi')
        fld=fields[key]
        if op=='contains':clauses.append("lower(COALESCE("+fld+",'')) LIKE ?");args.append('%'+value.lower()+'%')
        elif op=='equals':clauses.append("lower(COALESCE("+fld+",''))=?");args.append(value.lower())
        elif op in ('date_from','date_to') and key=='postingDate':
            from datetime import date as _date
            try:_date.fromisoformat(value)
            except ValueError:raise ValueError('Tarih YYYY-MM-DD olmalı')
            clauses.append(fld+('>=?' if op=='date_from' else '<=?'));args.append(value)
        else:raise ValueError('Filtre karşılaştırması desteklenmiyor')
    key="CASE WHEN TRIM(COALESCE(m.reservation,''))<>'' THEN TRIM(m.reservation) ELSE 'BELGE:'||COALESCE(NULLIF(TRIM(m.doc),''),CAST(m.id AS TEXT)) END"
    where=' AND '.join(clauses)
    group=f'''SELECT {key} reservationKey,MAX(TRIM(COALESCE(m.reservation,''))) reservationNo,
      MAX(CASE WHEN TRIM(COALESCE(m.reservation,''))='' THEN m.doc ELSE '' END) documentNo,
      COUNT(DISTINCT m.material_code) materialCount,COUNT(DISTINCT m.doc) documentCount,
      COUNT(*) eventCount,MAX(m.posting_date) lastPostingDate,
      COUNT(DISTINCT m.dy) depotCount
      FROM mb51 m WHERE {where} GROUP BY {key}'''
    if having:group+=' HAVING '+' AND '.join(having)
    order={'reservationNo':'reservationNo','materialCount':'materialCount','documentCount':'documentCount','postingDate':'lastPostingDate'}.get(str(sort_by),'lastPostingDate')
    direction='ASC' if str(sort_dir).lower()=='asc' else 'DESC'
    with indexed_engine.connect(_active_index_db()) as c:
        total=c.execute('SELECT COUNT(*) FROM ('+group+')',args+hargs).fetchone()[0]
        rows=[dict(r) for r in c.execute(group+f' ORDER BY {order} {direction},reservationKey ASC LIMIT ? OFFSET ?',args+hargs+[size,(page-1)*size]).fetchall()]
    return {'rows':rows,'total':total,'page':page,'pages':max(1,(total+size-1)//size),'pageSize':size,
        'note':'Rezervasyon yalnız bir kez gösterilir. Malzeme ve MB51 belge hareketleri satır açıldığında ayrıca yüklenir; farklı ölçü birimleri toplanmaz.'}

# FIX28Q: read-only grouped MB51 view. Signed quantity uses the EXISTING
# worktype_report_snapshot direction/reversal calculation, unchanged.
def worktype_given_group_snapshot(code,depot='',plant='',query='',page=1,page_size=100,column_filters=None,sort_by='',sort_dir='desc'):
    code=str(code or '').upper().strip()
    if code not in ('B','K','L','T'):raise ValueError('İş türü geçersiz')
    depot=str(depot or '').strip();plant=str(plant or '').strip();query=str(query or '').strip().lower()[:120]
    page=max(1,int(page or 1));size=max(1,min(250,int(page_size or 100)))
    allowed='SELECT DISTINCT dy FROM kesif WHERE work_code=? AND dy<>\'\''
    inside_src=f'm.dy IN ({allowed})';inside_tgt=f'm.target_dy IN ({allowed})'
    clauses=["m.movement IN ('301','302','311','312','401','402','411','412')",f'({inside_src} OR {inside_tgt})'];args=[code,code]
    if depot:clauses.append('(m.dy=? OR m.target_dy=?)');args.extend([depot,depot])
    if plant:clauses.append('(m.plant=? OR m.target_plant=?)');args.extend([plant,plant])
    if query:clauses.append('(lower(m.material_code) LIKE ? OR lower(m.material_desc) LIKE ? OR lower(m.reservation) LIKE ?)');args.extend(['%'+query+'%']*3)
    fields={'materialCode':'m.material_code','materialDesc':'m.material_desc','reservationNo':'m.reservation','documentNo':'m.doc','unit':'m.uom','postingDate':'m.posting_date'}
    column_filters=column_filters if isinstance(column_filters,dict) else {}
    if len(column_filters)>8:raise ValueError('En fazla 8 sütun filtresi')
    for key,item in column_filters.items():
        if key not in fields or not isinstance(item,dict):raise ValueError('Desteklenmeyen sütun filtresi')
        op=str(item.get('op') or 'contains');value=str(item.get('value') or '')[:120].strip()
        if not value:continue
        if op=='contains':clauses.append('lower(COALESCE('+fields[key]+",'')) LIKE ?");args.append('%'+value.lower()+'%')
        elif op=='equals':clauses.append('lower(COALESCE('+fields[key]+",''))=?");args.append(value.lower())
        elif op in ('date_from','date_to') and key=='postingDate':
            import datetime as _dt
            try:_dt.date.fromisoformat(value)
            except ValueError:raise ValueError('Tarih YYYY-MM-DD olmalı')
            clauses.append(fields[key]+('>=?' if op=='date_from' else '<=?'));args.append(value)
        else:raise ValueError('Filtre karşılaştırması desteklenmiyor')

    # Normalize before grouping or paging; unknown rows invalidate their group
    # rather than silently disappearing from SUM(NULL).
    with indexed_engine.connect(_active_index_db()) as c:
        scope_where=['k.work_code=?'];scope_args=[code]
        if depot:scope_where.append('k.dy=?');scope_args.append(depot)
        if plant:scope_where.append('d.uy=?');scope_args.append(plant)
        depots={(str(r['uy']),str(r['dy'])) for r in c.execute(
            'SELECT DISTINCT d.uy,k.dy FROM kesif k JOIN depots d ON d.dy=k.dy WHERE '+' AND '.join(scope_where),scope_args)}
        raw=c.execute('SELECT m.* FROM mb51 m WHERE '+' AND '.join(clauses)+' ORDER BY m.id',args).fetchall()
        groups={};cache={}
        for item in raw:
            r=dict(item);event=mb51_reconciliation.report_event(c,r,depots,cache)
            dst=(event.get('targetPlant'),event.get('targetDepot'))
            src=(event.get('sourcePlant'),event.get('sourceDepot'))
            selected=dst if dst in depots else src if src in depots else (str(r.get('plant') or ''),str(r.get('dy') or ''))
            unit=event.get('unit') or r.get('uom') or '—'
            identity=(*selected,str(r.get('material_code') or ''),str(r.get('reservation') or ''),unit)
            group=groups.setdefault(identity,{'plant':selected[0],'depot':selected[1],
                'materialCode':identity[2],'materialDesc':r.get('material_desc') or '',
                'reservationNo':identity[3],'unit':unit,'signedQty':0.0,
                'eventCount':0,'unknownCount':0,'lastPostingDate':'','_documents':set()})
            group['eventCount']+=1
            group['_documents'].add((r.get('doc'),r.get('doc_year')))
            group['lastPostingDate']=max(group['lastPostingDate'],str(r.get('posting_date') or ''))
            if event['signedQty'] is None:group['unknownCount']+=1
            else:group['signedQty']+=event['signedQty']
        rows=list(groups.values())
        for r in rows:
            r['documentCount']=len(r.pop('_documents'))
            r['signedQty']=None if r['unknownCount'] else round(r['signedQty'],3)
        order_col={'materialCode':'materialCode','materialDesc':'materialDesc','reservationNo':'reservationNo','postingDate':'lastPostingDate','unit':'unit'}.get(sort_by,'lastPostingDate')
        rows.sort(key=lambda r:(str(r.get(order_col) or ''),r['materialCode'],r['reservationNo']),reverse=str(sort_dir).lower()!='asc')
        total=len(rows);rows=rows[(page-1)*size:page*size]
    return {'rows':rows,'total':total,'page':page,'pages':max(1,(total+size-1)//size),'pageSize':size,
            'note':'Net miktar seçili üretim yeri/depo kapsamındadır. Karşı stok bacağı ve doğrulanmış tekrarlar yeniden sayılmaz; doğrulanamayan satır içeren grubun neti boş bırakılır. Filtreler SAP satırlarına, gruplamadan önce uygulanır.'}


# FIX26: paginated read-only BAKIM / KET / LED reports; no changes to SAP sources.
def worktype_report_snapshot(code,tab,depot='',query='',page=1,page_size=100,plant='',project_norm='',column_filters=None,sort_by='',sort_dir='asc'):
    code=str(code or '').upper().strip();tab=str(tab or '').lower().strip();depot=str(depot or '').strip();plant=str(plant or '').strip();query=str(query or '').strip().lower()
    if code not in ('B','K','L','T'):raise ValueError('Rapor iş türü BAKIM, KET, LED veya TESİS olmalıdır.')
    if tab not in ('money','material','diff','given','consumption','discovery'):raise ValueError('Geçersiz rapor sekmesi.')
    project_norm=str(project_norm or '').strip() if code=='T' else ''
    if project_norm and not depot:raise ValueError('TESİS proje filtresi için depo zorunludur.')
    page=max(1,int(page or 1));size=max(1,min(250,int(page_size or 100)))
    # FIX28Q: filters operate at database scope, before LIMIT/OFFSET. Identifiers are hard whitelisted.
    column_filters=column_filters if isinstance(column_filters,dict) else {}
    if len(column_filters)>8:raise ValueError('En fazla 8 sütun filtresi uygulanabilir.')
    sort_dir='DESC' if (str(sort_dir).lower()=='desc' or (not sort_by and tab in ('given','consumption'))) else 'ASC'
    def filter_expr(alias, cols):
        pieces=[];arguments=[]
        for key,rule in column_filters.items():
            field=cols.get(key)
            if not field:raise ValueError('Bu rapor için desteklenmeyen sütun filtresi: '+str(key))
            if not isinstance(rule,dict):raise ValueError('Geçersiz sütun filtresi')
            op=str(rule.get('op','contains'))
            val=str(rule.get('value','')).strip()[:120]
            if not val:continue
            if op=='contains':pieces.append(f"lower(COALESCE(CAST({alias}{field} AS TEXT),'')) LIKE ?");arguments.append('%'+val.lower()+'%')
            elif op=='equals':pieces.append(f"lower(COALESCE(CAST({alias}{field} AS TEXT),''))=?");arguments.append(val.lower())
            elif op in ('gt','lt','gte','lte'):
                try:v=float(val.replace(',','.'))
                except ValueError:raise ValueError('Sayısal filtre değeri geçersiz')
                if key not in ('discoveryQty','sourceGivenQty','differenceQty','rawQty'):raise ValueError('Bu sütun sayısal karşılaştırmayı desteklemiyor')
                operator={"gt":">","lt":"<","gte":">=","lte":"<="}[op]
                pieces.append(f"CAST({alias}{field} AS REAL) {operator} ?");arguments.append(v)
            elif op in ('date_from','date_to'):
                if key!='postingDate':raise ValueError('Tarih filtresi yalnız tarih alanına uygulanır')
                import datetime as _dt
                try:_dt.date.fromisoformat(val)
                except ValueError:raise ValueError('Tarih YYYY-MM-DD olmalıdır')
                pieces.append(f"{alias}{field} {'>=' if op=='date_from' else '<='} ?");arguments.append(val)
            else:raise ValueError('Filtre karşılaştırması geçersiz')
        return pieces,arguments

    where=['k.work_code=?'];params=[code]
    if depot:where.append('k.dy=?');params.append(depot)
    if project_norm:where.append('k.project_norm=?');params.append(project_norm)
    if plant:where.append('EXISTS (SELECT 1 FROM depots d WHERE d.dy=k.dy AND d.uy=?)');params.append(plant)
    if query:where.append("(lower(k.material_code) LIKE ? OR lower(k.material_desc) LIKE ? OR lower(k.dy) LIKE ?)");params.extend(['%'+query+'%']*3)
    rows=[];total=0;totals={};note='';monthlySpend=[]
    with indexed_engine.connect(_active_index_db()) as c:
        if tab in ('material','diff','money','discovery'):
            cond=' AND '.join(where)
            base=f'''SELECT k.dy depot,k.material_code materialCode,MAX(NULLIF(TRIM(k.material_desc),'')) materialDesc,MAX(k.uom) unit,
                         SUM(k.planned) discoveryQty,SUM(k.given) sourceGivenQty,SUM(k.remaining) sourceRemainingQty,
                         SUM(k.planned)-SUM(k.given) differenceQty,
                         SUM(CASE WHEN k.issue=1 THEN 1 ELSE 0 END) issues
                         {",k.project_norm projectNorm,MAX(k.project) projectName," if code=='T' else ''}
                         {"(SELECT MIN(p.project_id) FROM projects p WHERE p.dy=k.dy AND p.project_norm=k.project_norm) projectCode" if code=='T' else ",NULL projectCode"}
                    FROM kesif k WHERE {cond} GROUP BY k.dy,{"k.project_norm," if code=='T' else ''}k.material_code'''
            filter_cond=' WHERE differenceQty<>0' if tab=='diff' else ''
            subset=f'SELECT * FROM ({base}){filter_cond}'
            mapping={'materialCode':'materialCode','materialDesc':'materialDesc','depot':'depot','unit':'unit','discoveryQty':'discoveryQty','sourceGivenQty':'sourceGivenQty','differenceQty':'differenceQty'}
            if code=='T':mapping.update(projectCode='projectCode',projectName='projectName')
            pieces,extra=filter_expr('f.',mapping)
            if pieces:subset='SELECT * FROM ('+subset+') f WHERE '+' AND '.join(pieces)
            order_key=mapping.get(sort_by,'materialCode')
            total=c.execute('SELECT COUNT(*) n FROM ('+subset+')',params+extra).fetchone()['n']
            rows=[dict(r) for r in c.execute(subset+f' ORDER BY {order_key} {sort_dir}, depot,materialCode LIMIT ? OFFSET ?',params+extra+[size,(page-1)*size]).fetchall()]
            # FIX26D: missing discovery description falls back to authoritative material labels.
            # No arbitrary material code-to-name mapping is invented.
            for row in rows:
                if not str(row.get('materialDesc') or '').strip():
                    row['materialDesc']=_work_material_master().get(str(row['materialCode']),'')
                if not str(row.get('materialDesc') or '').strip():
                    row['materialDesc']=_work_material_master().get(str(row['materialCode']),'')
                if not str(row.get('materialDesc') or '').strip():
                    for table in ('mb52','mb51'):
                        found=c.execute(f"SELECT material_desc FROM {table} WHERE material_code=? AND TRIM(COALESCE(material_desc,''))<>'' ORDER BY id DESC LIMIT 1",(row['materialCode'],)).fetchone()
                        if found:
                            row['materialDesc']=found['material_desc'];break
                # Source-given and MB51-given are independent evidence (no double subtraction).
                if code=='T':
                    row['actualGivenQty']=None
                    row['mutabakat']='MB51 PROJE BAZINDA EŞLEŞTİRİLMEDİ'
                    continue
                actual=mb51_reconciliation.depot_actual(c,row['materialCode'],plant,row['depot'],row.get('unit'))
                row['actualGivenQty']=round(actual['actualQty'],3) if actual.get('verified') else None
                row['actualGivenVerified']=bool(actual.get('verified'))
                row['actualGivenError']=actual.get('error','')
                row['mutabakat']=('MB51 DOĞRULANAMADI: '+row['actualGivenError']) if row['actualGivenQty'] is None else 'KAYNAK-MB51 UYUMLU' if abs(row['actualGivenQty']-float(row.get('sourceGivenQty') or 0))<0.00001 else 'KAYNAK-MB51 FARKI'
            if tab=='money':
                # Material-level pricing: only YENİ valuation type; never infer a missing price as zero.
                for row in rows:
                    # Official price order: source plant+material NEW weighted average, then global weighted average.
                    dp=c.execute("SELECT DISTINCT uy FROM depots WHERE dy=? AND uy<>'' LIMIT 2",(row['depot'],)).fetchall()
                    plants=[str(x['uy']) for x in dp]
                    price=None;price_source='FİYAT BULUNAMADI'
                    if len(plants)==1:
                        price=c.execute('''SELECT SUM(total_value) val,SUM(qty) qty FROM mb52
                            WHERE plant=? AND material_code=? AND upper(valuation_type) IN ('YENİ','YENI') AND qty>0''',(plants[0],row['materialCode'])).fetchone()
                        if float(price['qty'] or 0)>0:price_source='MB52 YENİ / ÜY + MALZEME AĞIRLIKLI ORTALAMA'
                    if price_source=='FİYAT BULUNAMADI':
                        price=c.execute('''SELECT SUM(total_value) val,SUM(qty) qty FROM mb52
                            WHERE material_code=? AND upper(valuation_type) IN ('YENİ','YENI') AND qty>0''',(row['materialCode'],)).fetchone()
                        if float(price['qty'] or 0)>0:price_source='MB52 YENİ / GLOBAL YEDEK AĞIRLIKLI ORTALAMA'
                    qty=float(price['qty'] or 0) if price else 0
                    unit_price=float(price['val'] or 0)/qty if qty>0 else None
                    row['unitPrice']=unit_price;row['priceSource']=price_source
                    for amount,quantity in [('discoveryAmount','discoveryQty'),('givenAmount','sourceGivenQty'),('differenceAmount','differenceQty')]:
                        row[amount]=(round(float(row[quantity] or 0)*unit_price,2) if unit_price is not None else None)
                    row['actualGivenAmount']=(round(row['actualGivenQty']*unit_price,2) if row['actualGivenQty'] is not None and unit_price is not None else None)
                note=('TESİS parasal keşif proje bazındadır; MB51 fiili verilen proje bazında doğrulanmadığı için boş gösterilir. ' if code=='T' else '')+'Parasal alanlar yalnız fiyatı bulunan satırlarda hesaplanır. ÜY + malzeme fiyatı önceliklidir, bulunamazsa global fiyat kullanılır; fiyatı olmayan malzeme toplamda 0 kabul edilmez.'
            else:note=('TESİS proje keşfi ve kaynak verilen miktarı proje bazındadır. MB51 fiili verilen miktarı doğrulanmış proje bağı olmadığından projelere paylaştırılmaz; depo MB51 hareketleri ayrı sekmededir.' if code=='T' else 'Kaynak Verilen keşif dosyasından gelir; MB51 fiili verilen ayrı gösterilir ve iki kez düşülmez. Fark = keşif - kaynak verilen; fiiliyle uyuşmayan kalemleri mutabakata alın.')
        else:
            # A MB51 depot movement has no proven project allocation in this index.
            # Never show whole-depot movements as if they belonged to the selected project.
            if code=='T' and project_norm:
                note='Seçili TESİS projesine özgü MB51 hareketleri doğrulanmış proje bağı bulunmadığı için gösterilmez. Depo bazında tüm hareketleri görmek için Proje filtresini Tüm Projeler yapın.'
                return {'workCode':code,'tab':tab,'rows':[],'monthlySpend':[],
                        'filters':{'plant':plant,'depot':depot,'projectNorm':project_norm,'query':query},
                        'page':1,'pageSize':size,'total':0,'pages':1,'note':note,'pricingMissing':0}
            # Draw depot scope from the maintained kesif work code; non-associated MB51 rows are excluded.
            allowed="SELECT DISTINCT dy FROM kesif WHERE work_code=? AND dy<>''"
            moves=list(mb51_reconciliation.MOVEMENTS) if tab=='given' else ['221','222','Z22']
            marks=','.join('?'*len(moves));where_m=[f"m.movement IN ({marks})",f'(m.dy IN ({allowed}) OR m.target_dy IN ({allowed}))' if tab=='given' else f'm.dy IN ({allowed})']
            args=moves+([code,code] if tab=='given' else [code])
            if depot:where_m.append('(m.dy=? OR m.target_dy=?)');args.extend([depot,depot])
            if plant:where_m.append('(m.plant=? OR m.target_plant=?)');args.extend([plant,plant])
            if query:where_m.append('(lower(m.material_code) LIKE ? OR lower(m.material_desc) LIKE ? OR lower(m.reservation) LIKE ? OR lower(m.doc) LIKE ?)');args.extend(['%'+query+'%']*4)
            mapping={'materialCode':'m.material_code','materialDesc':'m.material_desc','reservationNo':'m.reservation','documentNo':'m.doc','postingDate':'m.posting_date','unit':'m.uom','sourceDepot':'m.dy','targetDepot':'m.target_dy','rawQty':'m.qty','movement':'m.movement'}
            pieces,extra=filter_expr('',mapping)
            if pieces:where_m.extend(pieces);args.extend(extra)
            wc=' AND '.join(where_m)
            base=f'''FROM mb51 m WHERE {wc}'''
            order_key=mapping.get(sort_by,'m.posting_date')
            total=c.execute('SELECT COUNT(*) n '+base,args).fetchone()['n']
            rows=[dict(r) for r in c.execute(f'''SELECT m.doc documentNo,m.posting_date postingDate,m.movement movement,
                   m.material_code materialCode,m.material_desc materialDesc,m.qty rawQty,m.uom unit,m.plant plant,
                   m.dy sourceDepot,m.target_dy targetDepot,m.reservation reservationNo,m.amount_upb amount,m.id _eventId
                   {base} ORDER BY {order_key} {sort_dir},m.id DESC LIMIT ? OFFSET ?''',args+[size,(page-1)*size]).fetchall()]
            scope_where=['k.work_code=?'];scope_args=[code]
            if depot:scope_where.append('k.dy=?');scope_args.append(depot)
            if plant:scope_where.append('d.uy=?');scope_args.append(plant)
            work_depots={(str(x['uy']),str(x['dy'])) for x in c.execute(
                'SELECT DISTINCT d.uy,k.dy FROM kesif k JOIN depots d ON d.dy=k.dy WHERE '+' AND '.join(scope_where),scope_args)}
            event_cache={}
            for r in rows:
                mv=r['movement'];qty=abs(float(r['rawQty'] or 0))
                if tab=='given':
                    raw=c.execute('SELECT * FROM mb51 WHERE id=?',(r['_eventId'],)).fetchone()
                    r.update(mb51_reconciliation.report_event(c,raw,work_depots,event_cache))
                else:r['signedQty']=round(qty if mv in ('221','Z22') else -qty,3)
                r.pop('_eventId',None)
            for row in rows:
                if not str(row.get('materialDesc') or '').strip():
                    for table in ('mb52','mb51'):
                        found=c.execute(f"SELECT material_desc FROM {table} WHERE material_code=? AND TRIM(COALESCE(material_desc,''))<>'' ORDER BY id DESC LIMIT 1",(row['materialCode'],)).fetchone()
                        if found:row['materialDesc']=found['material_desc'];break
            if tab=='consumption':
                expense_rows=[dict(r) for r in c.execute('SELECT m.* '+base,args).fetchall()]
                monthly,_,_,_=indexed_engine.operations_aggregation.consumption(expense_rows,36)
                monthlySpend=[{'month':r['month'],'amount221':r['grossSpend'],
                    'amount222':None if r['reversal222'] is None else -r['reversal222'],
                    'amountZ22':r['returnZ22'],'netAmount':r['netSpend'],
                    'events':r['events'],'unknownCount':r['unknownCount']} for r in reversed(monthly)]
            note='Verilen detayı seçili üretim yeri/depo kapsamına göre doğrulanır; karşı stok bacakları ve doğrulanmış tekrarlar net miktara ikinci kez eklenmez. Doğrulanamayan miktarlar boş bırakılır ve gerekçesi gösterilir. Tüketim: 221/Z22 pozitif, 222 ters etki.'
    return {'workCode':code,'tab':tab,'rows':rows,'monthlySpend':monthlySpend,'filters':{'plant':plant,'depot':depot,'projectNorm':project_norm,'query':query},'page':page,'pageSize':size,'total':total,'pages':max(1,(total+size-1)//size),'note':note,'pricingMissing':sum(1 for r in rows if tab=='money' and r.get('unitPrice') is None)}


# FIX28O: read-only net monthly consumption quantities by unit and material.
# Canonical SAP sources and approved published datasets are never modified here.
def worktype_monthly_consumption(code,year,plant='',depot='',query=''):
    code=str(code or '').upper().strip();year=str(year or '').strip()
    plant=str(plant or '').strip();depot=str(depot or '').strip();query=str(query or '').strip().lower()
    if code not in ('B','K','L'):raise ValueError('Geçersiz iş türü.')
    if not (len(year)==4 and year.isdigit() and 2000<=int(year)<=2100):raise ValueError('Yıl YYYY olmalıdır.')
    conditions=["m.movement IN ('221','222','Z22')", 'm.posting_date >= ?', 'm.posting_date < ?',
       "m.dy IN (SELECT DISTINCT dy FROM kesif WHERE work_code=? AND dy<>'')"]
    args=[year+'-01-01',str(int(year)+1)+'-01-01',code]
    if plant: conditions.append('m.plant=?');args.append(plant)
    if depot: conditions.append('m.dy=?');args.append(depot)
    if query:
        conditions.append('(lower(m.material_code) LIKE ? OR lower(m.material_desc) LIKE ?)')
        args.extend(['%'+query+'%']*2)
    where=' AND '.join(conditions)
    # Each unit remains separate. 221 and Z22 are positive, 222 reverses.
    # These movement rules match the existing FIX28N consumption reporting.
    # Keep raw mb51.uom in the group key; resolve empty/MASTER_BASE units after fetch
    # so AD/M/KG do not collapse under a single «Birim Belirsiz» month total.
    sql=f'''SELECT substr(m.posting_date,1,7) month,
      m.material_code materialCode,MAX(NULLIF(TRIM(m.material_desc),'')) materialDesc,
      TRIM(COALESCE(m.uom,'')) rawUnit,
      ROUND(SUM(CASE WHEN m.movement='222' THEN -ABS(m.qty)
                     ELSE ABS(m.qty) END),3) qty,
      COUNT(*) events
      FROM mb51 m WHERE {where}
      GROUP BY substr(m.posting_date,1,7),m.material_code,TRIM(COALESCE(m.uom,''))
      ORDER BY month,materialCode,rawUnit'''
    with indexed_engine.connect(_active_index_db()) as c:
        rows=[dict(x) for x in c.execute(sql,args).fetchall()]
        uom_cache={}
        material_master=_work_material_master()
        for row in rows:
            row['unit']=_resolve_consumption_unit(
                c, row.get('materialCode'), row.get('rawUnit') or '', cache=uom_cache)
            if not row.get('materialDesc'):
                row['materialDesc']=material_master.get(str(row.get('materialCode') or ''),'')
            row.pop('rawUnit',None)
    # No apparent total across units; negative net totals are retained.
    monthly={f'{year}-{i:02d}':{'units':{},'materialCount':0,'events':0} for i in range(1,13)}
    for row in rows:
        code_key=str(row['month'])
        if code_key not in monthly:continue
        rec=monthly[code_key];unit=str(row['unit'] or 'Birim Belirsiz')
        rec['units'][unit]=round(rec['units'].get(unit,0)+float(row['qty'] or 0),3)
        rec['materialCount']+=1;rec['events']+=int(row['events'] or 0)
    return {'workCode':code,'year':year,'plant':plant,'depot':depot,'months':monthly,'rows':rows,
            'note':'MB51 kayıt tarihine göre 221/Z22 pozitif ve 222 ters net miktardır; boş MB51 birimi MB52/TANIMLAR/keşiften tamamlanır, farklı birimler toplanmaz. Kaynak/veri güncelliği ayrıca doğrulanmalıdır.'}

PROJECT_STATUS_PATH = APP_DIR/'data_v2'/'07_AUDIT'/'tesis_project_status.json'
PROJECT_STATUS_VALUES = ('AKTIF','TAMAMLANDI','IPTAL','REVIZE')

def load_project_status_state():
    data=_json_load(PROJECT_STATUS_PATH,{'projects':{},'events':[]})
    if not isinstance(data,dict):data={'projects':{},'events':[]}
    data.setdefault('projects',{});data.setdefault('events',[]);return data

def project_key(depot,code,name=''):
    return f"{str(depot or '').strip()}|{str(code or '').strip()}|{str(name or '').strip()}"

def project_lifecycle_snapshot():
    data=load_project_status_state();return {'items':list(data.get('projects',{}).values()),'events':list(reversed(data.get('events',[])))[:500]}

def update_project_lifecycle(payload,actor='DATA_MANAGER'):
    depot=str(payload.get('depot') or '').strip();code=str(payload.get('projectCode') or '').strip();name=str(payload.get('projectName') or '').strip();status=str(payload.get('status') or '').upper().strip();reason=str(payload.get('reason') or '').strip()
    if not depot or not (code or name):raise ValueError('Depo ve proje bilgisi gereklidir.')
    if status not in PROJECT_STATUS_VALUES:raise ValueError('Geçersiz proje durumu.')
    if status in ('IPTAL','REVIZE') and not reason:raise ValueError('İptal/Revize işlemlerinde açıklama zorunludur.')
    data=load_project_status_state();canonical=project_key(depot,code,name);existing_key=canonical
    if canonical not in data['projects']:
        for ek,ex in list(data['projects'].items()):
            ed=str(ex.get('depot') or '');ec=str(ex.get('projectCode') or '').strip();en=str(ex.get('projectName') or '').strip()
            if depot not in ed:continue
            if (code and ec==code) or (name and en==name):existing_key=ek;break
    base=data['projects'].get(existing_key) or {};old=base.get('status') or 'AKTIF';now=datetime.now().astimezone().isoformat()
    def same_project_event(e):
        ed=str(e.get('depot') or '');ec=str(e.get('projectCode') or '').strip();en=str(e.get('projectName') or '').strip()
        return depot in ed and ((code and ec==code) or (name and en==name))
    rev=sum(1 for e in data['events'] if same_project_event(e))+1
    item={'key':canonical,'depot':depot,'projectCode':code,'projectName':name,'status':status,'reason':reason,'revision':rev,'updatedAt':now,'updatedBy':actor}
    if existing_key!=canonical:data['projects'].pop(existing_key,None)
    data['projects'][canonical]=item;event={**item,'previousStatus':old,'previousKey':existing_key if existing_key!=canonical else ''};data['events'].append(event);_json_save(PROJECT_STATUS_PATH,data)
    DATA_ARCH_V2.audit('PROJECT','PROJECT_STATUS_CHANGED',actor,'TESIS_PROJECT',canonical,event)
    nd=_notif_state();_notif_upsert(nd,'PROJECT-CHANGE-'+hashlib.sha1(canonical.encode('utf-8')).hexdigest()[:12],f'TESİS proje durumu değişti: {status}',f'{depot} • {name or code} projesi {old} durumundan {status} durumuna geçti.','WARNING' if status in ('IPTAL','REVIZE') else 'INFO','PROJE',{'depot':depot,'projectCode':code,'projectName':name,'previousStatus':old,'status':status,'reason':reason},[{'label':'TESİS ekranına git','action':'OPEN_TESIS','depot':depot}]);_save_notif_state(nd)
    return item

def operations_archive_snapshot(months=36):
    try:ops=indexed_engine.operations_metrics(_active_index_db(),'',months,None)
    except Exception:ops={'monthlySpend':[],'monthlyByDepot':[],'currentMonthByDepot':[]}
    life=project_lifecycle_snapshot();records=control_records_snapshot('', '', '', '', 1, 500)
    return {'monthlySpend':ops.get('monthlySpend') or [],'monthlyByDepot':ops.get('monthlyByDepot') or [],'projectEvents':life.get('events') or [],'controls':records.get('items') or [],'note':'Arşiv görünümü salt okunurdur; depo bazlı harcama, proje durum olayları ve kontrol kayıtları fiziksel olarak silinmez.'}


CLIENT_LOCK = threading.Lock()
CLIENT_STATE = {'seen': False, 'last': 0.0, 'close_requested': None}
# Browser background timer throttling must never terminate the local service.
# The service now closes only after an explicit client-close signal.
CLOSE_GRACE_SECONDS = 30.0

def mark_client_alive():
    now = time.monotonic()
    with CLIENT_LOCK:
        CLIENT_STATE['seen'] = True
        CLIENT_STATE['last'] = now
        CLIENT_STATE['close_requested'] = None

def mark_client_close():
    now = time.monotonic()
    with CLIENT_LOCK:
        CLIENT_STATE['seen'] = True
        CLIENT_STATE['close_requested'] = now

def client_watchdog(httpd):
    while True:
        time.sleep(1.0)
        now = time.monotonic()
        with CLIENT_LOCK:
            seen = CLIENT_STATE['seen']
            last = CLIENT_STATE['last']
            close_at = CLIENT_STATE['close_requested']
        if not seen:
            continue
        should_close = False
        if close_at is not None and last <= close_at and now - close_at >= CLOSE_GRACE_SECONDS:
            should_close = True
        if should_close:
            try:
                httpd.shutdown()
            except Exception:
                pass
            return



# -------------------- V3.12 Parquet + indeksli veri motoru --------------------
_ENGINE_BUILD_STATE={'building':False,'startedAt':'','finishedAt':'','error':''}
_ENGINE_BUILD_STATE_LOCK=threading.RLock()

def _engine_build_state():
    with _ENGINE_BUILD_STATE_LOCK:
        state=dict(_ENGINE_BUILD_STATE)
    # Tanı canlı ilerleme (okuma/index/yazma) — Ctrl+Q poll.
    try:
        prog=indexed_engine.get_build_progress()
    except Exception:
        prog={}
    if prog:
        state['progress']=prog
    return state

def _start_engine_rebuild_background(sources):
    # Veri Yenile butonu buyuk CSV/Parquet rebuild'ini beklemez. Tek bir
    # arka plan build'i calisir; mevcut saglikli indeks build tamamlanana kadar
    # sorgulara hizmet vermeye devam eder.
    # Sessiz accept’ler rebuild bitene kadar kuyrukta bekler (Halit INDEX_BUILDING).
    with _ENGINE_BUILD_STATE_LOCK:
        if _ENGINE_BUILD_STATE.get('building'):
            return False
        _ENGINE_BUILD_STATE.update({'building':True,'startedAt':time.strftime('%Y-%m-%dT%H:%M:%S'),'finishedAt':'','error':''})
    try:
        indexed_engine.set_build_progress(phase='index', source='INDEX', detail='INDEX başlıyor', active=True)
    except Exception:
        pass
    snap=sources
    def worker():
        try:
            _rebuild_engine(snap)
            err=''
        except Exception as exc:
            err=str(exc)
        finally:
            try:indexed_engine.clear_build_progress()
            except Exception:pass
            with _ENGINE_BUILD_STATE_LOCK:
                _ENGINE_BUILD_STATE.update({'building':False,'finishedAt':time.strftime('%Y-%m-%dT%H:%M:%S'),'error':err})
            _schedule_silent_accept_drain(delay_sec=0.3)
    threading.Thread(target=worker,name='talep-engine-rebuild',daemon=True).start()
    return True

def _active_index_db():
    return indexed_engine.active_index_db(APP_DIR)

def _engine_snapshot(sources=None, *, light:bool=False):
    """Engine status for API responses.

    light=True (monitor stamp-only): skip full index SHA + source quick_hash + SQLite
    quality re-query so polls stay fast while INDEX rebuild / GIL work runs.
    """
    global _ENGINE_LAST_ERROR
    if sources is None:
        _,sources,_=source_snapshot_cached(force=False, light=True) if light else source_snapshot_cached(force=False)
    try:
        state=indexed_engine.active_build_state(
            APP_DIR, sources or {},
            verify_integrity=not light,
            signature=not light,
        )
        # Fast boot: if local Index MISSING/CORRUPT, seed from 0-Database/KAYNAK_INDEKS once
        # before cold UNC rebuild. Never opens shared writable SQLite.
        if (not light) and not state.get('usable'):
            seed=_ensure_central_index_seed()
            if seed.get('seeded'):
                state=indexed_engine.active_build_state(APP_DIR,sources or {})
                state['centralSeed']=seed
            else:
                state['centralSeed']=seed
        else:
            seed=_CENTRAL_SEED_STATE.get('result') or {}
            if seed:
                state['centralSeed']=seed
            if not state.get('seededFromCentral'):
                # Reflect pointer flag even when seed ran in a prior process.
                try:
                    b=indexed_engine.resolve_active_build(APP_DIR)
                    state['seededFromCentral']=bool(b.get('seeded_from_central'))
                except Exception:
                    pass
        build_state=_engine_build_state()
        if build_state.get('building') and not state.get('sourceIndexMatch'):
            state['status']='REBUILDING'
        elif build_state.get('error') and not state.get('ready'):
            state['status']='FAILED'
        idx=Path(state.get('indexDb') or (indexed_engine.storage_root(APP_DIR)/'talep_index.sqlite'))
        if light:
            # Manifest quality already on state; avoid SQLite open during soft polls.
            quality=state.get('quality') or {'level':'NORMAL','critical':0,'warning':0,'findingTypes':0,'findings':[]}
        else:
            quality=indexed_engine.quality_summary(idx) if state.get('usable') else {'level':'CRITICAL','critical':1,'warning':0,'findingTypes':1,'findings':[]}
        return {
            **state,
            'engine':'PARQUET_SQLITE_INDEX',
            'indexExists':idx.exists(),
            'manifestExists':bool(state.get('manifestPath') and Path(state.get('manifestPath')).exists()),
            'lastError':state.get('lastError') or _ENGINE_LAST_ERROR,
            'quality':quality,
            **build_state,
        }
    except Exception as exc:
        _ENGINE_LAST_ERROR=str(exc)
        return {'ready':False,'usable':False,'status':'FAILED','engine':'PARQUET_SQLITE_INDEX','indexDb':str(indexed_engine.storage_root(APP_DIR)/'talep_index.sqlite'),'indexExists':False,'manifestExists':False,'parquetRoot':str(PARQUET_ROOT),'sourceDigest':'','indexSourceDigest':'','sourceIndexMatch':False,'lastError':str(exc),**_engine_build_state()}


def _rebuild_engine(sources=None, changed_sources=None, row_diffs=None):
    global _ENGINE_LAST_ERROR,_ENGINE_LAST_BUILD
    with _ENGINE_BUILD_LOCK:
        if sources is None:
            # Prefer cached/ACTIVE; do not block rebuild start on UNC force.
            _,sources,missing=source_snapshot_cached(force=False, light=True)
            if missing:
                _,sources,missing=source_snapshot_cached(force=False, light=False)
            if missing:
                raise RuntimeError('Eksik kaynak bulundu: '+', '.join(missing))
        sources=_normalize_kesif_roles_in_sources(sources or {})
        try:
            result=indexed_engine.build_engine(
                APP_DIR, sources or {}, build_parquet=True,
                changed_sources=changed_sources, row_diffs=row_diffs)
            _ENGINE_LAST_BUILD=result
            _ENGINE_LAST_ERROR=''
            try:
                state=indexed_engine.active_build_state(APP_DIR,sources or {})
                DATA_ARCH_V2.record_index_build({**state,'status':'ACTIVE','startedAt':time.strftime('%Y-%m-%dT%H:%M:%S',time.localtime(result.get('started_at') or time.time())),'finishedAt':time.strftime('%Y-%m-%dT%H:%M:%S')})
                DATA_ARCH_V2.audit('INDEX','ACTIVE_SWITCH','SYSTEM','INDEX_BUILD',state.get('buildId',''),{'sourceDigest':state.get('sourceDigest'),'quality':state.get('quality'),'incremental':result.get('incremental'),'rowDiffs':row_diffs or {}})
            except Exception:
                pass
            # Merkez salt-okunur indeks snapshot (yazılabilir ortak SQLite yok).
            try:
                cfg = load_config()
                if central_index_snapshot.enabled(cfg):
                    root = Path(str(cfg.get('shared_record_root') or ''))
                    rel = str(cfg.get('central_index_rel') or central_index_snapshot.REL_DIR)
                    central_index_snapshot.publish_in_background(APP_DIR, root, rel=rel)
            except Exception:
                pass
            # Eski RAM önbellekleri yeni indeksle karışmasın.
            with _FAST_CACHE_LOCK:
                _FAST_CACHE.clear()
            with _KESIF_CONTEXT_LOCK:
                _KESIF_CONTEXT_CACHE.clear()
            return result
        except Exception as exc:
            _ENGINE_LAST_ERROR=str(exc)
            try:indexed_engine.clear_build_progress()
            except Exception:pass
            raise


def _local_index_maintenance(action):
    if not _ENGINE_BUILD_LOCK.acquire(blocking=False):
        raise ValueError('Başka bir indeks işlemi sürüyor. Tamamlanınca tekrar deneyin.')
    try:
        if os.environ.get('TALEP_INDEX_ROOT'):
            raise ValueError('Veri bakımı standart yerel indeks klasöründe çalışır.')
        if action == 'reset':
            _, sources, missing = source_snapshot_cached(force=True)
            if missing:
                raise ValueError('İndeks için kaynak eksik: ' + ', '.join(missing))
            previous = indexed_engine.current_signature(sources)
            result = _rebuild_engine(sources)
            return {'message': 'Yerel indeks yeniden oluşturuldu.', 'buildId': result['build_id'],
                    'sourceDigest': previous['digest']}
        root = indexed_engine.storage_root(APP_DIR)
        active = indexed_engine.resolve_active_build(APP_DIR)
        builds, parquet = root / 'builds', root / 'parquet' / 'BUILDS'
        def redirected(path):
            return path.is_symlink() or getattr(path, 'is_junction', lambda: False)()

        for directory in (root, builds, root / 'parquet', parquet):
            if redirected(directory):
                raise ValueError('Yerel indeks klasörü bir yönlendirme içeriyor.')
        candidates = []
        for build in builds.iterdir() if builds.is_dir() else ():
            if (not re.fullmatch(r'IDX-\d{8}T\d{6}-[a-f0-9]{10}(?:-[a-f0-9]{12})?', build.name)
                    or build.name == active.get('build_id') or redirected(build)
                    or not build.is_dir() or (build / 'INDEX_MANIFEST.json').exists()
                    or time.time() - build.stat().st_mtime < 86400):
                continue
            companion = parquet / build.name
            protected = [Path(active[key]).resolve() for key in ('indexDb','manifestPath','parquetRoot')
                         if active.get(key)]
            if any(path.is_relative_to(build.resolve()) or path.is_relative_to(companion.resolve())
                   for path in protected):
                continue
            if redirected(companion):
                continue
            candidates.append((build, companion))
        if action == 'preview':
            return {'count': len(candidates), 'items': [build.name for build, _ in candidates]}
        for build, companion in candidates:
            if companion.is_dir():
                shutil.rmtree(companion)
            shutil.rmtree(build)
        return {'message': f'{len(candidates)} yarım kalmış yerel indeks temizlendi.'}
    finally:
        _ENGINE_BUILD_LOCK.release()


def _engine_ready_now(sources=None):
    # Yeni kaynak build edilirken mevcut doğrulanmış ACTIVE indeks sorgulara hizmet etmeye devam eder.
    return bool(_engine_snapshot(sources).get('usable'))

# -------------------- V3.11 hızlı veri motoru --------------------
# CSV dosyaları kaynak olmaya devam eder. Büyük tablolar tarayıcıya komple
# gönderilmez; Python servisi satırları bir kez normalize eder ve ekranlara
# filtrelenmiş/sayfalanmış sonuç döndürür.
_FAST_CACHE = {}
_FAST_CACHE_LOCK = threading.RLock()
_BOOK_CACHE = {}
_BOOK_CACHE_LOCK = threading.RLock()

def _source_info(source):
    cfg,sources,_=source_snapshot_cached(force=False)
    return (sources or {}).get(source)

def _source_fingerprint(source):
    info=_source_info(source) or {}
    files=info.get('files') or []
    return '|'.join(f"{x.get('path','')}:{x.get('size',0)}:{x.get('lastModified',0)}:{x.get('role','')}" for x in files)

def _open_public_csv(file_info):
    path=Path(file_info['path'])
    with path.open('rb') as fh: raw_sample=fh.read(262144)
    enc=_detect_encoding_bytes(raw_sample)
    return path.open('r',encoding=enc,errors='replace',newline='')

def _source_book_fast(source):
    fp=_source_fingerprint(source); cache_key=(source,fp)
    with _BOOK_CACHE_LOCK:
        if cache_key in _BOOK_CACHE:return _BOOK_CACHE[cache_key]
    info=_source_info(source)
    if not info: raise FileNotFoundError(f'{source} CSV kaynağı bulunamadı')
    book={}
    for idx,f in enumerate(info.get('files') or []):
        rows=[]
        with _open_public_csv(f) as fh:
            reader=csv.reader(fh,delimiter=f.get('delimiter') or ';')
            start=max(0,int(f.get('headerRow') or 0))
            for i,row in enumerate(reader):
                if i<start: continue
                if any(str(v or '').strip() for v in row): rows.append(row)
        name=str(f.get('sheet') or f.get('role') or source or f'CSV_{idx+1}')
        base=name; n=2
        while name in book:
            name=f'{base}__{n}'; n+=1
        book[name]=rows
    with _BOOK_CACHE_LOCK:
        # Aynı kaynak için eski fingerprint cache'lerini temizle.
        for k in list(_BOOK_CACHE):
            if k[0]==source and k!=cache_key:_BOOK_CACHE.pop(k,None)
        _BOOK_CACHE[cache_key]=book
    return book

_KESIF_CONTEXT_CACHE = {}
_KESIF_CONTEXT_LOCK = threading.RLock()


def _kesif_context_rows(dy, materials):
    dy=str(dy or '').strip()
    material_set={str(x or '').strip() for x in (materials or []) if str(x or '').strip()}
    if not dy or not material_set:return []
    if _engine_ready_now():
        return indexed_engine.kesif_context(_active_index_db(),dy,sorted(material_set))
    fp=_source_fingerprint('KESIFLER')
    cache_key=(fp,dy,tuple(sorted(material_set)))
    with _KESIF_CONTEXT_LOCK:
        cached=_KESIF_CONTEXT_CACHE.get(cache_key)
        if cached is not None:return cached
    info=_source_info('KESIFLER')
    if not info:raise FileNotFoundError('KESIFLER CSV kaynağı bulunamadı')
    agg={}
    for f in info.get('files') or []:
        code=indexed_engine.kesif_file_role(f)
        with _open_public_csv(f) as fh:
            reader=csv.reader(fh,delimiter=f.get('delimiter') or ';')
            start=max(0,int(f.get('headerRow') or 0));headers=None;idx={}
            for i,row in enumerate(reader):
                if i<start:continue
                if headers is None:
                    headers=row
                    idx={g:_idx_for(headers,g) for g in ('depot_code','storage','material','project_name','planned','group_no','group_desc','company','work_type')}
                    continue
                if not any(str(v or '').strip() for v in row):continue
                row_dy=str(_cell(row,idx.get('depot_code',-1)) or _cell(row,idx.get('storage',-1))).strip()
                if row_dy!=dy:continue
                mat=str(_cell(row,idx.get('material',-1))).strip()
                if mat not in material_set:continue
                row_code=code or _work_code(_cell(row,idx.get('work_type',-1)))
                if row_code not in ('T','K','B','L'):
                    for col in ('group_desc','project_name'):
                        row_code=indexed_engine.kesif_role_from_text(_cell(row,idx.get(col,-1)))
                        if row_code in ('T','K','B','L'):break
                if row_code not in ('T','K','B','L'):continue
                project=str(_cell(row,idx.get('project_name',-1))).strip() if row_code=='T' else ''
                k=(row_code,row_dy,project,mat) if row_code=='T' else (row_code,row_dy,'',mat)
                a=agg.setdefault(k,{'workCode':row_code,'dy':row_dy,'projectName':project,'materialCode':mat,'planned':0.0,'given':0.0,'rowCount':0,'groupNo':'','groupDesc':'','contractor':''})
                a['planned']+=_number(_cell(row,idx.get('planned',-1)))
                a['rowCount']+=1
                if not a['groupNo']:a['groupNo']=str(_cell(row,idx.get('group_no',-1))).strip()
                if not a['groupDesc']:a['groupDesc']=str(_cell(row,idx.get('group_desc',-1))).strip()
                if not a['contractor']:a['contractor']=str(_cell(row,idx.get('company',-1))).strip()
    rows=[]
    for a in agg.values():
        a['given']=0.0
        a['remaining']=a['planned']
        rows.append(a)
    rows.sort(key=lambda x:(x['workCode'],x['dy'],x['projectName'].casefold(),x['materialCode']))
    with _KESIF_CONTEXT_LOCK:
        # Eski kaynak sürümüne ait context önbelleğini temizle.
        for k in list(_KESIF_CONTEXT_CACHE):
            if k[0]!=fp:_KESIF_CONTEXT_CACHE.pop(k,None)
        _KESIF_CONTEXT_CACHE[cache_key]=rows
    return rows


def _idx_for(headers, group):
    aliases=FIELD_ALIASES.get(group,set())
    for i,h in enumerate(headers):
        if _norm_header(h) in aliases:return i
    return -1

def _cell(row, idx):
    return row[idx] if idx>=0 and idx<len(row) else ''

def _number(v):
    if isinstance(v,(int,float)):return float(v)
    t=str(v or '').strip().replace(' ','')
    if not t:return 0.0
    if ',' in t and '.' in t:
        if t.rfind(',')>t.rfind('.'):
            t=t.replace('.','').replace(',','.')
        else:
            t=t.replace(',','')
    elif ',' in t:
        t=t.replace(',','.')
    elif '.' in t and re.fullmatch(r'[+-]?\d{1,3}(?:\.\d{3})+',t):
        # SAP/TR biçiminde nokta binlik ayırıcıdır: 1.106 -> 1106.
        t=t.replace('.','')
    try:return float(t)
    except Exception:return 0.0

def _norm_search(v):
    return _norm_header(v)

def _normalized_rows(source):
    fp=_source_fingerprint(source); key=('rows',source,fp)
    with _FAST_CACHE_LOCK:
        if key in _FAST_CACHE:return _FAST_CACHE[key]
    info=_source_info(source)
    if not info: raise FileNotFoundError(f'{source} CSV kaynağı bulunamadı')
    out=[]
    for f in info.get('files') or []:
        with _open_public_csv(f) as fh:
            reader=csv.reader(fh,delimiter=f.get('delimiter') or ';')
            start=max(0,int(f.get('headerRow') or 0)); headers=None; indexes={}
            for i,row in enumerate(reader):
                if i<start:continue
                if headers is None:
                    headers=row
                    wanted=('material_doc','doc_date','movement','material','material_desc','material_group','material_group_desc','qty','uom','plant','storage','storage_desc','reservation','total_value','unrestricted','unrestricted_value','valuation_type','guarantee_main','guarantee_cash','guarantee_manual','z98_stock_value','z98_available','depot_code','group_no','group_desc','company','project_name','planned','given','remaining','work_type')
                    indexes={g:_idx_for(headers,g) for g in wanted}
                    if source=='ZMM098':
                        preferred=_norm_header('Rez.Yapılabilir Tutar (Açık Rez.Dahil)')
                        for j,h in enumerate(headers):
                            if _norm_header(h)==preferred:indexes['z98_available']=j;break
                    continue
                if not any(str(v or '').strip() for v in row):continue
                if source=='MB51':
                    d={'doc':str(_cell(row,indexes['material_doc'])).strip(),'date':str(_cell(row,indexes['doc_date'])).strip(),'movement':str(_cell(row,indexes['movement'])).strip(),'materialCode':str(_cell(row,indexes['material'])).strip(),'materialDesc':str(_cell(row,indexes['material_desc'])).strip(),'materialGroup':str(_cell(row,indexes['material_group'])).strip(),'materialGroupDesc':str(_cell(row,indexes['material_group_desc'])).strip(),'qty':_number(_cell(row,indexes['qty'])),'uom':str(_cell(row,indexes['uom'])).strip(),'plant':str(_cell(row,indexes['plant'])).strip(),'dy':str(_cell(row,indexes['storage'])).strip(),'reservation':str(_cell(row,indexes['reservation'])).strip()}
                    if d['materialCode'] or d['doc']:out.append(d)
                elif source=='MB52':
                    q=_number(_cell(row,indexes['unrestricted'])); tv=_number(_cell(row,indexes['total_value']))
                    d={'plant':str(_cell(row,indexes['plant'])).strip(),'dy':str(_cell(row,indexes['storage'])).strip(),'dyDesc':str(_cell(row,indexes['storage_desc'])).strip(),'materialGroup':str(_cell(row,indexes['material_group'])).strip(),'materialGroupDesc':str(_cell(row,indexes['material_group_desc'])).strip(),'materialCode':str(_cell(row,indexes['material'])).strip(),'materialDesc':str(_cell(row,indexes['material_desc'])).strip(),'qty':q,'uom':str(_cell(row,indexes['uom'])).strip(),'totalValue':tv,'valuationType':str(_cell(row,indexes['valuation_type'])).strip()}
                    if d['materialCode'] and d['dy']:out.append(d)
                elif source=='ZMM098':
                    d={'uy':str(_cell(row,indexes['plant'])).strip(),'dy':str(_cell(row,indexes['storage'])).strip(),'dyDesc':str(_cell(row,indexes['storage_desc'])).strip(),'main':_number(_cell(row,indexes['guarantee_main'])),'cash':_number(_cell(row,indexes['guarantee_cash'])),'manual':_number(_cell(row,indexes['guarantee_manual'])),'stockValue':_number(_cell(row,indexes['z98_stock_value'])),'available':_number(_cell(row,indexes['z98_available']))}
                    if d['uy'] and d['dy']:out.append(d)
                elif source=='KESIFLER':
                    file_role=indexed_engine.kesif_file_role(f)
                    code=file_role if file_role in ('T','K','B','L') else _work_code(_cell(row,indexes['work_type']))
                    if code not in ('T','K','B','L'):
                        for col in ('group_desc','project_name'):
                            code=indexed_engine.kesif_role_from_text(_cell(row,indexes[col]))
                            if code in ('T','K','B','L'):break
                    if code not in ('T','K','B','L'):continue
                    planned=_number(_cell(row,indexes['planned']))
                    sheet=str(f.get('sheet') or '')
                    if sheet.upper() in ('','KESIFLER','KESIF_DATA','KESIF_TANIMSIZ','KESIF_KARMA'):
                        sheet=_sheet_name('KESIFLER',code,Path(f.get('path') or ''))
                    d={'workCode':code,'sheet':sheet,'rowNo':i+1,'dy':str(_cell(row,indexes['depot_code'])).strip() or str(_cell(row,indexes['storage'])).strip(),'groupNo':str(_cell(row,indexes['group_no'])).strip(),'groupDesc':str(_cell(row,indexes['group_desc'])).strip(),'contractor':str(_cell(row,indexes['company'])).strip(),'project':str(_cell(row,indexes['project_name'])).strip(),'materialCode':str(_cell(row,indexes['material'])).strip(),'materialDesc':str(_cell(row,indexes['material_desc'])).strip(),'uom':str(_cell(row,indexes['uom'])).strip(),'planned':planned,'given':0.0,'remaining':planned}
                    if d['materialCode']:out.append(d)
    # Arama metnini bir kez üret; her tuş vuruşunda tekrar normalize etme.
    if source=='MB51':
        for d in out:d['_s']=_norm_search(' '.join(str(d.get(x,'')) for x in ('doc','date','movement','materialCode','materialDesc','materialGroup','materialGroupDesc','plant','dy','reservation')))
    elif source=='MB52':
        for d in out:d['_s']=_norm_search(' '.join(str(d.get(x,'')) for x in ('plant','dy','dyDesc','materialGroup','materialGroupDesc','materialCode','materialDesc','valuationType')))
    elif source=='ZMM098':
        for d in out:d['_s']=_norm_search(' '.join(str(d.get(x,'')) for x in ('uy','dy','dyDesc')))
    elif source=='KESIFLER':
        for d in out:d['_s']=_norm_search(' '.join(str(d.get(x,'')) for x in ('dy','groupNo','groupDesc','contractor','project','materialCode','materialDesc')))
    with _FAST_CACHE_LOCK:
        for k in list(_FAST_CACHE):
            if len(k)>=3 and k[0]=='rows' and k[1]==source and k!=key:_FAST_CACHE.pop(k,None)
        _FAST_CACHE[key]=out
    return out

def _mb51_scope():
    fp=_source_fingerprint('MB51');key=('scope','MB51',fp)
    with _FAST_CACHE_LOCK:
        if key in _FAST_CACHE:return _FAST_CACHE[key]
    rows=_normalized_rows('MB51');depots=set();pairs=set();group_by_material={}
    for r in rows:
        plant=str(r.get('plant') or '');dy=str(r.get('dy') or '')
        if dy:depots.add((plant,dy));depots.add(('',dy))
        token=str(r.get('materialGroup') or '').strip() or _norm_header(r.get('materialGroupDesc') or '')
        mc=str(r.get('materialCode') or '')
        if mc and token and mc not in group_by_material:group_by_material[mc]=(str(r.get('materialGroup') or ''),str(r.get('materialGroupDesc') or ''),token)
        if dy and token:pairs.add((plant,dy,token));pairs.add(('',dy,token))
    value={'depots':depots,'pairs':pairs,'groupByMaterial':group_by_material,'hasGroups':bool(pairs),'count':len(rows)}
    with _FAST_CACHE_LOCK:_FAST_CACHE[key]=value
    return value

def _paged(items,page,page_size):
    total=len(items);page_size=max(25,min(500,int(page_size or 100)));pages=max(1,(total+page_size-1)//page_size);page=max(1,min(int(page or 1),pages));start=(page-1)*page_size
    return items[start:start+page_size],total,page,pages,page_size

# Hız paketi adım 3 / [14]: ZMM048/MB52/ZMM098 IndexedDB book yok — indeks + /api/grid.
BOOK_DEFERRED_SOURCES=frozenset({'KESIFLER','ZMM048','MB52','ZMM098','MB51'})
INDEX_DECISION_SOURCES=frozenset({'ZMM048','MB52','ZMM098'})

def _grid_snapshot(view,query):
    q=_norm_search(query.get('q',''));page=int(query.get('page',1) or 1);size=int(query.get('pageSize',100) or 100)
    cols=json.loads(query.get('columnFilters') or '{}');sort_by=query.get('sortBy','');sort_dir=query.get('sortDir','asc')
    if _engine_ready_now():
        rawq=str(query.get('q','') or '')
        if view=='movements':return indexed_engine.grid_movements(_active_index_db(),rawq,page,size,cols,sort_by,sort_dir)
        if view=='guarantee':return indexed_engine.grid_guarantee(_active_index_db(),rawq,page,size,cols,sort_by,sort_dir)
        if view=='stocks':return indexed_engine.grid_stocks(_active_index_db(),rawq,page,size,str(query.get('scope') or 'mb51_group'),cols,sort_by,sort_dir)
        if view=='kesif':return indexed_engine.grid_kesif(_active_index_db(),rawq,page,size,str(query.get('type') or 'T'),str(query.get('status') or ''),str(query.get('depot') or ''),cols,sort_by,sort_dir)
        if view=='reservations':return indexed_engine.grid_reservations(_active_index_db(),rawq,page,size,cols,sort_by,sort_dir)
        if view=='decision':
            src=str(query.get('source') or '').upper().strip()
            if src not in INDEX_DECISION_SOURCES:
                raise ValueError('decision view source ZMM048/MB52/ZMM098 olmalı')
            return indexed_engine.decision_dataset(_active_index_db(),src)
    if cols or sort_by:
        raise ValueError('Tüm veri üzerinde sütun filtresi için SQLite indeksi hazır olmalı; indeks oluşturulmadan eksik filtre uygulanmaz.')
    if view=='movements':
        rows=_normalized_rows('MB51');filtered=[r for r in rows if not q or q in r.get('_s','')]
        shown,total,page,pages,size=_paged(filtered,page,size)
        return {'rows':[{k:v for k,v in r.items() if k!='_s'} for r in shown],'total':total,'page':page,'pages':pages,'pageSize':size,'source':'MB51'}
    if view=='guarantee':
        rows=_normalized_rows('ZMM098');filtered=[r for r in rows if not q or q in r.get('_s','')]
        shown,total,page,pages,size=_paged(filtered,page,size)
        return {'rows':[{k:v for k,v in r.items() if k!='_s'} for r in shown],'total':total,'page':page,'pages':pages,'pageSize':size,'source':'ZMM098'}
    if view=='stocks':
        rows=_normalized_rows('MB52');scope=str(query.get('scope') or 'mb51_group');scope_info=None;note='';scope_label='Tüm MB52 stokları'
        if scope!='all':
            scope_info=_mb51_scope();scope_label='MB51 Depo + Mal Grubu' if scope=='mb51_group' else 'MB51 Depoları / Tüm Mal Grupları'
        filtered=[]
        for r in rows:
            x=dict(r);fallback=(scope_info or {}).get('groupByMaterial',{}).get(x.get('materialCode'),('','','')) if scope_info else ('','','')
            x['displayMaterialGroup']=x.get('materialGroup') or fallback[0];x['displayMaterialGroupDesc']=x.get('materialGroupDesc') or fallback[1]
            if scope_info:
                plant=str(x.get('plant') or '');dy=str(x.get('dy') or '')
                if scope=='mb51_depot' and (plant,dy) not in scope_info['depots'] and ('',dy) not in scope_info['depots']:continue
                if scope=='mb51_group':
                    token=str(x.get('displayMaterialGroup') or '').strip() or _norm_header(x.get('displayMaterialGroupDesc') or '')
                    if scope_info['hasGroups']:
                        if not token or ((plant,dy,token) not in scope_info['pairs'] and ('',dy,token) not in scope_info['pairs']):continue
                    elif (plant,dy) not in scope_info['depots'] and ('',dy) not in scope_info['depots']:continue
            if q and q not in _norm_search(' '.join(str(x.get(k,'')) for k in ('plant','dy','dyDesc','displayMaterialGroup','displayMaterialGroupDesc','materialCode','materialDesc','valuationType'))):continue
            x.pop('_s',None);filtered.append(x)
        shown,total,page,pages,size=_paged(filtered,page,size)
        return {'rows':shown,'total':total,'page':page,'pages':pages,'pageSize':size,'source':'MB52','scopeLabel':scope_label,'note':note}
    if view=='kesif':
        code=str(query.get('type') or 'T').upper();status=str(query.get('status') or '');depot=str(query.get('depot') or '')
        rows=[dict(r) for r in _normalized_rows('KESIFLER') if str(r.get('workCode') or '').upper()==code]
        counts=Counter();known_dep=set()
        for r in rows:
            dup=(str(r.get('dy') or ''), _norm_header(r.get('project') or ''), str(r.get('materialCode') or '')) if code=='T' else (str(r.get('dy') or ''),str(r.get('materialCode') or ''))
            r['_dupkey']=dup;counts[dup]+=1;known_dep.add(str(r.get('dy') or ''))
        positive=zero=negative=mismatch=duplicate_rows=0;project_names=set();filtered=[]
        for r in rows:
            r['mismatch']=abs((float(r.get('planned') or 0)-float(r.get('given') or 0))-float(r.get('remaining') or 0))>0.001
            r['duplicate']=counts[r['_dupkey']]>1;r['issue']=r['mismatch'] or float(r.get('remaining') or 0)<0 or r['duplicate']
            rem=float(r.get('remaining') or 0)
            if rem>0:positive+=1
            elif rem<0:negative+=1
            else:zero+=1
            if r['mismatch']:mismatch+=1
            if r['duplicate']:duplicate_rows+=1
            if code=='T' and r.get('project'):project_names.add((r.get('dy'),_norm_header(r.get('project'))))
            if q and q not in r.get('_s',''):continue
            if depot and str(r.get('dy') or '')!=depot:continue
            if status=='issues' and not r['issue']:continue
            if status=='negative' and not rem<0:continue
            if status=='mismatch' and not r['mismatch']:continue
            if status=='duplicate' and not r['duplicate']:continue
            if status=='positive' and not rem>0:continue
            if status=='zero' and rem!=0:continue
            r.pop('_s',None);r.pop('_dupkey',None);filtered.append(r)
        shown,total,page,pages,size=_paged(filtered,page,size)
        stats={'rows':len(rows),'projects':len(project_names),'depots':len(known_dep),'positive':positive,'zero':zero,'negative':negative,'mismatch':mismatch,'duplicateRows':duplicate_rows,'duplicateKeys':sum(1 for v in counts.values() if v>1),'issues':sum(1 for r in rows if r.get('issue'))}
        return {'rows':shown,'total':total,'page':page,'pages':pages,'pageSize':size,'source':'KESIFLER','stats':stats,'depots':sorted(x for x in known_dep if x)}
    raise ValueError('Geçersiz grid görünümü')

class Handler(BaseHTTPRequestHandler):
    server_version = 'TalepKontrolCurrent/1.0.0'

    def log_message(self, fmt, *args):
        return

    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False, default=str).encode('utf-8', errors='replace')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path):
        try:
            body = path.read_bytes()
        except Exception as exc:
            return self._send_json({'ok': False, 'error': str(exc)}, 500)
        mime = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
        self.send_response(200)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self, max_bytes=5 * 1024 * 1024):
        try:length=int(self.headers.get('Content-Length') or '0')
        except Exception:length=0
        if length<=0:raise ValueError('İstek gövdesi boş.')
        if length>max_bytes:raise ValueError('Kayıt verisi izin verilen boyutu aşıyor.')
        return json.loads(self.rfile.read(length).decode('utf-8'))

    def _form_excel_receive(self, parsed, stage=False):
        try:
            q=urllib.parse.parse_qs(parsed.query)
            key=str((q.get('key') or [''])[0]).upper().strip()
            if key not in form_excel.FORMATS:raise form_excel.FormError('Form türü seçilmelidir.')
            length=int(self.headers.get('Content-Length') or '0')
            if length<=0 or length>form_excel.MAX_COMPRESSED:raise form_excel.FormError('Dosya boş veya izin verilen boyuttan büyük.')
            if 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' not in self.headers.get('Content-Type',''):
                raise form_excel.FormError('Yalnız .xlsx dosya yükleyin.')
            with tempfile.TemporaryDirectory(prefix='tk_form_import_') as td:
                tmp=Path(td)/'input.xlsx';tmp.write_bytes(self.rfile.read(length))
                result=form_excel.preview(tmp,key)
                if stage:
                    if result['count']<=0:raise form_excel.FormError('Miktar içermeyen form taslak import olarak kaydedilemez.')
                    with _FORM_IMPORT_STAGING_LOCK:
                        FORM_IMPORT_STAGING_ROOT.mkdir(parents=True,exist_ok=True)
                        batch_id='IMP-'+key+'-'+result['fileSha256'][:20]
                        final=FORM_IMPORT_STAGING_ROOT/batch_id
                        if not final.exists():
                            pending=FORM_IMPORT_STAGING_ROOT/('.PREPARING-'+uuid.uuid4().hex)
                            pending.mkdir()
                            try:
                                shutil.copy2(tmp,pending/'source.xlsx')
                                meta={'batchId':batch_id,'key':key,'sheet':result['sheet'],'sha256':result['fileSha256'],'count':result['count'],'status':'LOCAL_STAGING_REQUIRES_CENTRAL_APPROVAL','createdAt':datetime.now().astimezone().isoformat()}
                                (pending/'manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
                                os.rename(pending,final)
                            finally:
                                if pending.exists():shutil.rmtree(pending)
                        else:
                            old=json.loads((final/'manifest.json').read_text(encoding='utf-8'))
                            if old.get('sha256')!=result['fileSha256']:raise form_excel.FormError('İşlem kimliği çakışması tespit edildi.')
                    result['batchId']=batch_id;result['status']='LOCAL_STAGING_REQUIRES_CENTRAL_APPROVAL';result['localSaved']=True
                return self._send_json({'ok':True,**result})
        except (form_excel.FormError,ValueError,zipfile.BadZipFile) as exc:
            return self._send_json({'ok':False,'error':str(exc),'canPublish':False},400)
        except Exception:
            return self._send_json({'ok':False,'error':'Excel işlenemedi. Dosyayı ve form türünü kontrol edin.','canPublish':False},500)

    def _send_excel_blob(self, body, filename):
        self.send_response(200)
        self.send_header('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        self.send_header('Content-Disposition', 'attachment; filename="'+filename+'"')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        parsed=urllib.parse.urlparse(self.path)
        if parsed.path=='/api/kesif-drafts':
            try:
                import kesif_drafts28q
                payload=self._read_json(max_bytes=24*1024)
                if str(payload.get('workType') or '').upper()=='TESIS' and not str(payload.get('projectId') or '').strip():
                    depot=str(payload.get('depot') or '').strip().upper();name=str(payload.get('projectName') or '').strip()
                    if not depot or not name:raise ValueError('TESİS taslağında depo ve proje adı zorunludur.')
                    matched=next((r for r in operations_work_snapshot('T').get('projects') or [] if str(r.get('dy') or '')==depot and str(r.get('projectNorm') or '')==indexed_engine.norm(name)),None)
                    if matched:payload['projectId']=matched.get('projectCode')
                    else:
                        with indexed_engine.connect(_active_index_db()) as dbc:
                            master=[dict(r) for r in dbc.execute('SELECT dy,project_id,project_norm FROM projects').fetchall()]
                        candidate=[{'dy':depot,'projectName':name,'projectNorm':indexed_engine.norm(name),'projectCode':''}]
                        project_ids28r.assign(candidate,master,load_manual_tesis_projects().get('projects') or [],PROJECT_IDS28R_PATH)
                        payload['projectId']=candidate[0].get('projectCode')
                    if not payload.get('projectId'):raise ValueError('Proje kodu oluşturulamadı.')
                item=kesif_drafts28q.store(APP_DIR,payload,user_context().get('login') or 'LOCAL_USER')
                return self._send_json({'ok':True,'item':item,'published':False},201)
            except (ValueError,TypeError) as exc:return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if parsed.path=='/api/form-import/preview':return self._form_excel_receive(parsed,stage=False)
        if parsed.path=='/api/form-import/stage':return self._form_excel_receive(parsed,stage=True)
        if parsed.path=='/api/client-close':mark_client_close();return self._send_json({'ok':True})
        # Any real request proves the application is still alive and cancels a pending close.
        mark_client_alive()
        if parsed.path=='/api/local-index-maintenance':
            if (self.headers.get('Host') != f'127.0.0.1:{self.server.server_port}'
                    or self.headers.get('Origin') or self.headers.get('X-Talep-Maintenance') != 'panel'
                    or not central_security.is_designated_administrator()):
                return self._send_json({'ok':False,'error':'Yerel veri bakımı için Yönetici hesabı gerekir.'},403)
            try:
                action = self._read_json(max_bytes=4096).get('action')
                if action not in ('preview', 'clean', 'reset'):
                    raise ValueError('Geçersiz bakım işlemi.')
                return self._send_json({'ok':True, **_local_index_maintenance(action)})
            except (OSError, RuntimeError, ValueError) as exc:
                return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/shutdown':
            active_token = os.environ.get('TALEP_GUI_SHUTDOWN_TOKEN', '')
            given_token = self.headers.get('X-Talep-Session-Token', '')
            if active_token and not hmac.compare_digest(given_token, active_token):
                return self._send_json({'ok':False,'error':'Oturum yetkisi doğrulanamadı.'},403)
            self._send_json({'ok':True})
            threading.Thread(target=self.server.shutdown,daemon=True).start()
            return
        if parsed.path=='/api/package-update/apply':
            # Dilim A yedek: WebView host yoksa shutdown→apply→relaunch planla.
            try:
                result = package_update_schedule_apply(
                    shutdown_callback=lambda: (time.sleep(0.35), self.server.shutdown()))
                return self._send_json({'ok': True, **result})
            except ValueError as exc:
                return self._send_json({'ok': False, 'error': str(exc)}, 400)
            except Exception as exc:
                return self._send_json({'ok': False, 'error': str(exc)}, 500)
        if parsed.path=='/api/heartbeat':mark_client_alive();return self._send_json({'ok':True})
        if parsed.path=='/api/exemptions':
            try:
                payload=self._read_json(max_bytes=1024*1024);items=save_exemptions(payload.get('items') or [])
                return self._send_json({'ok':True,'items':items,'count':len(items),'path':str(EXEMPTION_PATH)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/capacity-projection':
            try:
                payload=self._read_json(max_bytes=1024*1024)
                return self._send_json({'ok':True,**capacity_context(payload.get('request'))})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},409)
        if parsed.path=='/api/save-control':
            expected_origin='http://127.0.0.1:'+str(self.server.server_port)
            if self.headers.get('Origin') != expected_origin or self.headers.get('Host') != expected_origin[7:]:
                return self._send_json({'ok':False,'error':'Kesin kayıt yalnız uygulama oturumundan yapılabilir.'},403)
            try:
                outer=self._read_json();encoded=str(outer.get('payloadBase64') or '')
                if not encoded:raise ValueError('Kayıt payload bilgisi bulunamadı.')
                payload=json.loads(base64.b64decode(encoded,validate=True).decode('utf-8'));allow_repeat=bool(outer.get('allowRepeat'));result=save_control_payload(payload,allow_repeat=allow_repeat,expected_previous_control_id=outer.get('expectedPreviousControlId'))
                return self._send_json({'ok':True,**result})
            except DuplicateReservationError as exc:return self._send_json({'ok':False,'code':'RESERVATION_ALREADY_CONTROLLED','error':str(exc),'history':exc.history},409)
            except MissingReservationNumberError as exc:return self._send_json({'ok':False,'code':exc.code,'error':str(exc)},400)
            except PermissionError as exc:return self._send_json({'ok':False,'code':'SHARED_WRITE_DISABLED','error':str(exc)},403)
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if parsed.path=='/api/control-record-delete':
            expected_origin='http://127.0.0.1:'+str(self.server.server_port)
            if self.headers.get('Origin') != expected_origin or self.headers.get('Host') != expected_origin[7:]:
                return self._send_json({'ok':False,'error':'Kontrol silme yalnız uygulama oturumundan yapılabilir.'},403)
            try:
                outer=self._read_json(max_bytes=64*1024)
                cid=str(outer.get('controlId') or outer.get('id') or '').strip()
                confirm=str(outer.get('confirmId') or outer.get('confirmControlId') or '').strip()
                result=delete_control_record(cid,confirm_id=confirm)
                return self._send_json({'ok':True,**result})
            except PermissionError as exc:return self._send_json({'ok':False,'code':'SHARED_WRITE_DISABLED','error':str(exc)},403)
            except FileExistsError as exc:return self._send_json({'ok':False,'code':'ALREADY_DELETED','error':str(exc)},409)
            except ValueError as exc:return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if parsed.path=='/api/project-lifecycle':
            try:
                payload=self._read_json(max_bytes=128*1024);item=update_project_lifecycle(payload,user_context().get('login') or 'DATA_MANAGER');return self._send_json({'ok':True,'item':item})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/user-responsibilities':
            if not central_security.role_allowed(load_config(), 'administrator'):
                return self._send_json({'ok':False,'code':'AD_ADMIN_REQUIRED','error':'Yönetim yetkisi Windows Active Directory grubundan doğrulanamadı. Yerel rol ayarı yetki yerine geçmez.'},403)
            try:
                payload=self._read_json(max_bytes=512*1024);result=save_user_responsibilities(payload,user_context().get('login') or 'ADMIN');return self._send_json({'ok':True,**result})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/notifications/action':
            try:
                payload=self._read_json(max_bytes=64*1024);item=notification_action(payload);return self._send_json({'ok':True,'item':item})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/notifications/clear':
            try:
                payload=self._read_json(max_bytes=64*1024);result=clear_notifications(payload);return self._send_json({'ok':True,**result})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/tesis-project':
            try:
                payload=self._read_json(max_bytes=512*1024);item=add_manual_tesis_project(payload);return self._send_json({'ok':True,'item':item})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/data-prep/select-excel':
            try:return self._send_json({'ok':True,**data_prep_select_excel()})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/data-prep/convert':
            try:
                payload=self._read_json(max_bytes=2*1024*1024);return self._send_json({'ok':True,**data_prep_convert(payload)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/data-prep/stage-source':
            try:
                payload=self._read_json(max_bytes=128*1024);return self._send_json({'ok':True,**data_prep_stage_source(payload)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/data-prep/open-folder':
            try:return self._send_json({'ok':True,**data_prep_open_folder()})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/source-update-choice':
            try:
                payload=self._read_json(max_bytes=64*1024);result=source_update_choice(payload.get('source'),payload.get('choice'),user_context().get('login') or 'DATA_MANAGER')
                return self._send_json({'ok':True,**result})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/http-sources/sync':
            try:
                payload=self._read_json(max_bytes=64*1024);force=bool((payload or {}).get('force'))
                result=sync_http_api_sources(force=force)
                pending=source_pending_updates(force=True) if result.get('staged') else []
                return self._send_json({'ok':True,**result,'pendingSourceUpdates':pending,'httpSources':http_sources_status()})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/http-sources/config':
            try:
                payload=self._read_json(max_bytes=256*1024)
                return self._send_json({'ok':True,**save_http_sources_config(payload)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/data-center/hermes/config':
            try:
                hermes_require_admin()
                payload=self._read_json(max_bytes=64*1024) or {}
                # API key only from this localhost session body; never logged.
                api_key=payload.pop('apiKey', None)
                if api_key is None:
                    api_key=payload.pop('api_key', None)
                return self._send_json({'ok':True,**hermes_ai.save_profile(payload, api_key=api_key)})
            except PermissionError as exc:
                return self._send_json({'ok':False,'code':'AD_ADMIN_REQUIRED','error':str(exc)},403)
            except ValueError as exc:
                return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:
                return self._send_json({'ok':False,'error':str(exc)},500)
        if parsed.path=='/api/data-center/hermes/test':
            try:
                hermes_require_admin()
                # Optional body ignored for secrets; uses stored DPAPI key only.
                try:self._read_json(max_bytes=4096)
                except Exception:pass
                return self._send_json({'ok':True,**hermes_ai.test_connection()})
            except PermissionError as exc:
                return self._send_json({'ok':False,'code':'AD_ADMIN_REQUIRED','error':str(exc)},403)
            except ValueError as exc:
                return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:
                return self._send_json({'ok':False,'error':str(exc)},500)
        if parsed.path=='/api/data-center/hermes/clear-secret':
            try:
                hermes_require_admin()
                try:self._read_json(max_bytes=4096)
                except Exception:pass
                cur=hermes_ai.load_profile()
                return self._send_json({'ok':True,**hermes_ai.save_profile({
                    'enabled':cur.get('enabled'),
                    'provider':cur.get('provider'),
                    'baseUrl':cur.get('baseUrl'),
                    'model':cur.get('model'),
                    'timeoutSec':cur.get('timeoutSec'),
                    'clearSecret':True,
                })})
            except PermissionError as exc:
                return self._send_json({'ok':False,'code':'AD_ADMIN_REQUIRED','error':str(exc)},403)
            except Exception as exc:
                return self._send_json({'ok':False,'error':str(exc)},500)
        if parsed.path=='/api/data-center/aktif-admin/github-config':
            try:
                aktif_github_require_admin()
                payload=self._read_json(max_bytes=64*1024) or {}
                token=payload.pop('token', None)
                if token is None:
                    token=payload.pop('pat', None)
                if token is None:
                    token=payload.pop('apiKey', None)
                return self._send_json({'ok':True,**github_aktif_pull.save_profile(payload, token=token)})
            except PermissionError as exc:
                return self._send_json({'ok':False,'code':'AD_ADMIN_REQUIRED','error':str(exc)},403)
            except ValueError as exc:
                return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:
                return self._send_json({'ok':False,'error':str(exc)},500)
        if parsed.path=='/api/data-center/aktif-admin/github-clear-secret':
            try:
                aktif_github_require_admin()
                try:self._read_json(max_bytes=4096)
                except Exception:pass
                cur=github_aktif_pull.load_profile()
                return self._send_json({'ok':True,**github_aktif_pull.save_profile({
                    'repo':cur.get('repo'),
                    'pruneOldPackages':cur.get('pruneOldPackages', True),
                    'clearSecret':True,
                })})
            except PermissionError as exc:
                return self._send_json({'ok':False,'code':'AD_ADMIN_REQUIRED','error':str(exc)},403)
            except Exception as exc:
                return self._send_json({'ok':False,'error':str(exc)},500)
        if parsed.path=='/api/data-center/aktif-admin/github-compare':
            try:
                aktif_github_require_admin()
                try:self._read_json(max_bytes=4096)
                except Exception:pass
                return self._send_json({'ok':True,**aktif_github_compare_only()})
            except PermissionError as exc:
                return self._send_json({'ok':False,'code':'AD_ADMIN_REQUIRED','error':str(exc)},403)
            except ValueError as exc:
                return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:
                return self._send_json({'ok':False,'error':str(exc)},500)
        if parsed.path=='/api/data-center/aktif-admin/github-pull':
            try:
                aktif_github_require_admin()
                payload={}
                try:payload=self._read_json(max_bytes=64*1024) or {}
                except Exception:payload={}
                force=bool(payload.get('forceGithub') or payload.get('force_github') or payload.get('force'))
                dry=bool(payload.get('dryRun') or payload.get('dry_run'))
                return self._send_json({'ok':True,**aktif_github_pull_and_prepare(force_github=force, dry_run=dry)})
            except PermissionError as exc:
                return self._send_json({'ok':False,'code':'AD_ADMIN_REQUIRED','error':str(exc)},403)
            except ValueError as exc:
                return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:
                return self._send_json({'ok':False,'error':str(exc)},500)
        if parsed.path=='/api/data-center/aktif-admin/uygulama-guncelleme-kontrol':
            try:
                aktif_github_require_admin()
                payload={}
                try:payload=self._read_json(max_bytes=64*1024) or {}
                except Exception:payload={}
                apply_gh=payload.get('applyGithubIfNewer')
                if apply_gh is None:
                    apply_gh=payload.get('apply_github_if_newer')
                if apply_gh is None:
                    apply_gh=True
                dry=bool(payload.get('dryRun') or payload.get('dry_run'))
                return self._send_json({
                    'ok':True,
                    **uygulama_guncelleme_kontrol(apply_github_if_newer=bool(apply_gh), dry_run=dry),
                })
            except PermissionError as exc:
                return self._send_json({'ok':False,'code':'AD_ADMIN_REQUIRED','error':str(exc)},403)
            except ValueError as exc:
                return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:
                return self._send_json({'ok':False,'error':str(exc)},500)
        if parsed.path=='/api/source-select-file':
            try:
                payload=self._read_json(max_bytes=64*1024);result=stage_source_file(payload.get('source'),user_context().get('login') or 'DATA_MANAGER')
                return self._send_json({'ok':True,**result})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/settings-select-folder':
            try:
                payload=self._read_json(max_bytes=64*1024);result=select_settings_folder(str(payload.get('kind') or ''))
                return self._send_json({'ok':True,**result})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/settings-open-folder':
            try:
                payload=self._read_json(max_bytes=64*1024);result=open_settings_folder(str(payload.get('kind') or ''))
                return self._send_json({'ok':True,**result})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/tech-refs/open':
            try:
                payload=self._read_json(max_bytes=16*1024) or {}
                kind=str(payload.get('kind') or payload.get('target') or '').strip()
                external=bool(payload.get('external') or payload.get('forceExternal'))
                return self._send_json({'ok':True,**open_tech_ref(kind, external=external)})
            except ValueError as exc:return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if parsed.path in ('/api/settings','/api/settings-save'):
            try:
                payload=self._read_json(max_bytes=256*1024);saved=save_settings_payload(payload)
                return self._send_json({'ok':True,**saved})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        if parsed.path=='/api/data-center/integrity/run':
            try:
                engine=_engine_snapshot();result=DATA_ARCH_V2.run_integrity_due(engine,force=True);return self._send_json({'ok':True,**result})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if parsed.path=='/api/data-center/quarantine/reprocess':
            try:
                body=self._read_json(max_bytes=64*1024);qid=str(body.get('quarantineId') or '').strip()
                if not qid:return self._send_json({'ok':False,'error':'Quarantine ID gereklidir.'},400)
                return self._send_json({'ok':True,**DATA_ARCH_V2.reprocess_quarantine(qid,user_context().get('login') or 'ADMIN')})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},400)
        return self._send_json({'ok':False,'error':'Geçersiz istek'},404)

    def _serve_official_excel(self, key):
        # Published keys only: no caller-supplied file paths, no writes to original XLSX.
        catalog_path = APP_DIR / 'templates' / 'kurumsal' / 'catalog.json'
        try:
            catalog = json.loads(catalog_path.read_text(encoding='utf-8'))
            item = catalog.get(key)
            if not item: return self._send_json({'ok':False,'error':'Bilinmeyen form.'},404)
            basename = item['file']
            if not basename.endswith('.xlsx') or Path(basename).name != basename:
                raise ValueError('Geçersiz form dosyası.')
            source = APP_DIR / 'templates' / 'kurumsal' / basename
            body = source.read_bytes()
            if len(body)!=int(item['bytes']) or hashlib.sha256(body).hexdigest()!=item['sha256']:
                raise ValueError('Kurumsal form bütünlüğü doğrulanamadı.')
            return self._send_excel_blob(body, basename)
        except Exception as exc:
            return self._send_json({'ok':False,'error':'Kurumsal form indirilemedi: '+str(exc)},503)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path
        # Any GET/static/API request proves the browser is still active.
        mark_client_alive()
        if route == '/api/tech-refs':
            try:
                return self._send_json({'ok':True,**tech_refs_status()})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route.startswith(HANDBOOK_HTTP_PREFIX) or route.rstrip('/') == '/api/tech-refs/handbook':
            rel = route[len(HANDBOOK_HTTP_PREFIX):] if route.startswith(HANDBOOK_HTTP_PREFIX) else 'index.html'
            if not rel or rel.endswith('/'):
                rel = (rel or '') + 'index.html'
            try:
                return self._send_file(resolve_handbook_asset(rel))
            except FileNotFoundError as exc:
                return self._send_json({'ok': False, 'error': str(exc)}, 404)
            except (ValueError, PermissionError) as exc:
                return self._send_json({'ok': False, 'error': str(exc)}, 403)
            except Exception as exc:
                return self._send_json({'ok': False, 'error': str(exc)}, 500)
        if route == '/api/form-library':
            try:
                catalog=json.loads((APP_DIR/'templates'/'kurumsal'/'catalog.json').read_text(encoding='utf-8'))
                items=[{'key':k,'name':v['title'],'sheet':v['sheet'],'bytes':v['bytes'],'status':v['status']} for k,v in catalog.items()]
                return self._send_json({'ok':True,'items':items,'readOnly':True,'format':'ORIGINAL_NOT_MODIFIED'})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},503)
        if route == '/api/form-library/download':
            q=urllib.parse.parse_qs(parsed.query)
            key=str((q.get('key') or [''])[0]).strip().upper()
            return self._serve_official_excel(key)
        if route == '/api/kesif-drafts':
            try:
                import kesif_drafts28q
                return self._send_json({'ok':True,'items':kesif_drafts28q.list_items(APP_DIR),'published':False})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/form-import/templates':
            return self._send_json({'ok':True,'items':[{'key':k,'name':v['label'],'sheet':v['sheet'],'kind':v['kind']} for k,v in form_excel.FORMATS.items()],'status':'LOCAL_PREVIEW_ONLY'})
        if route == '/api/form-import/template':
            q=urllib.parse.parse_qs(parsed.query);key=str((q.get('key') or [''])[0]).upper().strip()
            if key not in form_excel.FORMATS:return self._send_json({'ok':False,'error':'Bilinmeyen şablon.'},404)
            return self._serve_official_excel(key)  # Kurumsal formun orijinal biçimi korunur.
        if route == '/api/heartbeat':
            mark_client_alive()
            return self._send_json({'ok': True})
        if route == '/api/central-security-status':
            return self._send_json({'ok':True,**central_security.security_summary(load_config())})
        if route == '/api/user-context':
            try:return self._send_json({'ok':True,**user_context(audit=True)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/user-responsibilities':
            try:return self._send_json({'ok':True,**load_user_responsibilities()})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/data-center/audit':
            try:
                q=urllib.parse.parse_qs(parsed.query);limit=max(1,min(1000,int((q.get('limit') or ['250'])[0])))
                with DATA_ARCH_V2.connect() as con:
                    rows=[dict(r) for r in con.execute('SELECT id,event_time,category,action,actor,object_type,object_id,details_json FROM audit_events ORDER BY id DESC LIMIT ?',(limit,)).fetchall()]
                for r in rows:
                    try:r['details']=json.loads(r.pop('details_json') or '{}')
                    except Exception:r['details']={}
                return self._send_json({'ok':True,'items':rows,'count':len(rows)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/notifications':
            try:
                q=urllib.parse.parse_qs(parsed.query)
                force_mb51=str((q.get('force') or ['0'])[0]).lower() in ('1','true','yes')
                items=build_notifications(force_mb51=force_mb51)
                return self._send_json({'ok':True,'items':items,'openCount':sum(1 for x in items if x.get('status')=='OPEN'),'criticalCount':sum(1 for x in items if x.get('status')=='OPEN' and x.get('severity')=='CRITICAL'),'warningCount':sum(1 for x in items if x.get('status')=='OPEN' and x.get('severity')=='WARNING'),'infoCount':sum(1 for x in items if x.get('status')=='OPEN' and x.get('severity')=='INFO'),'mb51Lazy':True})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/http-sources':
            try:
                return self._send_json({'ok':True,**http_sources_status()})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/auto-final-record/run':
            try:
                return self._send_json({'ok':True,**try_auto_final_records()})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/tesis-projects':
            try:return self._send_json({'ok':True,**load_manual_tesis_projects()})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/exemptions':
            try:
                items=load_exemptions();return self._send_json({'ok':True,'items':items,'count':len(items),'path':str(EXEMPTION_PATH)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/data-center/health':
            try:
                cfg,srcs,_=source_snapshot_cached(force=False);DATA_ARCH_V2.observe_sources(srcs or {});engine=_engine_snapshot(srcs or {})
                return self._send_json({'ok':True,**DATA_ARCH_V2.health(engine,engine.get('quality') or {}, srcs or {}),'pendingSourceUpdates':cfg.get('_pending_source_updates',[])})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/data-center/quality':
            try:
                engine=_engine_snapshot();return self._send_json({'ok':True,**(engine.get('quality') or {})})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/data-center/quarantine':
            try:return self._send_json({'ok':True,'items':DATA_ARCH_V2.quarantine_items()})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/data-center/integrity':
            try:
                last=DATA_ARCH_V2._last_integrity('ACTIVE_ENGINE');return self._send_json({'ok':True,'last':dict(last) if last else None})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/data-center/snapshots':
            try:
                q=urllib.parse.parse_qs(parsed.query);source=str((q.get('source') or [''])[0]).strip().upper() or None;limit=int((q.get('limit') or ['200'])[0])
                return self._send_json({'ok':True,'items':DATA_ARCH_V2.snapshots(source,limit)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/data-center/config':
            try:return self._send_json({'ok':True,**DATA_ARCH_V2.config()})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/data-center/actions':
            try:return self._send_json({'ok':True,'items':DATA_ARCH_V2.actions()})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/data-prep':
            try:return self._send_json({'ok':True,'templates':_data_prep_templates_public(),'history':_data_prep_history()[:20],'outputRoot':str(DATA_PREP_ROOT)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/data-prep/download':
            try:
                q=urllib.parse.parse_qs(parsed.query);path=_data_prep_find_output((q.get('batch') or [''])[0],(q.get('file') or [''])[0]);body=path.read_bytes();self.send_response(200);self.send_header('Content-Type','text/csv; charset=utf-8');self.send_header('Content-Disposition',f'attachment; filename="{path.name}"');self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('Connection','close');self.end_headers();self.wfile.write(body);return
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},404)
        if route == '/api/health':
            return self._send_json({'ok': True, 'app': 'Talep Kontrol', 'version': APP_VERSION, 'build': APP_BUILD, 'sessionId':os.environ.get('TALEP_GUI_SESSION',''), 'servicePid':os.getpid(), 'capabilities': {'dashboard': True, 'dashboardDetails': True, 'csvArchive': True, 'csvSources': True, 'contentDetection': True, 'settings': True, 'exemptions': True, 'fastDataEngine': True, 'serverPaging': True, 'parquet': True, 'indexedQueries': True, 'controlHistory': True, 'localControlReadIndex': True, 'dataArchitectureV2': True, 'dataCenter': True, 'dataIntegrity': True, 'qualityChecks': True, 'atomicActiveBuild': True, 'rulesetTrace': True, 'sourceUpdateApproval': True, 'projectLifecycle': True, 'operationsArchive': True, 'itemLevelDecision': True, 'workTypeOperations': True, 'notifications': True, 'notificationClear': True, 'windowsSession': True, 'userResponsibilities': True, 'manualTesisProject': True, 'mb51Reconciliation': True, 'dataPreparation': True, 'tesisHistoryV2': True, 'worktypeReportsV2': True, 'reservationComboboxV2': True, 'tesisPreflightV2': True, 'packageUpdateStatus': True, 'packageUpdateApply': True, 'aktifAdminPanel': True, 'aktifGithubPull': True, 'uygulamaGuncellemeKontrol': True, 'hermesAiPanel': True}, 'recordSecurity': record_security_status(), 'engineBuild': _engine_build_state()})
        if route == '/api/package-update/status':
            try:
                q=urllib.parse.parse_qs(parsed.query)
                write_marker=str((q.get('mark') or ['0'])[0]).strip() in ('1','true','yes')
                return self._send_json({'ok':True,**package_update_status(write_marker=write_marker)})
            except Exception as exc:
                return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/data-center/aktif-admin':
            try:
                if not aktif_admin_allowed():
                    return self._send_json({
                        'ok': False,
                        'code': 'AD_ADMIN_REQUIRED',
                        'error': 'Aktif paket paneli yalnız yönetici hesabına açıktır.',
                    }, 403)
                q = urllib.parse.parse_qs(parsed.query)
                verify = str((q.get('verify') or ['0'])[0]).strip().lower() in ('1', 'true', 'yes')
                return self._send_json({'ok': True, **aktif_admin_snapshot(verify_zip=verify)})
            except PermissionError as exc:
                return self._send_json({'ok': False, 'code': 'AD_ADMIN_REQUIRED', 'error': str(exc)}, 403)
            except Exception as exc:
                return self._send_json({'ok': False, 'error': str(exc)}, 500)
        if route == '/api/data-center/hermes':
            try:
                hermes_require_admin()
                return self._send_json({'ok': True, **hermes_ai.public_status()})
            except PermissionError as exc:
                return self._send_json({'ok': False, 'code': 'AD_ADMIN_REQUIRED', 'error': str(exc)}, 403)
            except Exception as exc:
                return self._send_json({'ok': False, 'error': str(exc)}, 500)
        if route == '/api/engine-status':
            try:
                return self._send_json({'ok':True,'dataEngine':_engine_snapshot()})
            except Exception as exc:
                return self._send_json({'ok':False,'error':str(exc)},503)
        if route == '/api/tesis-control-preflight':
            try:
                q=urllib.parse.parse_qs(parsed.query)
                return self._send_json({'ok':True,**tesis_control_preflight((q.get('reservationNo') or [''])[0])})
            except ValueError as exc:return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/tesis-control-history':
            try:
                q=urllib.parse.parse_qs(parsed.query)
                if (q.get('detail') or [''])[0]=='1':
                    return self._send_json({'ok':True,**tesis_control_history_detail((q.get('controlId') or [''])[0],(q.get('reservationNo') or [''])[0],(q.get('materialCode') or [''])[0])})
                return self._send_json({'ok':True,**tesis_control_history_snapshot((q.get('q') or [''])[0],(q.get('status') or [''])[0],(q.get('depot') or [''])[0],(q.get('page') or ['1'])[0])})
            except ValueError as exc:return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/bakim-parasal-icmal':
            try:
                q=urllib.parse.parse_qs(parsed.query)
                result=f604_summary.get_report(APP_DIR,(q.get('depot') or [''])[0],(q.get('plant') or [''])[0],(q.get('q') or [''])[0])
                return self._send_json({'ok':True,**result})
            except ValueError as exc:return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/worktype-monthly-consumption':
            try:
                q=urllib.parse.parse_qs(parsed.query)
                return self._send_json({'ok':True,**worktype_monthly_consumption((q.get('code') or [''])[0],(q.get('year') or ['2026'])[0],(q.get('plant') or [''])[0],(q.get('depot') or [''])[0],(q.get('q') or [''])[0])})
            except ValueError as exc:return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/tesis-next-project-code':
            try:
                q=urllib.parse.parse_qs(parsed.query);depot=str((q.get('depot') or [''])[0]).strip().upper()
                # Materialize missing source IDs first; preview is not a confirmed reservation.
                operations_work_snapshot('T')
                with indexed_engine.connect(_active_index_db()) as dbc:
                    master=[dict(r) for r in dbc.execute('SELECT dy,project_id,project_norm FROM projects').fetchall()]
                nxt=project_ids28r.preview_next(depot,master,load_manual_tesis_projects().get('projects') or [],PROJECT_IDS28R_PATH)
                return self._send_json({'ok':True,'depot':depot,'nextCode':nxt,'previewOnly':True})
            except ValueError as exc:return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/worktype-given-reservations':
            try:
                q=urllib.parse.parse_qs(parsed.query)
                return self._send_json({'ok':True,**worktype_reservation_snapshot((q.get('code') or [''])[0],(q.get('depot') or [''])[0],(q.get('plant') or [''])[0],(q.get('q') or [''])[0],(q.get('page') or ['1'])[0],(q.get('pageSize') or ['100'])[0],json.loads((q.get('columnFilters') or ['{}'])[0]),(q.get('sortBy') or [''])[0],(q.get('sortDir') or ['desc'])[0])})
            except ValueError as exc:return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/worktype-given-groups':
            try:
                q=urllib.parse.parse_qs(parsed.query)
                return self._send_json({'ok':True,**worktype_given_group_snapshot((q.get('code') or [''])[0],(q.get('depot') or [''])[0],(q.get('plant') or [''])[0],(q.get('q') or [''])[0],(q.get('page') or ['1'])[0],(q.get('pageSize') or ['100'])[0],json.loads((q.get('columnFilters') or ['{}'])[0]),(q.get('sortBy') or [''])[0],(q.get('sortDir') or ['desc'])[0])})
            except ValueError as exc:return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/worktype-report':
            try:
                q=urllib.parse.parse_qs(parsed.query)
                return self._send_json({'ok':True,**worktype_report_snapshot((q.get('code') or [''])[0],(q.get('tab') or ['material'])[0],(q.get('depot') or [''])[0],(q.get('q') or [''])[0],(q.get('page') or ['1'])[0],(q.get('pageSize') or ['100'])[0],(q.get('plant') or [''])[0],(q.get('projectNorm') or [''])[0],json.loads((q.get('columnFilters') or ['{}'])[0]),(q.get('sortBy') or [''])[0],(q.get('sortDir') or ['asc'])[0])})
            except ValueError as exc:return self._send_json({'ok':False,'error':str(exc)},400)
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/control-history':
            try:
                q=urllib.parse.parse_qs(parsed.query);no=str((q.get('reservationNo') or [''])[0]).strip()
                if not no:return self._send_json({'ok':False,'error':'Rezervasyon numarası gereklidir.'},400)
                return self._send_json({'ok':True,**reservation_control_history(no)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/final-record/candidates':
            try:
                q=urllib.parse.parse_qs(parsed.query)
                return self._send_json({'ok':True,**final_record_candidates(
                    (q.get('q') or [''])[0], (q.get('limit') or ['80'])[0])})
            except FileNotFoundError as exc:
                return self._send_json({'ok':False,'code':'INDEX_MISSING','error':str(exc)},409)
            except Exception as exc:
                return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/final-record/hydrate':
            try:
                q=urllib.parse.parse_qs(parsed.query);no=str((q.get('reservationNo') or [''])[0]).strip()
                if not no:return self._send_json({'ok':False,'error':'Rezervasyon numarası gereklidir.'},400)
                return self._send_json({'ok':True,**hydrate_final_record_reservation(no)})
            except FileNotFoundError as exc:
                return self._send_json({'ok':False,'code':'INDEX_MISSING','error':str(exc)},409)
            except ValueError as exc:
                return self._send_json({'ok':False,'error':str(exc)},404)
            except Exception as exc:
                return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/control-records':
            try:
                q=urllib.parse.parse_qs(parsed.query);query=(q.get('q') or [''])[0];ctype=(q.get('type') or [''])[0];result=(q.get('result') or [''])[0]
                final=(q.get('final') or q.get('kesin') or [''])[0];page=(q.get('page') or ['1'])[0];page_size=(q.get('pageSize') or ['50'])[0]
                return self._send_json({'ok':True,**control_records_snapshot(query,ctype,result,final,page,page_size)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/control-record-detail':
            try:
                q=urllib.parse.parse_qs(parsed.query);cid=str((q.get('id') or [''])[0]).strip()
                return self._send_json({'ok':True,**control_record_detail(cid)})
            except ValueError as exc:return self._send_json({'ok':False,'error':str(exc)},404)
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/project-lifecycle':
            try:return self._send_json({'ok':True,**project_lifecycle_snapshot()})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/archive/operations':
            try:
                q=urllib.parse.parse_qs(parsed.query);months=int((q.get('months') or ['36'])[0]);return self._send_json({'ok':True,**operations_archive_snapshot(months)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/operations-work':
            try:
                q=urllib.parse.parse_qs(parsed.query);code=(q.get('code') or ['T'])[0];months=(q.get('months') or ['12'])[0]
                return self._send_json({'ok':True,**operations_work_snapshot(code,months)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/operations-work-project':
            try:
                q=urllib.parse.parse_qs(parsed.query);depot=(q.get('depot') or [''])[0];project_norm=(q.get('projectNorm') or [''])[0]
                rows=indexed_engine.worktype_project_materials(_active_index_db(),depot,project_norm)
                rows.extend(_manual_project_rows(depot,project_norm))
                projects=operations_work_snapshot('T').get('projects') or []
                ref=next((x for x in projects if str(x.get('dy') or '')==depot and str(x.get('projectNorm') or '')==project_norm),None)
                if ref:
                    for r in rows:
                        if not r.get('projectCode'):r['projectCode']=ref.get('projectCode') or ''
                return self._send_json({'ok':True,'depot':depot,'projectNorm':project_norm,'rows':rows})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/operations':
            try:
                q=urllib.parse.parse_qs(parsed.query);days=(q.get('days') or ['30'])[0];company=(q.get('company') or [''])[0];depot=(q.get('depot') or [''])[0];work_type=(q.get('workType') or [''])[0];months=(q.get('months') or ['12'])[0]
                return self._send_json({'ok':True,**operations_snapshot(days,company,depot,work_type,months)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/dashboard':
            try:
                q=urllib.parse.parse_qs(parsed.query);days=(q.get('days') or ['30'])[0];company=(q.get('company') or [''])[0];depot=(q.get('depot') or [''])[0];work_type=(q.get('workType') or [''])[0]
                snap=dashboard_snapshot(days,company,depot,work_type)
                compact=str((q.get('compact') or ['0'])[0]).lower() in ('1','true','yes')
                if compact:
                    snap={**snap,'contractorMaterials':[],'projectDistributions':[]}
                return self._send_json({'ok':True,**snap})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/dashboard-details':
            try:
                q=urllib.parse.parse_qs(parsed.query);days=(q.get('days') or ['30'])[0];kind=str((q.get('kind') or [''])[0]).lower();company=(q.get('company') or [''])[0];depot=(q.get('depot') or [''])[0];work_type=(q.get('workType') or [''])[0]
                snap=dashboard_snapshot(days,company,depot,work_type)
                if kind=='materials':items=snap.get('contractorMaterials',[])
                elif kind=='projects':items=snap.get('projectDistributions',[])
                else:return self._send_json({'ok':False,'error':'Geçersiz dashboard detay türü.'},400)
                return self._send_json({'ok':True,'kind':kind,'days':snap.get('days'),'count':len(items),'items':items,'warnings':snap.get('warnings',[])})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/record-info':
            try:
                root=load_record_root();dirs=record_dir_paths(root)
                return self._send_json({'ok':True,'recordRoot':str(root),'folders':{k:str(v) for k,v in dirs.items()},'format':'UTF-8 BOM / semicolon-separated CSV'})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route in ('/api/settings','/api/settings-info'):
            try:return self._send_json({'ok':True,**settings_snapshot()})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/book':
            try:
                q=urllib.parse.parse_qs(parsed.query);src=str((q.get('source') or [''])[0]).upper()
                if src not in SOURCE_NAMES:return self._send_json({'ok':False,'error':'Geçersiz kaynak'},400)
                # [14]/hız-3: ZMM048/MB52/ZMM098 IndexedDB book kaldırıldı — indeks+/api/grid.
                # Keşif/MB51 zaten lazy; tarayıcıya büyük JSON book gönderilmez.
                if src in BOOK_DEFERRED_SOURCES:
                    return self._send_json({'ok':True,'source':src,'book':{},'fingerprint':_source_fingerprint(src),'deferred':True,'via':'index_grid'})
                return self._send_json({'ok':True,'source':src,'book':_source_book_fast(src),'fingerprint':_source_fingerprint(src)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/commitment-context':
            try:
                q=urllib.parse.parse_qs(parsed.query)
                return self._send_json({'ok':True,**commitment_context((q.get('targetUY') or [''])[0],(q.get('targetDY') or [''])[0])})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},409)
        if route == '/api/kesif-context':
            try:
                q=urllib.parse.parse_qs(parsed.query);dy=str((q.get('dy') or [''])[0]).strip();raw=str((q.get('materials') or [''])[0])
                materials=[x.strip() for x in raw.split(',') if x.strip()]
                if not dy or not materials:return self._send_json({'ok':False,'error':'Depo ve malzeme bilgisi gereklidir.'},400)
                if len(materials)>500:return self._send_json({'ok':False,'error':'Tek istekte en fazla 500 malzeme sorgulanabilir.'},400)
                rows=_kesif_context_rows(dy,materials)
                return self._send_json({'ok':True,'dy':dy,'materials':materials,'rows':rows,'count':len(rows),'fingerprint':_source_fingerprint('KESIFLER')})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/grid':
            try:
                q0=urllib.parse.parse_qs(parsed.query)
                view=str((q0.get('view') or [''])[0]).lower()
                query={k:(v[0] if v else '') for k,v in q0.items()}
                return self._send_json({'ok':True,**_grid_snapshot(view,query)})
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
        if route == '/api/files':
            q=urllib.parse.parse_qs(parsed.query)
            force=str((q.get('refresh') or ['0'])[0]).lower() in ('1','true','yes')
            monitor=str((q.get('monitor') or ['0'])[0]).lower() in ('1','true','yes')
            light=str((q.get('light') or ['0'])[0]).lower() in ('1','true','yes') or monitor
            auto_accept_results=[]
            # [9] monitor: stamp-only — damga aynıysa full UNC refresh yok.
            # Never call non-light source_snapshot_cached here: cache TTL 30s +
            # client poll 60s used to sync-scan UNC every minute → MONITOR timeout
            # while engine was already READY / sourceAccess OK.
            if monitor:
                with _SNAPSHOT_LOCK:
                    cached0 = _SNAPSHOT_CACHE.get('value')
                if cached0 is not None:
                    cfg0, sources0, missing0 = cached0
                else:
                    cfg0, sources0, missing0 = source_snapshot_cached(force=False, light=True)
                sources0 = _normalize_kesif_roles_in_sources(sources0)
                unchanged, stamp = revision_runtime.monitor_stamp_unchanged(sources0)
                if unchanged:
                    # light engine: no full index SHA / source quick_hash (Halit soft timeout).
                    engine0=_engine_snapshot(sources0, light=True)
                    access0=source_access_state(cfg0,sources0,engine0)
                    health0={'sources':[],'light':True,'stampOnly':True}
                    warn_h=float(cfg0.get('freshness_warn_hours') or revision_runtime.SOURCE_FRESHNESS_WARN_HOURS)
                    return self._send_json({
                        'ok': True, 'monitor': True, 'stampOnly': True, 'monitorStamp': stamp,
                        'sources': sources0, 'missing': missing0,
                        'roots': cfg0.get('roots', []), 'externalRoot': cfg0.get('external_root', ''),
                        'bundledRoot': str(BUNDLED_ROOT), 'recursive': bool(cfg0.get('recursive', False)),
                        'scanMaxDepth': revision_runtime.scan_max_depth(cfg0),
                        'configError': cfg0.get('_config_error', ''),
                        'scanDiagnostics': [], 'scanCount': cfg0.get('_scan_count', 0),
                        'sourceMode': 'CSV_TO_PARQUET_INDEXED', 'dataEngine': engine0,
                        'sourceVersions': {}, 'engineRefreshError': '',
                        'pendingSourceUpdates': cfg0.get('_pending_source_updates', []),
                        'sourceHealth': health0,
                        'freshnessWarnings': revision_runtime.freshness_warnings(health0, warn_h),
                        'sourceAccess': access0, 'recordSecurity': record_security_status(),
                        'autoAccept': [], 'silentActiveAccept': revision_runtime.pending_auto_accept_enabled(cfg0),
                    })
                # Damga gerçekten değişti → async UNC (HTTP asla beklemez)
                force=True
            # force/monitor-changed: NEVER block HTTP on UNC — async pipeline.
            # light=1: ACTIVE disk only. Sync force was hanging WebView polls
            # (“Yerel servis yanıt vermedi”) and inventing salt-okunur.
            # force=1 with or without light → async (UI UNC ile kilitlenmesin).
            async_refresh=False
            if force:
                cfg, sources, missing = _async_force_snapshot_response()
                async_refresh=True
                auto_accept_results=[{'source':'*','ok':True,'result':{'status':'QUEUED','queued':True,'message':'Sessiz accept arka plan taraması sonrası'}}]
            else:
                cfg, sources, missing = source_snapshot_cached(force=False, light=light)
            source_versions={} if (light or async_refresh) else DATA_ARCH_V2.observe_sources(sources or {})
            engine=_engine_snapshot(sources)
            engine_refresh_error=''
            if async_refresh and not engine.get('ready'):
                engine={**engine,'building':True,'status':engine.get('status') or 'REBUILDING'}
            if light and not async_refresh:
                source_health={'sources':[],'light':True}
            elif async_refresh:
                source_health={'sources':[],'light':True,'asyncRefresh':True}
            else:
                source_health=DATA_ARCH_V2.health(engine,engine.get('quality') or {}, sources or {})
            warn_h=float(cfg.get('freshness_warn_hours') or revision_runtime.SOURCE_FRESHNESS_WARN_HOURS)
            access=source_access_state(cfg,sources,engine)
            try:
                print(access.get('diagnosis',{}).get('logLine') or '', flush=True)
            except Exception:
                pass
            return self._send_json({
                'ok': True,
                'monitor': monitor,
                'stampOnly': False,
                'asyncRefresh': async_refresh,
                'light': bool(light or cfg.get('_light_snapshot') or async_refresh),
                'sources': sources,
                'missing': missing,
                'roots': cfg.get('roots', []),
                'externalRoot': cfg.get('external_root', ''),
                'bundledRoot': str(BUNDLED_ROOT),
                'recursive': bool(cfg.get('recursive', False)),
                'scanMaxDepth': revision_runtime.scan_max_depth(cfg),
                'configError': cfg.get('_config_error', ''),
                'scanDiagnostics': cfg.get('_scan_diagnostics', []),
                'scanCount': cfg.get('_scan_count', 0),
                'sourceMode': 'CSV_TO_PARQUET_INDEXED',
                'dataEngine': engine,
                'sourceVersions': source_versions,
                'engineRefreshError': engine_refresh_error,
                'pendingSourceUpdates': cfg.get('_pending_source_updates', []),
                'sourceHealth': source_health,
                'freshnessWarnings': [] if light else revision_runtime.freshness_warnings(source_health, warn_h),
                'sourceAccess': access,
                'recordSecurity': record_security_status(),
                'autoAccept': auto_accept_results,
                'silentActiveAccept': revision_runtime.pending_auto_accept_enabled(cfg),
                'releaseId': RELEASE_ID or cfg.get('release_id') or '',
                'httpSources': http_sources_status() if not light else {
                    'enabled': http_source_adapter.enabled(cfg),
                    'onRefresh': http_source_adapter.on_refresh_enabled(cfg),
                    'writableSharedSqlite': False,
                    'appServer': False,
                },
            })
        if route == '/api/file':
            q=urllib.parse.parse_qs(parsed.query);src=(q.get('source') or [''])[0]
            try:file_index=int((q.get('index') or ['0'])[0])
            except Exception:file_index=0
            cfg,sources,_=source_snapshot_cached(force=False);info=sources.get(src)
            files=(info or {}).get('files') or []
            if not info or file_index<0 or file_index>=len(files):
                return self._send_json({'ok':False,'error':f'{src} CSV kaynağı bulunamadı'},404)
            item=files[file_index];path=Path(item['path'])
            try:
                # Tarayıcıya her zaman UTF-8 gönderilir; kaynak cp1254/cp1252 olsa bile Türkçe karakter bozulmaz.
                raw=path.read_bytes();text=None
                for enc in ('utf-8-sig','utf-8','cp1254','cp1252','latin-1'):
                    try:text=raw.decode(enc);break
                    except UnicodeDecodeError:continue
                body=(text if text is not None else raw.decode('utf-8',errors='replace')).encode('utf-8-sig')
            except Exception as exc:return self._send_json({'ok':False,'error':str(exc)},500)
            self.send_response(200);self.send_header('Content-Type','text/csv; charset=utf-8');self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('Connection','close');self.end_headers();self.wfile.write(body);return

        rel = 'index.html' if route in ('', '/') else urllib.parse.unquote(route.lstrip('/'))
        candidate = (APP_DIR / rel).resolve()
        try:
            candidate.relative_to(APP_DIR)
        except ValueError:
            return self._send_json({'ok': False, 'error': 'Geçersiz yol'}, 403)
        if not candidate.exists() or not candidate.is_file():
            return self._send_json({'ok': False, 'error': 'Dosya bulunamadı'}, 404)
        return self._send_file(candidate)


def open_browser(port):
    time.sleep(0.7)
    webbrowser.open(f'http://{HOST}:{port}/')


def _initial_engine_prepare():
    """Prepare the first verified read index without delaying the local GUI heartbeat.

    Halit (sıfırdan): ilk veri 0-Database/KAYNAK_INDEKS seed; farklılıklar Excel’den
    (async forceScan + accept). Seed fail → usable yok → cold UNC/Excel rebuild
    (seededFromCentral=0; INDEX MB51 cold). Usable seed → cold yok. Progressive.
    New source revisions still use controlled acceptance. No shared writable SQLite.
    """
    try:
        # Seed ASAP (before sleep) so first /api/files light can hit usable Index.
        _ensure_central_index_seed()
    except Exception:
        pass
    time.sleep(0.8)
    try:
        # Light first: never block startup on UNC managed scan (locks boot /api/files).
        cfg, sources, missing = source_snapshot_cached(force=False, light=True)
        engine=_engine_snapshot(sources)
        if missing and (engine.get('usable') or not any(sources.get(k) for k in ('MB51','MB52','ZMM048','KESIFLER'))):
            return
        # Seeded usable Index is enough for progressive boot; skip cold rebuild.
        # Background forceScan / accept will refresh when sources actually change.
        # Seed fail + not usable → fall through to cold Excel/UNC rebuild below.
        if engine.get('usable'):
            return
        if not engine.get('ready'):
            _start_engine_rebuild_background(sources)
    except Exception as exc:
        with _ENGINE_BUILD_STATE_LOCK:
            _ENGINE_BUILD_STATE['error'] = 'İlk indeks hazırlığı: '+str(exc)


def _integrity_scheduler():
    time.sleep(3)
    while True:
        try:
            engine=_engine_snapshot()
            if engine.get('usable'):
                DATA_ARCH_V2.record_index_build({**engine,'status':'ACTIVE','startedAt':engine.get('builtAt',''),'finishedAt':engine.get('builtAt','')})
                # [12] integrity TTL zaten verify_active_engine içinde (günlük)
                DATA_ARCH_V2.run_integrity_due(engine,force=False)
        except Exception as exc:
            try:DATA_ARCH_V2.audit('INTEGRITY','SCHEDULE_ERROR','SYSTEM','ENGINE','ACTIVE',{'error':str(exc)})
            except Exception:pass
        time.sleep(3600)


def _auto_final_scheduler():
    """[3] Tesis dışı otomatik kesin kayıt — periyodik tarama."""
    time.sleep(12)
    while True:
        try:
            if revision_runtime.auto_final_record_enabled(load_config()):
                try_auto_final_records(limit=10)
        except Exception as exc:
            try:DATA_ARCH_V2.audit('CONTROL','AUTO_FINAL_SCHEDULE_ERROR','SYSTEM','CONTROL','AUTO',{'error':str(exc)})
            except Exception:pass
        time.sleep(300)


class TalepHTTPServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        # When WebView2 cancels an in-flight HTTP request on navigation/close,
        # Windows reports 10053/10054. This is a client disconnect, not a
        # fatal server failure. Preserve normal error reporting otherwise.
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        if isinstance(exc, OSError) and getattr(exc, 'winerror', None) in (10053, 10054):
            return
        return super().handle_error(request, client_address)


def main():
    selected_port = PORT
    try:
        httpd = TalepHTTPServer((HOST, selected_port), Handler)
    except OSError as exc:
        print(f'Yerel port {selected_port} başlatılamadı: {exc}')
        return 20

    if os.environ.get('TALEP_NO_BROWSER', '').strip().lower() not in ('1', 'true'):
        threading.Thread(target=open_browser, args=(selected_port,), daemon=True).start()

    threading.Thread(target=_integrity_scheduler,name='talep-integrity-scheduler',daemon=True).start()
    threading.Thread(target=_auto_final_scheduler,name='talep-auto-final',daemon=True).start()
    threading.Thread(target=_initial_engine_prepare,name='talep-initial-index',daemon=True).start()

    try:user_context(audit=True)
    except Exception:pass
    cfg = load_config()
    print('=' * 76)
    print('TALEP KONTROL - YEREL SERVİS')
    print('Dış kaynak klasörü :', cfg.get('external_root', ''))
    print('Paket CSV yedeği   :', BUNDLED_ROOT)
    print('Veri motoru         : CSV -> Parquet + SQLite indeks (büyük veri tarayıcıya taşınmaz).')
    print('-' * 76)
    print(f'Uygulama: http://{HOST}:{selected_port}/')
    print('Tarayıcı sayfası kapandığında yerel servis otomatik kapanır.')
    print('=' * 76)
    threading.Thread(target=client_watchdog, args=(httpd,), daemon=True).start()
    try:
        httpd.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == '__main__':
    raise SystemExit(main() or 0)

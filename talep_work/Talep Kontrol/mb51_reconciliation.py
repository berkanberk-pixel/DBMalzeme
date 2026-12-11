"""Scoped SAP transfer reconciliation. No shared writes and no guessed legs.

Only a verified source leg contributes to actual quantity. Receiving legs are
excluded so a transfer cannot be counted twice. Ambiguous source, unit, event
identity or reverse direction returns an unverified result, never a zero balance.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

MOVEMENTS = {'301': 1, '302': -1, '311': 1, '312': -1,
             '401': 1, '402': -1, '411': 1, '412': -1}
EPS = Decimal('0.0000001')


def text(value):
    return str(value if value is not None else '').strip()


def unit(value):
    value = text(value).upper()
    return {'AD': 'AD', 'ADT': 'AD', 'ADET': 'AD', 'M': 'M', 'MT': 'M', 'M.': 'M', 'MT.': 'M', 'KG.': 'KG'}.get(value, value)


def decimal(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError('Miktar sayısal değil.')
    if not result.is_finite():
        raise ValueError('Miktar sonlu bir sayı olmalıdır.')
    return result


def unknown(message, **extra):
    return {'found': False, 'actualQty': None, 'events': 0,
            'status': 'KONTROL_EDILEMEDI', 'state': 'UNVERIFIED',
            'pendingQty': None, 'excessQty': None, 'lastDate': '',
            'verified': False, 'error': message, **extra}


def make_scope(source_uy, source_dy, target_uy, target_dy, uom=''):
    return dict(source_uy=text(source_uy), source_dy=text(source_dy),
                target_uy=text(target_uy), target_dy=text(target_dy), uom=unit(uom))


def header_scope(header, uom=''):
    scope=make_scope(header.get('KaynakUY'), header.get('KaynakDepo'),
                      header.get('HedefUY'), header.get('HedefDepo'), uom)
    if text(header.get('KontrolID')):scope['historicalControlId']=text(header['KontrolID'])
    return scope


def master_unit(connection, material, *plants):
    """Tekil MB52 temel birimi; boş/çoklu plant biriminde '' (fail-closed).

    Önce verilen üretim yerlerinde arar; bulunamazsa malzeme genelinde tekil
    birime düşer (UI enrichEmptyReservationUoms ile aynı mantık). Çakışmada ''.
    """
    code = text(material)
    if not code:
        return ''
    plants = [text(p) for p in plants if text(p)]
    if plants:
        placeholders = ','.join('?' for _ in plants)
        rows = connection.execute(
            f'SELECT DISTINCT uom FROM mb52 WHERE material_code=? AND plant IN ({placeholders})',
            (code, *plants)).fetchall()
        units = {unit(r[0]) for r in rows if text(r[0])}
        if len(units) == 1:
            return units.pop()
        if len(units) > 1:
            return ''
    rows = connection.execute(
        'SELECT DISTINCT uom FROM mb52 WHERE material_code=?', (code,)).fetchall()
    units = {unit(r[0]) for r in rows if text(r[0])}
    return units.pop() if len(units) == 1 else ''


_SCOPE_KEYS = ('source_uy', 'source_dy', 'target_uy', 'target_dy', 'uom')


def _collapse_uom_scopes(scopes):
    """Aynı kaynak-hedef depoda '' ile dolu birimi tek kapsama indirger.

    MB52 yedek birimi yokken bile kardeş ZMM048 satırındaki tekil dolu birim
    boş birimi kapatır. Gerçekten çelişen dolu birimler fail-closed kalır.
    """
    by_depot = {}
    for scope in scopes:
        depot = scope[:4]
        by_depot.setdefault(depot, set()).add(scope[4])
    collapsed = set()
    for depot, uoms in by_depot.items():
        nonempty = {u for u in uoms if u}
        if len(nonempty) == 1:
            collapsed.add(depot + (next(iter(nonempty)),))
        elif not nonempty:
            collapsed.add(depot + ('',))
        else:
            for uom in uoms:
                collapsed.add(depot + (uom,))
    return collapsed


def scope_from_reservation(connection, reservation, material,
                            target_uy='', target_dy='', preferred_uom=''):
    """ZMM048'den tekil kaynak-hedef-birim kapsamı.

    target_uy/target_dy verilirse yalnız o hedefe giden satırlar dikkate alınır
    (aynı rezervasyonda başka hedefler keşif fiilini düşürmez). preferred_uom
    veya MB52 master_unit, depo rotası tekilken çelişen dolu birimleri çözer.
    """
    rows = connection.execute('''SELECT DISTINCT source_uy,source_dy,target_uy,target_dy,uom
          FROM zmm048 WHERE reservation_no=? AND material_code=?''',
          (text(reservation), text(material))).fetchall()
    if not rows:
        raise ValueError('Rezervasyon/malzeme için tek bir kaynak-hedef depo ve birim doğrulanamadı.')
    want_uy, want_dy = text(target_uy), text(target_dy)
    if want_uy and want_dy:
        targeted = [r for r in rows
                    if text(r[2]) == want_uy and text(r[3]) == want_dy]
        if not targeted:
            raise ValueError('Rezervasyon/malzeme için tek bir kaynak-hedef depo ve birim doğrulanamadı.')
        rows = targeted
    # ZMM048 «Giriş ölçü birimi» sık boş; boş birimi MB52 tekil temel birimiyle doldur.
    # Aksi halde '' ile 'AD' ayrı kapsam sayılıp keşif/MB51 doğrulaması düşer.
    scopes = set()
    for row in rows:
        scope = make_scope(*tuple(row))
        if not scope['uom']:
            filled = master_unit(connection, material, scope['source_uy'], scope['target_uy'])
            if filled:
                scope['uom'] = filled
        scopes.add(tuple(scope[k] for k in _SCOPE_KEYS))
    scopes = _collapse_uom_scopes(scopes)
    if len(scopes) == 1:
        return dict(zip(_SCOPE_KEYS, scopes.pop()))
    # Depo rotası tekil, birim çelişkili: keşif/MB52 birimi çakışan dolu
    # birimlerden biriyle eşleşiyorsa onu seç (uydurma yok).
    depots = {scope[:4] for scope in scopes}
    if len(depots) == 1:
        depot = next(iter(depots))
        nonempty = {scope[4] for scope in scopes if scope[4]}
        pref = unit(preferred_uom)
        filled = master_unit(connection, material, depot[0], depot[2])
        for candidate in (pref, filled):
            if candidate and candidate in nonempty:
                return dict(zip(_SCOPE_KEYS, depot + (candidate,)))
            if candidate and not nonempty:
                return dict(zip(_SCOPE_KEYS, depot + (candidate,)))
    raise ValueError('Rezervasyon/malzeme için tek bir kaynak-hedef depo ve birim doğrulanamadı.')


def scope_from_stock_legs(rows, target_uy, target_dy, uom, hint_source=None):
    """ZMM048 yokken STOCK_LEDGER: bilinen hedef + tek diğer stok bacağı = kaynak.

    Keşif fiili (F-010) için: tamamlanmış rezervasyon ZMM048'den düşer ama MB51
    stok bacakları kalır. Hedef depo biliniyorsa ve rezervasyonda tam iki stok
    deposu varsa kaynak/hedef uydurulmaz — tek alternatif kaynak seçilir.
    3+ bacakta hint_source (ZMM048 hedefe göre tekil kaynak) bacaklar içindeyse
    o kaynak kullanılır; aksi halde fail-closed.
    """
    target = (text(target_uy), text(target_dy))
    resolved = unit(uom)
    if not all(target) or not resolved:
        return None
    legs = {(text(r.get('plant')), text(r.get('dy'))) for r in rows
            if text(r.get('plant')) and text(r.get('dy'))}
    if target not in legs:
        return None
    others = [leg for leg in legs if leg != target]
    if len(others) == 1:
        source = others[0]
    else:
        hint = _as_depot_hint(hint_source)
        if hint and hint in others:
            source = hint
        else:
            return None
    if not all(source) or source == target:
        return None
    return make_scope(source[0], source[1], target[0], target[1], resolved)


def _as_depot_hint(hint_source):
    if hint_source is None:
        return None
    if len(hint_source) < 2:
        return None
    hint = (text(hint_source[0]), text(hint_source[1]))
    return hint if all(hint) else None


def scope_from_single_leg_target(rows, target_uy, target_dy, uom, hint_source=None):
    """ZMM048 yok + yalnız hedef stok bacağı: kaynak uydurma yok.

    hint_source (COMMITTED veya kapasite Kaynak ÜY/DY) hedeften farklıysa tam
    kapsam döner. Hint yoksa None — çağıran F-010 için hedef fiili sayar.
    """
    target = (text(target_uy), text(target_dy))
    resolved = unit(uom)
    if not all(target) or not resolved:
        return None
    legs = {(text(r.get('plant')), text(r.get('dy'))) for r in rows
            if text(r.get('plant')) and text(r.get('dy'))}
    if legs != {target}:
        return None
    if not _has_inbound_target_receipt(rows, target):
        return None
    hint = _as_depot_hint(hint_source)
    if hint and hint != target:
        return make_scope(hint[0], hint[1], target[0], target[1], resolved)
    return None


def _has_inbound_target_receipt(rows, target):
    """STOCK_LEDGER hedef bacağında yönü doğru en az bir nakil var mı?"""
    for raw in rows:
        stock = (text(raw.get('plant')), text(raw.get('dy')))
        if stock != target:
            continue
        move = text(raw.get('movement')).upper()
        if move not in MOVEMENTS:
            continue
        try:
            signed_qty = decimal(raw.get('qty'))
        except ValueError:
            continue
        # reconcile_rows STOCK_LEDGER hedef kuralı: signed * MOVEMENTS[move] >= 0
        if signed_qty * MOVEMENTS[move] >= 0 and signed_qty != 0:
            return True
    return False


def _count_single_leg_target_receipt(connection, rows, material, target_uy, target_dy, uom):
    """F-010: tek stok bacağı = keşif hedefi → inbound miktarı (kaynak uydurulmaz).

    Birim MB52/keşif (preferred uom) ile doğrulanır. 0/2+/belirsiz → None.
    """
    target = (text(target_uy), text(target_dy))
    resolved = unit(uom)
    if not all(target) or not resolved:
        return None
    legs = {(text(r.get('plant')), text(r.get('dy'))) for r in rows
            if text(r.get('plant')) and text(r.get('dy'))}
    if legs != {target}:
        return None
    needs_master = any(r.get('uom_layout') == 'MASTER_BASE_REQUIRED' for r in rows)
    if needs_master:
        filled = master_unit(connection, material, target_uy)
        if not filled or filled != resolved:
            return None
    total, events = Decimal(0), 0
    for raw in rows:
        stock = (text(raw.get('plant')), text(raw.get('dy')))
        if stock != target:
            continue
        move = text(raw.get('movement')).upper()
        if move not in MOVEMENTS:
            continue
        if not text(raw.get('doc')):
            return None
        try:
            signed_qty = decimal(raw.get('qty'))
        except ValueError:
            return None
        if signed_qty * MOVEMENTS[move] < 0:
            return None
        row_uom = resolved if raw.get('uom_layout') == 'MASTER_BASE_REQUIRED' else unit(raw.get('uom'))
        if row_uom and row_uom != resolved:
            return None
        # STOCK_LEDGER hedef: ham işaretli miktar (reconcile_rows ile aynı).
        total += signed_qty
        events += 1
    if events <= 0 or total <= EPS:
        return None
    return {
        'verified': True, 'found': True, 'actualQty': float(total), 'events': events,
        'scopeEvidence': 'SINGLE_LEG_TARGET_RECEIPT',
        'scope': {'target_uy': target[0], 'target_dy': target[1], 'uom': resolved},
    }


def _committed_scope_for_target(committed_scope, target_uy, target_dy, uom):
    """COMMITTED Kaynak/Hedef — hedef keşif deposuyla eşleşirse kapsam."""
    if not committed_scope:
        return None
    scope = make_scope(
        committed_scope.get('source_uy'), committed_scope.get('source_dy'),
        committed_scope.get('target_uy'), committed_scope.get('target_dy'),
        committed_scope.get('uom') or uom)
    target = (text(target_uy), text(target_dy))
    if (scope['target_uy'], scope['target_dy']) != target:
        return None
    if not all(scope[k] for k in _SCOPE_KEYS):
        return None
    if (scope['source_uy'], scope['source_dy']) == target:
        return None
    if unit(uom) and scope['uom'] != unit(uom):
        return None
    out = dict(scope)
    cid = text(committed_scope.get('historicalControlId') or committed_scope.get('KontrolID'))
    if cid:
        out['historicalControlId'] = cid
    out['scopeEvidence'] = 'VERIFIED_COMMITTED_RECORD_SCOPE'
    return out


def _zmm048_source_hint(connection, reservation, material, target_uy, target_dy):
    """Hedefe giden ZMM048 satırlarından tekil kaynak deposu (birim yok sayılır)."""
    want_uy, want_dy = text(target_uy), text(target_dy)
    if not (want_uy and want_dy):
        return None
    rows = connection.execute(
        '''SELECT DISTINCT source_uy,source_dy FROM zmm048
           WHERE reservation_no=? AND material_code=? AND target_uy=? AND target_dy=?''',
        (text(reservation), text(material), want_uy, want_dy)).fetchall()
    sources = {(text(r[0]), text(r[1])) for r in rows if text(r[0]) and text(r[1])}
    if len(sources) != 1:
        return None
    return sources.pop()

def reconcile_rows(rows, reservation, material, approved_qty, scope):
    try:
        approved = decimal(approved_qty)
    except ValueError as exc:
        return unknown(str(exc))
    if approved < 0:
        return unknown('Onaylanan miktar negatif olamaz.')
    input_scope=dict(scope)
    scope = make_scope(*(scope.get(k) for k in
        ('source_uy', 'source_dy', 'target_uy', 'target_dy', 'uom')))
    scope.update({k:input_scope[k] for k in ('stockLedgerScopeVerified','scopeEvidence','baseUnitVerified','historicalControlId') if k in input_scope})
    source = (scope['source_uy'], scope['source_dy'])
    target = (scope['target_uy'], scope['target_dy'])
    if not all(source + target) or source == target or not scope['uom']:
        return unknown('Kaynak/hedef ÜY-depo ve ölçü birimi eksiksiz ve farklı olmalıdır.', scope=scope)
    candidates, issues, mirrors, excluded, ignored = [], [], [], 0, 0
    source_only=[]
    for raw in rows:
        row = dict(raw)
        if text(row.get('reservation')) != text(reservation) or text(row.get('material_code')) != text(material):
            continue
        move = text(row.get('movement')).upper()
        if move not in MOVEMENTS:
            ignored += 1
            continue
        stock_leg = (text(row.get('plant')), text(row.get('dy')))
        if row.get('route_layout')=='STOCK_LEDGER':
            if not scope.get('stockLedgerScopeVerified'):
                issues.append('Stok satırı biçimindeki MB51 için benzersiz rezervasyon/kayıt kaynak-hedef kapsamı doğrulanamadı.')
                continue
            if stock_leg==source:
                source_only.append(row)
                continue
            if stock_leg!=target:
                excluded+=1
                continue
            if not text(row.get('doc')):
                issues.append('MB51 malzeme belge numarası eksik.')
                continue
            if row.get('uom_layout')=='MASTER_BASE_REQUIRED' and not scope.get('baseUnitVerified'):
                issues.append('MB51 temel miktar birimi malzeme ana verisinden doğrulanamadı.')
                continue
            if unit(row.get('uom'))!=scope['uom']:
                issues.append('MB51 miktar birimi onay birimiyle uyuşmuyor.')
                continue
            try:
                signed_qty=decimal(row.get('qty'))
            except ValueError as exc:
                issues.append(str(exc))
                continue
            if signed_qty*MOVEMENTS[move]<0:
                issues.append('Hedef stok satırının miktar işareti hareket/ters kayıt yönüyle uyuşmuyor.')
                continue
            candidates.append((row,signed_qty))
            continue
        explicit_source = (text(row.get('source_plant')), text(row.get('source_dy')))
        receiver = (text(row.get('target_plant')), text(row.get('target_dy')))
        # 311/312 are same-plant transfers, so the missing target plant is known.
        if move in ('311', '312') and not receiver[0] and stock_leg[0]:
            receiver = (stock_leg[0], receiver[1])
        if stock_leg == target:
            if all(explicit_source) and explicit_source != source:
                excluded += 1
            else:
                mirrors.append(row)
            continue
        sender = explicit_source if all(explicit_source) else stock_leg
        if sender != source:
            # A fully identified different depot is outside this approval.
            if all(sender):
                excluded += 1
            else:
                issues.append('MB51 satırının teslim eden üretim yeri/deposu eksik.')
            continue
        if all(explicit_source) and all(stock_leg) and stock_leg != source:
            issues.append('MB51 stok bacağı ile teslim eden depo tutarsız.')
            continue
        if not all(receiver):
            issues.append('MB51 teslim alan üretim yeri/deposu eksik; rezervasyondan varsayılmadı.')
            continue
        if receiver != target:
            excluded += 1
            continue
        if unit(row.get('uom')) != scope['uom']:
            issues.append('MB51 ve onay ölçü birimleri uyuşmuyor veya MB51 birimi eksik.')
            continue
        if not text(row.get('doc')):
            issues.append('MB51 malzeme belge numarası eksik.')
            continue
        try:
            qty = abs(decimal(row.get('qty')))
        except ValueError as exc:
            issues.append(str(exc))
            continue
        # Match only the original source leg, including its reversal. If the
        # export stores reversals with swapped endpoints, a sample is required;
        # such a receiver-only event must never release a pending commitment.
        candidates.append((row, qty * MOVEMENTS[move]))
    if source_only and not candidates:
        issues.append('Yalnız kaynak stok satırı bulundu; hedefe fiili teslim doğrulanamadı.')
    if mirrors and not candidates:
        issues.append('Yalnız teslim alan stok bacağı bulundu; kaynak bacağı veya ters kayıt yönü doğrulanamadı.')
    if ignored and not candidates and not mirrors and not excluded:
        issues.append('Rezervasyondaki hareketler nakil mutabakatı kapsamı dışında.')
    seen, accepted, duplicates = {}, [], 0
    for row, qty in candidates:
        # Full SAP document identity permits exact duplicate elimination.
        full = all(text(row.get(k)) for k in ('doc_year', 'doc_item'))
        route = (source, target)
        if full:
            identity = (text(row['doc']), text(row['doc_year']), text(row['doc_item']),
                        text(row['movement']), text(material), route)
        else:
            identity = (text(row['doc']), text(row.get('date')), text(row.get('posting_date')),
                        text(row['movement']), text(material), route, qty, unit(row.get('uom')))
        signature = (qty, unit(row.get('uom')), text(row.get('posting_date')), text(row.get('pyp')))
        if identity in seen:
            if full and seen[identity] == signature:
                duplicates += 1
                continue
            issues.append('Tekrarlanan veya çelişen MB51 olayı; belge yılı/kalemiyle tekillik doğrulanamadı.')
            continue
        seen[identity] = signature
        accepted.append((row, qty))
    if issues:
        return unknown(' | '.join(dict.fromkeys(issues)), scope=scope,
                       excludedRows=excluded, receiverRows=len(mirrors), duplicateRows=duplicates,
                       ignoredRows=ignored)
    def mirror_key(row):
        return (text(row.get('doc')), text(row.get('doc_year')), text(row.get('doc_item')),
                text(row.get('movement')), abs(decimal(row.get('qty'))), unit(row.get('uom')))
    try:
        source_events = {mirror_key(row) for row, _ in accepted}
        if any(mirror_key(row) not in source_events for row in mirrors):
            return unknown('Teslim alan stok bacağının eşleşen kaynak olayı bulunamadı.',
                           scope=scope, receiverRows=len(mirrors), excludedRows=excluded)
    except ValueError as exc:
        return unknown(str(exc), scope=scope)
    actual = sum((qty for _, qty in accepted), Decimal(0))
    if actual < -EPS:
        return unknown('Net ters kayıt miktarı ileri hareketi aşıyor; kaynak dönem/yönü doğrulanmalı.', scope=scope)
    actual = max(actual, Decimal(0))
    if not accepted:
        state, status = 'WAITING', 'MB51_BEKLENIYOR'
    elif actual <= EPS and any(qty < 0 for _, qty in accepted):
        state, status = 'REVERSED', 'FIILI_MIKTAR_FARKI'
    elif abs(actual - approved) <= EPS:
        state, status = 'MATCHED', 'MUTABIK'
    elif actual < approved:
        state, status = 'PARTIAL', 'FIILI_MIKTAR_FARKI'
    else:
        state, status = 'EXCESS', 'FIILI_MIKTAR_FARKI'
    return dict(found=bool(accepted), actualQty=float(actual), events=len(accepted),
                status=status, state=state, verified=True, pendingQty=float(max(approved-actual, Decimal(0))),
                excessQty=float(max(actual-approved, Decimal(0))), approvedQty=float(approved), scope=scope,
                lastDate=max((text(row.get('posting_date')) for row, _ in accepted), default=''),
                excludedRows=excluded, receiverRows=len(mirrors), duplicateRows=duplicates, ignoredRows=ignored)


def reconcile_connection(connection, reservation, material, approved_qty=0, scope=None):
    try:
        scope = scope if scope is not None else scope_from_reservation(connection, reservation, material)
        # Old indexes remain readable; new metadata improves identity on rebuild.
        rows = [dict(r) for r in connection.execute('SELECT * FROM mb51 WHERE reservation=? AND material_code=?',
                                  (text(reservation), text(material))).fetchall()]
        scope=dict(scope)
        if any(r.get('route_layout')=='STOCK_LEDGER' for r in rows):
            current=connection.execute('SELECT COUNT(*) FROM zmm048 WHERE reservation_no=? AND material_code=?',(text(reservation),text(material))).fetchone()[0]
            legs={(text(r.get('plant')),text(r.get('dy'))) for r in rows
                  if text(r.get('plant')) and text(r.get('dy'))}
            expected={(scope['source_uy'],scope['source_dy']),(scope['target_uy'],scope['target_dy'])}
            scope_in_legs=(all(scope.get(k) for k in _SCOPE_KEYS) and expected <= legs
                           and (scope['source_uy'],scope['source_dy'])!=(scope['target_uy'],scope['target_dy']))
            # Tam iki bacak = klasik UNIQUE_STOCK_LEGS; fazladan gürültü bacağı
            # (401/411 vb.) varken yalnız ZMM048/hedef ipucuyla gelen kapsam kabul.
            unique_legs=scope_in_legs and len(legs)==2 and legs==expected
            if current:
                try:
                    # Sağlanan kapsamdaki hedefe göre filtrele; çok hedefli
                    # ZMM048 keşif fiilini yeniden düşürmesin (#30 ailesi).
                    reference=scope_from_reservation(
                        connection,reservation,material,
                        target_uy=scope.get('target_uy'),target_dy=scope.get('target_dy'),
                        preferred_uom=scope.get('uom'))
                except ValueError:
                    # ZMM048 birim/kapsam belirsizken (ör. '' vs AD, MB52 yedeksiz)
                    # depot_actual UNIQUE_STOCK_LEGS ile kurtarmış olabilir; aynı
                    # stok bacağı eşleşmesi burada da kabul edilir — aksi halde
                    # keşif fiili aynı toast ile yeniden düşer.
                    if scope_in_legs:
                        scope.update(stockLedgerScopeVerified=True,scopeEvidence='UNIQUE_STOCK_LEGS')
                    else:
                        return unknown('Rezervasyon/malzeme için tek bir kaynak-hedef depo ve birim doğrulanamadı.')
                else:
                    if any(reference[k]!=scope[k] for k in ('source_uy','source_dy','target_uy','target_dy','uom')):
                        return unknown('MB51 stok satırı ile rezervasyonun kaynak/hedef/birim kapsamı uyuşmuyor.')
                    scope.update(stockLedgerScopeVerified=True,scopeEvidence='UNIQUE_ZMM048_SCOPE')
            elif scope.get('historicalControlId'):
                scope.update(stockLedgerScopeVerified=True,scopeEvidence='VERIFIED_COMMITTED_RECORD_SCOPE')
            else:
                # ZMM048 düşmüş tamamlanmış nakil: yalnız stok bacakları tekil
                # kaynak+hedef olarak sağlanan kapsamla birebir örtüşüyorsa kabul.
                # Tek bacak = hedef: kaynak COMMITTED/kapasite hint ile doluysa
                # (MB51'de kaynak uydurulmaz) F-010 keşif fiili için kabul.
                single_target = (
                    all(scope.get(k) for k in _SCOPE_KEYS)
                    and legs == {(scope['target_uy'], scope['target_dy'])}
                    and (scope['source_uy'], scope['source_dy']) != (scope['target_uy'], scope['target_dy'])
                )
                if unique_legs:
                    scope.update(stockLedgerScopeVerified=True,scopeEvidence='UNIQUE_STOCK_LEGS')
                elif single_target:
                    scope.update(stockLedgerScopeVerified=True,
                                 scopeEvidence=scope.get('scopeEvidence') or 'SINGLE_LEG_TARGET_RECEIPT')
                else:
                    return unknown('Teslim eden depo MB51 çıktısında yok; benzersiz rezervasyon veya doğrulanmış kayıt kapsamı gerekli.')
            if any(r.get('uom_layout')=='MASTER_BASE_REQUIRED' for r in rows):
                filled=master_unit(connection,material,scope['source_uy'],scope['target_uy'])
                if not filled or filled!=scope['uom']:
                    return unknown('MB51 birimi yok; MB52 malzeme temel birimi tekil/eşleşir biçimde doğrulanamadı.')
                scope['baseUnitVerified']=True
                for r in rows:
                    if r.get('uom_layout')=='MASTER_BASE_REQUIRED':r['uom']=scope['uom']
        return reconcile_rows(rows, reservation, material, approved_qty, scope)
    except Exception as exc:
        return unknown(str(exc))


def group_control_rows(rows):
    """A reservation material is compared to its approved total, not each item."""
    groups = {}
    for row in rows:
        code = text(row.get('MalzemeKodu'))
        if not code:
            continue
        group = groups.setdefault(code, {'materialCode': code, 'approvedQty': Decimal(0),
                                        'units': set(), 'rows': []})
        group['units'].add(unit(row.get('Birim')))
        if text(row.get('KalemKarari')).upper() == 'ONAYLA':
            group['approvedQty'] += decimal(text(row.get('OnaylananMiktar') or '0').replace(',', '.'))
        group['rows'].append(row)
    for group in groups.values():
        group['approvedQty'] = float(group['approvedQty'])
        group['uom'] = next(iter(group['units'])) if len(group['units']) == 1 else ''
    return list(groups.values())


_EMPTY_DEPOT_ISSUED = (
    'Bu depo/malzeme için MB51 nakil kanıtı bulunamadı.',
    'Bu depo için doğrulanmış gelen nakil bulunamadı.',
)


def depot_discovery_issued(connection, material, target_uy, target_dy, uom,
                           source_hint=None, committed_scope=None,
                           committed_scope_for=None):
    """Closed MB51 receipts for keşif remaining (F-010).

    No inbound transfer evidence ⇒ verified 0 (never delivered). Ambiguous or
    partial routes stay unverified — capacity must not invent a balance.
    """
    result = depot_actual(
        connection, material, target_uy, target_dy, uom,
        source_hint=source_hint, committed_scope=committed_scope,
        committed_scope_for=committed_scope_for)
    if result.get('verified'):
        return result
    err = text(result.get('error'))
    if err in _EMPTY_DEPOT_ISSUED:
        return {
            'verified': True, 'found': False, 'actualQty': 0.0, 'events': 0,
            'routes': 0, 'error': '', 'empty': True,
            'scope': {
                'target_uy': text(target_uy), 'target_dy': text(target_dy),
                'uom': unit(uom),
            },
        }
    return result


def _resolve_mb51_primary_scope(connection, reservation, material, rows,
                                target_uy, target_dy, uom, source_hint=None,
                                committed_scope=None, committed_scope_for=None):
    """ZMM048 yokken kapsam merdiveni: COMMITTED → 2 bacak → tek bacak+hint.

    Kaynak MB51'den uydurulmaz. Dönüş: (scope_dict | None, single_leg_result | None).
    single_leg_result doluysa F-010 yalnız hedef fiili sayılmıştır (kaynak yok).
    """
    per_res = None
    if committed_scope_for is not None:
        try:
            per_res = committed_scope_for(reservation, material)
        except Exception:
            per_res = None
    committed = _committed_scope_for_target(
        per_res if per_res is not None else committed_scope,
        target_uy, target_dy, uom)
    if committed:
        return committed, None
    zmm_hint = _zmm048_source_hint(connection, reservation, material, target_uy, target_dy)
    hint = zmm_hint or _as_depot_hint(source_hint)
    scope = scope_from_stock_legs(rows, target_uy, target_dy, uom, hint_source=hint)
    if scope:
        return scope, None
    scope = scope_from_single_leg_target(
        rows, target_uy, target_dy, uom, hint_source=hint)
    if scope:
        if hint and _as_depot_hint(hint) == (scope['source_uy'], scope['source_dy']):
            scope = dict(scope)
            scope['scopeEvidence'] = 'SINGLE_LEG_TARGET_RECEIPT'
        return scope, None
    counted = _count_single_leg_target_receipt(
        connection, rows, material, target_uy, target_dy, uom)
    if counted:
        return None, counted
    return None, None


def depot_actual(connection, material, target_uy, target_dy, uom,
                 source_hint=None, committed_scope=None, committed_scope_for=None):
    """Read-only depot receipt total; reuse transfer validation for each route.

    An unresolved contributing reservation invalidates the whole total, rather
    than silently returning a partial amount. Project attribution is not inferred.

    ZMM048 yokken MB51-öncelikli merdiven (Halit / DTK-67): COMMITTED Kaynak/Hedef
    → iki stok bacağı → tek bacak hedef inbound (+ isteğe bağlı kaynak hint).
    F-010 formülü değişmez; kaynak deposu MB51'den uydurulmaz.
    """
    material, target_dy, target_uy = text(material), text(target_dy), text(target_uy)
    if not target_uy:
        plants = {text(r[0]) for r in connection.execute(
            "SELECT DISTINCT uy FROM depots WHERE dy=? AND TRIM(COALESCE(uy,''))<>''", (target_dy,))}
        if len(plants) != 1:
            return unknown('Hedef deponun üretim yeri tekil olarak doğrulanamadı.')
        target_uy = plants.pop()
    if not target_dy or not unit(uom):
        return unknown('Hedef depo ve keşif ölçü birimi zorunludur.')
    target = (target_uy, target_dy)
    # Keep all legs for candidate reservations: source/receiver mirrors must be
    # checked together, not independently summed with ABS(qty).
    all_rows = [dict(r) for r in connection.execute(
        'SELECT * FROM mb51 WHERE material_code=?', (material,))
        if text(r['movement']) in MOVEMENTS]
    relevant = [r for r in all_rows if
        ((text(r.get('target_dy')) == target_dy and
          text(r.get('target_plant') or (r.get('plant') if text(r.get('movement')) in ('311','312') else '')) in ('', target_uy))
         or (text(r.get('dy')) == target_dy and text(r.get('plant')) in ('',target_uy)))]
    if not relevant:
        return unknown('Bu depo/malzeme için MB51 nakil kanıtı bulunamadı.')
    total, events, routes_count = Decimal(0), 0, 0
    for reservation in {text(r.get('reservation')) for r in relevant}:
        rows = [r for r in all_rows if text(r.get('reservation')) == reservation]
        local = [r for r in relevant if text(r.get('reservation')) == reservation]
        routes = set()
        if any(r.get('route_layout') == 'STOCK_LEDGER' for r in local):
            try:
                scope = scope_from_reservation(
                    connection, reservation, material,
                    target_uy=target_uy, target_dy=target_dy, preferred_uom=uom)
                single_leg = None
            except ValueError as exc:
                # MB51-öncelikli merdiven: COMMITTED → 2 bacak → tek bacak hedef.
                scope, single_leg = _resolve_mb51_primary_scope(
                    connection, reservation, material, rows,
                    target_uy, target_dy, uom,
                    source_hint=source_hint, committed_scope=committed_scope,
                    committed_scope_for=committed_scope_for)
                if single_leg:
                    total += decimal(single_leg['actualQty'])
                    events += single_leg['events']
                    routes_count += 1
                    continue
                if not scope:
                    return unknown(str(exc))
            if not scope.get('uom'):
                scope = dict(scope)
                scope['uom'] = unit(uom)
            if (scope['target_uy'],scope['target_dy']) == target:
                if scope['uom'] != unit(uom):
                    return unknown('MB51/rezervasyon ile keşif birimi uyuşmuyor.')
                result = reconcile_connection(connection,reservation,material,0,scope)
                if not result.get('verified') or not result.get('found'):
                    return unknown(result.get('error') or 'MB51 fiili teslim doğrulanamadı.')
                total += decimal(result['actualQty']); events += result['events']; routes_count += 1
            elif (scope['source_uy'],scope['source_dy']) != target:
                return unknown('Stok satırının rezervasyon kaynak/hedef kapsamı uyuşmuyor.')
            # Outgoing stock-only transfers do not belong to receipts.
            continue
        for row in local:
            stock = (text(row.get('plant')),text(row.get('dy')))
            receiver = (text(row.get('target_plant')),text(row.get('target_dy')))
            if text(row.get('movement')) in ('311','312') and not receiver[0]:
                receiver = (stock[0],receiver[1])
            if stock == target:
                continue  # receiving mirrors are validated against source events below
            sender = (text(row.get('source_plant')),text(row.get('source_dy')))
            if not all(sender):sender=stock
            if receiver != target or not all(sender):
                return unknown('MB51 naklinin teslim eden/alan üretim yeri-depo kapsamı eksik.')
            routes.add(sender)
        if not routes:
            # Only clearly identified outgoing rows can be safely ignored.
            if all((text(r.get('plant')),text(r.get('dy'))) == target
                   and text(r.get('target_dy')) and
                   (text(r.get('target_plant') or r.get('plant')),text(r.get('target_dy'))) != target
                   for r in local):
                continue
            return unknown('Yalnız teslim alan stok bacağı bulundu; kaynak olayı doğrulanamadı.')
        # Do not let an outgoing transfer at this depot masquerade as a receiver mirror.
        checked_rows=[r for r in rows if not (
            (text(r.get('plant')),text(r.get('dy'))) == target and
            text(r.get('target_dy')) and
            (text(r.get('target_plant') or r.get('plant')),text(r.get('target_dy'))) != target)]
        def event_key(r):
            # Quantity/unit validation remains in reconcile_rows. Document keys
            # only associate receiver mirrors with their original source route.
            return tuple(text(r.get(k)) for k in ('doc','doc_year','doc_item','movement'))
        source_keys={sender:{event_key(r) for r in checked_rows
            if ((text(r.get('source_plant')),text(r.get('source_dy'))) if
                all(text(r.get(k)) for k in ('source_plant','source_dy')) else
                (text(r.get('plant')),text(r.get('dy')))) == sender}
            for sender in routes}
        all_keys=set().union(*source_keys.values())
        if any((text(r.get('plant')),text(r.get('dy'))) == target and event_key(r) not in all_keys
               for r in checked_rows):
            return unknown('Teslim alan stok bacağının eşleşen kaynak olayı bulunamadı.')
        for sender in routes:
            scope=make_scope(*sender,*target,uom)
            route_rows=[r for r in checked_rows if
                (text(r.get('plant')),text(r.get('dy'))) != target or event_key(r) in source_keys[sender]]
            result=reconcile_rows(route_rows,reservation,material,0,scope)
            if not result.get('verified') or not result.get('found'):
                return unknown(result.get('error') or 'MB51 fiili teslim doğrulanamadı.')
            total+=decimal(result['actualQty']);events+=result['events'];routes_count+=1
    if not routes_count:
        return unknown('Bu depo için doğrulanmış gelen nakil bulunamadı.')
    return {'verified':True,'found':True,'actualQty':float(total),'events':events,
            'routes':routes_count,'error':'','scope':{'target_uy':target_uy,'target_dy':target_dy,'uom':unit(uom)}}


def report_event(connection, raw, depots, cache=None):
    """Signed contribution of one raw row to the selected depot scope.

    Raw rows remain visible. Source/receiver copies and exact duplicates have
    zero contribution only after route reconciliation succeeds. Unknown events
    remain null. cache is request-local, never shared between snapshots.
    """
    row=dict(raw);cache=cache if cache is not None else {}
    def fail(reason):
        return {'signedQty':None,'movementDirection':'YÖN DOĞRULANAMADI: '+reason,
                'movementVerified':False,'eventCounted':False}
    try:
        code,reservation=text(row.get('material_code')),text(row.get('reservation'))
        key=(reservation,code)
        if key not in cache:
            cache[key]=[dict(r) for r in connection.execute(
                'SELECT * FROM mb51 WHERE reservation=? AND material_code=?',(reservation,code))
                if text(r['movement']) in MOVEMENTS]
        rows=cache[key]
        def stock(r):return (text(r.get('plant')),text(r.get('dy')))
        def route(r):
            sender=(text(r.get('source_plant')),text(r.get('source_dy')))
            if not all(sender):sender=stock(r)
            receiver=(text(r.get('target_plant')),text(r.get('target_dy')))
            if text(r.get('movement')) in ('311','312') and not receiver[0]:receiver=(stock(r)[0],receiver[1])
            return sender,receiver
        def event(r):return tuple(text(r.get(k)) for k in ('doc','doc_year','doc_item','movement'))
        ledger=row.get('route_layout')=='STOCK_LEDGER'
        if ledger:
            scope=scope_from_reservation(connection,reservation,code)
            sender=(scope['source_uy'],scope['source_dy']);receiver=(scope['target_uy'],scope['target_dy'])
            result=reconcile_connection(connection,reservation,code,0,scope)
            accepted=[r for r in rows if stock(r)==receiver]
            mirror=stock(row)==sender
            resolved_unit=scope['uom']
        else:
            sender,receiver=route(row)
            mirror=False
            # A receiver copy often omits the route. Match its SAP event to a
            # source row rather than inventing the sender from its stock depot.
            matches={route(r) for r in rows if event(r)==event(row) and
                     all(route(r)[0]+route(r)[1]) and route(r)[0]!=route(r)[1]
                     and stock(r)==route(r)[0] and route(r)[1]==stock(row)}
            if matches:
                if len(matches)!=1:return fail('Belge olayı birden fazla kaynak/hedefe bağlı.')
                sender,receiver=matches.pop();mirror=True
            if not all(sender+receiver) or sender==receiver:
                return fail('Kaynak/hedef üretim yeri ve depo eksik veya aynı.')
            accepted=[r for r in rows if stock(r)==sender and route(r)==(sender,receiver)]
            source_events={event(r) for r in accepted}
            scoped=accepted+[r for r in rows if stock(r)==receiver and event(r) in source_events
                             and not (all(route(r)[1]) and route(r)[1]!=receiver)]
            resolved_unit=unit(row.get('uom'))
            scope=make_scope(*sender,*receiver,resolved_unit)
            result=reconcile_rows(scoped,reservation,code,0,scope)
        if not result.get('verified') or not result.get('found'):
            return fail(result.get('error') or 'Eşleşen fiili nakil bulunamadı.')
        inside_src,inside_dst=sender in depots,receiver in depots
        if not inside_src and not inside_dst:return fail('Nakil seçili üretim yeri/depo kapsamına ait değil.')
        factor=int(inside_dst)-int(inside_src)
        direction='İÇ NAKİL' if factor==0 else ('DEPOYA GİRİŞ' if factor>0 else 'DEPODAN ÇIKIŞ')
        if MOVEMENTS[text(row.get('movement'))]<0:direction+=' · TERS KAYIT'
        contribution=decimal(0);counted=False
        if mirror:
            direction+=' · KARŞI STOK BACAĞI (TEKRAR SAYILMAZ)'
        else:
            copies=[r for r in accepted if event(r)==event(row)]
            canonical=min((int(r['id']) for r in copies),default=int(row['id']))
            if int(row['id'])!=canonical:
                direction+=' · YİNELENEN KAYIT (TEKRAR SAYILMAZ)'
            else:
                counted=True
                contribution=(decimal(row.get('qty')) if ledger else
                              abs(decimal(row.get('qty')))*MOVEMENTS[text(row.get('movement'))])*factor
        return {'signedQty':float(contribution),'movementDirection':direction,'movementVerified':True,'eventCounted':counted,
                'sourcePlant':sender[0],'sourceDepot':sender[1],
                'targetPlant':receiver[0],'targetDepot':receiver[1],'unit':resolved_unit}
    except (ValueError,KeyError,TypeError) as exc:
        return fail(str(exc))

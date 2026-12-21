"""Consultas de presentación. Sin commits, transiciones ni cargas de modelos."""
import json
import re
from datetime import timedelta
from pathlib import Path

from sqlalchemy import text

from app.domain.rules import GROUPS, is_expired
from app.presentation.data import REFERENCE
from app.services.alerts import EXPIRY_WINDOWS, eligible_donors, expiry_alerts, stock_alerts
from app.services.network import availability, institutions, transferable_candidates
from app.services.recommendations import weekly_recommendations
from app.services.thresholds import InstitutionNotFound, effective_thresholds
from app.presentation.terminology import scenario_diagram

ROOT = Path(__file__).resolve().parents[2]


def page(rows, number, size=20):
    return {"rows": rows[(number-1)*size:number*size], "total": len(rows), "page": number,
            "pages": max(1, (len(rows)+size-1)//size), "page_size": size}


def scope(db, code):
    owners = institutions(db)
    if code and code not in {r['code'] for r in owners}:
        raise InstitutionNotFound('establecimiento inexistente')
    return owners, code or (owners[0]['code'] if owners else None)


def inventory_data(db, code, group, component, state, search, soon, sort, number):
    owners, selected = scope(db, code)
    rows = [dict(r) for r in db.execute(text('''SELECT u.unit_id,u.blood_group,u.component,
        u.extraction_date,u.expiration_date,u.state,i.code,i.name FROM blood_units u
        JOIN institutions i ON i.id=u.owner_institution_id
        WHERE (CAST(:code AS text) IS NULL OR i.code=:code)
        AND (CAST(:group AS text) IS NULL OR u.blood_group::text=:group)
        AND (CAST(:component AS text) IS NULL OR u.component::text=:component)
        AND (CAST(:state AS text) IS NULL OR u.state::text=:state)
        AND position(lower(:search) in lower(u.unit_id))>0'''),
        dict(code=selected, group=group, component=component, state=state, search=search)).mappings()]
    for row in rows:
        row['days_remaining']=(row['expiration_date']-REFERENCE).days
        row['expiry_label']=('Vencida' if row['days_remaining']<=0 else
                             ('Próxima a vencer' if row['days_remaining']<=EXPIRY_WINDOWS[row['component']] else 'Vigente'))
        row['effective'] = ('Vencida · no utilizable' if is_expired(row['expiration_date'], REFERENCE)
                            else ('Disponible' if row['state']=='disponible' else 'No disponible'))
    if soon:
        rows = [r for r in rows if r['state'] in ('disponible','reservada')
                and 0 < (r['expiration_date']-REFERENCE).days <= EXPIRY_WINDOWS[r['component']]]
    rows.sort(key=lambda r: (r[sort], r['unit_id']))
    return {"institutions": owners, "selected": selected, "inventory": page(rows, number),
            "thresholds": effective_thresholds(db, selected) if selected else []}


def requests_data(db, code, request_id):
    owners, selected = scope(db, code)
    result, reservations = None, []
    if request_id:
        stored = db.execute(text('SELECT response_body FROM idempotency_keys WHERE request_id=:id'),
                            {'id': request_id}).scalar()
        if stored is not None:
            raw = json.loads(stored) if isinstance(stored, str) else stored
            result = {key: raw.get(key) for key in ('request_id','status','requested_quantity',
                      'compatible_available','deficit','reserved_unit_ids','reason')}
            reservations = [dict(row) for row in db.execute(text('''SELECT r.id,r.reserved_at,
                r.released_at,u.unit_id FROM reservations r JOIN blood_requests b ON b.id=r.request_id
                JOIN blood_units u ON u.id=r.unit_id WHERE b.request_id=:id ORDER BY r.id'''),
                {'id': request_id}).mappings()]
            for row in reservations:
                row['expires_at'] = row['reserved_at']+timedelta(hours=24) if row['reserved_at'] else None
    return {"institutions": owners, "selected": selected, "result": result,
            "request_id": request_id, "reservations": reservations}


def network_data(db, code, group, quantity, transfer_id, number, request_id=''):
    owners, selected = scope(db, code)
    stock = []
    for owner in owners:
        if owner['code']==selected:
            continue
        rows, candidates, policies = transferable_candidates(
            db, owner['code'], group or 'O-', 'globulos_rojos', REFERENCE)
        threshold = next((p for p in policies if p['blood_group']==(group or 'O-')), None)
        # Empty stock still has a meaningful effective threshold.
        if threshold is None:
            from app.services.thresholds import resolve_threshold
            threshold = resolve_threshold(db, owner['code'], group or 'O-')
        stock.append({**owner, 'available': len(rows), 'transferable': len(candidates),
                      'threshold': threshold['effective_threshold'], 'source': threshold['threshold_source']})
    offers = availability(db, selected, group or 'O-', 'globulos_rojos', quantity, REFERENCE) if selected else []
    local_rows=transferable_candidates(db,selected,group or 'O-','globulos_rojos',REFERENCE)[0] if selected else []
    from app.domain.rules import compatible
    movements=[dict(r) for r in db.execute(text('''SELECT t.state,u.blood_group,u.expiration_date
        FROM network_transfers t JOIN network_transfer_units tu ON tu.transfer_id=t.id
        JOIN blood_units u ON u.id=tu.unit_id JOIN institutions i ON i.id=t.destination_institution_id
        WHERE i.code=:code AND t.state IN ('RECIBIDA','EN_TRANSITO')'''),{'code':selected}).mappings()]
    relevant=[r for r in movements if compatible(r['blood_group'],group or 'O-','globulos_rojos')]
    stored=db.execute(text('SELECT response_body FROM idempotency_keys WHERE request_id=:id'),{'id':request_id}).scalar() if request_id else None
    original=json.loads(stored) if isinstance(stored,str) else stored
    demand=original.get('requested_quantity') if original else None
    availability_context={'quantity_queried':quantity,'local_available':len(local_rows),
        'received':sum(r['state']=='RECIBIDA' for r in relevant),
        'in_transit':sum(r['state']=='EN_TRANSITO' for r in relevant),
        'request_id':request_id,'original':original,
        'pending':(0 if original['status']=='reserved' else max(0,demand-len(local_rows))) if demand is not None else None}
    transfers = [dict(row) for row in db.execute(text('''SELECT t.transfer_id,t.request_id,t.state,
        t.quantity,t.recipient_group,t.created_at,s.name AS source,d.name AS destination
        FROM network_transfers t JOIN institutions s ON s.id=t.source_institution_id
        JOIN institutions d ON d.id=t.destination_institution_id
        WHERE (:id='' OR t.transfer_id=:id) ORDER BY t.created_at DESC,t.transfer_id'''),
        {'id': transfer_id}).mappings()]
    for transfer in transfers:
        transfer['units']=[dict(r) for r in db.execute(text('''SELECT u.unit_id,u.blood_group,
            u.expiration_date,u.state,i.name FROM network_transfer_units tu JOIN blood_units u
            ON u.id=tu.unit_id JOIN network_transfers t ON t.id=tu.transfer_id
            JOIN institutions i ON i.id=u.owner_institution_id WHERE t.transfer_id=:id ORDER BY u.unit_id'''),
            {'id':transfer['transfer_id']}).mappings()]
        for unit in transfer['units']:
            days=(unit['expiration_date']-REFERENCE).days
            unit['expiry_label']='Vencida' if days<=0 else ('Próxima a vencer' if days<=3 else 'Vigente')
    evidence = None
    path = ROOT/'data/demo/network_evidence.json'
    if path.exists():
        try:
            candidate = json.loads(path.read_text(encoding='utf-8'))
            if candidate['mode']=='recorded_test_evidence' and len(candidate['stages'])==5:
                evidence = candidate
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return {'institutions': owners, 'selected': selected, 'network_stock': stock, 'offers': offers,
            'transfers': page(transfers, number), 'evidence': evidence,
            'diagram': scenario_diagram(evidence) if evidence else None,'availability_context':availability_context}


def donors_data(db, code, group, demo=False):
    owners, selected = scope(db, code)
    eligible = {g: eligible_donors(db, g, REFERENCE) for g in GROUPS}
    root=ROOT/('data/demo' if demo else 'data/official')
    history_available=(root/'02_banco_sangre/solicitudes.jsonl').is_file()
    return {'institutions': owners, 'selected': selected,
            'registered': db.execute(text('SELECT count(*) FROM donors')).scalar(),
            'eligible_total': sum(map(len, eligible.values())),
            'eligible_counts': {g: len(v) for g, v in eligible.items()},
            'donors': eligible[group or 'O-'],
            'selected_deficit': next((r['deficit'] for r in stock_alerts(db,REFERENCE,selected)
                                      if r['blood_group']==(group or 'O-')),0),
            'recommendations': weekly_recommendations(db, REFERENCE,root,selected)
                if history_available else [],'history_available':history_available}


def safe_reason(reason):
    if re.search(r'password|secret|token|paciente|patient|://|bearer|@', reason, re.I):
        return 'Detalle sensible omitido'
    return reason[:160]


def audit_data(db, event_type, entity, start, end, number):
    rows = [dict(row) for row in db.execute(text('''SELECT a.id,a.occurred_at,a.source,
        a.previous_state,a.new_state,a.reason,a.request_id,u.unit_id,i.name,a.unit_id AS unit_pk,
        a.logistics->>'evaluation_date' AS evaluation_date,
        a.logistics->>'source_institution_id' AS source_id,
        a.logistics->>'destination_institution_id' AS destination_id,
        a.logistics->>'operation' AS operation,a.logistics->>'transfer_id' AS transfer_id,
        a.logistics->>'correlation_id' AS correlation,
        a.logistics->>'previous_transfer_state' AS previous_transfer,
        a.logistics->>'new_transfer_state' AS following_transfer
        FROM audit_events a LEFT JOIN blood_units u ON u.id=a.unit_id
        LEFT JOIN institutions i ON i.id=a.institution_id
        WHERE (:type='' OR a.source=:type)
        AND (CAST(:start AS date) IS NULL OR a.occurred_at>=CAST(:start AS date))
        AND (CAST(:end AS date) IS NULL OR a.occurred_at<CAST(:end AS date)+INTERVAL '1 day')
        ORDER BY a.occurred_at DESC,a.id DESC'''), {'type': event_type, 'start': start, 'end': end}).mappings()]
    transfer_map={r['transfer_id']:dict(r) for r in db.execute(text('''SELECT t.transfer_id,
        t.request_id,s.name AS origin,d.name AS destination FROM network_transfers t
        JOIN institutions s ON s.id=t.source_institution_id
        JOIN institutions d ON d.id=t.destination_institution_id''')).mappings()}
    names={str(r[0]):r[1] for r in db.execute(text('SELECT id,name FROM institutions'))}
    paired={}
    for r in db.execute(text("""SELECT unit_id,occurred_at,request_id,
        logistics->>'transfer_id' AS transfer_id,logistics->>'correlation_id' AS correlation
        FROM audit_events WHERE source='network.lifecycle' AND logistics->>'operation'='receive'""")).mappings():
        paired.setdefault((r['unit_id'],r['occurred_at']),[]).append(dict(r))
    for row in rows:
        row['link_explanation']=None
        if row['source']=='network' and row['unit_pk'] is not None:
            candidates=paired.get((row['unit_pk'],row['occurred_at']),[])
            if len(candidates)==1:
                link=candidates[0]
                row['transfer_id']=row['transfer_id'] or link['transfer_id']
                row['correlation']=row['correlation'] or link['correlation'] or link['request_id']
                row['link_explanation']='Vinculado por unidad y fecha a una recepción registrada'
        transfer=transfer_map.get(row['transfer_id'])
        row['origin']=names.get(row['source_id']) or (transfer['origin'] if transfer else None)
        row['destination']=names.get(row['destination_id']) or (transfer['destination'] if transfer else None)
        if not row['name'] and transfer:
            row['name']=transfer['destination'] if row['source']=='network' else transfer['origin']
        row['correlation']=row['correlation'] or row['request_id'] or (transfer['request_id'] if transfer else None)
        row['entity']='unidad' if row['unit_pk'] is not None else ('transferencia' if row['transfer_id'] else 'configuración')
        row['reason']=safe_reason(row['reason'])
    if entity:
        rows = [r for r in rows if r['entity']==entity]
    sources = [r[0] for r in db.execute(text('SELECT DISTINCT source FROM audit_events ORDER BY source'))]
    return {'audit': page(rows, number), 'sources': sources}


def all_alerts(db, code):
    owners, selected = scope(db, code)
    ids = set(db.execute(text('''SELECT unit_id FROM blood_units WHERE owner_institution_id=
        (SELECT id FROM institutions WHERE code=:code)'''), {'code': selected}).scalars())
    return {'institutions': owners, 'selected': selected,
            'stock_alerts': stock_alerts(db, REFERENCE, selected),
            'expiry_alerts': [a for a in expiry_alerts(db, REFERENCE) if a['unit_id'] in ids]}

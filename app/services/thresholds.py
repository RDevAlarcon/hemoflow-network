"""Single hierarchy and locking policy for institutional RBC safety stock."""
import json

from sqlalchemy import text

from app.domain.rules import GROUPS


class InstitutionNotFound(ValueError):
    pass


class ConfigurationIncomplete(ValueError):
    pass


def institution(session, code, lock=False):
    # Serialize configuration and logistics without blocking the KEY SHARE
    # acquired by clinical FK checks after locking their unit rows.
    row = session.execute(text('SELECT id,code FROM institutions WHERE code=:code' + (' FOR NO KEY UPDATE' if lock else '')), {'code': code}).mappings().first()
    if row is None:
        raise InstitutionNotFound('establecimiento inexistente')
    return row


def resolve_threshold(session, code, group, lock=False):
    if group not in GROUPS:
        raise ValueError('grupo sanguineo invalido')
    owner = institution(session, code, lock=lock) if code is not None else None
    local = None
    if owner:
        local = session.execute(text('SELECT minimum_stock FROM institutional_thresholds WHERE institution_id=:id AND blood_group=:group'), {'id': owner['id'], 'group': group}).scalar()
    # A shared global-row lock prevents an official threshold UPDATE/DELETE while
    # reserving. Institution row comes first, then global rows, then unit rows.
    global_value = session.execute(text("SELECT minimum_stock FROM thresholds WHERE component='globulos_rojos' AND blood_group=:group" + (' FOR SHARE' if lock else '')), {'group': group}).scalar()
    value = local if local is not None else global_value
    return {'institution_code': code, 'blood_group': group, 'component': 'globulos_rojos',
            'effective_threshold': value,
            'threshold_source': 'INSTITUTIONAL' if local is not None else ('GLOBAL' if global_value is not None else None),
            'configured': value is not None}


def effective_thresholds(session, code):
    institution(session, code)
    return [resolve_threshold(session, code, group) for group in GROUPS]


def change_threshold(session, code, group, value=None, delete=False):
    if group not in GROUPS or (not delete and (type(value) is not int or value < 0)):
        raise ValueError('grupo o umbral invalido')
    owner = institution(session, code, lock=True)
    previous = resolve_threshold(session, code, group, lock=True)
    old_override = session.execute(text('SELECT minimum_stock FROM institutional_thresholds WHERE institution_id=:id AND blood_group=:group'), {'id': owner['id'], 'group': group}).scalar()
    if delete:
        session.execute(text('DELETE FROM institutional_thresholds WHERE institution_id=:id AND blood_group=:group'), {'id': owner['id'], 'group': group})
    else:
        session.execute(text('''INSERT INTO institutional_thresholds(institution_id,blood_group,minimum_stock)
            VALUES (:id,:group,:value) ON CONFLICT (institution_id,blood_group)
            DO UPDATE SET minimum_stock=excluded.minimum_stock,updated_at=now()'''), {'id': owner['id'], 'group': group, 'value': value})
    current = resolve_threshold(session, code, group)
    if old_override != (None if delete else value):
        details = {'operation': 'delete_threshold' if delete else 'set_threshold',
                   'institution_code': code, 'blood_group': group,
                   'previous_override': old_override, 'new_override': None if delete else value,
                   'previous_effective': previous['effective_threshold'], 'new_effective': current['effective_threshold'],
                   'previous_source': previous['threshold_source'], 'new_source': current['threshold_source']}
        session.execute(text('''INSERT INTO audit_events(unit_id,new_state,reason,institution_id,source,logistics)
            VALUES (NULL,'disponible',:reason,:id,'thresholds',CAST(:details AS jsonb))'''),
            {'reason': details['operation'], 'id': owner['id'], 'details': json.dumps(details)})
    session.commit()
    return current

"""Vocabulario hospitalario de presentación; nunca cambia códigos o contratos."""
from datetime import date, datetime, timezone

NAVIGATION = (
    ('', 'Panel de control', 'overview'),
    ('inventory', 'Inventario sanguíneo', 'inventory'),
    ('requests', 'Solicitudes transfusionales', 'requests'),
    ('network', 'Red hospitalaria', 'network'),
    ('donors', 'Gestión de donantes', 'donors'),
    ('intelligence', 'Proyección de demanda', 'intelligence'),
    ('audit', 'Trazabilidad y auditoría', 'audit'),
)
LABELS = {
    'mae': 'Error absoluto medio (MAE)', 'rmse': 'Raíz del error cuadrático medio (RMSE)',
    'wape': 'Error porcentual ponderado (WAPE)', 'bias': 'Sesgo de predicción',
    'globulos_rojos': 'Glóbulos rojos', 'plaquetas': 'Plaquetas', 'plasma': 'Plasma',
    'disponible': 'Disponible', 'reservada': 'Reservada', 'transfundida': 'Transfundida',
    'descartada': 'Descartada', 'SOLICITADA': 'Solicitada', 'RESERVADA': 'Reservada',
    'EN_TRANSITO': 'En tránsito', 'RECIBIDA': 'Recibida', 'CANCELADA': 'Cancelada',
    'EXPIRADA': 'Expirada', 'reserved': 'Reservada', 'rejected': 'Solicitud rechazada por stock insuficiente',
    'GLOBAL': 'Política general de stock', 'INSTITUTIONAL': 'Política del establecimiento',
    'initial': 'Inventario inicial', 'in_transit': 'Unidades en tránsito',
    'received': 'Unidades recibidas', 'clinical_reserved': 'Reserva transfusional completada',
    'moving_7': 'Media móvil de 7 días', 'moving_14': 'Media móvil de 14 días',
    'moving_28': 'Media móvil de 28 días', 'linear': 'Regresión lineal',
    'ridge': 'Regresión Ridge', 'random_forest': 'Bosque aleatorio',
    'hist_gradient': 'Gradient Boosting', 'expiry': 'Próxima a vencer', 'expired': 'Vencida',
    'create': 'Creación', 'reserve': 'Reserva', 'dispatch': 'Despacho',
    'receive': 'Recepción', 'cancel': 'Cancelación', 'expire': 'Expiración',
    'core': 'Reserva transfusional', 'core.expiry': 'Descarte por vencimiento',
    'network': 'Cambio de establecimiento', 'network.lifecycle': 'Movimiento en la red',
    'thresholds': 'Configuración de stock mínimo', 'maintenance': 'Mantenimiento',
    'set_threshold': 'Actualización de stock mínimo', 'delete_threshold': 'Restauración de política general',
    'demo.seed': 'Inicialización del escenario', 'demo.donation': 'Registro de donación',
    'reserva por solicitud': 'Reserva por solicitud transfusional',
    'unidad vencida en evaluacion': 'Descarte por vencimiento durante la evaluación',
    'liberacion por reserva expirada': 'Liberación por vencimiento de la reserva',
    'descarte por vencimiento antes de transfusion': 'Descarte por vencimiento antes de transfundir',
    'recepción de transferencia': 'Recepción de unidades trasladadas',
    'expiración de transferencia': 'Vencimiento de la reserva de traslado',
    'cancelación solicitada': 'Cancelación solicitada del traslado',
}
PARAMETERS = {
    'model__alpha': 'Regularización (alpha)', 'model__n_estimators': 'Número de árboles',
    'model__max_depth': 'Profundidad máxima', 'model__min_samples_leaf': 'Muestras mínimas por hoja',
    'model__max_features': 'Fracción de características', 'model__learning_rate': 'Tasa de aprendizaje',
    'model__max_iter': 'Iteraciones máximas', 'model__max_leaf_nodes': 'Hojas máximas',
    'model__l2_regularization': 'Regularización L2',
}


def hospital_label(value):
    return LABELS.get(value, value) if value is not None else 'No registrado'


def days_cl(value):
    return f"{value} {'día' if abs(value)==1 else 'días'}"


def audit_attribute(row, field):
    """Distingue ausencia histórica de atributos ajenos al tipo de evento."""
    value=row.get(field)
    if value is not None and value!='':
        return date_cl(value) if field=='evaluation_date' else value
    source=row.get('source','')
    if source=='demo.seed' or (field in ('origin','destination') and not source.startswith('network')):
        return 'No aplica'
    if field=='correlation' and source=='demo.donation':
        return 'No aplica'
    if field=='evaluation_date' and (source=='demo.donation' or row.get('operation')=='create'):
        return 'No aplica'
    return 'No registrado'


def date_cl(value):
    if value is None:
        return 'No registrada'
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value) if 'T' in value or ' ' in value else date.fromisoformat(value)
        except ValueError:
            return value
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.strftime('%d-%m-%Y %H:%M:%S') + ' (zona no registrada)'
        return value.astimezone(timezone.utc).strftime('%d-%m-%Y %H:%M:%S UTC')
    return value.strftime('%d-%m-%Y') if isinstance(value, date) else str(value)


def decimal_cl(value, digits=2):
    if value is None:
        return '—'
    return format(float(value), f',.{digits}f').translate(str.maketrans(',.', '.,'))


def scenario_diagram(evidence):
    """Solo diferencias entre snapshots grabados; no ejecuta ni simula el motor."""
    try:
        stages = {s['stage']: s for s in evidence['stages']}
        initial, transit, received, final = [stages[k]['available'] for k in
                                           ('initial','in_transit','received','clinical_reserved')]
        requested = received['DEMO-A'] - final['DEMO-A']
        return {'a_initial': initial['DEMO-A'], 'requested': requested,
                'b_initial': initial['DEMO-B'], 'c_initial': initial['DEMO-C'],
                'b_transfer': initial['DEMO-B']-transit['DEMO-B'],
                'c_transfer': initial['DEMO-C']-transit['DEMO-C'],
                'b_retained': received['DEMO-B'], 'c_retained': received['DEMO-C'],
                'a_received': received['DEMO-A']-initial['DEMO-A'],
                'a_available': received['DEMO-A'], 'reserved': requested,
                'initial_deficit': max(0, requested-initial['DEMO-A']),
                'final_deficit': max(0, requested-received['DEMO-A']),
                'total': stages['initial']['total']}
    except (KeyError, TypeError):
        return None

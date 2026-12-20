"""Mensajes HTML derivados de resultados confirmados; sin reglas de negocio."""
TITLES={
    'transfer-create':'Solicitud de traslado registrada correctamente',
    'transfer-reserve':'Unidades reservadas para traslado',
    'transfer-dispatch':'Despacho confirmado',
    'transfer-receive':'Recepción confirmada',
    'transfer-cancel':'Traslado cancelado correctamente',
    'reserve':'Solicitud transfusional reservada correctamente',
    'donation':'Unidad sanguínea registrada correctamente',
    'maintain':'Evaluación de inventario completada',
}


def confirmation_title(action,result):
    if result.get('status')=='rejected':
        return 'Solicitud rechazada por stock insuficiente'
    return TITLES[action]


def return_label(action):
    if action.startswith('transfer-'):
        return 'Volver a red hospitalaria'
    if action=='reserve':
        return 'Volver a solicitudes transfusionales'
    return 'Volver a inventario sanguíneo'

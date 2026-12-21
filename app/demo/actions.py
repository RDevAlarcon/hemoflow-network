import secrets
from datetime import date
from typing import Literal
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.config import get_settings
from app.demo.security import COOKIE, valid_token, verify_origin, write_session
from app.demo.seed import NOW, REFERENCE
from app.schemas import BloodGroup, ReservationRequest, UnitCreate
from app.services.core import reserve
from app.services.maintenance import maintain
from app.services.network import (
    create_transfer, reserve_transfer, dispatch_transfer, receive_transfer, cancel_transfer, expire_transfers,
)
from app.services.units import register_unit

router=APIRouter(prefix='/demo',tags=['presentation-demo'])
Institution=Literal['DEMO-A','DEMO-B','DEMO-C']


class Command(BaseModel):
    model_config=ConfigDict(extra='forbid')


class Donation(Command):
    unit_id:str=Field(min_length=1,max_length=64,pattern=r'^[A-Za-z0-9][A-Za-z0-9._:-]*$')
    institution_code:Institution
    blood_group:BloodGroup
    component:Literal['globulos_rojos','plaquetas','plasma']
    extraction_date:date


class Clinical(Command):
    request_id:str=Field(min_length=1,max_length=64,pattern=r'^[A-Za-z0-9._:-]+$')
    institution_code:Institution
    patient_id:str=Field(pattern=r'^DEMO-[A-Za-z0-9._:-]{1,80}$')
    blood_group:BloodGroup
    quantity:int=Field(ge=1,le=10000)
    reference_date:date
    component:Literal['globulos_rojos']='globulos_rojos'


class Transfer(Command):
    request_id:str=Field(min_length=1,max_length=48,pattern=r'^[A-Za-z0-9._:-]+$')
    source:Institution
    destination:Institution
    blood_group:BloodGroup
    quantity:int=Field(ge=1,le=10000)


class TransferStep(Command):
    transfer_id:str=Field(min_length=1,max_length=64)


async def command_values(request,settings):
    if not settings.demo_mode:
        raise HTTPException(403,'Modo demostrativo no habilitado')
    verify_origin(request,settings)
    if request.headers.get('content-type','').split(';')[0]!='application/x-www-form-urlencoded':
        raise HTTPException(415,'Se requiere formulario local')
    body=await request.body()
    if len(body)>8192:
        raise HTTPException(413,'Formulario demasiado grande')
    try:
        parsed=parse_qs(body.decode('utf-8'),keep_blank_values=True,max_num_fields=20,strict_parsing=True)
    except (ValueError,UnicodeError):
        raise HTTPException(422,'Formulario inválido') from None
    if any(len(values)!=1 for values in parsed.values()):
        raise HTTPException(422,'Campos duplicados no autorizados')
    values={key:value[0] for key,value in parsed.items()}
    token=values.pop('csrf_token','')
    if (not valid_token(token,settings) or not secrets.compare_digest(token,request.cookies.get(COOKIE,''))):
        raise HTTPException(403,'Protección contra solicitudes cruzadas: token inválido')
    if values.pop('confirm','')!='SI':
        raise HTTPException(422,'Debe confirmar explícitamente la operación demostrativa')
    return values


@router.post('/actions/{action}',include_in_schema=False)
async def demo_action(action:str,request:Request,settings=Depends(get_settings)):
    values=await command_values(request,settings)
    try:
        model={'donation':Donation,'reserve':Clinical,'transfer-create':Transfer,
               'transfer-reserve':TransferStep,'transfer-dispatch':TransferStep,
               'transfer-receive':TransferStep,'transfer-cancel':TransferStep,
               'maintain':Command}.get(action)
        if model is None:
            raise HTTPException(404,'Acción no disponible')
        command=model.model_validate(values)
    except ValidationError as error:
        raise HTTPException(422,detail=error.errors(include_input=False,include_url=False)) from None
    status=200
    confirmation={}
    try:
        with write_session(settings) as db:
            if action=='donation':
                if command.extraction_date>REFERENCE:
                    raise HTTPException(422,'La extracción no puede ser posterior a la fecha del escenario')
                result=register_unit(db,UnitCreate(unit_id=command.unit_id,
                    owner_institution_code=command.institution_code,blood_group=command.blood_group,
                    component=command.component,extraction_date=command.extraction_date),audit=True)
                destination='/dashboard/inventory'
            elif action=='reserve':
                if command.reference_date!=REFERENCE:
                    raise HTTPException(422,'La fecha controlada del escenario es 16-12-2026')
                payload=ReservationRequest(request_id=command.request_id,
                    requesting_institution_code=command.institution_code,patient_id=command.patient_id,
                    recipient_group=command.blood_group,component=command.component,quantity=command.quantity)
                result=reserve(db,payload,REFERENCE,now=NOW)
                result['reservation_details']=[dict(r) for r in db.execute(text('''SELECT r.id,
                    u.unit_id,u.blood_group,u.expiration_date,r.reserved_at FROM reservations r
                    JOIN blood_units u ON u.id=r.unit_id JOIN blood_requests b ON b.id=r.request_id
                    WHERE b.request_id=:id ORDER BY r.id'''),{'id':command.request_id}).mappings()]
                destination='/dashboard/requests?request_id='+command.request_id
                if result['status']=='rejected':
                    status=409
                    result['network_url']='/dashboard/network?institution_code='+command.institution_code+'&group='+command.blood_group.replace('+','%2B')+'&quantity='+str(result['deficit'])+'&request_id='+command.request_id
            elif action=='maintain':
                result=maintain(db,REFERENCE,now=NOW)
                result['logistics']=expire_transfers(db,reference_time=NOW,reference=REFERENCE)
                destination='/dashboard/inventory'
            elif action=='transfer-create':
                if command.source==command.destination:
                    raise HTTPException(422,'Origen y destino deben ser distintos')
                db.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:id,0))'),{'id':command.request_id})
                existing=db.execute(text('''SELECT s.code AS source,d.code AS destination,
                    t.recipient_group,t.quantity FROM network_transfers t JOIN institutions s
                    ON s.id=t.source_institution_id JOIN institutions d ON d.id=t.destination_institution_id
                    WHERE t.request_id=:id'''),{'id':command.request_id}).mappings().first()
                if existing and (existing['source'],existing['destination'],existing['recipient_group'],existing['quantity'])!=(command.source,command.destination,command.blood_group,command.quantity):
                    raise HTTPException(409,'Número de traslado existente con contenido diferente')
                result=create_transfer(db,command.request_id,command.source,command.destination,
                                       command.blood_group,'globulos_rojos',command.quantity)
                destination='/dashboard/network?transfer_id='+result['transfer_id']
            else:
                operation={'transfer-reserve':reserve_transfer,'transfer-dispatch':dispatch_transfer,
                           'transfer-receive':receive_transfer,'transfer-cancel':cancel_transfer}[action]
                result=operation(db,command.transfer_id,REFERENCE,**({'now':NOW} if action!='transfer-cancel' else {}))
                destination='/dashboard/network?transfer_id='+command.transfer_id
            if action.startswith('transfer-') and 'application/json' not in request.headers.get('accept',''):
                confirmation=dict(db.execute(text('''SELECT s.name AS origin,d.name AS destination,
                    t.recipient_group AS blood_group,t.quantity,t.state,
                    (SELECT count(*) FROM network_transfer_units tu WHERE tu.transfer_id=t.id) AS associated,
                    (SELECT count(*) FROM network_transfer_units tu JOIN blood_units u ON u.id=tu.unit_id
                     WHERE tu.transfer_id=t.id AND u.state='disponible') AS available,
                    (SELECT count(*) FROM network_transfer_units tu JOIN blood_units u ON u.id=tu.unit_id
                     WHERE tu.transfer_id=t.id AND u.state='descartada') AS discarded
                    FROM network_transfers t JOIN institutions s ON s.id=t.source_institution_id
                    JOIN institutions d ON d.id=t.destination_institution_id WHERE t.transfer_id=:id'''),
                    {'id':result['transfer_id']}).mappings().one())
    except IntegrityError:
        raise HTTPException(409,'Identificador duplicado o integridad no válida; no se confirmó la operación') from None
    except ValueError as error:
        raise HTTPException(409,str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(503,'No se confirmó la operación; servicio de datos no disponible') from None
    result=jsonable_encoder(result)
    if 'application/json' in request.headers.get('accept',''):
        return JSONResponse({'demo':True,'action':action,'result':result,'refresh_url':destination},status_code=status)
    from app.presentation.routes import templates,MODULES
    from app.presentation.confirmations import confirmation_title,return_label
    return templates.TemplateResponse(request=request,name='demo_result.html',context={
        'demo_enabled':True,'modules':MODULES,'active':'','title':confirmation_title(action,result),
        'description':'Operación sobre datos ficticios aislados.','reference':REFERENCE,
        'result':result,'destination':destination,'action':action,'confirmation':confirmation,
        'return_label':return_label(action)},status_code=status)

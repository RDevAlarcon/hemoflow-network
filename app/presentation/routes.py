from pathlib import Path
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from typing import Literal

from app.db import SessionLocal
from app.config import get_settings
from app.demo.security import verify_demo
from app.presentation.data import REFERENCE, executive_summary
from app.services.thresholds import InstitutionNotFound
from app.presentation.modules import (
    inventory_data, requests_data, network_data, donors_data, audit_data, all_alerts,
)
from app.domain.rules import GROUPS, STATES
from app.presentation.terminology import (
    NAVIGATION, LABELS, PARAMETERS, hospital_label, date_cl, decimal_cl, days_cl, audit_attribute,
)

BASE = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE / "templates"))
templates.env.filters["number_cl"] = lambda value: f"{int(value):,}".replace(",", ".")
templates.env.filters.update(hospital=hospital_label, date_cl=date_cl, decimal_cl=decimal_cl)
templates.env.filters.update(days_cl=days_cl)
templates.env.globals['audit_attribute']=audit_attribute
templates.env.globals.update(presentation_vocabulary={'labels': LABELS, 'parameters': PARAMETERS})
presentation_settings=get_settings()
templates.env.globals.update(
    demo_enabled=presentation_settings.demo_mode,
    demo_link=(presentation_settings.demo_public_url or 'http://127.0.0.1:8032')
        if (BASE.parents[1]/'.env.demo').exists() else None,
    demo_csrf=lambda request:getattr(request.state,'demo_csrf',''),
)
MODULES = NAVIGATION
router = APIRouter(prefix="/dashboard", tags=["presentation"])


def dashboard_session():
    with SessionLocal() as db:
        yield db


@router.get("", include_in_schema=False)
def dashboard(request: Request, institution_code: str | None = Query(default=None, max_length=64),
              db=Depends(dashboard_session)):
    context = {"modules": MODULES, "active": "", "title": MODULES[0][1], "reference": REFERENCE,
               "description": "Una mirada clara al inventario y las prioridades de abastecimiento."}
    try:
        # Fail closed even if a reused service gains a mutation in a future gate.
        db.execute(text("SET TRANSACTION READ ONLY"))
        if get_settings().demo_mode:
            verify_demo(db,get_settings())
        context["data"] = executive_summary(db, institution_code)
    except InstitutionNotFound:
        raise HTTPException(404, "Establecimiento no encontrado") from None
    except SQLAlchemyError:
        return templates.TemplateResponse(request=request, name="overview.html",
                                          context={**context, "error": True}, status_code=503)
    return templates.TemplateResponse(request=request, name="overview.html", context=context)


@router.get("/{module}", include_in_schema=False)
def module_page(
    module: str, request: Request, institution_code: str | None = Query(default=None, max_length=64),
    group: str = Query(default='', max_length=4), component: str = Query(default='', max_length=32),
    state: str = Query(default='', max_length=32), q: str = Query(default='', max_length=64),
    soon: bool = False, sort: Literal['unit_id','expiration_date','blood_group'] = 'expiration_date',
    page: int = Query(default=1, ge=1, le=10000), quantity: int = Query(default=18, ge=1, le=10000),
    request_id: str = Query(default='', max_length=64), transfer_id: str = Query(default='', max_length=64),
    event_type: str = Query(default='', max_length=80), entity: str = Query(default='', max_length=32),
    start: str = Query(default='', max_length=10), end: str = Query(default='', max_length=10),
    db=Depends(dashboard_session),
):
    try:
        start_date, end_date = (date.fromisoformat(start) if start else None,
                                date.fromisoformat(end) if end else None)
    except ValueError:
        raise HTTPException(422, 'Fecha no válida') from None
    if group and group not in GROUPS or component and component not in ('globulos_rojos','plaquetas','plasma') or state and state not in STATES:
        raise HTTPException(422, 'Filtro no válido')
    if start_date and end_date and start_date > end_date:
        raise HTTPException(422, 'Rango de fechas no válido')
    if module == 'alerts':
        selected = ('alerts', 'Todas las alertas', 'alert')
    else:
        selected = next((r for r in MODULES if r[0] == module and module), None)
    if selected is None:
        raise HTTPException(404, "Sección no encontrada")
    context = {
        "modules": MODULES, "active": module, "title": selected[1], "reference": REFERENCE,
        "description": ("Gestión operativa sobre datos ficticios aislados"
                        if get_settings().demo_mode and module in ('inventory','requests','network')
                        else "Consulta operativa de solo lectura · sin alterar el inventario."),
        "groups": GROUPS, "states": STATES,
    }
    if module == 'intelligence':
        return templates.TemplateResponse(request=request, name='modules.html', context={
            **context, 'reference': date(2025,12,24),
            'description': 'Experimento sintético 2025 · separado del desafío oficial 2026.'})
    try:
        db.execute(text('SET TRANSACTION READ ONLY'))
        if get_settings().demo_mode:
            verify_demo(db,get_settings())
        if module == 'inventory':
            context.update(inventory_data(db, institution_code, group or None, component or None,
                                          state or None, q, soon, sort, page))
        elif module == 'requests':
            context.update(requests_data(db, institution_code, request_id))
        elif module == 'network':
            context.update(network_data(db, institution_code, group, quantity, transfer_id, page,request_id))
        elif module == 'donors':
            context.update(donors_data(db, institution_code, group, demo=get_settings().demo_mode))
        elif module == 'audit':
            context.update(audit_data(db, event_type, entity, start_date, end_date, page))
        elif module == 'alerts':
            context.update(all_alerts(db, institution_code))
    except InstitutionNotFound:
        raise HTTPException(404, 'Establecimiento no encontrado') from None
    except SQLAlchemyError:
        return templates.TemplateResponse(request=request, name='modules.html',
                                          context={**context, 'error': True}, status_code=503)
    return templates.TemplateResponse(request=request, name='modules.html', context=context)

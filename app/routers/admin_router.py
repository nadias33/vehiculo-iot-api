from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from app.models.admin_schemas import (
    AsignacionCrear,
    ClienteActualizar,
    ClienteCrear,
    DemoEditorActualizar,
    DemoEditorCrear,
    InvitadoMovimientoCrear,
    InvitadoReservaCrear,
    LoginRequest,
    LoginResponse,
    ModeloActualizar,
    ModeloComandosActualizar,
    ModeloCrear,
    SoporteConsentimientoActualizar,
    UnidadActualizar,
    UnidadCrear,
)
from app.repositories.admin_repository import admin_repo
from app.security.auth_security import require_auth, require_roles
from app.services.admin_service import admin_service


router = APIRouter(prefix="/api/v1")


def _client_ip(request: Request) -> Optional[str]:
    return request.client.host if request.client else None


# ==========================================
# AUTENTICACIÓN Y PERFIL
# ==========================================
@router.post("/auth/login", response_model=LoginResponse, tags=["Autenticación"])
def auth_login(body: LoginRequest, request: Request):
    return admin_service.login(body.username, body.password, _client_ip(request))


@router.post("/auth/logout", tags=["Autenticación"])
def auth_logout(request: Request, user: dict = Depends(require_auth)):
    return admin_service.logout(user, _client_ip(request))


@router.get("/auth/me", tags=["Autenticación"])
def auth_me(user: dict = Depends(require_auth)):
    admin_service._require_schema()
    db_user = admin_repo.get_user_by_id(user["id_usuario"])
    if not db_user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return db_user


# ==========================================
# DASHBOARD Y AUDITORÍA (SOLO ADMINISTRADOR)
# ==========================================
@router.get("/admin/dashboard", tags=["Administración - Dashboard"])
def admin_dashboard(actor: dict = Depends(require_roles("ADMINISTRADOR"))):
    admin_service._require_schema()
    metrics = admin_repo.get_dashboard_metrics()
    return {"metricas": metrics}


@router.get("/admin/auditoria", tags=["Administración - Dashboard"])
def admin_auditoria(
    accion: Optional[str] = Query(None),
    resultado: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    actor: dict = Depends(require_roles("ADMINISTRADOR")),
):
    admin_service._require_schema()
    return admin_repo.list_auditoria(accion=accion, resultado=resultado, limit=limit, offset=offset)


# ==========================================
# MODELOS COMERCIALES Y CAPACIDADES (SOLO ADMINISTRADOR)
# ==========================================
@router.get("/admin/modelos", tags=["Administración - Modelos"])
def admin_listar_modelos(actor: dict = Depends(require_roles("ADMINISTRADOR"))):
    return admin_service.listar_modelos()


@router.post("/admin/modelos", status_code=status.HTTP_201_CREATED, tags=["Administración - Modelos"])
def admin_crear_modelo(
    body: ModeloCrear,
    request: Request,
    actor: dict = Depends(require_roles("ADMINISTRADOR")),
):
    return admin_service.crear_modelo(body.model_dump(), actor, _client_ip(request))


@router.put("/admin/modelos/{id_modelo}", tags=["Administración - Modelos"])
def admin_actualizar_modelo(
    id_modelo: int,
    body: ModeloActualizar,
    request: Request,
    actor: dict = Depends(require_roles("ADMINISTRADOR")),
):
    return admin_service.actualizar_modelo(id_modelo, body.model_dump(), actor, _client_ip(request))


@router.get("/admin/modelos/{id_modelo}/comandos", tags=["Administración - Modelos"])
def admin_obtener_comandos_modelo(
    id_modelo: int,
    actor: dict = Depends(require_roles("ADMINISTRADOR")),
):
    admin_service._require_schema()
    if not admin_repo.get_modelo(id_modelo):
        raise HTTPException(status_code=404, detail="Modelo no encontrado")
    return admin_repo.list_modelo_comandos(id_modelo)


@router.put("/admin/modelos/{id_modelo}/comandos", tags=["Administración - Modelos"])
def admin_configurar_comandos_modelo(
    id_modelo: int,
    body: ModeloComandosActualizar,
    request: Request,
    actor: dict = Depends(require_roles("ADMINISTRADOR")),
):
    comandos = [c.model_dump() for c in body.comandos]
    return admin_service.actualizar_comandos_modelo(id_modelo, comandos, actor, _client_ip(request))


# ==========================================
# UNIDADES FÍSICAS (SOLO ADMINISTRADOR)
# ==========================================
@router.get("/admin/unidades", tags=["Administración - Unidades"])
def admin_listar_unidades(
    search: Optional[str] = Query(None),
    estado_comercial: Optional[str] = Query(None),
    actor: dict = Depends(require_roles("ADMINISTRADOR")),
):
    return admin_service.listar_unidades(search=search, estado_comercial=estado_comercial)


@router.post("/admin/unidades", status_code=status.HTTP_201_CREATED, tags=["Administración - Unidades"])
def admin_crear_unidad(
    body: UnidadCrear,
    request: Request,
    actor: dict = Depends(require_roles("ADMINISTRADOR")),
):
    return admin_service.crear_unidad(body.model_dump(), actor, _client_ip(request))


@router.put("/admin/unidades/{id_vehiculo}", tags=["Administración - Unidades"])
def admin_actualizar_unidad(
    id_vehiculo: int,
    body: UnidadActualizar,
    request: Request,
    actor: dict = Depends(require_roles("ADMINISTRADOR")),
):
    return admin_service.actualizar_unidad(id_vehiculo, body.model_dump(), actor, _client_ip(request))


@router.patch("/admin/unidades/{id_vehiculo}/desactivar", tags=["Administración - Unidades"])
def admin_desactivar_unidad(
    id_vehiculo: int,
    request: Request,
    actor: dict = Depends(require_roles("ADMINISTRADOR")),
):
    return admin_service.desactivar_unidad(id_vehiculo, actor, _client_ip(request))


# ==========================================
# CLIENTES Y ASIGNACIONES (SOLO ADMINISTRADOR)
# ==========================================
@router.get("/admin/clientes", tags=["Administración - Clientes y Asignaciones"])
def admin_listar_clientes(
    search: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    actor: dict = Depends(require_roles("ADMINISTRADOR")),
):
    admin_service._require_schema()
    return admin_repo.list_clientes(search=search, limit=limit, offset=offset)


@router.post("/admin/clientes", status_code=status.HTTP_201_CREATED, tags=["Administración - Clientes y Asignaciones"])
def admin_crear_cliente(
    body: ClienteCrear,
    request: Request,
    actor: dict = Depends(require_roles("ADMINISTRADOR")),
):
    return admin_service.crear_cliente(body.model_dump(), actor, _client_ip(request))


@router.put("/admin/clientes/{id_usuario}", tags=["Administración - Clientes y Asignaciones"])
def admin_actualizar_cliente(
    id_usuario: int,
    body: ClienteActualizar,
    request: Request,
    actor: dict = Depends(require_roles("ADMINISTRADOR")),
):
    return admin_service.actualizar_cliente(id_usuario, body.model_dump(), actor, _client_ip(request))


@router.post("/admin/asignaciones", tags=["Administración - Clientes y Asignaciones"])
async def admin_asignar_unidad(
    body: AsignacionCrear,
    request: Request,
    actor: dict = Depends(require_roles("ADMINISTRADOR")),
):
    return await admin_service.asignar_unidad(body.model_dump(), actor, _client_ip(request))


# ==========================================
# USUARIO COMPRADOR: MIS VEHÍCULOS Y CONSENTIMIENTO
# ==========================================
@router.get("/usuario/mis-vehiculos", tags=["Usuario - Mis Vehículos"])
def usuario_mis_vehiculos(actor: dict = Depends(require_roles("USUARIO", "ADMINISTRADOR"))):
    admin_service._require_schema()
    if str(actor["rol"]).upper() == "ADMINISTRADOR":
        # Admin ve unidades con autorización de soporte o inventario en exhibición/disponible
        return admin_repo.list_unidades()
    return admin_repo.list_mis_vehiculos(actor["id_usuario"])


@router.patch("/usuario/mis-vehiculos/{id_vehiculo}/soporte", tags=["Usuario - Mis Vehículos"])
def usuario_autorizar_soporte(
    id_vehiculo: int,
    body: SoporteConsentimientoActualizar,
    request: Request,
    actor: dict = Depends(require_roles("USUARIO")),
):
    return admin_service.actualizar_consentimiento_soporte(
        id_vehiculo, body.soporte_autorizado, body.notas_soporte, actor, _client_ip(request)
    )


# ==========================================
# EDITOR VISUAL DE DEMOS PERSISTENTES
# ==========================================
@router.get("/demos-editor", tags=["Editor de Demos"])
def listar_demos_editor(
    request: Request,
    id_vehiculo: Optional[int] = Query(None),
    actor: dict = Depends(require_roles("ADMINISTRADOR", "USUARIO")),
):
    admin_service._require_schema()
    if str(actor["rol"]).upper() == "ADMINISTRADOR":
        return admin_repo.list_demos_detalladas(id_vehiculo=id_vehiculo, incluir_fabrica=True)
    if id_vehiculo is not None:
        admin_service.verificar_acceso_unidad(
            user=actor, id_vehiculo=id_vehiculo, modo="VER", ip_origen=_client_ip(request)
        )
    return admin_repo.list_demos_detalladas(
        id_vehiculo=id_vehiculo, id_creador=actor["id_usuario"], incluir_fabrica=True
    )


@router.get("/demos-editor/{id_demo}", tags=["Editor de Demos"])
def obtener_demo_editor(
    id_demo: int,
    request: Request,
    actor: dict = Depends(require_roles("ADMINISTRADOR", "USUARIO")),
):
    return admin_service.obtener_demo_detalle(id_demo, actor, _client_ip(request))


@router.post("/demos-editor", status_code=status.HTTP_201_CREATED, tags=["Editor de Demos"])
def crear_demo_editor(
    body: DemoEditorCrear,
    request: Request,
    actor: dict = Depends(require_roles("ADMINISTRADOR", "USUARIO")),
):
    return admin_service.crear_demo_editor(body.model_dump(), actor, _client_ip(request))


@router.put("/demos-editor/{id_demo}", tags=["Editor de Demos"])
def actualizar_demo_editor(
    id_demo: int,
    body: DemoEditorActualizar,
    request: Request,
    actor: dict = Depends(require_roles("ADMINISTRADOR", "USUARIO")),
):
    return admin_service.actualizar_demo_editor(id_demo, body.model_dump(), actor, _client_ip(request))


@router.delete("/demos-editor/{id_demo}", tags=["Editor de Demos"])
def eliminar_demo_editor(
    id_demo: int,
    request: Request,
    actor: dict = Depends(require_roles("ADMINISTRADOR", "USUARIO")),
):
    return admin_service.eliminar_demo_editor(id_demo, actor, _client_ip(request))


# ==========================================
# INVITADO: CATÁLOGO PÚBLICO Y PRUEBA LIMITADA
# ==========================================
@router.get("/invitado/catalogo", tags=["Invitado - Exhibición"])
def invitado_catalogo():
    admin_service._require_schema()
    return admin_repo.list_catalogo_publico()


@router.post("/invitado/reservas", status_code=status.HTTP_201_CREATED, tags=["Invitado - Exhibición"])
async def invitado_solicitar_reserva(body: InvitadoReservaCrear, request: Request):
    return await admin_service.solicitar_reserva_invitado(body.model_dump(), _client_ip(request))


@router.get("/invitado/reservas/actual", tags=["Invitado - Exhibición"])
def invitado_reserva_actual(x_guest_token: str = Header(..., alias="X-Guest-Token")):
    admin_service._require_schema()
    reserva = admin_repo.get_reserva_activa_por_token(x_guest_token)
    if not reserva:
        raise HTTPException(status_code=401, detail="Sesión temporal expirada o inválida")
    return reserva


@router.post("/invitado/movimiento", tags=["Invitado - Exhibición"])
async def invitado_ejecutar_movimiento(
    body: InvitadoMovimientoCrear,
    request: Request,
    x_guest_token: str = Header(..., alias="X-Guest-Token"),
):
    return await admin_service.ejecutar_movimiento_invitado(
        x_guest_token, body.id_comando, body.origen, _client_ip(request)
    )


@router.post("/invitado/reservas/finalizar", tags=["Invitado - Exhibición"])
async def invitado_finalizar_reserva(
    request: Request,
    x_guest_token: str = Header(..., alias="X-Guest-Token"),
):
    return await admin_service.finalizar_reserva_invitado(
        x_guest_token, "FINALIZADA_POR_INVITADO", _client_ip(request)
    )

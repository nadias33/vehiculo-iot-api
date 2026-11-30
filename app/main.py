import json
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.models.schemas import (
    VehiculoCrear, VehiculoActualizar,
    ComandoCrear, ComandoActualizar,
    EstadoActualizar, HistorialRegistrar, MovimientoIndividual,
    DemoCrear, DemoActualizar,
    DemoMovimientoCrear, DemoMovimientoActualizar
)

from app.repositories.iot_repository import IoTRepository
from app.repositories.admin_repository import admin_repo
from app.routers.admin_router import router as admin_router
from app.security.auth_security import decode_access_token, get_current_user_optional
from app.services.admin_service import admin_service
from app.services.vehiculo_service import vehiculo_service
from app.websocket.websocket_manager import ws_manager

app = FastAPI(
    title="API Vehículo IoT - 21 Stored Procedures & WebSocket",
    description="Sistema de control telemático y DEMO para vehículo IoT con Amazon RDS y FastAPI",
    version="2.0"
)

# ==========================================
# CONFIGURACIÓN DE CORS (PERMISOS PARA LOCALHOST Y GITHUB PAGES)
# ==========================================
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Asegura respuesta JSON estructurada con cabeceras CORS ante errores 500."""
    return JSONResponse(
        status_code=500,
        content={"detail": f"Error interno del servidor: {str(exc)}"}
    )


repo = IoTRepository()
app.include_router(admin_router)


def _autorizar_rest(request: Request, id_vehiculo: int, modo: str = "VER"):
    user = get_current_user_optional(request)
    guest_token = request.headers.get("X-Guest-Token")
    ip_origen = request.client.host if request.client else None
    admin_service.verificar_acceso_unidad(
        user=user,
        id_vehiculo=id_vehiculo,
        modo=modo,
        guest_token=guest_token,
        ip_origen=ip_origen,
    )
    return user, guest_token, ip_origen


# ==========================================
# DIAGNÓSTICO DEL SISTEMA Y DEPENDENCIAS (AWS & AMAZON RDS)
# ==========================================
@app.get("/health", tags=["Sistema"], summary="Diagnóstico de API y Amazon RDS")
def diagnostico_sistema():
    """
    Comprobación segura de dependencias.
    Verifica que la API esté viva y que la conexión con Amazon RDS responda.
    """
    try:
        vehiculos = repo.sp_obtener_vehiculos()
        return {
            "status": "ok",
            "api": "disponible",
            "rds": "disponible",
            "total_vehiculos": len(vehiculos)
        }
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "api": "disponible",
                "rds": "no_disponible",
                "detail": f"Fallo en dependencia RDS: {str(e)}"
            }
        )

# ==========================================
# 1 a 5: VEHÍCULOS (sp_crear_vehiculo, sp_obtener_vehiculos, sp_obtener_vehiculo, sp_actualizar_vehiculo, sp_eliminar_vehiculo)
# ==========================================
@app.post("/vehiculos", tags=["Vehículos"], summary="SP: sp_crear_vehiculo")
def crear_vehiculo(v: VehiculoCrear):
    return repo.sp_crear_vehiculo(v.nombre, v.modelo, v.descripcion, v.microcontrolador)

@app.get("/vehiculos", tags=["Vehículos"], summary="SP: sp_obtener_vehiculos")
def obtener_vehiculos():
    return repo.sp_obtener_vehiculos()

@app.get("/vehiculos/{id_vehiculo}", tags=["Vehículos"], summary="SP: sp_obtener_vehiculo")
def obtener_vehiculo(id_vehiculo: int, request: Request):
    _autorizar_rest(request, id_vehiculo, "VER")
    res = repo.sp_obtener_vehiculo(id_vehiculo)
    if not res:
        raise HTTPException(status_code=404, detail="Vehículo no encontrado")
    return res

@app.post("/vehiculos/{id_vehiculo}/actualizar", tags=["Vehículos"], summary="SP: sp_actualizar_vehiculo")
def actualizar_vehiculo(id_vehiculo: int, v: VehiculoActualizar):
    return repo.sp_actualizar_vehiculo(id_vehiculo, v.nombre, v.modelo, v.descripcion, v.microcontrolador, v.activo)

@app.post("/vehiculos/{id_vehiculo}/eliminar", tags=["Vehículos"], summary="SP: sp_eliminar_vehiculo")
def eliminar_vehiculo(id_vehiculo: int):
    return repo.sp_eliminar_vehiculo(id_vehiculo)

# ==========================================
# 6 a 9: COMANDOS (sp_crear_comando, sp_obtener_comandos_vehiculo, sp_actualizar_comando, sp_eliminar_comando)
# ==========================================
@app.post("/comandos", tags=["Comandos"], summary="SP: sp_crear_comando")
def crear_comando(c: ComandoCrear):
    return repo.sp_crear_comando(c.id_vehiculo, c.nombre, c.codigo, c.descripcion)

@app.get("/vehiculos/{id_vehiculo}/comandos", tags=["Comandos"], summary="SP: sp_obtener_comandos_vehiculo")
def obtener_comandos_vehiculo(id_vehiculo: int, request: Request):
    _autorizar_rest(request, id_vehiculo, "VER")
    return repo.sp_obtener_comandos_vehiculo(id_vehiculo)

@app.post("/comandos/{id_comando}/actualizar", tags=["Comandos"], summary="SP: sp_actualizar_comando")
def actualizar_comando(id_comando: int, c: ComandoActualizar):
    return repo.sp_actualizar_comando(id_comando, c.nombre, c.codigo, c.descripcion, c.activo)

@app.post("/comandos/{id_comando}/eliminar", tags=["Comandos"], summary="SP: sp_eliminar_comando")
def eliminar_comando(id_comando: int):
    return repo.sp_eliminar_comando(id_comando)

# ==========================================
# 10 a 11: ESTADO (sp_actualizar_estado, sp_obtener_estado)
# ==========================================
@app.post("/vehiculos/{id_vehiculo}/estado", tags=["Estado"], summary="SP: sp_actualizar_estado")
def actualizar_estado(id_vehiculo: int, e: EstadoActualizar):
    return repo.sp_actualizar_estado(id_vehiculo, e.id_comando, e.conectado)

@app.get("/vehiculos/{id_vehiculo}/estado", tags=["Estado"], summary="SP: sp_obtener_estado")
def obtener_estado(id_vehiculo: int, request: Request):
    _autorizar_rest(request, id_vehiculo, "VER")
    res = repo.sp_obtener_estado(id_vehiculo)
    if not res:
        raise HTTPException(status_code=404, detail="Estado no encontrado")
    return res

# ==========================================
# 12 a 13: HISTORIAL (sp_registrar_historial, sp_obtener_historial)
# ==========================================
@app.post("/vehiculos/{id_vehiculo}/historial", tags=["Historial"], summary="SP: sp_registrar_historial")
def registrar_historial(id_vehiculo: int, h: HistorialRegistrar):
    return repo.sp_registrar_historial(id_vehiculo, h.id_comando, h.origen)

@app.get("/vehiculos/{id_vehiculo}/historial", tags=["Historial"], summary="SP: sp_obtener_historial (Máx 10)")
def obtener_historial(id_vehiculo: int, request: Request):
    _autorizar_rest(request, id_vehiculo, "VER")
    # Regla: Máximo 10 movimientos más recientes
    return vehiculo_service.obtener_historial_reciente(id_vehiculo, limite=10)

# ==========================================
# 14 a 17: DEMOS (sp_crear_demo, sp_obtener_demos, sp_actualizar_demo, sp_eliminar_demo)
# ==========================================
@app.post("/demos", tags=["Demos"], summary="SP: sp_crear_demo")
def crear_demo(d: DemoCrear):
    return repo.sp_crear_demo(d.id_vehiculo, d.nombre, d.descripcion)

@app.get("/vehiculos/{id_vehiculo}/demos", tags=["Demos"], summary="SP: sp_obtener_demos")
def obtener_demos(id_vehiculo: int, request: Request):
    user, _, _ = _autorizar_rest(request, id_vehiculo, "VER")
    if admin_repo.is_admin_schema_ready() and user and str(user.get("rol", "")).upper() == "USUARIO":
        return admin_repo.list_demos_detalladas(
            id_vehiculo=id_vehiculo, id_creador=user["id_usuario"], incluir_fabrica=True
        )
    if admin_repo.is_admin_schema_ready() and not user:
        demos = admin_repo.list_demos_detalladas(id_vehiculo=id_vehiculo, incluir_fabrica=True)
        return [d for d in demos if d.get("tipo_demo", "FABRICA") == "FABRICA"]
    return repo.sp_obtener_demos(id_vehiculo)

@app.post("/demos/{id_demo}/actualizar", tags=["Demos"], summary="SP: sp_actualizar_demo")
def actualizar_demo(id_demo: int, d: DemoActualizar):
    return repo.sp_actualizar_demo(id_demo, d.nombre, d.descripcion, d.activo)

@app.post("/demos/{id_demo}/eliminar", tags=["Demos"], summary="SP: sp_eliminar_demo")
def eliminar_demo(id_demo: int):
    return repo.sp_eliminar_demo(id_demo)

# ==========================================
# 18 a 21: MOVIMIENTOS DEMO (sp_agregar_movimiento_demo, sp_obtener_movimientos_demo, sp_actualizar_movimiento_demo, sp_eliminar_movimiento_demo)
# ==========================================
@app.post("/demos/{id_demo}/movimientos", tags=["Movimientos Demo"], summary="SP: sp_agregar_movimiento_demo")
def agregar_movimiento_demo(id_demo: int, m: DemoMovimientoCrear):
    return repo.sp_agregar_movimiento_demo(id_demo, m.id_comando, m.orden, m.duracion_ms, m.pausa_ms)

@app.get("/demos/{id_demo}/movimientos", tags=["Movimientos Demo"], summary="SP: sp_obtener_movimientos_demo")
def obtener_movimientos_demo(id_demo: int):
    return repo.sp_obtener_movimientos_demo(id_demo)

@app.post("/demos/movimientos/{id_mov}/actualizar", tags=["Movimientos Demo"], summary="SP: sp_actualizar_movimiento_demo")
def actualizar_movimiento_demo(id_mov: int, m: DemoMovimientoActualizar):
    return repo.sp_actualizar_movimiento_demo(id_mov, m.id_comando, m.orden, m.duracion_ms, m.pausa_ms)

@app.post("/demos/movimientos/{id_mov}/eliminar", tags=["Movimientos Demo"], summary="SP: sp_eliminar_movimiento_demo")
def eliminar_movimiento_demo(id_mov: int):
    return repo.sp_eliminar_movimiento_demo(id_mov)

# ==========================================
# FLUJOS CRÍTICOS: MOVIMIENTO INDIVIDUAL Y CONTROL DE DEMO
# ==========================================
@app.post("/vehiculos/{id_vehiculo}/movimiento", tags=["Control Operativo"], summary="Ejecutar Movimiento Individual (Transacción)")
async def ejecutar_movimiento(id_vehiculo: int, mov: MovimientoIndividual, request: Request):
    _, guest_token, ip_origen = _autorizar_rest(request, id_vehiculo, "CONTROLAR")
    if guest_token:
        return await admin_service.ejecutar_movimiento_invitado(
            guest_token, mov.id_comando, mov.origen, ip_origen
        )
    return await vehiculo_service.ejecutar_movimiento_individual(id_vehiculo, mov.id_comando, mov.origen)

@app.post("/vehiculos/{id_vehiculo}/demos/{id_demo}/iniciar", tags=["Control Operativo"], summary="Iniciar DEMO (WebSocket sin historial)")
async def iniciar_demo(id_vehiculo: int, id_demo: int, request: Request):
    user, guest_token, _ = _autorizar_rest(request, id_vehiculo, "CONTROLAR")
    if guest_token and not user:
        raise HTTPException(status_code=403, detail="Los invitados deben operar manualmente dentro de su sesión temporal")
    return await vehiculo_service.iniciar_demo(id_vehiculo, id_demo)

@app.post("/vehiculos/{id_vehiculo}/demos/cancelar", tags=["Control Operativo"], summary="Cancelar DEMO en curso")
async def cancelar_demo(id_vehiculo: int, request: Request):
    _autorizar_rest(request, id_vehiculo, "CONTROLAR")
    return await vehiculo_service.cancelar_demo(id_vehiculo)

# ==========================================
# CANAL WEBSOCKET POR VEHÍCULO
# ==========================================
@app.websocket("/ws/vehiculos/{id_vehiculo}")
@app.websocket("/ws")  # Alias para evitar errores si no se pone el ID
async def websocket_vehiculo(websocket: WebSocket, id_vehiculo: int = 1):
    token = websocket.query_params.get("token")
    guest_token = websocket.query_params.get("guest_token")
    ip_origen = websocket.client.host if websocket.client else None

    user = None
    if token:
        try:
            user = decode_access_token(token)
        except HTTPException:
            await websocket.accept()
            await websocket.close(code=4401)
            return

    try:
        admin_service.verificar_acceso_unidad(
            user=user,
            id_vehiculo=id_vehiculo,
            modo="VER",
            guest_token=guest_token,
            ip_origen=ip_origen,
        )
    except HTTPException:
        await websocket.accept()
        await websocket.close(code=4403)
        return

    meta = {
        "rol": user["rol"] if user else ("INVITADO" if guest_token else "ANONIMO"),
        "id_usuario": user["id_usuario"] if user else None,
        "guest_token": guest_token,
    }
    await ws_manager.conectar(id_vehiculo, websocket, meta=meta)

    # Entregar de inmediato el último estado guardado en RDS sin cerrar el socket si falla RDS
    try:
        ultimo_estado = repo.sp_obtener_estado(id_vehiculo)
        if ultimo_estado:
            await websocket.send_json(jsonable_encoder({
                "tipo": "ESTADO_INICIAL",
                "datos": ultimo_estado
            }))
    except Exception as err_init:
        try:
            await websocket.send_json(jsonable_encoder({
                "tipo": "ERROR_RDS",
                "detalle": f"No se pudo consultar el estado inicial en RDS: {str(err_init)}"
            }))
        except Exception:
            pass

    async def _procesar_comando_ws(id_cmd_int: int, origen_ws: str):
        if guest_token and not user:
            await admin_service.ejecutar_movimiento_invitado(
                guest_token, id_cmd_int, origen_ws, ip_origen
            )
            return
        admin_service.verificar_acceso_unidad(
            user=user,
            id_vehiculo=id_vehiculo,
            modo="CONTROLAR",
            guest_token=guest_token,
            ip_origen=ip_origen,
        )
        await vehiculo_service.ejecutar_movimiento_individual(id_vehiculo, id_cmd_int, origen_ws)

    try:
        while True:
            mensaje_raw = await websocket.receive_text()
            if not mensaje_raw:
                continue

            try:
                data = json.loads(mensaje_raw)
                if not isinstance(data, dict):
                    continue

                # Manejo de Ping / Heartbeat
                if data.get("tipo") == "PING":
                    await websocket.send_json({"tipo": "PONG"})
                    continue

                # Procesar comando de movimiento entrante por WebSocket
                id_cmd = data.get("id_comando")
                if id_cmd is None:
                    id_cmd = data.get("codigo")
                if id_cmd is None:
                    id_cmd = data.get("comando")
                origen = data.get("origen", "WSS_CONTROL")

                if id_cmd is not None:
                    try:
                        id_cmd_int = int(id_cmd)
                        await _procesar_comando_ws(id_cmd_int, origen)
                    except HTTPException as err_http:
                        await websocket.send_json(jsonable_encoder({
                            "tipo": "ERROR_COMANDO",
                            "detalle": err_http.detail
                        }))
                    except Exception as err_ejecutar:
                        await websocket.send_json(jsonable_encoder({
                            "tipo": "ERROR_COMANDO",
                            "detalle": str(err_ejecutar)
                        }))
            except json.JSONDecodeError:
                # Si llega como texto plano numérico directo (ej: "1" o "9")
                if mensaje_raw.strip().isdigit():
                    try:
                        await _procesar_comando_ws(int(mensaje_raw.strip()), "WSS_RAW")
                    except HTTPException as err_http:
                        await websocket.send_json(jsonable_encoder({
                            "tipo": "ERROR_COMANDO",
                            "detalle": err_http.detail
                        }))
                    except Exception as err_raw:
                        await websocket.send_json(jsonable_encoder({
                            "tipo": "ERROR_COMANDO",
                            "detalle": str(err_raw)
                        }))
    except WebSocketDisconnect:
        pass
    except Exception as e:
        print(f"Error en WebSocket: {e}")
    finally:
        ws_manager.desconectar(id_vehiculo, websocket)
        if guest_token and not user:
            await admin_service.finalizar_reserva_invitado(guest_token, "DESCONEXION_WSS", ip_origen)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
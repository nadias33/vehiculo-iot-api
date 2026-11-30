import asyncio
import secrets
from typing import Literal, Optional
import pymysql
from fastapi import HTTPException
from app.config import settings
from app.repositories.admin_repository import admin_repo
from app.repositories.iot_repository import IoTRepository
from app.security.auth_security import (
    create_access_token,
    hash_password,
    revocation_store,
    verify_password,
)
from app.services.vehiculo_service import vehiculo_service
from app.websocket.websocket_manager import ws_manager


class AdminService:
    def __init__(self):
        self.iot_repo = IoTRepository()
        self.guest_timers: dict[str, asyncio.Task] = {}

    def _require_schema(self):
        if not admin_repo.is_admin_schema_ready():
            raise HTTPException(
                status_code=503,
                detail="Esquema SQL 4.3 no instalado en Amazon RDS. Ejecuta primero migrations/V001__admin_iot_up.sql.",
            )

    @staticmethod
    def _handle_integrity_error(err: pymysql.IntegrityError, default_msg: str):
        if err.args and err.args[0] == 1062:
            raise HTTPException(status_code=409, detail=default_msg)
        raise HTTPException(status_code=400, detail=f"Error de integridad de datos: {err}")

    # ==========================================
    # AUTENTICACIÓN Y SESIÓN
    # ==========================================
    def login(self, username: str, password: str, ip_origen: Optional[str]) -> dict:
        self._require_schema()
        user_row = admin_repo.get_user_by_username(username.strip())
        if not user_row or not verify_password(password, user_row["password_hash"]):
            admin_repo.registrar_auditoria(
                id_usuario=user_row["id_usuario"] if user_row else None,
                actor_username=username.strip(),
                rol=user_row["rol"] if user_row else "DESCONOCIDO",
                accion="LOGIN",
                recurso="AUTENTICACION",
                id_recurso=None,
                ip_origen=ip_origen,
                resultado="DENEGADO",
                detalles="Credenciales inválidas",
            )
            raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")

        if not user_row.get("activo"):
            admin_repo.registrar_auditoria(
                id_usuario=user_row["id_usuario"],
                actor_username=user_row["username"],
                rol=user_row["rol"],
                accion="LOGIN",
                recurso="AUTENTICACION",
                id_recurso=user_row["id_usuario"],
                ip_origen=ip_origen,
                resultado="DENEGADO",
                detalles="Cuenta desactivada",
            )
            raise HTTPException(status_code=403, detail="La cuenta se encuentra inactiva")

        token, ttl = create_access_token(
            user_id=user_row["id_usuario"],
            username=user_row["username"],
            rol=user_row["rol"],
            nombre_completo=user_row["nombre_completo"],
        )
        admin_repo.registrar_auditoria(
            id_usuario=user_row["id_usuario"],
            actor_username=user_row["username"],
            rol=user_row["rol"],
            accion="LOGIN",
            recurso="AUTENTICACION",
            id_recurso=user_row["id_usuario"],
            ip_origen=ip_origen,
            resultado="EXITO",
            detalles="Inicio de sesión exitoso",
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_in": ttl,
            "usuario": {
                "id_usuario": user_row["id_usuario"],
                "username": user_row["username"],
                "email": user_row["email"],
                "nombre_completo": user_row["nombre_completo"],
                "rol": user_row["rol"],
                "activo": bool(user_row["activo"]),
            },
        }

    def logout(self, user: dict, ip_origen: Optional[str]) -> dict:
        if user.get("jti"):
            revocation_store.revoke_jti(user["jti"])
        admin_repo.registrar_auditoria(
            id_usuario=user["id_usuario"],
            actor_username=user["username"],
            rol=user["rol"],
            accion="LOGOUT",
            recurso="AUTENTICACION",
            id_recurso=user["id_usuario"],
            ip_origen=ip_origen,
            resultado="EXITO",
            detalles="Cierre de sesión voluntario",
        )
        return {"mensaje": "Sesión cerrada y token revocado"}

    # ==========================================
    # AUTORIZACIÓN POR RECURSO (RBAC + PROPIEDAD)
    # ==========================================
    def verificar_acceso_unidad(
        self,
        *,
        user: Optional[dict],
        id_vehiculo: int,
        modo: Literal["VER", "CONTROLAR"],
        guest_token: Optional[str] = None,
        ip_origen: Optional[str] = None,
    ) -> Optional[dict]:
        """Valida permisos reales en RDS antes de operar o leer una unidad."""
        if not admin_repo.is_admin_schema_ready():
            return None

        unidad = admin_repo.get_unidad(id_vehiculo)
        if not unidad:
            raise HTTPException(status_code=404, detail="Unidad física no encontrada")

        # 1. Acceso temporal de INVITADO con reserva exclusiva
        if guest_token and not user:
            reserva = admin_repo.get_reserva_activa_por_token(guest_token)
            if not reserva or int(reserva["id_vehiculo"]) != int(id_vehiculo):
                admin_repo.registrar_auditoria(
                    id_usuario=None,
                    actor_username="INVITADO",
                    rol="INVITADO",
                    accion=f"ACCESO_UNIDAD_{modo}",
                    recurso="VEHICULO",
                    id_recurso=id_vehiculo,
                    ip_origen=ip_origen,
                    resultado="DENEGADO",
                    detalles="Token de exhibición inválido, expirado o asignado a otra unidad",
                )
                raise HTTPException(status_code=403, detail="Sesión temporal de invitado inválida o expirada para esta unidad")
            if unidad.get("estado_comercial") != "exhibicion":
                raise HTTPException(status_code=403, detail="Los invitados únicamente pueden operar unidades de exhibición")
            return unidad

        # 2. Usuario autenticado (ADMINISTRADOR o USUARIO comprador)
        if user:
            rol = str(user.get("rol", "")).upper()
            if rol == "USUARIO":
                if unidad.get("id_propietario") != user["id_usuario"]:
                    admin_repo.registrar_auditoria(
                        id_usuario=user["id_usuario"],
                        actor_username=user["username"],
                        rol=rol,
                        accion=f"ACCESO_CRUZADO_{modo}",
                        recurso="VEHICULO",
                        id_recurso=id_vehiculo,
                        ip_origen=ip_origen,
                        resultado="DENEGADO",
                        detalles="Intento de acceso a unidad ajena (BOLA/IDOR bloqueado)",
                    )
                    raise HTTPException(status_code=403, detail="No tienes permisos sobre esta unidad física")
                return unidad

            if rol == "ADMINISTRADOR":
                if modo == "CONTROLAR" and unidad.get("estado_comercial") == "vendido" and not unidad.get("soporte_autorizado"):
                    admin_repo.registrar_auditoria(
                        id_usuario=user["id_usuario"],
                        actor_username=user["username"],
                        rol=rol,
                        accion="CONTROL_ADMIN_SIN_SOPORTE",
                        recurso="VEHICULO",
                        id_recurso=id_vehiculo,
                        ip_origen=ip_origen,
                        resultado="DENEGADO",
                        detalles="Admin intentó controlar unidad vendida sin consentimiento del propietario",
                    )
                    raise HTTPException(
                        status_code=403,
                        detail="Esta unidad fue vendida y requiere autorización explícita de soporte del comprador para ser operada por Administración.",
                    )
                return unidad

            raise HTTPException(status_code=403, detail="Rol sin permiso directo sobre esta unidad")

        # 3. Solicitud anónima (sin JWT ni guest_token)
        if unidad.get("estado_comercial") == "vendido":
            raise HTTPException(
                status_code=401,
                detail="Unidad privada asignada a cliente. Inicia sesión para acceder.",
            )

        if modo == "CONTROLAR" and unidad.get("estado_comercial") == "exhibicion":
            reserva_activa = admin_repo.get_reserva_activa_unidad(id_vehiculo)
            if reserva_activa:
                raise HTTPException(
                    status_code=409,
                    detail="Esta unidad de exhibición se encuentra reservada actualmente por otro invitado.",
                )

        return unidad

    # ==========================================
    # CRUD ADMINISTRATIVO DE MODELOS Y CAPACIDADES
    # ==========================================
    def listar_modelos(self) -> list[dict]:
        self._require_schema()
        modelos = admin_repo.list_modelos(solo_activos=False)
        for m in modelos:
            m["comandos"] = admin_repo.list_modelo_comandos(m["id_modelo"])
        return modelos

    def crear_modelo(self, payload: dict, actor: dict, ip: Optional[str]) -> dict:
        self._require_schema()
        try:
            modelo = admin_repo.create_modelo(**payload)
        except pymysql.IntegrityError as err:
            self._handle_integrity_error(err, "Ya existe un modelo con ese nombre o código comercial")

        admin_repo.registrar_auditoria(
            id_usuario=actor["id_usuario"],
            actor_username=actor["username"],
            rol=actor["rol"],
            accion="ALTA_MODELO",
            recurso="MODELO",
            id_recurso=modelo["id_modelo"],
            ip_origen=ip,
            resultado="EXITO",
            detalles=f"Modelo {modelo['codigo_modelo']} ({modelo['nombre_modelo']})",
        )
        modelo["comandos"] = admin_repo.list_modelo_comandos(modelo["id_modelo"])
        return modelo

    def actualizar_modelo(self, id_modelo: int, payload: dict, actor: dict, ip: Optional[str]) -> dict:
        self._require_schema()
        if not admin_repo.get_modelo(id_modelo):
            raise HTTPException(status_code=404, detail="Modelo no encontrado")
        try:
            modelo = admin_repo.update_modelo(id_modelo, **payload)
        except pymysql.IntegrityError as err:
            self._handle_integrity_error(err, "Nombre o código de modelo duplicado")

        admin_repo.registrar_auditoria(
            id_usuario=actor["id_usuario"],
            actor_username=actor["username"],
            rol=actor["rol"],
            accion="EDICION_MODELO",
            recurso="MODELO",
            id_recurso=id_modelo,
            ip_origen=ip,
            resultado="EXITO",
            detalles=f"Actualizado {modelo['codigo_modelo']}",
        )
        modelo["comandos"] = admin_repo.list_modelo_comandos(id_modelo)
        return modelo

    def actualizar_comandos_modelo(self, id_modelo: int, comandos: list[dict], actor: dict, ip: Optional[str]) -> list[dict]:
        self._require_schema()
        if not admin_repo.get_modelo(id_modelo):
            raise HTTPException(status_code=404, detail="Modelo no encontrado")

        codigos = [c["codigo_comando"] for c in comandos]
        if len(codigos) != len(set(codigos)):
            raise HTTPException(status_code=400, detail="Los códigos de comando del modelo no pueden repetirse")
        if 9 not in codigos:
            raise HTTPException(status_code=400, detail="Por seguridad física, todo modelo debe incluir el comando DETENER (código 9)")

        res = admin_repo.replace_modelo_comandos(id_modelo, comandos)
        admin_repo.registrar_auditoria(
            id_usuario=actor["id_usuario"],
            actor_username=actor["username"],
            rol=actor["rol"],
            accion="CONFIG_COMANDOS_MODELO",
            recurso="MODELO",
            id_recurso=id_modelo,
            ip_origen=ip,
            resultado="EXITO",
            detalles=f"{len(res)} capacidades configuradas",
        )
        return res

    # ==========================================
    # CRUD ADMINISTRATIVO DE UNIDADES FÍSICAS
    # ==========================================
    def listar_unidades(self, search: Optional[str], estado_comercial: Optional[str]) -> list[dict]:
        self._require_schema()
        unidades = admin_repo.list_unidades(search=search, estado_comercial=estado_comercial)
        conectados = ws_manager.clientes_conectados()
        for u in unidades:
            u["clientes_wss"] = conectados.get(u["id_vehiculo"], 0)
        return unidades

    def crear_unidad(self, payload: dict, actor: dict, ip: Optional[str]) -> dict:
        self._require_schema()
        modelo = admin_repo.get_modelo(payload["id_modelo"])
        if not modelo or not modelo.get("activo"):
            raise HTTPException(status_code=400, detail="El modelo seleccionado no existe o está inactivo")

        comandos_modelo = admin_repo.list_modelo_comandos(modelo["id_modelo"])
        if not comandos_modelo:
            comandos_modelo = [
                {"codigo_comando": 9, "nombre_comando": "DETENER", "descripcion": "Parada prioritaria", "habilitado": True}
            ]

        try:
            unidad = admin_repo.create_unidad(
                id_modelo=modelo["id_modelo"],
                nombre_modelo=modelo["nombre_modelo"],
                numero_serie=payload["numero_serie"].strip(),
                nombre=payload["nombre"].strip(),
                descripcion=payload.get("descripcion"),
                microcontrolador=payload.get("microcontrolador") or "ESP8266",
                estado_comercial=payload.get("estado_comercial") or "disponible",
                comandos_modelo=comandos_modelo,
            )
        except pymysql.IntegrityError as err:
            self._handle_integrity_error(err, "Ya existe una unidad física con ese número de serie")

        admin_repo.registrar_auditoria(
            id_usuario=actor["id_usuario"],
            actor_username=actor["username"],
            rol=actor["rol"],
            accion="ALTA_UNIDAD",
            recurso="VEHICULO",
            id_recurso=unidad["id_vehiculo"],
            ip_origen=ip,
            resultado="EXITO",
            detalles=f"Serie {unidad['numero_serie']} · Modelo {modelo['codigo_modelo']}",
        )
        return unidad

    def actualizar_unidad(self, id_vehiculo: int, payload: dict, actor: dict, ip: Optional[str]) -> dict:
        self._require_schema()
        actual = admin_repo.get_unidad(id_vehiculo)
        if not actual:
            raise HTTPException(status_code=404, detail="Unidad física no encontrada")

        modelo = admin_repo.get_modelo(payload["id_modelo"])
        if not modelo:
            raise HTTPException(status_code=400, detail="El modelo indicado no existe")

        try:
            unidad = admin_repo.update_unidad(
                id_vehiculo,
                id_modelo=modelo["id_modelo"],
                nombre_modelo=modelo["nombre_modelo"],
                numero_serie=payload["numero_serie"].strip(),
                nombre=payload["nombre"].strip(),
                descripcion=payload.get("descripcion"),
                microcontrolador=payload.get("microcontrolador"),
                estado_comercial=payload["estado_comercial"],
                activo=payload["activo"],
            )
        except pymysql.IntegrityError as err:
            self._handle_integrity_error(err, "Número de serie duplicado en otra unidad")

        admin_repo.registrar_auditoria(
            id_usuario=actor["id_usuario"],
            actor_username=actor["username"],
            rol=actor["rol"],
            accion="EDICION_UNIDAD",
            recurso="VEHICULO",
            id_recurso=id_vehiculo,
            ip_origen=ip,
            resultado="EXITO",
            detalles=f"Estado={unidad['estado_comercial']} Activo={unidad['activo']}",
        )
        return unidad

    def desactivar_unidad(self, id_vehiculo: int, actor: dict, ip: Optional[str]) -> dict:
        self._require_schema()
        if not admin_repo.get_unidad(id_vehiculo):
            raise HTTPException(status_code=404, detail="Unidad física no encontrada")
        unidad = admin_repo.desactivar_unidad(id_vehiculo)
        admin_repo.registrar_auditoria(
            id_usuario=actor["id_usuario"],
            actor_username=actor["username"],
            rol=actor["rol"],
            accion="BAJA_LOGICA_UNIDAD",
            recurso="VEHICULO",
            id_recurso=id_vehiculo,
            ip_origen=ip,
            resultado="EXITO",
            detalles="Unidad marcada como inactiva preservando historial",
        )
        return unidad

    # ==========================================
    # CLIENTES Y ASIGNACIÓN COMERCIAL
    # ==========================================
    def crear_cliente(self, payload: dict, actor: dict, ip: Optional[str]) -> dict:
        self._require_schema()
        pw_hash = hash_password(payload["password"])
        try:
            cliente = admin_repo.create_cliente(
                id_rol=int(payload.get("id_rol") or 2),
                username=payload["username"].strip(),
                email=payload["email"].strip(),
                password_hash=pw_hash,
                nombre_completo=payload["nombre_completo"].strip(),
                telefono=payload.get("telefono"),
            )
        except pymysql.IntegrityError as err:
            self._handle_integrity_error(err, "El username o correo electrónico ya está registrado")

        admin_repo.registrar_auditoria(
            id_usuario=actor["id_usuario"],
            actor_username=actor["username"],
            rol=actor["rol"],
            accion="ALTA_CLIENTE",
            recurso="USUARIO",
            id_recurso=cliente["id_usuario"],
            ip_origen=ip,
            resultado="EXITO",
            detalles=f"Usuario {cliente['username']} ({cliente['rol']})",
        )
        return cliente

    def actualizar_cliente(self, id_usuario: int, payload: dict, actor: dict, ip: Optional[str]) -> dict:
        self._require_schema()
        prev = admin_repo.get_user_by_id(id_usuario)
        if not prev:
            raise HTTPException(status_code=404, detail="Cliente no encontrado")

        pw_hash = hash_password(payload["password"]) if payload.get("password") else None
        try:
            updated = admin_repo.update_cliente(
                id_usuario,
                email=payload["email"].strip(),
                nombre_completo=payload["nombre_completo"].strip(),
                telefono=payload.get("telefono"),
                activo=bool(payload.get("activo", True)),
                password_hash=pw_hash,
            )
        except pymysql.IntegrityError as err:
            self._handle_integrity_error(err, "Correo electrónico duplicado en otro cliente")

        if not updated["activo"]:
            revocation_store.revoke_user_sessions(id_usuario)

        admin_repo.registrar_auditoria(
            id_usuario=actor["id_usuario"],
            actor_username=actor["username"],
            rol=actor["rol"],
            accion="EDICION_CLIENTE",
            recurso="USUARIO",
            id_recurso=id_usuario,
            ip_origen=ip,
            resultado="EXITO",
            detalles=f"Activo={updated['activo']}",
        )
        return updated

    async def asignar_unidad(self, payload: dict, actor: dict, ip: Optional[str]) -> dict:
        self._require_schema()
        unidad = admin_repo.get_unidad(payload["id_vehiculo"])
        if not unidad:
            raise HTTPException(status_code=404, detail="Unidad física no encontrada")
        if unidad.get("estado_comercial") == "inactivo":
            raise HTTPException(status_code=400, detail="No se puede asignar una unidad dada de baja")

        cliente = admin_repo.get_user_by_id(payload["id_usuario"])
        if not cliente or not cliente.get("activo"):
            raise HTTPException(status_code=400, detail="El cliente destino no existe o está inactivo")
        if str(cliente["rol"]).upper() != "USUARIO":
            raise HTTPException(status_code=400, detail="Las unidades comerciales se asignan a cuentas con rol USUARIO")

        reserva = admin_repo.get_reserva_activa_unidad(unidad["id_vehiculo"])
        if reserva:
            admin_repo.cerrar_reserva(reserva["token_sesion"], "REASIGNADA_POR_ADMIN")

        prev_owner_id = unidad.get("id_propietario")
        nueva = admin_repo.asignar_unidad(
            id_vehiculo=unidad["id_vehiculo"],
            id_usuario=cliente["id_usuario"],
            soporte_autorizado=bool(payload.get("soporte_autorizado", False)),
            notas_soporte=payload.get("notas_soporte"),
        )

        # Revocar de inmediato sesiones WebSocket del propietario anterior
        if prev_owner_id and prev_owner_id != cliente["id_usuario"]:
            await ws_manager.desconectar_usuario_de_vehiculo(unidad["id_vehiculo"], int(prev_owner_id))

        admin_repo.registrar_auditoria(
            id_usuario=actor["id_usuario"],
            actor_username=actor["username"],
            rol=actor["rol"],
            accion="ASIGNACION_UNIDAD",
            recurso="VEHICULO",
            id_recurso=unidad["id_vehiculo"],
            ip_origen=ip,
            resultado="EXITO",
            detalles=f"Asignada a {cliente['username']} (anterior={prev_owner_id})",
        )
        return nueva

    def actualizar_consentimiento_soporte(
        self, id_vehiculo: int, autorizado: bool, notas: Optional[str], actor: dict, ip: Optional[str]
    ) -> dict:
        self._require_schema()
        unidad = admin_repo.get_unidad(id_vehiculo)
        if not unidad:
            raise HTTPException(status_code=404, detail="Unidad no encontrada")
        if unidad.get("id_propietario") != actor["id_usuario"]:
            raise HTTPException(status_code=403, detail="Solo el comprador propietario puede autorizar soporte remoto")

        asig = admin_repo.actualizar_soporte_autorizado(id_vehiculo, actor["id_usuario"], autorizado, notas)
        admin_repo.registrar_auditoria(
            id_usuario=actor["id_usuario"],
            actor_username=actor["username"],
            rol=actor["rol"],
            accion="AUTORIZACION_SOPORTE",
            recurso="VEHICULO",
            id_recurso=id_vehiculo,
            ip_origen=ip,
            resultado="EXITO",
            detalles=f"Soporte remoto = {autorizado}",
        )
        return asig

    # ==========================================
    # EDITOR VISUAL DE DEMOS Y VALIDACIÓN FÍSICA
    # ==========================================
    def _validar_pasos_demo(self, id_vehiculo: int, pasos: list[dict]):
        comandos_unidad = self.iot_repo.sp_obtener_comandos_vehiculo(id_vehiculo) or []
        valid_ids = {int(c["id_comando"]) for c in comandos_unidad if c.get("activo")}
        ordenes = [int(p["orden"]) for p in pasos]
        if len(ordenes) != len(set(ordenes)):
            raise HTTPException(status_code=400, detail="Los números de orden de los pasos no pueden duplicarse")

        total_ms = 0
        for p in pasos:
            if int(p["id_comando"]) not in valid_ids:
                raise HTTPException(
                    status_code=400,
                    detail=f"El comando #{p['id_comando']} no es compatible o está inactivo para esta unidad/modelo",
                )
            total_ms += int(p["duracion_ms"]) + int(p.get("pausa_ms", 0))

        if total_ms > 60_000:
            raise HTTPException(
                status_code=400,
                detail="Por seguridad física del hardware, la duración total de la DEMO no puede exceder 60 segundos.",
            )

    def crear_demo_editor(self, payload: dict, actor: dict, ip: Optional[str]) -> dict:
        self._require_schema()
        id_vehiculo = int(payload["id_vehiculo"])
        unidad = self.verificar_acceso_unidad(
            user=actor, id_vehiculo=id_vehiculo, modo="VER", ip_origen=ip
        )
        rol = str(actor["rol"]).upper()
        tipo_demo = payload.get("tipo_demo", "PRIVADA_USUARIO")
        if rol == "USUARIO":
            tipo_demo = "PRIVADA_USUARIO"
        elif rol == "ADMINISTRADOR" and tipo_demo not in {"FABRICA", "PRIVADA_USUARIO"}:
            tipo_demo = "FABRICA"

        self._validar_pasos_demo(id_vehiculo, payload["pasos"])
        demo = admin_repo.create_demo_con_pasos(
            id_vehiculo=id_vehiculo,
            id_modelo=unidad.get("id_modelo") if unidad else None,
            nombre=payload["nombre"].strip(),
            descripcion=payload.get("descripcion"),
            tipo_demo=tipo_demo,
            id_creador=actor["id_usuario"],
            pasos=sorted(payload["pasos"], key=lambda x: x["orden"]),
        )
        admin_repo.registrar_auditoria(
            id_usuario=actor["id_usuario"],
            actor_username=actor["username"],
            rol=actor["rol"],
            accion="CREAR_DEMO_EDITOR",
            recurso="DEMO",
            id_recurso=demo["id_demo"],
            ip_origen=ip,
            resultado="EXITO",
            detalles=f"{demo['nombre']} ({tipo_demo}, {len(demo['pasos'])} pasos)",
        )
        return demo

    def obtener_demo_detalle(self, id_demo: int, actor: dict, ip: Optional[str]) -> dict:
        self._require_schema()
        demo = admin_repo.get_demo_detalle(id_demo)
        if not demo:
            raise HTTPException(status_code=404, detail="DEMO no encontrada")
        self.verificar_acceso_unidad(
            user=actor, id_vehiculo=demo["id_vehiculo"], modo="VER", ip_origen=ip
        )
        if (
            str(actor["rol"]).upper() == "USUARIO"
            and demo.get("tipo_demo") == "PRIVADA_USUARIO"
            and demo.get("id_creador") != actor["id_usuario"]
        ):
            raise HTTPException(status_code=403, detail="No puedes consultar DEMOs privadas de otro usuario")
        return demo

    def actualizar_demo_editor(self, id_demo: int, payload: dict, actor: dict, ip: Optional[str]) -> dict:
        self._require_schema()
        demo = admin_repo.get_demo_header(id_demo)
        if not demo:
            raise HTTPException(status_code=404, detail="DEMO no encontrada")

        rol = str(actor["rol"]).upper()
        if rol == "USUARIO":
            if demo.get("tipo_demo") != "PRIVADA_USUARIO" or demo.get("id_creador") != actor["id_usuario"]:
                admin_repo.registrar_auditoria(
                    id_usuario=actor["id_usuario"],
                    actor_username=actor["username"],
                    rol=rol,
                    accion="EDICION_DEMO_AJENA",
                    recurso="DEMO",
                    id_recurso=id_demo,
                    ip_origen=ip,
                    resultado="DENEGADO",
                    detalles="Intento de modificar DEMO de fábrica o de otro usuario",
                )
                raise HTTPException(status_code=403, detail="Solo puedes editar tus propias DEMOs privadas")
        self.verificar_acceso_unidad(
            user=actor, id_vehiculo=demo["id_vehiculo"], modo="VER", ip_origen=ip
        )
        self._validar_pasos_demo(demo["id_vehiculo"], payload["pasos"])
        updated = admin_repo.update_demo_con_pasos(
            id_demo,
            nombre=payload["nombre"].strip(),
            descripcion=payload.get("descripcion"),
            activo=bool(payload.get("activo", True)),
            pasos=sorted(payload["pasos"], key=lambda x: x["orden"]),
        )
        admin_repo.registrar_auditoria(
            id_usuario=actor["id_usuario"],
            actor_username=actor["username"],
            rol=actor["rol"],
            accion="ACTUALIZAR_DEMO_EDITOR",
            recurso="DEMO",
            id_recurso=id_demo,
            ip_origen=ip,
            resultado="EXITO",
            detalles=f"{updated['nombre']} ({len(updated['pasos'])} pasos)",
        )
        return updated

    def eliminar_demo_editor(self, id_demo: int, actor: dict, ip: Optional[str]) -> dict:
        self._require_schema()
        demo = admin_repo.get_demo_header(id_demo)
        if not demo:
            raise HTTPException(status_code=404, detail="DEMO no encontrada")
        rol = str(actor["rol"]).upper()
        if rol == "USUARIO" and (
            demo.get("tipo_demo") != "PRIVADA_USUARIO" or demo.get("id_creador") != actor["id_usuario"]
        ):
            raise HTTPException(status_code=403, detail="No puedes eliminar DEMOs de fábrica o de otro comprador")
        admin_repo.desactivar_demo(id_demo)
        admin_repo.registrar_auditoria(
            id_usuario=actor["id_usuario"],
            actor_username=actor["username"],
            rol=actor["rol"],
            accion="ELIMINAR_DEMO_EDITOR",
            recurso="DEMO",
            id_recurso=id_demo,
            ip_origen=ip,
            resultado="EXITO",
            detalles=f"DEMO #{id_demo} desactivada",
        )
        return {"mensaje": "DEMO eliminada lógicamente"}

    # ==========================================
    # INVITADOS: EXHIBICIÓN EXCLUSIVA Y SEGURA
    # ==========================================
    async def _detener_unidad_segura(self, id_vehiculo: int, origen: str = "SEGURIDAD_AUTO"):
        try:
            comandos = self.iot_repo.sp_obtener_comandos_vehiculo(id_vehiculo) or []
            stop_cmd = next((c for c in comandos if c.get("codigo") == 9 and c.get("activo")), None)
            if stop_cmd:
                await vehiculo_service.ejecutar_movimiento_individual(
                    id_vehiculo, stop_cmd["id_comando"], origen[:30]
                )
        except Exception as err:
            print(f"[SEGURIDAD STOP WARN] Vehículo {id_vehiculo}: {err}")

    async def _programar_expiracion_invitado(self, token_sesion: str, id_vehiculo: int, segundos: int):
        try:
            await asyncio.sleep(segundos)
            cerrada = admin_repo.cerrar_reserva(token_sesion, "TIEMPO_EXPIRADO")
            if cerrada:
                await self._detener_unidad_segura(id_vehiculo, "INVITADO_EXPIRADO")
                await ws_manager.emitir_a_vehiculo(
                    id_vehiculo,
                    {"tipo": "INVITADO_SESION_EXPIRADA", "id_vehiculo": id_vehiculo, "motivo": "TIEMPO_EXPIRADO"},
                )
        except asyncio.CancelledError:
            pass
        finally:
            self.guest_timers.pop(token_sesion, None)

    async def solicitar_reserva_invitado(self, payload: dict, ip: Optional[str]) -> dict:
        self._require_schema()
        id_vehiculo = int(payload["id_vehiculo"])
        unidad = admin_repo.get_unidad(id_vehiculo)
        if not unidad or not unidad.get("activo"):
            raise HTTPException(status_code=404, detail="Unidad de exhibición no encontrada")
        if unidad.get("estado_comercial") != "exhibicion":
            raise HTTPException(
                status_code=403,
                detail="Esta unidad no está habilitada para exhibición pública",
            )

        ocupada = admin_repo.get_reserva_activa_unidad(id_vehiculo)
        if ocupada:
            admin_repo.registrar_auditoria(
                id_usuario=None,
                actor_username=payload.get("alias_invitado") or "Invitado",
                rol="INVITADO",
                accion="RESERVA_INVITADO",
                recurso="VEHICULO",
                id_recurso=id_vehiculo,
                ip_origen=ip,
                resultado="DENEGADO",
                detalles="Unidad ocupada por otra sesión temporal simultánea",
            )
            raise HTTPException(
                status_code=409,
                detail=f"La unidad de exhibición está ocupada en este momento (restan {ocupada['segundos_restantes']}s).",
            )

        duracion = min(
            int(payload.get("duracion_segundos") or settings.GUEST_SESSION_MAX_SECONDS),
            settings.GUEST_SESSION_MAX_SECONDS,
        )
        token_sesion = secrets.token_hex(24)
        reserva = admin_repo.crear_reserva(
            token_sesion=token_sesion,
            id_vehiculo=id_vehiculo,
            alias_invitado=payload.get("alias_invitado", "Invitado Demo").strip(),
            duracion_segundos=duracion,
        )

        # Comandos permitidos para exhibición pública
        comandos_unidad = self.iot_repo.sp_obtener_comandos_vehiculo(id_vehiculo) or []
        comandos_permitidos = [
            c
            for c in comandos_unidad
            if c.get("activo")
            and admin_repo.is_codigo_permitido_invitado(unidad.get("id_modelo"), int(c["codigo"]))
        ]

        task = asyncio.create_task(self._programar_expiracion_invitado(token_sesion, id_vehiculo, duracion))
        self.guest_timers[token_sesion] = task

        admin_repo.registrar_auditoria(
            id_usuario=None,
            actor_username=reserva["alias_invitado"],
            rol="INVITADO",
            accion="RESERVA_INVITADO",
            recurso="VEHICULO",
            id_recurso=id_vehiculo,
            ip_origen=ip,
            resultado="EXITO",
            detalles=f"Reserva exclusiva por {duracion}s",
        )
        return {
            "reserva": reserva,
            "unidad": {
                "id_vehiculo": unidad["id_vehiculo"],
                "nombre": unidad["nombre"],
                "nombre_modelo": unidad["nombre_modelo"],
                "numero_serie": unidad["numero_serie"],
            },
            "comandos_permitidos": comandos_permitidos,
            "limite_segundos": duracion,
        }

    async def ejecutar_movimiento_invitado(self, guest_token: str, id_comando: int, origen: str, ip: Optional[str]) -> dict:
        self._require_schema()
        reserva = admin_repo.get_reserva_activa_por_token(guest_token)
        if not reserva:
            raise HTTPException(status_code=401, detail="Sesión de invitado expirada o inexistente")

        id_vehiculo = int(reserva["id_vehiculo"])
        unidad = admin_repo.get_unidad(id_vehiculo)
        if not unidad or unidad.get("estado_comercial") != "exhibicion":
            raise HTTPException(status_code=403, detail="La unidad dejó de estar disponible para exhibición")

        comandos = self.iot_repo.sp_obtener_comandos_vehiculo(id_vehiculo) or []
        cmd = next((c for c in comandos if c.get("id_comando") == id_comando and c.get("activo")), None)
        if not cmd:
            cmd = next((c for c in comandos if c.get("codigo") == id_comando and c.get("activo")), None)
        if not cmd:
            raise HTTPException(status_code=400, detail="Comando no válido para esta unidad")

        if not admin_repo.is_codigo_permitido_invitado(unidad.get("id_modelo"), int(cmd["codigo"])):
            admin_repo.registrar_auditoria(
                id_usuario=None,
                actor_username=reserva["alias_invitado"],
                rol="INVITADO",
                accion="COMANDO_INVITADO_BLOQUEADO",
                recurso="VEHICULO",
                id_recurso=id_vehiculo,
                ip_origen=ip,
                resultado="DENEGADO",
                detalles=f"Comando {cmd['nombre']} restringido en modo invitado",
            )
            raise HTTPException(
                status_code=403,
                detail=f"El comando {cmd['nombre']} está restringido en la prueba de exhibición para invitados",
            )

        return await vehiculo_service.ejecutar_movimiento_individual(id_vehiculo, cmd["id_comando"], origen)

    async def finalizar_reserva_invitado(self, guest_token: str, motivo: str, ip: Optional[str]) -> dict:
        self._require_schema()
        task = self.guest_timers.pop(guest_token, None)
        if task:
            task.cancel()
        cerrada = admin_repo.cerrar_reserva(guest_token, motivo)
        if cerrada:
            id_vehiculo = int(cerrada["id_vehiculo"])
            await self._detener_unidad_segura(id_vehiculo, "INVITADO_FIN")
            await ws_manager.emitir_a_vehiculo(
                id_vehiculo,
                {"tipo": "INVITADO_SESION_EXPIRADA", "id_vehiculo": id_vehiculo, "motivo": motivo},
            )
            admin_repo.registrar_auditoria(
                id_usuario=None,
                actor_username="INVITADO",
                rol="INVITADO",
                accion="LIBERAR_EXHIBICION",
                recurso="VEHICULO",
                id_recurso=id_vehiculo,
                ip_origen=ip,
                resultado="EXITO",
                detalles=f"Reserva cerrada ({motivo}) con parada segura",
            )
            return {"mensaje": "Reserva liberada y vehículo detenido con seguridad", "id_vehiculo": id_vehiculo}
        return {"mensaje": "La sesión temporal ya había finalizado"}


admin_service = AdminService()

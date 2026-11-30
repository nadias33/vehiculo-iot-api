from typing import Any, Optional
import pymysql
from app.database import DatabaseManager


_REQUIRED_ADMIN_TABLES = {
    "roles",
    "usuarios",
    "modelos_vehiculo",
    "modelo_comandos",
    "asignaciones_vehiculo",
    "sesiones_invitado",
    "bitacora_auditoria",
}


class AdminRepository:
    """Repositorio parametrizado para Administración (4.3) reutilizando DatabaseManager."""

    def __init__(self):
        self._schema_verified = False

    def is_admin_schema_ready(self) -> bool:
        if self._schema_verified:
            return True
        try:
            with DatabaseManager.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT TABLE_NAME
                        FROM INFORMATION_SCHEMA.TABLES
                        WHERE TABLE_SCHEMA = DATABASE()
                          AND TABLE_NAME IN (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        tuple(sorted(_REQUIRED_ADMIN_TABLES)),
                    )
                    rows = cursor.fetchall() or []
                    DatabaseManager.drain_cursor(cursor)
                conn.rollback()
            found = {r["TABLE_NAME"] for r in rows}
            if _REQUIRED_ADMIN_TABLES.issubset(found):
                self._schema_verified = True
                return True
            return False
        except Exception:
            return False

    # ==========================================
    # USUARIOS, ROLES Y CLIENTES
    # ==========================================
    def get_user_by_username(self, username: str) -> Optional[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT u.id_usuario, u.id_rol, r.nombre_rol AS rol,
                           u.username, u.email, u.password_hash,
                           u.nombre_completo, u.telefono, u.activo, u.fecha_creacion
                    FROM usuarios u
                    INNER JOIN roles r ON r.id_rol = u.id_rol
                    WHERE u.username = %s
                    LIMIT 1
                    """,
                    (username,),
                )
                row = cursor.fetchone()
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return row

    def get_user_by_id(self, id_usuario: int) -> Optional[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT u.id_usuario, u.id_rol, r.nombre_rol AS rol,
                           u.username, u.email, u.nombre_completo,
                           u.telefono, u.activo, u.fecha_creacion
                    FROM usuarios u
                    INNER JOIN roles r ON r.id_rol = u.id_rol
                    WHERE u.id_usuario = %s
                    LIMIT 1
                    """,
                    (id_usuario,),
                )
                row = cursor.fetchone()
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return row

    def list_clientes(self, search: Optional[str] = None, limit: int = 50, offset: int = 0) -> list[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                sql = """
                    SELECT u.id_usuario, u.id_rol, r.nombre_rol AS rol,
                           u.username, u.email, u.nombre_completo, u.telefono,
                           u.activo, u.fecha_creacion,
                           (SELECT COUNT(*) FROM asignaciones_vehiculo a
                            WHERE a.id_usuario = u.id_usuario AND a.fecha_baja IS NULL) AS total_unidades
                    FROM usuarios u
                    INNER JOIN roles r ON r.id_rol = u.id_rol
                """
                params: list[Any] = []
                if search:
                    like = f"%{search.strip()}%"
                    sql += " WHERE (u.username LIKE %s OR u.nombre_completo LIKE %s OR u.email LIKE %s)"
                    params.extend([like, like, like])
                sql += " ORDER BY u.id_usuario DESC LIMIT %s OFFSET %s"
                params.extend([int(limit), int(offset)])
                cursor.execute(sql, tuple(params))
                rows = cursor.fetchall() or []
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return rows

    def create_cliente(
        self,
        *,
        id_rol: int,
        username: str,
        email: str,
        password_hash: str,
        nombre_completo: str,
        telefono: Optional[str],
    ) -> dict:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO usuarios (id_rol, username, email, password_hash, nombre_completo, telefono, activo)
                    VALUES (%s, %s, %s, %s, %s, %s, TRUE)
                    """,
                    (id_rol, username, email, password_hash, nombre_completo, telefono),
                )
                new_id = cursor.lastrowid
                DatabaseManager.drain_cursor(cursor)
            conn.commit()
        return self.get_user_by_id(new_id)

    def update_cliente(
        self,
        id_usuario: int,
        *,
        email: str,
        nombre_completo: str,
        telefono: Optional[str],
        activo: bool,
        password_hash: Optional[str] = None,
    ) -> Optional[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                if password_hash:
                    cursor.execute(
                        """
                        UPDATE usuarios
                        SET email = %s, nombre_completo = %s, telefono = %s, activo = %s, password_hash = %s
                        WHERE id_usuario = %s
                        """,
                        (email, nombre_completo, telefono, bool(activo), password_hash, id_usuario),
                    )
                else:
                    cursor.execute(
                        """
                        UPDATE usuarios
                        SET email = %s, nombre_completo = %s, telefono = %s, activo = %s
                        WHERE id_usuario = %s
                        """,
                        (email, nombre_completo, telefono, bool(activo), id_usuario),
                    )
                DatabaseManager.drain_cursor(cursor)
            conn.commit()
        return self.get_user_by_id(id_usuario)

    # ==========================================
    # MODELOS COMERCIALES Y CAPACIDADES
    # ==========================================
    def list_modelos(self, solo_activos: bool = False) -> list[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                sql = """
                    SELECT m.id_modelo, m.nombre_modelo, m.codigo_modelo, m.descripcion,
                           m.imagen_url, m.activo, m.fecha_creacion,
                           (SELECT COUNT(*) FROM vehiculos v WHERE v.id_modelo = m.id_modelo AND v.activo = 1) AS total_unidades,
                           (SELECT COUNT(*) FROM modelo_comandos mc WHERE mc.id_modelo = m.id_modelo AND mc.habilitado = 1) AS total_comandos
                    FROM modelos_vehiculo m
                """
                if solo_activos:
                    sql += " WHERE m.activo = 1"
                sql += " ORDER BY m.id_modelo ASC"
                cursor.execute(sql)
                rows = cursor.fetchall() or []
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return rows

    def get_modelo(self, id_modelo: int) -> Optional[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id_modelo, nombre_modelo, codigo_modelo, descripcion, imagen_url, activo, fecha_creacion
                    FROM modelos_vehiculo
                    WHERE id_modelo = %s
                    LIMIT 1
                    """,
                    (id_modelo,),
                )
                row = cursor.fetchone()
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return row

    def create_modelo(self, *, nombre_modelo: str, codigo_modelo: str, descripcion: Optional[str], imagen_url: Optional[str]) -> dict:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO modelos_vehiculo (nombre_modelo, codigo_modelo, descripcion, imagen_url, activo)
                    VALUES (%s, %s, %s, %s, TRUE)
                    """,
                    (nombre_modelo, codigo_modelo, descripcion, imagen_url),
                )
                new_id = cursor.lastrowid
                # Comando de seguridad DETENER (9) obligatorio por defecto en todo modelo
                cursor.execute(
                    """
                    INSERT IGNORE INTO modelo_comandos (id_modelo, codigo_comando, nombre_comando, descripcion, permitido_invitado, habilitado)
                    VALUES (%s, 9, 'DETENER', 'Parada prioritaria de emergencia', TRUE, TRUE)
                    """,
                    (new_id,),
                )
                DatabaseManager.drain_cursor(cursor)
            conn.commit()
        return self.get_modelo(new_id)

    def update_modelo(self, id_modelo: int, *, nombre_modelo: str, codigo_modelo: str, descripcion: Optional[str], imagen_url: Optional[str], activo: bool) -> Optional[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE modelos_vehiculo
                    SET nombre_modelo = %s, codigo_modelo = %s, descripcion = %s, imagen_url = %s, activo = %s
                    WHERE id_modelo = %s
                    """,
                    (nombre_modelo, codigo_modelo, descripcion, imagen_url, bool(activo), id_modelo),
                )
                DatabaseManager.drain_cursor(cursor)
            conn.commit()
        return self.get_modelo(id_modelo)

    def list_modelo_comandos(self, id_modelo: int) -> list[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id_modelo, codigo_comando, nombre_comando, descripcion, permitido_invitado, habilitado
                    FROM modelo_comandos
                    WHERE id_modelo = %s
                    ORDER BY codigo_comando ASC
                    """,
                    (id_modelo,),
                )
                rows = cursor.fetchall() or []
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return rows

    def replace_modelo_comandos(self, id_modelo: int, comandos: list[dict]) -> list[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("DELETE FROM modelo_comandos WHERE id_modelo = %s", (id_modelo,))
                for cmd in comandos:
                    cursor.execute(
                        """
                        INSERT INTO modelo_comandos (id_modelo, codigo_comando, nombre_comando, descripcion, permitido_invitado, habilitado)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (
                            id_modelo,
                            int(cmd["codigo_comando"]),
                            cmd["nombre_comando"],
                            cmd.get("descripcion"),
                            bool(cmd.get("permitido_invitado", False)),
                            bool(cmd.get("habilitado", True)),
                        ),
                    )
                DatabaseManager.drain_cursor(cursor)
            conn.commit()
        return self.list_modelo_comandos(id_modelo)

    # ==========================================
    # UNIDADES FÍSICAS Y ASIGNACIONES
    # ==========================================
    def list_unidades(self, search: Optional[str] = None, estado_comercial: Optional[str] = None) -> list[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                sql = """
                    SELECT v.id_vehiculo, v.id_modelo, v.numero_serie, v.nombre,
                           COALESCE(m.nombre_modelo, v.modelo) AS nombre_modelo,
                           m.codigo_modelo,
                           v.descripcion, v.microcontrolador, v.estado_comercial, v.activo,
                           a.id_asignacion, a.id_usuario AS id_propietario,
                           u.username AS propietario_username, u.nombre_completo AS propietario_nombre,
                           COALESCE(a.soporte_autorizado, FALSE) AS soporte_autorizado
                    FROM vehiculos v
                    LEFT JOIN modelos_vehiculo m ON m.id_modelo = v.id_modelo
                    LEFT JOIN asignaciones_vehiculo a ON a.id_vehiculo = v.id_vehiculo AND a.fecha_baja IS NULL
                    LEFT JOIN usuarios u ON u.id_usuario = a.id_usuario
                    WHERE 1=1
                """
                params: list[Any] = []
                if search:
                    like = f"%{search.strip()}%"
                    sql += " AND (v.nombre LIKE %s OR v.numero_serie LIKE %s OR m.nombre_modelo LIKE %s OR u.nombre_completo LIKE %s)"
                    params.extend([like, like, like, like])
                if estado_comercial:
                    sql += " AND v.estado_comercial = %s"
                    params.append(estado_comercial)
                sql += " ORDER BY v.id_vehiculo ASC"
                cursor.execute(sql, tuple(params))
                rows = cursor.fetchall() or []
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return rows

    def get_unidad(self, id_vehiculo: int) -> Optional[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT v.id_vehiculo, v.id_modelo, v.numero_serie, v.nombre,
                           COALESCE(m.nombre_modelo, v.modelo) AS nombre_modelo,
                           m.codigo_modelo,
                           v.descripcion, v.microcontrolador, v.estado_comercial, v.activo,
                           a.id_asignacion, a.id_usuario AS id_propietario,
                           u.username AS propietario_username, u.nombre_completo AS propietario_nombre,
                           COALESCE(a.soporte_autorizado, FALSE) AS soporte_autorizado,
                           a.notas_soporte
                    FROM vehiculos v
                    LEFT JOIN modelos_vehiculo m ON m.id_modelo = v.id_modelo
                    LEFT JOIN asignaciones_vehiculo a ON a.id_vehiculo = v.id_vehiculo AND a.fecha_baja IS NULL
                    LEFT JOIN usuarios u ON u.id_usuario = a.id_usuario
                    WHERE v.id_vehiculo = %s
                    LIMIT 1
                    """,
                    (id_vehiculo,),
                )
                row = cursor.fetchone()
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return row

    def create_unidad(
        self,
        *,
        id_modelo: int,
        nombre_modelo: str,
        numero_serie: str,
        nombre: str,
        descripcion: Optional[str],
        microcontrolador: str,
        estado_comercial: str,
        comandos_modelo: list[dict],
    ) -> dict:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                # Reutiliza el SP existente para mantener inicialización de estado_vehiculo
                cursor.callproc("sp_crear_vehiculo", (nombre, nombre_modelo, descripcion or "", microcontrolador))
                res = cursor.fetchone()
                DatabaseManager.drain_cursor(cursor)

                new_id = None
                if isinstance(res, dict):
                    new_id = res.get("id_vehiculo") or res.get("id")
                    if new_id is None and res:
                        new_id = next(iter(res.values()), None)
                if new_id is None:
                    cursor.execute("SELECT LAST_INSERT_ID() AS id")
                    row_id = cursor.fetchone()
                    new_id = row_id["id"] if row_id else None
                if not new_id:
                    raise RuntimeError("No se pudo obtener el ID de la unidad física creada")

                cursor.execute(
                    """
                    UPDATE vehiculos
                    SET id_modelo = %s, numero_serie = %s, estado_comercial = %s
                    WHERE id_vehiculo = %s
                    """,
                    (id_modelo, numero_serie, estado_comercial, int(new_id)),
                )
                DatabaseManager.drain_cursor(cursor)

                # Replicar los comandos habilitados del modelo en la tabla comandos usando SP existente
                for cmd in comandos_modelo:
                    if not cmd.get("habilitado", True):
                        continue
                    cursor.callproc(
                        "sp_crear_comando",
                        (
                            int(new_id),
                            cmd["nombre_comando"],
                            int(cmd["codigo_comando"]),
                            cmd.get("descripcion") or cmd["nombre_comando"],
                        ),
                    )
                    DatabaseManager.drain_cursor(cursor)
            conn.commit()
        return self.get_unidad(int(new_id))

    def update_unidad(
        self,
        id_vehiculo: int,
        *,
        id_modelo: int,
        nombre_modelo: str,
        numero_serie: str,
        nombre: str,
        descripcion: Optional[str],
        microcontrolador: Optional[str],
        estado_comercial: str,
        activo: bool,
    ) -> Optional[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE vehiculos
                    SET id_modelo = %s, modelo = %s, numero_serie = %s,
                        nombre = %s, descripcion = %s, microcontrolador = %s,
                        estado_comercial = %s, activo = %s
                    WHERE id_vehiculo = %s
                    """,
                    (
                        id_modelo,
                        nombre_modelo,
                        numero_serie,
                        nombre,
                        descripcion,
                        microcontrolador,
                        estado_comercial,
                        bool(activo),
                        id_vehiculo,
                    ),
                )
                DatabaseManager.drain_cursor(cursor)
            conn.commit()
        return self.get_unidad(id_vehiculo)

    def desactivar_unidad(self, id_vehiculo: int) -> Optional[dict]:
        """Baja lógica sin destruir historial ni registros de telemetría."""
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE vehiculos
                    SET estado_comercial = 'inactivo', activo = FALSE
                    WHERE id_vehiculo = %s
                    """,
                    (id_vehiculo,),
                )
                DatabaseManager.drain_cursor(cursor)
            conn.commit()
        return self.get_unidad(id_vehiculo)

    def get_asignacion_activa(self, id_vehiculo: int) -> Optional[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT a.id_asignacion, a.id_vehiculo, a.id_usuario,
                           a.fecha_asignacion, a.soporte_autorizado, a.notas_soporte,
                           u.username, u.nombre_completo
                    FROM asignaciones_vehiculo a
                    INNER JOIN usuarios u ON u.id_usuario = a.id_usuario
                    WHERE a.id_vehiculo = %s AND a.fecha_baja IS NULL
                    ORDER BY a.id_asignacion DESC
                    LIMIT 1
                    """,
                    (id_vehiculo,),
                )
                row = cursor.fetchone()
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return row

    def list_mis_vehiculos(self, id_usuario: int) -> list[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT v.id_vehiculo, v.id_modelo, v.numero_serie, v.nombre,
                           COALESCE(m.nombre_modelo, v.modelo) AS nombre_modelo,
                           m.codigo_modelo, v.descripcion, v.microcontrolador,
                           v.estado_comercial, v.activo,
                           a.id_asignacion, a.fecha_asignacion, a.soporte_autorizado, a.notas_soporte
                    FROM asignaciones_vehiculo a
                    INNER JOIN vehiculos v ON v.id_vehiculo = a.id_vehiculo
                    LEFT JOIN modelos_vehiculo m ON m.id_modelo = v.id_modelo
                    WHERE a.id_usuario = %s AND a.fecha_baja IS NULL AND v.activo = 1
                    ORDER BY a.fecha_asignacion DESC
                    """,
                    (id_usuario,),
                )
                rows = cursor.fetchall() or []
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return rows

    def asignar_unidad(
        self,
        *,
        id_vehiculo: int,
        id_usuario: int,
        soporte_autorizado: bool,
        notas_soporte: Optional[str],
    ) -> dict:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE asignaciones_vehiculo
                    SET fecha_baja = NOW()
                    WHERE id_vehiculo = %s AND fecha_baja IS NULL
                    """,
                    (id_vehiculo,),
                )
                cursor.execute(
                    """
                    INSERT INTO asignaciones_vehiculo (id_vehiculo, id_usuario, soporte_autorizado, notas_soporte)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (id_vehiculo, id_usuario, bool(soporte_autorizado), notas_soporte),
                )
                cursor.execute(
                    "UPDATE vehiculos SET estado_comercial = 'vendido', activo = TRUE WHERE id_vehiculo = %s",
                    (id_vehiculo,),
                )
                DatabaseManager.drain_cursor(cursor)
            conn.commit()
        return self.get_unidad(id_vehiculo)

    def actualizar_soporte_autorizado(self, id_vehiculo: int, id_usuario: int, soporte_autorizado: bool, notas: Optional[str]) -> Optional[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE asignaciones_vehiculo
                    SET soporte_autorizado = %s, notas_soporte = %s
                    WHERE id_vehiculo = %s AND id_usuario = %s AND fecha_baja IS NULL
                    """,
                    (bool(soporte_autorizado), notas, id_vehiculo, id_usuario),
                )
                DatabaseManager.drain_cursor(cursor)
            conn.commit()
        return self.get_asignacion_activa(id_vehiculo)

    # ==========================================
    # EDITOR DE DEMOS (FÁBRICA Y PRIVADAS)
    # ==========================================
    def list_demos_detalladas(
        self,
        *,
        id_vehiculo: Optional[int] = None,
        id_creador: Optional[int] = None,
        incluir_fabrica: bool = True,
    ) -> list[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                sql = """
                    SELECT d.id_demo, d.id_vehiculo, v.nombre AS nombre_vehiculo,
                           d.nombre, d.descripcion, d.tipo_demo, d.id_creador, d.id_modelo, d.activo,
                           u.username AS creador_username
                    FROM demos d
                    INNER JOIN vehiculos v ON v.id_vehiculo = d.id_vehiculo
                    LEFT JOIN usuarios u ON u.id_usuario = d.id_creador
                    WHERE d.activo = 1
                """
                params: list[Any] = []
                if id_vehiculo is not None:
                    sql += " AND d.id_vehiculo = %s"
                    params.append(int(id_vehiculo))
                if id_creador is not None:
                    if incluir_fabrica:
                        sql += " AND (d.tipo_demo = 'FABRICA' OR d.id_creador = %s)"
                    else:
                        sql += " AND d.id_creador = %s"
                    params.append(int(id_creador))
                sql += " ORDER BY d.id_demo DESC"
                cursor.execute(sql, tuple(params))
                rows = cursor.fetchall() or []
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return rows

    def get_demo_header(self, id_demo: int) -> Optional[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT d.id_demo, d.id_vehiculo, d.nombre, d.descripcion,
                           d.tipo_demo, d.id_creador, d.id_modelo, d.activo
                    FROM demos d
                    WHERE d.id_demo = %s
                    LIMIT 1
                    """,
                    (id_demo,),
                )
                row = cursor.fetchone()
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return row

    def get_demo_pasos(self, id_demo: int) -> list[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.callproc("sp_obtener_movimientos_demo", (id_demo,))
                rows = cursor.fetchall() or []
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return rows

    def create_demo_con_pasos(
        self,
        *,
        id_vehiculo: int,
        id_modelo: Optional[int],
        nombre: str,
        descripcion: Optional[str],
        tipo_demo: str,
        id_creador: Optional[int],
        pasos: list[dict],
    ) -> dict:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.callproc("sp_crear_demo", (id_vehiculo, nombre, descripcion or ""))
                res = cursor.fetchone()
                DatabaseManager.drain_cursor(cursor)

                new_id = None
                if isinstance(res, dict):
                    new_id = res.get("id_demo") or res.get("id")
                    if new_id is None and res:
                        new_id = next(iter(res.values()), None)
                if new_id is None:
                    cursor.execute("SELECT LAST_INSERT_ID() AS id")
                    row_id = cursor.fetchone()
                    new_id = row_id["id"] if row_id else None
                if not new_id:
                    raise RuntimeError("No se pudo obtener el ID de la demo creada")

                cursor.execute(
                    """
                    UPDATE demos
                    SET tipo_demo = %s, id_creador = %s, id_modelo = %s
                    WHERE id_demo = %s
                    """,
                    (tipo_demo, id_creador, id_modelo, int(new_id)),
                )
                DatabaseManager.drain_cursor(cursor)

                for paso in pasos:
                    cursor.callproc(
                        "sp_agregar_movimiento_demo",
                        (
                            int(new_id),
                            int(paso["id_comando"]),
                            int(paso["orden"]),
                            int(paso["duracion_ms"]),
                            int(paso.get("pausa_ms", 0)),
                        ),
                    )
                    DatabaseManager.drain_cursor(cursor)
            conn.commit()
        return self.get_demo_detalle(int(new_id))

    def get_demo_detalle(self, id_demo: int) -> Optional[dict]:
        header = self.get_demo_header(id_demo)
        if not header:
            return None
        header["pasos"] = self.get_demo_pasos(id_demo)
        return header

    def update_demo_con_pasos(
        self,
        id_demo: int,
        *,
        nombre: str,
        descripcion: Optional[str],
        activo: bool,
        pasos: list[dict],
    ) -> Optional[dict]:
        existentes = self.get_demo_pasos(id_demo)
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.callproc("sp_actualizar_demo", (id_demo, nombre, descripcion or "", bool(activo)))
                DatabaseManager.drain_cursor(cursor)

                for item in existentes:
                    mov_id = item.get("id_demo_movimiento") or item.get("id_movimiento") or item.get("id")
                    if mov_id is not None:
                        cursor.callproc("sp_eliminar_movimiento_demo", (int(mov_id),))
                        DatabaseManager.drain_cursor(cursor)

                for paso in pasos:
                    cursor.callproc(
                        "sp_agregar_movimiento_demo",
                        (
                            int(id_demo),
                            int(paso["id_comando"]),
                            int(paso["orden"]),
                            int(paso["duracion_ms"]),
                            int(paso.get("pausa_ms", 0)),
                        ),
                    )
                    DatabaseManager.drain_cursor(cursor)
            conn.commit()
        return self.get_demo_detalle(id_demo)

    def desactivar_demo(self, id_demo: int) -> None:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.callproc("sp_eliminar_demo", (id_demo,))
                DatabaseManager.drain_cursor(cursor)
            conn.commit()

    # ==========================================
    # INVITADOS Y EXHIBICIÓN TEMPORAL
    # ==========================================
    def expirar_reservas_vencidas(self) -> list[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id_sesion, id_vehiculo, token_sesion
                    FROM sesiones_invitado
                    WHERE activa = TRUE AND fecha_expiracion <= NOW()
                    """
                )
                vencidas = cursor.fetchall() or []
                if vencidas:
                    cursor.execute(
                        """
                        UPDATE sesiones_invitado
                        SET activa = FALSE, motivo_cierre = 'EXPIRADA'
                        WHERE activa = TRUE AND fecha_expiracion <= NOW()
                        """
                    )
                DatabaseManager.drain_cursor(cursor)
            conn.commit()
            return vencidas

    def list_catalogo_publico(self) -> dict:
        self.expirar_reservas_vencidas()
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id_modelo, nombre_modelo, codigo_modelo, descripcion, imagen_url
                    FROM modelos_vehiculo
                    WHERE activo = 1
                    ORDER BY id_modelo ASC
                    """
                )
                modelos = cursor.fetchall() or []

                cursor.execute(
                    """
                    SELECT v.id_vehiculo, v.id_modelo, v.nombre,
                           COALESCE(m.nombre_modelo, v.modelo) AS nombre_modelo,
                           v.descripcion, v.estado_comercial,
                           EXISTS(
                               SELECT 1 FROM sesiones_invitado s
                               WHERE s.id_vehiculo = v.id_vehiculo
                                 AND s.activa = TRUE
                                 AND s.fecha_expiracion > NOW()
                           ) AS ocupada_exhibicion
                    FROM vehiculos v
                    LEFT JOIN modelos_vehiculo m ON m.id_modelo = v.id_modelo
                    WHERE v.activo = 1 AND v.estado_comercial = 'exhibicion'
                    ORDER BY v.id_vehiculo ASC
                    """
                )
                exhibicion = cursor.fetchall() or []
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return {"modelos": modelos, "unidades_exhibicion": exhibicion}

    def get_reserva_activa_unidad(self, id_vehiculo: int) -> Optional[dict]:
        self.expirar_reservas_vencidas()
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id_sesion, token_sesion, id_vehiculo, alias_invitado,
                           fecha_inicio, fecha_expiracion, activa,
                           TIMESTAMPDIFF(SECOND, NOW(), fecha_expiracion) AS segundos_restantes
                    FROM sesiones_invitado
                    WHERE id_vehiculo = %s AND activa = TRUE AND fecha_expiracion > NOW()
                    ORDER BY id_sesion DESC
                    LIMIT 1
                    """,
                    (id_vehiculo,),
                )
                row = cursor.fetchone()
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return row

    def get_reserva_activa_por_token(self, token_sesion: str) -> Optional[dict]:
        self.expirar_reservas_vencidas()
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id_sesion, token_sesion, id_vehiculo, alias_invitado,
                           fecha_inicio, fecha_expiracion, activa,
                           TIMESTAMPDIFF(SECOND, NOW(), fecha_expiracion) AS segundos_restantes
                    FROM sesiones_invitado
                    WHERE token_sesion = %s AND activa = TRUE AND fecha_expiracion > NOW()
                    LIMIT 1
                    """,
                    (token_sesion,),
                )
                row = cursor.fetchone()
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return row

    def crear_reserva(self, *, token_sesion: str, id_vehiculo: int, alias_invitado: str, duracion_segundos: int) -> dict:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO sesiones_invitado (token_sesion, id_vehiculo, alias_invitado, fecha_expiracion, activa)
                    VALUES (%s, %s, %s, DATE_ADD(NOW(), INTERVAL %s SECOND), TRUE)
                    """,
                    (token_sesion, id_vehiculo, alias_invitado, int(duracion_segundos)),
                )
                DatabaseManager.drain_cursor(cursor)
            conn.commit()
        return self.get_reserva_activa_por_token(token_sesion)

    def cerrar_reserva(self, token_sesion: str, motivo: str = "CERRADA_POR_USUARIO") -> Optional[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id_sesion, id_vehiculo, token_sesion
                    FROM sesiones_invitado
                    WHERE token_sesion = %s AND activa = TRUE
                    LIMIT 1
                    """,
                    (token_sesion,),
                )
                row = cursor.fetchone()
                if row:
                    cursor.execute(
                        """
                        UPDATE sesiones_invitado
                        SET activa = FALSE, motivo_cierre = %s
                        WHERE id_sesion = %s
                        """,
                        (motivo[:60], row["id_sesion"]),
                    )
                DatabaseManager.drain_cursor(cursor)
            conn.commit()
            return row

    def is_codigo_permitido_invitado(self, id_modelo: Optional[int], codigo: int) -> bool:
        if codigo == 9:  # DETENER siempre permitido por seguridad física
            return True
        if id_modelo is None:
            return codigo in {1, 2, 5, 6, 9}
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT permitido_invitado, habilitado
                    FROM modelo_comandos
                    WHERE id_modelo = %s AND codigo_comando = %s
                    LIMIT 1
                    """,
                    (id_modelo, codigo),
                )
                row = cursor.fetchone()
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return bool(row and row.get("habilitado") and row.get("permitido_invitado"))

    # ==========================================
    # DASHBOARD Y AUDITORÍA
    # ==========================================
    def get_dashboard_metrics(self) -> dict:
        self.expirar_reservas_vencidas()
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT COUNT(*) AS total FROM modelos_vehiculo WHERE activo = 1")
                modelos = cursor.fetchone()["total"]

                cursor.execute(
                    """
                    SELECT COUNT(*) AS total,
                           SUM(CASE WHEN estado_comercial = 'vendido' THEN 1 ELSE 0 END) AS vendidas,
                           SUM(CASE WHEN estado_comercial = 'exhibicion' THEN 1 ELSE 0 END) AS exhibicion,
                           SUM(CASE WHEN estado_comercial = 'disponible' THEN 1 ELSE 0 END) AS disponibles,
                           SUM(CASE WHEN estado_comercial = 'inactivo' OR activo = 0 THEN 1 ELSE 0 END) AS inactivas
                    FROM vehiculos
                    """
                )
                u_stats = cursor.fetchone() or {}

                cursor.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM usuarios u
                    INNER JOIN roles r ON r.id_rol = u.id_rol
                    WHERE r.nombre_rol = 'USUARIO' AND u.activo = 1
                    """
                )
                clientes = cursor.fetchone()["total"]

                cursor.execute("SELECT COUNT(*) AS total FROM demos WHERE activo = 1")
                demos = cursor.fetchone()["total"]

                cursor.execute(
                    "SELECT COUNT(*) AS total FROM sesiones_invitado WHERE activa = TRUE AND fecha_expiracion > NOW()"
                )
                sesiones_inv = cursor.fetchone()["total"]
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()

        return {
            "total_modelos": int(modelos or 0),
            "total_unidades": int(u_stats.get("total") or 0),
            "unidades_vendidas": int(u_stats.get("vendidas") or 0),
            "unidades_exhibicion": int(u_stats.get("exhibicion") or 0),
            "unidades_disponibles": int(u_stats.get("disponibles") or 0),
            "unidades_inactivas": int(u_stats.get("inactivas") or 0),
            "total_clientes": int(clientes or 0),
            "total_demos": int(demos or 0),
            "sesiones_invitado_activas": int(sesiones_inv or 0),
        }

    def registrar_auditoria(
        self,
        *,
        id_usuario: Optional[int],
        actor_username: str,
        rol: str,
        accion: str,
        recurso: str,
        id_recurso: Optional[int],
        ip_origen: Optional[str],
        resultado: str,
        detalles: Optional[str] = None,
    ) -> None:
        if not self.is_admin_schema_ready():
            return
        try:
            with DatabaseManager.get_connection() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO bitacora_auditoria
                            (id_usuario, actor_username, rol, accion, recurso, id_recurso, ip_origen, resultado, detalles)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            id_usuario,
                            str(actor_username)[:60],
                            str(rol)[:30],
                            str(accion)[:60],
                            str(recurso)[:40],
                            id_recurso,
                            str(ip_origen or "")[:45] or None,
                            resultado,
                            str(detalles or "")[:500] or None,
                        ),
                    )
                    DatabaseManager.drain_cursor(cursor)
                conn.commit()
        except Exception as err:
            print(f"[AUDIT WARN] No se pudo registrar auditoría: {err}")

    def list_auditoria(
        self,
        *,
        accion: Optional[str] = None,
        resultado: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                sql = """
                    SELECT id_auditoria, id_usuario, actor_username, rol, accion,
                           recurso, id_recurso, ip_origen, fecha_hora, resultado, detalles
                    FROM bitacora_auditoria
                    WHERE 1=1
                """
                params: list[Any] = []
                if accion:
                    sql += " AND accion LIKE %s"
                    params.append(f"%{accion.strip()}%")
                if resultado:
                    sql += " AND resultado = %s"
                    params.append(resultado.strip().upper())
                sql += " ORDER BY id_auditoria DESC LIMIT %s OFFSET %s"
                params.extend([int(limit), int(offset)])
                cursor.execute(sql, tuple(params))
                rows = cursor.fetchall() or []
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return rows


admin_repo = AdminRepository()

from app.database import DatabaseManager


class IoTRepository:
    """Capa de acceso a datos que implementa los 21 Stored Procedures en MySQL/RDS."""

    def _call_read_one(self, proc_name: str, args: tuple = ()):
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.callproc(proc_name, args)
                res = cursor.fetchone()
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return res

    def _call_read_all(self, proc_name: str, args: tuple = ()):
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.callproc(proc_name, args)
                res = cursor.fetchall()
                DatabaseManager.drain_cursor(cursor)
            conn.rollback()
            return res or []

    def _call_write(self, proc_name: str, args: tuple = (), fetch_one: bool = False):
        with DatabaseManager.get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.callproc(proc_name, args)
                res = cursor.fetchone() if fetch_one else None
                DatabaseManager.drain_cursor(cursor)
                conn.commit()
                return res

    # ------------------ 1 a 5: VEHÍCULOS ------------------
    def sp_crear_vehiculo(self, nombre, modelo, descripcion, microcontrolador):
        return self._call_write("sp_crear_vehiculo", (nombre, modelo, descripcion, microcontrolador), fetch_one=True)

    def sp_obtener_vehiculos(self):
        return self._call_read_all("sp_obtener_vehiculos")

    def sp_obtener_vehiculo(self, id_vehiculo: int):
        return self._call_read_one("sp_obtener_vehiculo", (id_vehiculo,))

    def sp_actualizar_vehiculo(self, id_vehiculo: int, nombre, modelo, descripcion, micro, activo: bool):
        self._call_write("sp_actualizar_vehiculo", (id_vehiculo, nombre, modelo, descripcion, micro, activo))
        return {"mensaje": "Vehículo actualizado exitosamente"}

    def sp_eliminar_vehiculo(self, id_vehiculo: int):
        self._call_write("sp_eliminar_vehiculo", (id_vehiculo,))
        return {"mensaje": "Vehículo eliminado exitosamente"}

    # ------------------ 6 a 9: COMANDOS ------------------
    def sp_crear_comando(self, id_vehiculo: int, nombre, codigo: int, descripcion):
        return self._call_write("sp_crear_comando", (id_vehiculo, nombre, codigo, descripcion), fetch_one=True)

    def sp_obtener_comandos_vehiculo(self, id_vehiculo: int):
        return self._call_read_all("sp_obtener_comandos_vehiculo", (id_vehiculo,))

    def sp_actualizar_comando(self, id_comando: int, nombre, codigo: int, descripcion, activo: bool):
        self._call_write("sp_actualizar_comando", (id_comando, nombre, codigo, descripcion, activo))
        return {"mensaje": "Comando actualizado exitosamente"}

    def sp_eliminar_comando(self, id_comando: int):
        self._call_write("sp_eliminar_comando", (id_comando,))
        return {"mensaje": "Comando eliminado exitosamente"}

    # ------------------ 10 a 11: ESTADO ------------------
    def sp_actualizar_estado(self, id_vehiculo: int, id_comando, conectado: bool):
        self._call_write("sp_actualizar_estado", (id_vehiculo, id_comando, conectado))
        return {"mensaje": "Estado actualizado"}

    def sp_obtener_estado(self, id_vehiculo: int):
        return self._call_read_one("sp_obtener_estado", (id_vehiculo,))

    # ------------------ 12 a 13: HISTORIAL ------------------
    def sp_registrar_historial(self, id_vehiculo: int, id_comando, origen: str):
        self._call_write("sp_registrar_historial", (id_vehiculo, id_comando, origen))
        return {"mensaje": "Movimiento registrado en historial"}

    def sp_obtener_historial(self, id_vehiculo: int):
        return self._call_read_all("sp_obtener_historial", (id_vehiculo,))

    # ------------------ 14 a 17: DEMOS ------------------
    def sp_crear_demo(self, id_vehiculo: int, nombre: str, descripcion: str):
        return self._call_write("sp_crear_demo", (id_vehiculo, nombre, descripcion), fetch_one=True)

    def sp_obtener_demos(self, id_vehiculo: int):
        return self._call_read_all("sp_obtener_demos", (id_vehiculo,))

    def sp_actualizar_demo(self, id_demo: int, nombre: str, descripcion: str, activo: bool):
        self._call_write("sp_actualizar_demo", (id_demo, nombre, descripcion, activo))
        return {"mensaje": "Demo actualizada exitosamente"}

    def sp_eliminar_demo(self, id_demo: int):
        self._call_write("sp_eliminar_demo", (id_demo,))
        return {"mensaje": "Demo eliminada exitosamente"}

    # ------------------ 18 a 21: MOVIMIENTOS DEMO ------------------
    def sp_agregar_movimiento_demo(self, id_demo: int, id_comando: int, orden: int, duracion_ms: int, pausa_ms: int):
        self._call_write("sp_agregar_movimiento_demo", (id_demo, id_comando, orden, duracion_ms, pausa_ms))
        return {"mensaje": "Movimiento agregado a la demo"}

    def sp_obtener_movimientos_demo(self, id_demo: int):
        return self._call_read_all("sp_obtener_movimientos_demo", (id_demo,))

    def sp_actualizar_movimiento_demo(self, id_demo_movimiento: int, id_comando: int, orden: int, duracion_ms: int, pausa_ms: int):
        self._call_write("sp_actualizar_movimiento_demo", (id_demo_movimiento, id_comando, orden, duracion_ms, pausa_ms))
        return {"mensaje": "Movimiento de demo actualizado"}

    def sp_eliminar_movimiento_demo(self, id_demo_movimiento: int):
        self._call_write("sp_eliminar_movimiento_demo", (id_demo_movimiento,))
        return {"mensaje": "Movimiento de demo eliminado"}
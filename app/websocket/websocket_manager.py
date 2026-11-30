from fastapi import WebSocket
from fastapi.encoders import jsonable_encoder
from typing import Any, Dict, List, Optional


class VehicleWebSocketManager:
    """Gestiona conexiones WebSocket segregadas por vehículo con metadatos de sesión."""

    def __init__(self):
        self.canales: Dict[int, List[WebSocket]] = {}
        self.meta: Dict[WebSocket, Dict[str, Any]] = {}

    async def conectar(
        self,
        id_vehiculo: int,
        websocket: WebSocket,
        meta: Optional[Dict[str, Any]] = None,
    ):
        await websocket.accept()
        if id_vehiculo not in self.canales:
            self.canales[id_vehiculo] = []
        self.canales[id_vehiculo].append(websocket)
        self.meta[websocket] = meta or {"rol": "ANONIMO", "id_usuario": None, "guest_token": None}

    def desconectar(self, id_vehiculo: int, websocket: WebSocket):
        self.meta.pop(websocket, None)
        if id_vehiculo in self.canales:
            if websocket in self.canales[id_vehiculo]:
                self.canales[id_vehiculo].remove(websocket)
            if len(self.canales[id_vehiculo]) == 0:
                del self.canales[id_vehiculo]

    def clientes_conectados(self) -> Dict[int, int]:
        return {vid: len(sockets) for vid, sockets in self.canales.items()}

    async def desconectar_usuario_de_vehiculo(self, id_vehiculo: int, id_usuario: int, code: int = 4403):
        """Revoca en tiempo real sesiones WebSocket de un propietario anterior."""
        sockets = list(self.canales.get(id_vehiculo, []))
        for socket in sockets:
            info = self.meta.get(socket, {})
            if info.get("id_usuario") == id_usuario:
                try:
                    await socket.close(code=code)
                except Exception:
                    pass
                self.desconectar(id_vehiculo, socket)

    async def emitir_a_vehiculo(self, id_vehiculo: int, mensaje: dict):
        if id_vehiculo not in self.canales:
            return

        mensaje_seguro = jsonable_encoder(mensaje)
        desconectados = []
        for socket in list(self.canales[id_vehiculo]):
            try:
                await socket.send_json(mensaje_seguro)
            except Exception:
                desconectados.append(socket)
        for caido in desconectados:
            self.desconectar(id_vehiculo, caido)


ws_manager = VehicleWebSocketManager()
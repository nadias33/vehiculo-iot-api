from pydantic import BaseModel, Field
from typing import List, Literal, Optional


# ==========================================
# AUTENTICACIÓN Y USUARIOS
# ==========================================
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=4, max_length=128)


class UsuarioPublico(BaseModel):
    id_usuario: int
    username: str
    email: str
    nombre_completo: str
    rol: str
    activo: bool


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    usuario: UsuarioPublico


class ClienteCrear(BaseModel):
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9._-]+$")
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)
    nombre_completo: str = Field(..., min_length=3, max_length=150)
    telefono: Optional[str] = Field(None, max_length=30)
    id_rol: int = Field(2, ge=1, le=3)


class ClienteActualizar(BaseModel):
    email: str = Field(..., min_length=5, max_length=120)
    nombre_completo: str = Field(..., min_length=3, max_length=150)
    telefono: Optional[str] = Field(None, max_length=30)
    activo: bool = True
    password: Optional[str] = Field(None, min_length=6, max_length=128)


# ==========================================
# MODELOS COMERCIALES Y CAPACIDADES DE HARDWARE
# ==========================================
class ModeloCrear(BaseModel):
    nombre_modelo: str = Field(..., min_length=2, max_length=80)
    codigo_modelo: str = Field(..., min_length=2, max_length=30)
    descripcion: Optional[str] = Field(None, max_length=500)
    imagen_url: Optional[str] = Field(None, max_length=255)


class ModeloActualizar(BaseModel):
    nombre_modelo: str = Field(..., min_length=2, max_length=80)
    codigo_modelo: str = Field(..., min_length=2, max_length=30)
    descripcion: Optional[str] = Field(None, max_length=500)
    imagen_url: Optional[str] = Field(None, max_length=255)
    activo: bool = True


class ModeloComandoItem(BaseModel):
    codigo_comando: int = Field(..., ge=1, le=99)
    nombre_comando: str = Field(..., min_length=2, max_length=60)
    descripcion: Optional[str] = Field(None, max_length=255)
    permitido_invitado: bool = False
    habilitado: bool = True


class ModeloComandosActualizar(BaseModel):
    comandos: List[ModeloComandoItem] = Field(..., min_length=1)


# ==========================================
# UNIDADES FÍSICAS Y ASIGNACIONES
# ==========================================
EstadoComercial = Literal["disponible", "vendido", "exhibicion", "inactivo"]


class UnidadCrear(BaseModel):
    id_modelo: int = Field(..., ge=1)
    numero_serie: str = Field(..., min_length=3, max_length=60)
    nombre: str = Field(..., min_length=2, max_length=80)
    descripcion: Optional[str] = Field(None, max_length=255)
    microcontrolador: str = Field("ESP8266", max_length=50)
    estado_comercial: EstadoComercial = "disponible"


class UnidadActualizar(BaseModel):
    id_modelo: int = Field(..., ge=1)
    numero_serie: str = Field(..., min_length=3, max_length=60)
    nombre: str = Field(..., min_length=2, max_length=80)
    descripcion: Optional[str] = Field(None, max_length=255)
    microcontrolador: Optional[str] = Field("ESP8266", max_length=50)
    estado_comercial: EstadoComercial = "disponible"
    activo: bool = True


class AsignacionCrear(BaseModel):
    id_vehiculo: int = Field(..., ge=1)
    id_usuario: int = Field(..., ge=1)
    soporte_autorizado: bool = False
    notas_soporte: Optional[str] = Field(None, max_length=255)


class SoporteConsentimientoActualizar(BaseModel):
    soporte_autorizado: bool
    notas_soporte: Optional[str] = Field(None, max_length=255)


# ==========================================
# EDITOR DE DEMOS PERSISTENTES
# ==========================================
class DemoPasoInput(BaseModel):
    id_comando: int = Field(..., ge=1)
    orden: int = Field(..., ge=1, le=50)
    duracion_ms: int = Field(..., ge=100, le=5000)
    pausa_ms: int = Field(0, ge=0, le=3000)


class DemoEditorCrear(BaseModel):
    id_vehiculo: int = Field(..., ge=1)
    nombre: str = Field(..., min_length=2, max_length=80)
    descripcion: Optional[str] = Field(None, max_length=255)
    tipo_demo: Literal["FABRICA", "PRIVADA_USUARIO"] = "PRIVADA_USUARIO"
    pasos: List[DemoPasoInput] = Field(..., min_length=1, max_length=20)


class DemoEditorActualizar(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=80)
    descripcion: Optional[str] = Field(None, max_length=255)
    activo: bool = True
    pasos: List[DemoPasoInput] = Field(..., min_length=1, max_length=20)


# ==========================================
# INVITADO: PRUEBA TEMPORAL DE EXHIBICIÓN
# ==========================================
class InvitadoReservaCrear(BaseModel):
    id_vehiculo: int = Field(..., ge=1)
    alias_invitado: str = Field("Invitado Demo", min_length=2, max_length=60)
    duracion_segundos: Optional[int] = Field(None, ge=30, le=180)


class InvitadoMovimientoCrear(BaseModel):
    id_comando: int = Field(..., ge=1)
    origen: str = Field("INVITADO_DEMO", max_length=30)

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Callable, Optional
from fastapi import HTTPException, Request
from app.config import settings


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def hash_password(plain: str) -> str:
    """Genera hash PBKDF2-HMAC-SHA256 compatible con la biblioteca estándar de Python."""
    iterations = 120_000
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        plain.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
        dklen=32,
    ).hex()
    return f"pbkdf2_sha256${iterations}${salt}${digest}"


def verify_password(plain: str, stored: str) -> bool:
    """Verifica contraseña en tiempo constante evitando ataques de temporización."""
    if not stored or not plain:
        return False
    try:
        scheme, iter_str, salt, expected_hex = stored.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        actual_hex = hashlib.pbkdf2_hmac(
            "sha256",
            plain.encode("utf-8"),
            salt.encode("utf-8"),
            iterations,
            dklen=32,
        ).hex()
        return hmac.compare_digest(actual_hex, expected_hex)
    except Exception:
        return False


class TokenRevocationStore:
    """Registro en memoria de tokens cerrados e invalidación por cambio de permisos."""

    def __init__(self):
        self.revoked_jtis: set[str] = set()
        self.user_min_iat: dict[int, int] = {}

    def revoke_jti(self, jti: str):
        if jti:
            self.revoked_jtis.add(jti)

    def revoke_user_sessions(self, user_id: int):
        self.user_min_iat[int(user_id)] = int(time.time()) + 1

    def is_revoked(self, payload: dict) -> bool:
        jti = payload.get("jti")
        if jti and jti in self.revoked_jtis:
            return True
        uid = payload.get("uid")
        iat = int(payload.get("iat") or 0)
        if uid is not None and int(uid) in self.user_min_iat:
            if iat < self.user_min_iat[int(uid)]:
                return True
        return False


revocation_store = TokenRevocationStore()


def create_access_token(
    *,
    user_id: int,
    username: str,
    rol: str,
    nombre_completo: str,
    expires_minutes: Optional[int] = None,
) -> tuple[str, int]:
    """Emite JWT HS256 firmado usando biblioteca estándar."""
    now = int(time.time())
    ttl = int((expires_minutes or settings.AUTH_TOKEN_EXPIRE_MINUTES) * 60)
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "uid": int(user_id),
        "sub": username,
        "rol": rol,
        "name": nombre_completo,
        "jti": secrets.token_hex(12),
        "iat": now,
        "exp": now + ttl,
    }
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(settings.AUTH_SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}", ttl


def decode_access_token(token: str) -> dict:
    """Valida firma HS256, expiración y revocación; lanza 401 si es inválido."""
    try:
        parts = token.strip().split(".")
        if len(parts) != 3:
            raise ValueError("Formato JWT inválido")
        h_b64, p_b64, s_b64 = parts
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        expected_sig = hmac.new(
            settings.AUTH_SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        actual_sig = _b64url_decode(s_b64)
        if not hmac.compare_digest(actual_sig, expected_sig):
            raise ValueError("Firma inválida")
        payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
        now = int(time.time())
        if int(payload.get("exp") or 0) <= now:
            raise HTTPException(status_code=401, detail="Sesión expirada. Inicia sesión nuevamente.")
        if revocation_store.is_revoked(payload):
            raise HTTPException(status_code=401, detail="Token revocado. Inicia sesión nuevamente.")
        return {
            "id_usuario": int(payload["uid"]),
            "username": payload["sub"],
            "rol": payload["rol"],
            "nombre_completo": payload.get("name", payload["sub"]),
            "jti": payload.get("jti"),
            "exp": payload.get("exp"),
        }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Token de autenticación inválido")


def extract_bearer_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization") or ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        return token or None
    return None


def get_current_user_optional(request: Request) -> Optional[dict]:
    """Retorna usuario autenticado o None si no envió Bearer; rechaza 401 si envió token inválido."""
    token = extract_bearer_token(request)
    if not token:
        return None
    return decode_access_token(token)


def require_auth(request: Request) -> dict:
    user = get_current_user_optional(request)
    if not user:
        raise HTTPException(status_code=401, detail="Se requiere autenticación (Bearer token)")
    return user


def require_roles(*allowed_roles: str) -> Callable[[Request], dict]:
    allowed = {r.upper() for r in allowed_roles}

    def _dependency(request: Request) -> dict:
        user = require_auth(request)
        if str(user.get("rol", "")).upper() not in allowed:
            raise HTTPException(
                status_code=403,
                detail=f"Acceso prohibido para el rol {user.get('rol')}",
            )
        return user

    return _dependency

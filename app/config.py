import os
from dotenv import load_dotenv

load_dotenv(override=False)

_DEFAULT_RDS_HOST = "instancia-rds-iot.cgnw48eewetu.us-east-1.rds.amazonaws.com"


def _resolve_rds_host() -> str:
    raw = (os.getenv("DB_HOST") or "").strip()
    if not raw or raw.lower() in {"localhost", "127.0.0.1", "::1"}:
        return _DEFAULT_RDS_HOST
    return raw


class Settings:
    DB_HOST: str = _resolve_rds_host()
    DB_PORT: int = int(os.getenv("DB_PORT", "3306"))
    DB_USER: str = os.getenv("DB_USER", "admin")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD", "Admin1234#")
    DB_NAME: str = os.getenv("DB_NAME", "vehiculo_iot")
    DB_POOL_SIZE: int = int(os.getenv("DB_POOL_SIZE", "8"))
    DB_CONNECT_TIMEOUT: int = int(os.getenv("DB_CONNECT_TIMEOUT", "5"))
    DB_READ_TIMEOUT: int = int(os.getenv("DB_READ_TIMEOUT", "10"))
    AUTH_SECRET_KEY: str = os.getenv("AUTH_SECRET_KEY", "iot-rc-change-me-in-env-2026")
    AUTH_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("AUTH_TOKEN_EXPIRE_MINUTES", "180"))
    GUEST_SESSION_MAX_SECONDS: int = int(os.getenv("GUEST_SESSION_MAX_SECONDS", "120"))


settings = Settings()
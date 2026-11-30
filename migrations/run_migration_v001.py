"""
Ejecutor seguro de la migración versionada V001__admin_iot_up.sql contra Amazon RDS.
No modifica .env ni tablas históricas existentes; imprime conteos ANTES y DESPUÉS.

Uso recomendado en el Escritorio Remoto (C:\websocket_iot):
  .\.venv\Scripts\Activate.ps1
  python migrations\run_migration_v001.py
"""

import os
import sys
from pathlib import Path
import pymysql
from pymysql.cursors import DictCursor

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.config import settings  # noqa: E402

HISTORICAL_TABLES = [
    "vehiculos",
    "comandos",
    "estado_vehiculo",
    "historial_comandos",
    "demos",
    "demo_movimientos",
]

NEW_TABLES = [
    "roles",
    "usuarios",
    "modelos_vehiculo",
    "modelo_comandos",
    "asignaciones_vehiculo",
    "sesiones_invitado",
    "bitacora_auditoria",
]


def split_sql_statements(sql_text: str) -> list[str]:
    """Elimina comentarios '--' y divide sentencias por ';' respetando comillas."""
    cleaned_lines = []
    for line in sql_text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("--"):
            continue
        cleaned_lines.append(line)
    text = "\n".join(cleaned_lines)

    statements: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    escape = False

    for ch in text:
        if escape:
            buf.append(ch)
            escape = False
            continue
        if ch == "\\" and quote is not None:
            buf.append(ch)
            escape = True
            continue
        if ch in ("'", '"'):
            if quote is None:
                quote = ch
            elif quote == ch:
                quote = None
            buf.append(ch)
            continue
        if ch == ";" and quote is None:
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            continue
        buf.append(ch)

    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def print_table_counts(cursor, title: str, tables: list[str]):
    print(f"\n=== {title} ===")
    for table in tables:
        try:
            cursor.execute(f"SELECT COUNT(*) AS total FROM `{table}`")
            row = cursor.fetchone()
            print(f"  - {table}: {row['total']} filas")
        except Exception as err:
            print(f"  - {table}: [no disponible: {err}]")


def main():
    sql_path = Path(__file__).resolve().parent / "V001__admin_iot_up.sql"
    if not sql_path.exists():
        print(f"[ERROR] No se encontró {sql_path}")
        sys.exit(1)

    print(f"Conectando a Amazon RDS: {settings.DB_HOST}:{settings.DB_PORT} (esquema: {settings.DB_NAME})...")
    conn = pymysql.connect(
        host=settings.DB_HOST,
        port=settings.DB_PORT,
        user=settings.DB_USER,
        password=settings.DB_PASSWORD,
        database=settings.DB_NAME,
        cursorclass=DictCursor,
        autocommit=False,
        charset="utf8mb4",
        connect_timeout=settings.DB_CONNECT_TIMEOUT,
        read_timeout=settings.DB_READ_TIMEOUT,
        write_timeout=settings.DB_READ_TIMEOUT,
    )

    try:
        with conn.cursor() as cursor:
            print_table_counts(cursor, "CONTEO ANTES DE LA MIGRACIÓN (TABLAS HISTÓRICAS)", HISTORICAL_TABLES)

            statements = split_sql_statements(sql_path.read_text(encoding="utf-8"))
            print(f"\nAplicando {len(statements)} sentencias de V001__admin_iot_up.sql...")
            for idx, stmt in enumerate(statements, start=1):
                cursor.execute(stmt)
                try:
                    cursor.fetchall()
                    while cursor.nextset():
                        cursor.fetchall()
                except Exception:
                    pass
                print(f"  [OK] Sentencia {idx}/{len(statements)}")

            conn.commit()
            print_table_counts(cursor, "CONTEO DESPUÉS (TABLAS HISTÓRICAS PRESERVADAS)", HISTORICAL_TABLES)
            print_table_counts(cursor, "CONTEO DESPUÉS (TABLAS NUEVAS MÓDULO 4.3)", NEW_TABLES)

        print("\n[EXITO] Migración V001 aplicada y verificada en Amazon RDS.")
    except Exception as exc:
        conn.rollback()
        print(f"\n[ERROR] Fallo aplicando migración V001: {exc}")
        sys.exit(1)
    finally:
        conn.close()


if __name__ == "__main__":
    main()

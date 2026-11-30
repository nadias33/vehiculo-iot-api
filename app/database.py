import queue
from contextlib import contextmanager
import pymysql
from pymysql.cursors import DictCursor
from app.config import settings


class DatabaseManager:
    """Administrador de pool y reconexión automática hacia Amazon RDS MySQL."""

    _pool: queue.LifoQueue = queue.LifoQueue(maxsize=max(1, settings.DB_POOL_SIZE))

    @classmethod
    def _create_connection(cls):
        return pymysql.connect(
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

    @classmethod
    def _create_with_retry(cls):
        try:
            return cls._create_connection()
        except (pymysql.OperationalError, pymysql.InterfaceError):
            return cls._create_connection()

    @classmethod
    def _safe_close(cls, conn):
        if conn is None:
            return
        try:
            conn.close()
        except Exception:
            pass

    @classmethod
    def _acquire_connection(cls):
        try:
            conn = cls._pool.get_nowait()
        except queue.Empty:
            return cls._create_with_retry()

        try:
            if not conn.open:
                cls._safe_close(conn)
                return cls._create_with_retry()
            conn.ping(reconnect=True)
            return conn
        except Exception:
            cls._safe_close(conn)
            return cls._create_with_retry()

    @staticmethod
    def drain_cursor(cursor):
        """Limpia result sets residuales de Stored Procedures para evitar error 2014."""
        if cursor is None:
            return
        try:
            while cursor.nextset():
                pass
        except Exception:
            pass

    @classmethod
    @contextmanager
    def get_connection(cls):
        conn = cls._acquire_connection()
        try:
            yield conn
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            cls._safe_close(conn)
            raise
        else:
            if getattr(conn, "open", False):
                try:
                    cls._pool.put_nowait(conn)
                    return
                except queue.Full:
                    pass
            cls._safe_close(conn)
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor

from app.config import Settings, settings


class Database:
    def __init__(self, config: Settings = settings):
        self.config = config

    @contextmanager
    def connection(self):
        connection = pymysql.connect(
            host=self.config.db_host,
            port=self.config.db_port,
            user=self.config.db_user,
            password=self.config.db_password,
            database=self.config.db_name,
            charset=self.config.db_charset,
            cursorclass=DictCursor,
            connect_timeout=5,
            read_timeout=5,
            write_timeout=5,
            autocommit=False,
        )
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()


class AuthRepository:
    def __init__(self, database: Database):
        self.database = database

    def find_user(self, email: str):
        with self.database.connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT id, email, name, password_hash, is_active FROM use_data WHERE email = %s",
                (email,),
            )
            return cursor.fetchone()

    def create_session(self, user_id: int, digest: str, ttl: int, previous_digest: str | None):
        with self.database.connection() as connection, connection.cursor() as cursor:
            cursor.execute("DELETE FROM auth_sessions WHERE expires_at <= UTC_TIMESTAMP()")
            if previous_digest:
                cursor.execute("DELETE FROM auth_sessions WHERE token_hash = %s", (previous_digest,))
            cursor.execute(
                "INSERT INTO auth_sessions (token_hash, user_id, expires_at) "
                "VALUES (%s, %s, TIMESTAMPADD(SECOND, %s, UTC_TIMESTAMP()))",
                (digest, user_id, ttl),
            )

    def session_user(self, digest: str):
        with self.database.connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT u.id, u.email, u.name FROM auth_sessions s "
                "JOIN use_data u ON u.id = s.user_id "
                "WHERE s.token_hash = %s AND s.expires_at > UTC_TIMESTAMP() AND u.is_active = 1",
                (digest,),
            )
            return cursor.fetchone()

    def delete_session(self, digest: str):
        with self.database.connection() as connection, connection.cursor() as cursor:
            cursor.execute("DELETE FROM auth_sessions WHERE token_hash = %s", (digest,))

    def create_user(self, email: str, password_hash: str, name: str) -> int:
        with self.database.connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO use_data (email, password_hash, name) VALUES (%s, %s, %s)",
                (email, password_hash, name),
            )
            return cursor.lastrowid


repository = AuthRepository(Database())


def get_repository() -> AuthRepository:
    return repository

"""Persistência de usuários em SQLite com hash de senha bcrypt."""
from __future__ import annotations

import os
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import bcrypt

# Hash dummy pré-computado para mitigar timing attack quando o e-mail não existe.
_DUMMY_PASSWORD_HASH = bcrypt.hashpw(b"p-maus-dummy-timing-guard", bcrypt.gensalt()).decode("utf-8")


@dataclass(frozen=True)
class UserRecord:
    """Representa um usuário persistido no banco de autenticação."""

    id: str
    email: str
    name: str
    password_hash: str
    created_at: str


def normalize_email(email: str) -> str:
    return email.strip().lower()


def hash_password(password: str) -> str:
    """Gera hash bcrypt seguro a partir da senha em texto."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verifica senha contra hash bcrypt sem vazar erro em hash inválido."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


class AuthStore:
    """Camada de persistência SQLite para usuários do P-maus."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        raw_path = db_path or os.environ.get("AUTH_DB_PATH", "db/pmaus_auth.db")
        self.db_path = raw_path
        if raw_path != ":memory:":
            Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_users_email ON users (email)")
            conn.commit()

    @staticmethod
    def _row_to_user(row: sqlite3.Row) -> UserRecord:
        return UserRecord(
            id=row["id"],
            email=row["email"],
            name=row["name"],
            password_hash=row["password_hash"],
            created_at=row["created_at"],
        )

    def get_user_by_email(self, email: str) -> Optional[UserRecord]:
        norm = normalize_email(email)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, email, name, password_hash, created_at FROM users WHERE email = ?",
                (norm,),
            ).fetchone()
        return self._row_to_user(row) if row else None

    def get_user_by_id(self, user_id: str) -> Optional[UserRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, email, name, password_hash, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        return self._row_to_user(row) if row else None

    def create_user(self, email: str, name: str, password: str) -> UserRecord:
        norm = normalize_email(email)
        if not norm or "@" not in norm:
            raise ValueError("E-mail inválido.")
        if not password or len(password) < 6:
            raise ValueError("A senha deve ter pelo menos 6 caracteres.")
        clean_name = name.strip() or norm.split("@")[0]
        user = UserRecord(
            id=str(uuid.uuid4()),
            email=norm,
            name=clean_name,
            password_hash=hash_password(password),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO users (id, email, name, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                (user.id, user.email, user.name, user.password_hash, user.created_at),
            )
            conn.commit()
        return user

    def upsert_user(self, email: str, name: str, password: str) -> UserRecord:
        """Cria ou atualiza usuário (útil para seed local idempotente)."""
        norm = normalize_email(email)
        existing = self.get_user_by_email(norm)
        if existing is None:
            return self.create_user(norm, name, password)
        if not password or len(password) < 6:
            raise ValueError("A senha deve ter pelo menos 6 caracteres.")
        clean_name = name.strip() or existing.name
        new_hash = hash_password(password)
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET name = ?, password_hash = ? WHERE id = ?",
                (clean_name, new_hash, existing.id),
            )
            conn.commit()
        return UserRecord(
            id=existing.id,
            email=existing.email,
            name=clean_name,
            password_hash=new_hash,
            created_at=existing.created_at,
        )

    def authenticate(self, email: str, password: str) -> Optional[UserRecord]:
        """Valida e-mail e senha; retorna UserRecord ou None."""
        user = self.get_user_by_email(email)
        if user is None:
            verify_password(password, _DUMMY_PASSWORD_HASH)
            return None
        if not verify_password(password, user.password_hash):
            return None
        return user

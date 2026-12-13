"""CLI para criar/atualizar usuário local no SQLite sem commitar credenciais.

Uso:
    python -m app.seed_user --email usuario@exemplo.com --password sua-senha --name "Seu Nome"
Ou via variáveis de ambiente:
    SEED_USER_EMAIL=... SEED_USER_PASSWORD=... SEED_USER_NAME=... python -m app.seed_user
"""
from __future__ import annotations

import argparse
import os
import sys

from dotenv import load_dotenv

from app.core.auth_store import AuthStore


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Cria ou atualiza usuário no banco local do P-maus.")
    parser.add_argument("--email", default=os.environ.get("SEED_USER_EMAIL", ""))
    parser.add_argument("--password", default=os.environ.get("SEED_USER_PASSWORD", ""))
    parser.add_argument("--name", default=os.environ.get("SEED_USER_NAME", ""))
    parser.add_argument("--db-path", default=os.environ.get("AUTH_DB_PATH", "db/pmaus_auth.db"))
    args = parser.parse_args()

    if not args.email or not args.password:
        print(
            "Erro: informe --email e --password (ou SEED_USER_EMAIL e SEED_USER_PASSWORD).",
            file=sys.stderr,
        )
        return 1

    store = AuthStore(db_path=args.db_path)
    user = store.upsert_user(email=args.email, name=args.name, password=args.password)
    print(f"Usuário pronto no SQLite ({args.db_path}): id={user.id} email={user.email} name={user.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Runner idempotente de migrações SQL PostgreSQL (migrations/*.sql) para AgroLog OS."""

from __future__ import annotations

import argparse
from contextlib import closing
import os
from pathlib import Path
import sys

_REPO_ROOT = Path(__file__).resolve().parent.parent


def discover_migrations(migrations_dir: Path) -> list[Path]:
    """Lista arquivos .sql em ordem lexical determinística."""
    if not migrations_dir.exists() or not migrations_dir.is_dir():
        raise FileNotFoundError(f"Diretório de migrações não encontrado: {migrations_dir}")
    return sorted(p for p in migrations_dir.iterdir() if p.is_file() and p.suffix.lower() == ".sql")


def apply_migrations(
    migrations_dir: Path,
    database_url: str | None = None,
    *,
    dry_run: bool = False,
) -> list[str]:
    """Aplica migrações em ordem lexical (ou apenas lista quando dry_run=True)."""
    files = discover_migrations(migrations_dir)
    if dry_run:
        return [p.name for p in files]

    dsn = (database_url if database_url is not None else os.getenv("DATABASE_URL") or "").strip()
    if not dsn:
        raise ValueError("DATABASE_URL não definida. Informe --database-url ou a variável de ambiente.")
    lower = dsn.lower()
    if not (lower.startswith("postgres://") or lower.startswith("postgresql://")):
        raise ValueError("DATABASE_URL deve iniciar com postgres:// ou postgresql://")

    import psycopg

    applied: list[str] = []
    with closing(psycopg.connect(dsn, connect_timeout=15)) as conn:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    filename TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        for sql_file in files:
            with conn:
                already = conn.execute(
                    "SELECT 1 FROM schema_migrations WHERE filename = %s",
                    (sql_file.name,),
                ).fetchone()
                if already is not None:
                    continue
                sql_text = sql_file.read_text(encoding="utf-8")
                conn.execute(sql_text)
                conn.execute(
                    "INSERT INTO schema_migrations (filename) VALUES (%s)",
                    (sql_file.name,),
                )
                applied.append(sql_file.name)
    return applied


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Aplica migrações SQL PostgreSQL em ordem lexical.")
    parser.add_argument(
        "--migrations-dir",
        type=Path,
        default=_REPO_ROOT / "migrations",
        help="Pasta contendo arquivos .sql ordenados (padrão: migrations/).",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="DSN PostgreSQL (padrão: env DATABASE_URL).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Lista migrações encontradas sem conectar ao banco.",
    )
    args = parser.parse_args(argv)

    try:
        names = apply_migrations(
            args.migrations_dir,
            database_url=args.database_url,
            dry_run=bool(args.dry_run),
        )
    except Exception as exc:
        # Nunca exibe DSN ou credenciais em mensagens de erro.
        print(f"ERRO ao executar migrações: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"Dry-run: {len(names)} migração(ões) em {args.migrations_dir}:")
        for name in names:
            print(f"  - {name}")
    else:
        print(f"Migrações aplicadas ({len(names)}):")
        for name in names:
            print(f"  - {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

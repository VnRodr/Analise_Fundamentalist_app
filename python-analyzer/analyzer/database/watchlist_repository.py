"""Preferências locais de empresas acompanhadas pelo usuário."""

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


def _connect(database: Path) -> sqlite3.Connection:
    path = database.resolve(strict=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def list_watchlist(database: Path) -> list[dict]:
    with closing(_connect(database)) as connection:
        return [dict(row) for row in connection.execute(
            """SELECT w.company_id, c.ticker, c.market, c.name, w.created_at, w.note
               FROM watchlist AS w JOIN companies AS c ON c.id = w.company_id
               JOIN data_sources AS s ON s.id = c.source_id AND s.provider = 'obm'
               ORDER BY c.ticker, c.market"""
        )]


def add_to_watchlist(database: Path, company_id: int, note: str = "") -> None:
    if len(note) > 500:
        raise ValueError("A nota deve ter no máximo 500 caracteres")
    with closing(_connect(database)) as connection:
        with connection:
            connection.execute(
                """INSERT INTO watchlist(company_id, created_at, note) VALUES (?, ?, ?)
                   ON CONFLICT(company_id) DO UPDATE SET note = excluded.note""",
                (company_id, datetime.now(timezone.utc).isoformat(), note.strip()),
            )


def remove_from_watchlist(database: Path, company_id: int) -> None:
    with closing(_connect(database)) as connection:
        with connection:
            connection.execute("DELETE FROM watchlist WHERE company_id = ?", (company_id,))

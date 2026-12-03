"""Thin database layer.

Production (Vercel) uses Postgres through DATABASE_URL, because serverless
functions have no persistent disk. Local runs and tests use a SQLite file.
Queries are written once with `?` placeholders and translated for Postgres.
"""
import sqlite3

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS bookings (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    phone     TEXT NOT NULL,
    name      TEXT,
    service   TEXT NOT NULL,
    start_at  TEXT NOT NULL,
    end_at    TEXT NOT NULL,
    status    TEXT NOT NULL DEFAULT 'booked',
    reminded  INTEGER NOT NULL DEFAULT 0,
    created   TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_booking_per_start ON bookings(start_at) WHERE status = 'booked';
CREATE TABLE IF NOT EXISTS sessions (
    phone    TEXT PRIMARY KEY,
    state    TEXT NOT NULL,
    updated  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS processed_messages (
    id       TEXT PRIMARY KEY
);
"""

POSTGRES_SCHEMA = """
CREATE TABLE IF NOT EXISTS bookings (
    id        SERIAL PRIMARY KEY,
    phone     TEXT NOT NULL,
    name      TEXT,
    service   TEXT NOT NULL,
    start_at  TEXT NOT NULL,
    end_at    TEXT NOT NULL,
    status    TEXT NOT NULL DEFAULT 'booked',
    reminded  INTEGER NOT NULL DEFAULT 0,
    created   TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_booking_per_start ON bookings(start_at) WHERE status = 'booked';
CREATE TABLE IF NOT EXISTS sessions (
    phone    TEXT PRIMARY KEY,
    state    TEXT NOT NULL,
    updated  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS processed_messages (
    id       TEXT PRIMARY KEY
);
"""


class IntegrityError(Exception):
    """Raised when a unique constraint fails (for example a slot that was just taken)."""


class Database:
    def __init__(self, url: str):
        self.is_postgres = url.startswith(("postgres://", "postgresql://"))
        if self.is_postgres:
            import psycopg
            from psycopg.rows import dict_row

            self._pg = psycopg
            self._connect = lambda: psycopg.connect(url, row_factory=dict_row, autocommit=True)
            self.conn = self._connect()
            self._pg_run(POSTGRES_SCHEMA, (), lambda cur: None)
        else:
            path = url.removeprefix("sqlite:///")
            self.conn = sqlite3.connect(path, check_same_thread=False)
            self.conn.row_factory = sqlite3.Row
            self.conn.executescript(SQLITE_SCHEMA)
            self.conn.commit()

    def _sql(self, query: str) -> str:
        return query.replace("?", "%s") if self.is_postgres else query

    def _pg_run(self, query: str, params: tuple, read):
        """Run one Postgres statement. Serverless hosts keep the process alive between requests
        while the database closes idle connections, so reconnect once if the link is gone."""
        for attempt in (1, 2):
            try:
                with self.conn.cursor() as cur:
                    cur.execute(self._sql(query), params)
                    return read(cur)
            except (self._pg.OperationalError, self._pg.InterfaceError):
                if attempt == 2:
                    raise
                self.conn = self._connect()

    def execute(self, query: str, params: tuple = ()) -> None:
        try:
            if self.is_postgres:
                self._pg_run(query, params, lambda cur: None)
            else:
                self.conn.execute(query, params)
                self.conn.commit()
        except sqlite3.IntegrityError as e:
            raise IntegrityError(str(e)) from e
        except Exception as e:
            if self.is_postgres and isinstance(e, self._pg.errors.UniqueViolation):
                raise IntegrityError(str(e)) from e
            raise

    def insert(self, query: str, params: tuple) -> int:
        """Run an INSERT ... RETURNING id and give back the new id."""
        try:
            if self.is_postgres:
                return self._pg_run(query, params, lambda cur: cur.fetchone()["id"])
            cur = self.conn.execute(query, params)
            new_id = cur.fetchone()[0]
            self.conn.commit()
            return new_id
        except sqlite3.IntegrityError as e:
            self.conn.rollback()
            raise IntegrityError(str(e)) from e
        except Exception as e:
            if self.is_postgres and isinstance(e, self._pg.errors.UniqueViolation):
                raise IntegrityError(str(e)) from e
            raise

    def fetchone(self, query: str, params: tuple = ()):
        rows = self.fetchall(query, params)
        return rows[0] if rows else None

    def fetchall(self, query: str, params: tuple = ()) -> list[dict]:
        if self.is_postgres:
            return self._pg_run(query, params, lambda cur: list(cur.fetchall()))
        return [dict(r) for r in self.conn.execute(query, params).fetchall()]

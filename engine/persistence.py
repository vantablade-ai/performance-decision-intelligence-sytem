import sqlite3
from contextlib import contextmanager
from pathlib import Path


class DomainError(Exception):
    def __init__(self, code, status=409):
        self.code, self.status = code, status
        super().__init__(code)


class Refusal(DomainError):
    """A preflight refusal whose audit/invalidation writes can safely commit."""


class Store:
    def __init__(self, path):
        self.path = str(path)
        if self.path == ":memory:":
            raise ValueError("file_database_required")
        with self.connection() as db:
            db.commit()
            db.executescript(Path(__file__).with_name("schema.sql").read_text())
            for table in (
                "evidence",
                "plans",
                "policies",
                "snapshots",
                "approvals",
                "receipts",
                "audit",
                "decisions",
            ):
                for operation in ("UPDATE", "DELETE") if table != "decisions" else ("DELETE",):
                    db.execute(
                        f"CREATE TRIGGER IF NOT EXISTS immutable_{table}_{operation} "
                        f"BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT,'immutable_history'); END"
                    )

    @contextmanager
    def connection(self, write=False):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except Refusal:
            # Expected refusals intentionally commit only audit and invalidation records.
            # Operations must perform every refusal check before any mutation of plan history.
            db.commit()
            raise
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

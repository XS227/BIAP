"""Every request opened a connection that was never closed; biap-fin ended up with hundreds of open handles."""
import sqlite3

import pytest

import account_ops_local
import local_auth
from audit_store import AuditStore


@pytest.mark.parametrize("name", ["auth", "ops", "audit"])
def test_connection_is_closed_and_transaction_kept(tmp_path, monkeypatch, name):
    db = str(tmp_path / "t.sqlite3")
    if name == "auth":
        connect = lambda: local_auth._connect(db)
    elif name == "ops":
        monkeypatch.setattr(account_ops_local, "_db_path", lambda: db)
        connect = account_ops_local._connect
    else:
        connect = AuditStore(db)._connect
    with connect() as conn:
        conn.execute("CREATE TABLE demo(x)")
        conn.execute("INSERT INTO demo VALUES (1)")
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")
    with pytest.raises(RuntimeError):
        with connect() as failed:
            failed.execute("INSERT INTO demo VALUES (2)")
            raise RuntimeError
    with pytest.raises(sqlite3.ProgrammingError):
        failed.execute("SELECT 1")
    with connect() as conn:
        assert [r[0] for r in conn.execute("SELECT x FROM demo")] == [1]

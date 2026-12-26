"""Extract ordinary SQLite table data into a new application-owned snapshot.

No uploaded schema SQL, views, triggers, indexes, virtual tables or custom
functions are installed in the destination database.
"""
import math
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from fastapi import HTTPException


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def reject(message):
    raise HTTPException(422, message)


def affinity(declared):
    declared = declared.upper()
    if "INT" in declared:
        return "INTEGER"
    if any(t in declared for t in ("CHAR", "CLOB", "TEXT")):
        return "TEXT"
    if not declared or "BLOB" in declared:
        return "BLOB"
    if any(t in declared for t in ("REAL", "FLOA", "DOUB")):
        return "REAL"
    return "NUMERIC"


def identifier(value):
    if not isinstance(value, str) or not value or len(value) > 100 or "\x00" in value:
        reject("SQLite identifiers must be non-empty and at most 100 characters.")
    return value


def copy_sqlite(destination, data, *, max_tables, max_rows, max_columns, max_cells, max_cell_chars):
    if len(data) < 100 or data[:16] != b"SQLite format 3\x00":
        reject("File is not a supported SQLite database.")
    # A standalone upload cannot include the separate WAL file.
    if data[18:20] != b"\x01\x01":
        reject("SQLite file uses WAL mode. Export a checkpointed database in DELETE journal mode first.")
    deadline = perf_counter() + 10
    budget = 0
    with TemporaryDirectory(prefix="querymind-sqlite-") as folder:
        path = Path(folder) / "source.db"
        path.write_bytes(data)
        conn = None
        try:
            conn = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True, timeout=2)
            conn.execute("PRAGMA query_only=ON")
            conn.execute("PRAGMA trusted_schema=OFF")
            conn.set_progress_handler(lambda: int(perf_counter() > deadline), 1000)
            if hasattr(conn, "setlimit"):
                conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 2*1024*1024)
            # Inspect metadata only, refusing virtual/shadow tables. Ignore views.
            metadata = conn.execute("PRAGMA main.table_list").fetchall()
            if any(row[2] in {"virtual", "shadow"} for row in metadata if row[0] == "main"):
                reject("SQLite virtual tables and shadow tables are not supported.")
            names = [identifier(row[1]) for row in metadata if row[0] == "main" and row[2] == "table"
                     and not row[1].lower().startswith("sqlite_")]
            if not 1 <= len(names) <= max_tables:
                reject(f"SQLite files must contain 1–{max_tables} ordinary tables.")
            names.sort()
            descriptors = {}
            for name in names:
                info = conn.execute(f"PRAGMA main.table_xinfo({quote(name)})").fetchall()
                if not 1 <= len(info) <= max_columns or any(row[6] != 0 for row in info):
                    reject("SQLite tables with too many columns or generated/hidden columns are unsupported.")
                columns = [identifier(row[1]) for row in info]
                types = [affinity(row[2]) for row in info]
                pk = [row[1] for row in sorted((row for row in info if row[5]), key=lambda row: row[5])]
                foreign = conn.execute(f"PRAGMA main.foreign_key_list({quote(name)})").fetchall()
                descriptors[name] = (columns, types, pk, foreign)
            # Runtime authorizer for source reads only; no user-provided SQL is executed.
            def authorize(action, obj, arg, database, source):
                if action == sqlite3.SQLITE_SELECT:
                    return sqlite3.SQLITE_OK
                if action == sqlite3.SQLITE_READ and obj in names and database == "main":
                    return sqlite3.SQLITE_OK
                return sqlite3.SQLITE_DENY
            conn.set_authorizer(authorize)
            records = {}
            for name in names:
                columns, types, pk, foreign = descriptors[name]
                rows = []
                sql = "SELECT " + ",".join(quote(c) for c in columns) + " FROM " + quote(name)
                for row in conn.execute(sql):
                    if perf_counter() > deadline or len(rows) >= max_rows:
                        reject("SQLite table exceeds the import row or time limit.")
                    budget += len(columns)
                    if budget > max_cells:
                        reject("SQLite file exceeds the supported cell limit.")
                    for v in row:
                        if isinstance(v, (str, bytes)) and len(v) > max_cell_chars:
                            reject("SQLite cell exceeds the supported length.")
                        if isinstance(v, float) and not math.isfinite(v):
                            reject("SQLite file contains a non-finite number.")
                    rows.append(row)
                records[name] = rows
            # Build constraints only from metadata, never from raw sqlite_schema SQL.
            usable_pks = {}
            for name in names:
                columns, types, pk, foreign = descriptors[name]
                indexes = [columns.index(c) for c in pk]
                usable_pks[name] = pk if pk and all(all(row[i] is not None for i in indexes)
                                                   for row in records[name]) else []
            for name in names:
                columns, types, pk, foreign = descriptors[name]
                definitions = [f"{quote(c)} {t}" for c,t in zip(columns,types)]
                if usable_pks[name]:
                    definitions.append("PRIMARY KEY (" + ",".join(quote(c) for c in usable_pks[name]) + ")")
                groups = {}
                for fk in foreign:
                    groups.setdefault(fk[0], []).append(fk)
                for group in groups.values():
                    group.sort(key=lambda item: item[1])
                    parent = next((n for n in names if n.casefold() == group[0][2].casefold()), None)
                    if not parent:
                        continue
                    local = [g[3] for g in group]
                    remote = [g[4] for g in group]
                    if not all(c in columns for c in local):
                        continue
                    if all(c is None for c in remote):
                        remote = usable_pks[parent]
                    if len(remote) != len(local) or not all(c in descriptors[parent][0] for c in remote):
                        continue
                    definitions.append("FOREIGN KEY (" + ",".join(quote(c) for c in local) + ") REFERENCES "
                                       + quote(parent) + " (" + ",".join(quote(c) for c in remote) + ")")
                destination.execute(f"CREATE TABLE {quote(name)} ({','.join(definitions)})")
                destination.executemany(f"INSERT INTO {quote(name)} VALUES ({','.join('?' for _ in columns)})", records[name])
            return [{"name": name, "row_count": len(records[name]), "column_count": len(descriptors[name][0])}
                    for name in names]
        except (sqlite3.Error, UnicodeError, ValueError, TypeError, IndexError):
            reject("Unable to safely import this SQLite database.")
        finally:
            if conn is not None:
                conn.close()

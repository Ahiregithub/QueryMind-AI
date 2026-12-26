"""Bounded CSV/XLSX ingestion into immutable, user-owned SQLite snapshots."""
import csv
import io
import math
import re
import sqlite3
from datetime import date, datetime, time
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile, ZipFile
from xml.etree.ElementTree import ParseError

from fastapi import HTTPException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import create_engine, select
from sqlalchemy.pool import NullPool

from app.config import get_settings
from app.models.entities import ConnectionMetadata, User
from app.services.sqlite_import import copy_sqlite

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_ROWS = 20_000
MAX_COLUMNS = 100
MAX_CELLS = 200_000
MAX_SHEETS = 10
MAX_CELL_CHARS = 4000
MAX_UNCOMPRESSED = 60 * 1024 * 1024


def fail(message):
    raise HTTPException(422, message)


def normalize(name, fallback, used):
    base = re.sub(r"[^\w]+", "_", str(name or "").strip(), flags=re.UNICODE).strip("_").lower()[:60]
    base = base or fallback
    if base[0].isdigit() or base.startswith("sqlite_"):
        base = "data_" + base
    value = base
    suffix = 2
    while value.casefold() in used:
        value = f"{base}_{suffix}"
        suffix += 1
    used.add(value.casefold())
    return value


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def cell_text(value):
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (date, datetime, time)):
        value = value.isoformat()
    if isinstance(value, float) and not math.isfinite(value):
        fail("Spreadsheet contains a non-finite number.")
    result = str(value)
    if len(result) > MAX_CELL_CHARS or "\x00" in result:
        fail("A cell exceeds the supported length or contains invalid characters.")
    return result


INTEGER = re.compile(r"^-?(?:0|[1-9][0-9]{0,17})$")
REAL = re.compile(r"^-?(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,12})?$")


def column_type(values):
    nonempty = [v for v in values if v is not None]
    if not nonempty:
        return "TEXT"
    if all(INTEGER.fullmatch(v) for v in nonempty):
        return "INTEGER"
    if all(REAL.fullmatch(v) for v in nonempty):
        return "REAL"
    return "TEXT"


def prepare_table(raw_rows, budget):
    iterator = iter(raw_rows)
    headers = next(iterator, None)
    if not headers or not any(v is not None and str(v).strip() for v in headers):
        fail("Each table must start with a non-empty header row.")
    if len(headers) > MAX_COLUMNS:
        fail(f"Tables may contain at most {MAX_COLUMNS} columns.")
    used = set()
    columns = [normalize(cell_text(v), f"column_{i+1}", used) for i, v in enumerate(headers)]
    width = len(columns)
    records = []
    for row_index, row in enumerate(iterator, 1):
        if row_index > MAX_ROWS:
            fail(f"Each table may contain at most {MAX_ROWS} data rows.")
        if not row:
            continue
        if len(row) != width:
            fail("A data row has a different number of columns than the header.")
        budget[0] += width
        if budget[0] > MAX_CELLS:
            fail(f"Upload exceeds the {MAX_CELLS} cell limit.")
        converted = [cell_text(v) for v in row]
        if any(v is not None for v in converted):
            records.append(converted)
    types = [column_type(row[i] for row in records) for i in range(width)]
    return columns, types, records


def load_csv(data):
    try:
        text = data.decode("utf-8-sig")
        yield "data", prepare_table(csv.reader(io.StringIO(text, newline=""), strict=True), [0])
    except (UnicodeError, csv.Error):
        fail("CSV must be valid UTF-8, comma-separated, with a header row.")


def check_xlsx(data):
    # Reject excessive decompression, encrypted ZIP entries, and DTD/entity XML.
    with ZipFile(io.BytesIO(data)) as archive:
        members = archive.infolist()
        if len(members) > 1000 or sum(m.file_size for m in members) > MAX_UNCOMPRESSED:
            fail("The Excel workbook is too large after decompression.")
        if any(m.flag_bits & 1 for m in members):
            fail("Password-protected Excel workbooks are not supported.")
        for member in members:
            if member.filename.lower().endswith((".xml", ".rels")):
                previous = b""
                with archive.open(member) as stream:
                    while chunk := stream.read(65536):
                        merged = (previous + chunk).lower().replace(b"\x00", b"")
                        if b"<!doctype" in merged or b"<!entity" in merged:
                            fail("Excel XML declarations are unsupported.")
                        previous = chunk[-64:]


def load_xlsx(data):
    workbook = None
    try:
        check_xlsx(data)
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)
        if not 1 <= len(workbook.worksheets) <= MAX_SHEETS:
            fail(f"Import a workbook with 1–{MAX_SHEETS} worksheets.")
        used = set()
        budget = [0]
        for i, sheet in enumerate(workbook.worksheets):
            if sheet.max_row is not None and sheet.max_row > MAX_ROWS + 1:
                fail("A worksheet exceeds the row limit.")
            if sheet.max_column is not None and sheet.max_column > MAX_COLUMNS:
                fail("A worksheet exceeds the column limit.")
            # Bound even worksheets without dimension metadata.
            if sheet.max_row is None or sheet.max_column is None:
                fail("Worksheet dimensions are missing; re-save the file in Excel.")
            if sheet.max_row * sheet.max_column > MAX_CELLS - budget[0] + MAX_COLUMNS:
                fail("Workbook exceeds the cell limit.")
            yield normalize(sheet.title, f"sheet_{i+1}", used), prepare_table(
                sheet.iter_rows(values_only=True), budget)
    except (BadZipFile, InvalidFileException, OSError, ValueError, KeyError, TypeError, RuntimeError, ParseError, IndexError, OverflowError, EOFError):
        fail("Unable to read this Excel workbook. Save it as a standard .xlsx file.")
    finally:
        if workbook is not None:
            workbook.close()


def dataset_path(user_id, file_id):
    if not re.fullmatch(r"[a-f0-9]{32}", file_id):
        raise HTTPException(503, "Dataset storage metadata is invalid.")
    root = get_settings().upload_directory.resolve()
    path = root / str(user_id) / (file_id + ".sqlite3")
    if path.resolve() != path:
        raise HTTPException(503, "Dataset storage path is invalid.")
    return path


def open_dataset_engine(entry):
    data = entry.metadata_json
    path = dataset_path(entry.user_id, data["file_id"])
    if not path.is_file():
        raise HTTPException(503, "Uploaded dataset file is unavailable.")
    def connect():
        conn = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True,
                               check_same_thread=False, timeout=2)
        conn.execute("PRAGMA query_only = ON")
        conn.execute("PRAGMA trusted_schema = OFF")
        if hasattr(conn, "setlimit"):
            conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 2 * 1024 * 1024)
        return conn
    return create_engine("sqlite://", creator=connect, poolclass=NullPool, hide_parameters=True)


def import_dataset(session, user_id, filename, data):
    # The original filename is a label, never a path.
    filename = re.split(r"[/\\]", filename)[-1]
    suffix = Path(filename).suffix.lower()
    if suffix not in {".csv", ".xlsx", ".sqlite", ".sqlite3", ".db"}:
        fail("Only CSV, XLSX and SQLite database uploads are supported.")
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Upload an existing file up to 10 MB.")
    session.scalar(select(User.id).where(User.id == user_id).with_for_update())
    if len(session.scalars(select(ConnectionMetadata.id).where(
        ConnectionMetadata.user_id == user_id).limit(20)).all()) >= 20:
        fail("Maximum of 20 saved connections reached.")
    file_id = uuid4().hex
    path = dataset_path(user_id, file_id)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    committed = False
    conn = None
    try:
        conn = sqlite3.connect(path)
        tables = []
        if suffix in {".sqlite", ".sqlite3", ".db"}:
            tables = copy_sqlite(conn, data, max_tables=MAX_SHEETS, max_rows=MAX_ROWS,
                                 max_columns=MAX_COLUMNS, max_cells=MAX_CELLS,
                                 max_cell_chars=MAX_CELL_CHARS)
        else:
            loader = load_csv if suffix == ".csv" else load_xlsx
            for name, (columns, types, rows) in loader(data):
                declaration = ", ".join(f"{quote(c)} {t}" for c, t in zip(columns, types))
                conn.execute(f"CREATE TABLE {quote(name)} ({declaration})")
                conn.executemany(f"INSERT INTO {quote(name)} VALUES ({','.join('?' for _ in columns)})", rows)
                tables.append({"name": name, "row_count": len(rows), "column_count": len(columns)})
        conn.commit()
        conn.close()
        conn = None
        label = filename[:100]
        entry = ConnectionMetadata(user_id=user_id, label=label, dialect="sqlite",
            metadata_json={"database": label, "file_id": file_id, "format": suffix[1:], "tables": tables})
        session.add(entry)
        session.flush()
        result = {"id": entry.id, "label": label, "database": label, "dialect": "sqlite",
                  "format": suffix[1:], "tables": tables}
        session.commit()
        committed = True
        return result
    except sqlite3.Error:
        fail("Unable to import this dataset.")
    finally:
        if conn is not None:
            conn.close()
        if not committed:
            path.unlink(missing_ok=True)

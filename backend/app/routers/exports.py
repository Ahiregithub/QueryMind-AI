import csv
import io
import math
import re

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from pydantic import BaseModel, Field, ValidationError, StrictBool, StrictFloat, StrictInt, StrictStr
from starlette.concurrency import run_in_threadpool

from app.core.security import current_user
from app.models.entities import User

router = APIRouter(prefix="/api/exports", tags=["Exports"])
MAX_BYTES = 8 * 1024 * 1024
CellValue = StrictStr | StrictInt | StrictFloat | StrictBool | None


class ExportPayload(BaseModel):
    columns: list[str] = Field(min_length=1, max_length=200)
    rows: list[list[CellValue]] = Field(max_length=1000)


def safe_text(value):
    # XML 1.0 disallows these characters, including lone UTF-16 surrogates.
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "", value)


def csv_value(value):
    if value is None:
        return ""
    if isinstance(value, str):
        value = safe_text(value)
        # Prevent spreadsheet formula injection from headers and returned text.
        if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
            return "'" + value
    return value


def make_export(payload, format):
    def validate_row(row):
        if len(row) != len(payload.columns):
            raise HTTPException(422, "Result row width does not match its columns.")
        if any(isinstance(v, str) and len(v) > 32767 or isinstance(v, float) and not math.isfinite(v) for v in row):
            raise HTTPException(422, "Result contains an unsupported cell value.")
    validate_row(payload.columns)
    for row in payload.rows:
        validate_row(row)
    if format == "csv":
        output = io.StringIO(newline="")
        writer = csv.writer(output, quoting=csv.QUOTE_ALL)
        writer.writerow([csv_value(v) for v in payload.columns])
        writer.writerows([csv_value(v) for v in row] for row in payload.rows)
        return output.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8"
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Query results")
    # Strings remain strings (including IDs, decimal strings, formulas).
    for row in [payload.columns, *payload.rows]:
        cells = []
        for value in row:
            if isinstance(value, str) or isinstance(value, int) and not isinstance(value, bool) and abs(value) >= 10**15:
                cell = WriteOnlyCell(sheet, value=safe_text(str(value)))
                cell.data_type = "s"
                cells.append(cell)
            else:
                cells.append(value)
        sheet.append(cells)
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.post("/{format}")
async def export_results(format: str, request: Request, user: User = Depends(current_user)):
    if format not in {"csv", "xlsx"}:
        raise HTTPException(404, "Export format not supported.")
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise HTTPException(415, "Expected JSON result data.")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Result is too large to export. Ask for a smaller result.")
        raw.extend(chunk)
    try:
        payload = ExportPayload.model_validate_json(raw)
    except (ValidationError, ValueError):
        raise HTTPException(422, "Invalid or oversized result data.") from None
    content, media_type = await run_in_threadpool(make_export, payload, format)
    return Response(content, media_type=media_type, headers={
        "Content-Disposition": f'attachment; filename="querymind-results.{format}"',
        "Cache-Control": "no-store"
    })

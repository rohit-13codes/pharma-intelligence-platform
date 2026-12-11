"""Bounded tabular upload and safe spreadsheet downloads."""

import csv
from datetime import datetime, time

from io import BytesIO, StringIO
from pathlib import PurePath
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException
from fastapi.responses import JSONResponse, Response
from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.utils.exceptions import InvalidFileException
from xml.etree.ElementTree import ParseError

MAX_UPLOAD = 2 * 1024 * 1024
MAX_REQUEST = MAX_UPLOAD + 64 * 1024
MAX_ROWS = 5000
MAX_COLUMNS = 64


def rows_from_upload(filename, content):
    extension = PurePath(filename or "").suffix.lower()
    if extension not in {".csv", ".xlsx"}:
        raise HTTPException(415, "Use CSV or XLSX")
    try:
        if extension == ".csv":
            return bounded_rows(csv.reader(StringIO(content.decode("utf-8-sig"), newline=""), strict=True))
        with ZipFile(BytesIO(content)) as archive:
            entries = archive.infolist()
            if (len(entries) > 100 or sum(entry.file_size for entry in entries) > 12 * 1024 * 1024
                    or any(entry.flag_bits & 1 or "vbaproject" in entry.filename.lower()
                           for entry in entries)):
                raise ValueError("Unsupported or oversized workbook archive")
            for entry in entries:
                if entry.filename.endswith((".xml", ".rels")):
                    xml = archive.read(entry).upper()
                    if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml or b"\x00" in xml:
                        raise ValueError("Unsupported workbook XML")
        workbook = load_workbook(BytesIO(content), read_only=True, keep_links=False)
        try:
            if len(workbook.worksheets) != 1:
                raise ValueError("Use a single worksheet")
            sheet = workbook.worksheets[0]
            sheet.reset_dimensions()
            return bounded_rows(tuple(cell_value(cell) for cell in row)
                                for row in sheet.iter_rows())
        finally:
            workbook.close()
    except (BadZipFile, InvalidFileException, ParseError, UnicodeError, csv.Error,
            ValueError, KeyError, IndexError, RuntimeError, OSError):
        raise HTTPException(422, "Invalid spreadsheet, workbook limits exceeded, or formulas present") from None


def cell_value(cell):
    if cell.data_type in {"f", "e"}:
        raise ValueError("Formula or error cell")
    value = cell.value
    return value.date().isoformat() if isinstance(value, datetime) and value.time() == time.min else value


def bounded_rows(rows):
    result = []
    for index, row in enumerate(rows, 1):
        if index > MAX_ROWS + 1 or any(value is not None and len(str(value)) > 4096 for value in row):
            raise ValueError("Spreadsheet limits exceeded")
        row = list(row)
        while row and row[-1] is None:
            row.pop()
        if len(row) > MAX_COLUMNS:
            raise ValueError("Too many columns")
        result.append(row)
    return result


def spreadsheet(filename, fmt, rows):
    if fmt == "xlsx":
        workbook = Workbook(write_only=True)
        sheet = workbook.create_sheet("PIAP")
        for row in rows:
            cells = []
            for value in row:
                cell = WriteOnlyCell(sheet, value=value)
                if isinstance(value, str):
                    cell.data_type = "s"
                cells.append(cell)
            sheet.append(cells)
        buffer = BytesIO()
        workbook.save(buffer)
        body = buffer.getvalue()
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        buffer = StringIO(newline="")
        writer = csv.writer(buffer)
        for row in rows:
            writer.writerow("'" + value if isinstance(value, str) and
                            value.lstrip().startswith(("=", "+", "-", "@"))
                            else value for value in row)
        body = buffer.getvalue().encode("utf-8-sig")
        media = "text/csv; charset=utf-8"
    return Response(body, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{filename}.{fmt}"',
        "X-Content-Type-Options": "nosniff",
    })



class LimitImportBody:
    """Bound the raw multipart body before Starlette parses and spools it."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        is_import = (scope["type"] == "http" and scope["method"] == "POST"
                     and scope["path"].rstrip("/").startswith("/api/imports/"))
        if not is_import:
            await self.app(scope, receive, send)
            return
        buffer = bytearray()
        while True:
            event = await receive()
            if event["type"] == "http.disconnect":
                return
            chunk = event.get("body", b"")
            if len(buffer) + len(chunk) > MAX_REQUEST:
                response = JSONResponse({"detail": "Import request exceeds the upload limit"}, status_code=413)
                await response(scope, receive, send)
                return
            buffer.extend(chunk)
            if not event.get("more_body"):
                break

        pending = True

        async def read_buffer():
            nonlocal pending
            if pending:
                pending = False
                body = bytes(buffer)
                buffer.clear()
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, read_buffer, send)

"""Excel hisobot: oylik to'lovlar jadvali va shu oydagi to'lovlar ro'yxati."""
from __future__ import annotations

import io
from contextlib import closing

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

import db
import pay

HEAD = PatternFill("solid", fgColor="2481CC")
FILL = {"paid": PatternFill("solid", fgColor="D4F4DD"), "part": PatternFill("solid", fgColor="FFE8C7"),
        "debt": PatternFill("solid", fgColor="FFD6D2"), "none": PatternFill("solid", fgColor="F0F0F0")}
LABEL = {"paid": "To'lagan", "part": "Qisman", "debt": "Qarz", "none": "Narx yo'q"}
THIN = Side(style="thin", color="D0D0D0")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
NUM = '#,##0'


def _head(ws, row: int, cols: list[str]) -> None:
    for i, h in enumerate(cols, 1):
        c = ws.cell(row=row, column=i, value=h)
        c.font, c.fill, c.border = Font(bold=True, color="FFFFFF"), HEAD, BORDER
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def build(month: str) -> bytes:
    rep = pay.report(month)
    wb = Workbook()
    ws = wb.active
    ws.title = "To'lovlar"
    ws.cell(row=1, column=1, value=f"To'lovlar — {rep['title']}").font = Font(bold=True, size=14)
    cols = ["№", "O'quvchi", "Sinf", "Narx", "Chegirma %", "To'lash kerak", "To'langan", "Qoldi", "Holat"]
    _head(ws, 3, cols)
    r = 3
    for n, x in enumerate(sorted(rep["items"], key=lambda x: x["name"].lower()), 1):
        r += 1
        vals = [n, x["name"], x["class_name"] or "", x["base"], x["discount"], x["due"], x["paid"], x["left"], LABEL[x["status"]]]
        for i, v in enumerate(vals, 1):
            c = ws.cell(row=r, column=i, value=v)
            c.border = BORDER
            if i in (4, 6, 7, 8):
                c.number_format = NUM
        ws.cell(row=r, column=9).fill = FILL[x["status"]]
    r += 1
    ws.cell(row=r, column=2, value="Jami").font = Font(bold=True)
    for col, v in ((6, rep["expected"]), (7, rep["collected"]), (8, rep["debt"])):
        c = ws.cell(row=r, column=col, value=v)
        c.font, c.number_format, c.border = Font(bold=True), NUM, BORDER
    for col, w in zip("ABCDEFGHI", (5, 28, 14, 13, 11, 15, 13, 13, 12)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "C4"

    w2 = wb.create_sheet("To'lov tarixi")
    _head(w2, 1, ["Sana", "O'quvchi", "Summa", "Izoh"])
    with closing(db._conn()) as c:
        rows = c.execute(
            """SELECT p.created_at, COALESCE(u.full_name, p.user_id) AS name, p.amount, p.note
               FROM payments p LEFT JOIN users u ON u.id = p.user_id WHERE p.month=? ORDER BY p.id""", (month,)).fetchall()
    for i, p in enumerate(rows, 2):
        for j, v in enumerate((p["created_at"][:16], p["name"], p["amount"], p["note"] or ""), 1):
            cell = w2.cell(row=i, column=j, value=v)
            cell.border = BORDER
            if j == 3:
                cell.number_format = NUM
    for col, w in zip("ABCD", (18, 28, 14, 36)):
        w2.column_dimensions[col].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

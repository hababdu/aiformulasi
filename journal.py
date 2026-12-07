"""Excel jurnal: o'quvchilar × vazifalar, ballar va o'rtacha baho."""
from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

import config as cfg
import db

HEAD = PatternFill("solid", fgColor="2481CC")
GREEN, ORANGE, RED, GREY = (PatternFill("solid", fgColor=c) for c in ("D4F4DD", "FFE8C7", "FFD6D2", "F0F0F0"))
THIN = Side(style="thin", color="D0D0D0")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _cell(sub):
    """(matn, to'ldirish rangi) – bitta (o'quvchi, vazifa) uchun."""
    if not sub:
        return "—", GREY
    if sub["status"] == "graded":
        n = sub["num"]
        txt = (f"{n:g}" if n is not None else str(sub["grade"])) + (" (kech)" if sub["late"] else "")
        return txt, GREEN
    if sub["status"] == "redo":
        return "qaytarilgan", RED
    return "tekshirilmoqda", ORANGE


def build() -> bytes:
    snap = db.stats_snapshot(cfg.ADMIN_IDS)
    students, tasks, subs = snap["students"], list(reversed(snap["tasks"])), snap["subs"]
    by = {(s["user_id"], s["task_id"]): s for s in subs}
    order = sorted(students, key=lambda s: (-s["points"], s["full_name"].lower()))

    wb = Workbook()
    ws = wb.active
    ws.title = "Jurnal"
    head = ["№", "O'quvchi", "Username"] + [t["title"] for t in tasks] + ["Jami ball", "O'rtacha", "Topshirgan"]
    ws.append(head)
    for i, st in enumerate(order, 1):
        row = [i, st["full_name"], ("@" + st["username"]) if st["username"] else ""]
        row += [_cell(by.get((st["id"], t["id"])))[0] for t in tasks]
        row += [st["points"], round(st["avg"], 2) if st["avg"] is not None else "", f"{st['submitted']}/{len(tasks)}"]
        ws.append(row)
        for j, t in enumerate(tasks):
            ws.cell(row=i + 1, column=4 + j).fill = _cell(by.get((st["id"], t["id"])))[1]
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HEAD
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for row in ws.iter_rows():
        for c in row:
            c.border = BORDER
            if c.row > 1 and c.column != 2:
                c.alignment = Alignment(horizontal="center")
    ws.row_dimensions[1].height = 42
    ws.column_dimensions["A"].width = 5
    ws.column_dimensions["B"].width = 28
    ws.column_dimensions["C"].width = 18
    for j in range(len(tasks)):
        ws.column_dimensions[get_column_letter(4 + j)].width = 16
    for k in range(3):
        ws.column_dimensions[get_column_letter(4 + len(tasks) + k)].width = 12
    ws.freeze_panes = "D2"

    w2 = wb.create_sheet("Vazifalar")
    w2.append(["Vazifa", "Holat", "Topshirgan", "Tekshirilmagan", "Qaytarilgan", "O'rtacha baho"])
    for t in tasks:
        w2.append([t["title"], "faol" if t["active"] else "yopilgan", f"{t['submitted']}/{len(students)}",
                   t["pending"], t["redo"], round(t["avg"], 2) if t["avg"] is not None else ""])
    for c in w2[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HEAD
    w2.column_dimensions["A"].width = 36
    for col in "BCDEF":
        w2.column_dimensions[col].width = 16

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


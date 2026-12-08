"""To'lovlar hisobi: oylik narx, chegirma, qisman to'lov, qarzdorlar.

Bot pul qabul qilmaydi: o'qituvchi to'lovni qo'lda kiritadi. Hisob oy bo'yicha yuritiladi.
Oylik to'lov = narx × (100 − chegirma%) / 100.
Narx tartibi: o'quvchining shaxsiy narxi → sinf narxi → umumiy narx.
"""
from __future__ import annotations

import re
from contextlib import closing

import config as cfg
import db
import deadline as dl

MONTHS = ["Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"]
MAX_AMOUNT = 1_000_000_000
_MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


# ---------- oy yordamchilari ----------
def month_now(now=None) -> str:
    n = (now or dl.now_utc()).astimezone(dl.UZ)
    return f"{n.year:04d}-{n.month:02d}"


def valid_month(m) -> bool:
    return isinstance(m, str) and bool(_MONTH_RE.match(m)) and 2000 <= int(m[:4]) <= 2100


def shift(month: str, delta: int) -> str:
    y, m = int(month[:4]), int(month[5:])
    i = y * 12 + (m - 1) + delta
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


def month_name(month: str) -> str:
    return f"{MONTHS[int(month[5:]) - 1]} {month[:4]}"


def som(n: int) -> str:
    return f"{int(n):,}".replace(",", " ") + " so'm"


def _touch_start(month: str) -> None:
    """Hisob yuritish boshlangan eng birinchi oy: undan oldingi oylar qarz hisoblanmaydi."""
    cur = db.get_meta("pay_start")
    if not cur or month < cur:
        db.set_meta("pay_start", month)


# ---------- sozlamalar ----------
def get_settings() -> dict:
    fee = db.get_meta("pay_default_fee")
    day = db.get_meta("pay_remind_day")
    return {"default_fee": int(fee) if fee and fee.isdigit() else 0, "remind_day": int(day) if day and day.isdigit() else 0}


def save_settings(default_fee: int, remind_day: int, now=None) -> None:
    """Eslatma kuni 0 = o'chiq. Joriy oy kuni o'tib ketgan bo'lsa, bu oy uchun darhol yuborilmaydi."""
    db.set_meta("pay_default_fee", str(default_fee))
    db.set_meta("pay_remind_day", str(remind_day))
    if default_fee:
        _touch_start(month_now(now))
    n = (now or dl.now_utc()).astimezone(dl.UZ)
    if remind_day and n.day >= remind_day:
        db.set_meta("pay_remind_month", month_now(now))


def set_class_fee(class_id: int, fee: int) -> bool:
    if fee:
        _touch_start(month_now())
    with closing(db._conn()) as c:
        cur = c.execute("UPDATE classes SET fee=? WHERE id=?", (fee, class_id))
        db._commit(c)
        return cur.rowcount > 0


def set_user_fee(user_id: int, fee: int | None, discount: int) -> bool:
    if fee:
        _touch_start(month_now())
    with closing(db._conn()) as c:
        cur = c.execute("UPDATE users SET fee=?, discount=? WHERE id=?", (fee, discount, user_id))
        db._commit(c)
        return cur.rowcount > 0


# ---------- to'lovlar ----------
def add_payment(user_id: int, month: str, amount: int, note: str | None, by_id: int | None) -> int:
    _touch_start(month)
    with closing(db._conn()) as c:
        cur = c.execute(
            "INSERT INTO payments (user_id, month, amount, note, by_id) VALUES (?,?,?,?,?)",
            (user_id, month, amount, (note or "").strip() or None, by_id),
        )
        db._commit(c)
        return cur.lastrowid


def get_payment(pid: int):
    with closing(db._conn()) as c:
        return c.execute("SELECT * FROM payments WHERE id=?", (pid,)).fetchone()


def delete_payment(pid: int) -> bool:
    with closing(db._conn()) as c:
        cur = c.execute("DELETE FROM payments WHERE id=?", (pid,))
        db._commit(c)
        return cur.rowcount > 0


def payments_of(user_id: int, month: str | None = None) -> list[dict]:
    q, a = "SELECT * FROM payments WHERE user_id=?", [user_id]
    if month:
        q, a = q + " AND month=?", a + [month]
    with closing(db._conn()) as c:
        return [dict(r) for r in c.execute(q + " ORDER BY id DESC", a)]


def _paid_by_user(month: str) -> dict[int, int]:
    with closing(db._conn()) as c:
        return {r["user_id"]: r["s"] for r in c.execute(
            "SELECT user_id, SUM(amount) AS s FROM payments WHERE month=? GROUP BY user_id", (month,))}


# ---------- hisob ----------
def calc(fee, discount, class_fee, default_fee, paid: int) -> dict:
    base = fee if fee is not None else (class_fee or default_fee or 0)
    disc = max(0, min(100, discount or 0))
    due = round(base * (100 - disc) / 100)
    left = max(due - paid, 0)
    if not base:
        status = "none"
    elif paid >= due:
        status = "paid"
    elif paid > 0:
        status = "part"
    else:
        status = "debt"
    return {"base": base, "discount": disc, "due": due, "paid": paid, "left": left, "status": status}


def _row(r, paid_map, default_fee) -> dict:
    out = calc(r["fee"], r["discount"], r["class_fee"], default_fee, paid_map.get(r["id"], 0))
    out.update(id=r["id"], name=r["full_name"], username=r["username"], started=bool(r["started"]),
               class_id=r["class_id"], class_name=r["class_name"], own_fee=r["fee"])
    return out


def report(month: str) -> dict:
    """Oy bo'yicha hamma o'quvchilar holati va jami hisob."""
    default_fee = get_settings()["default_fee"]
    paid_map = _paid_by_user(month)
    rows = [_row(r, paid_map, default_fee) for r in db.all_students(cfg.ADMIN_IDS)]
    order = {"debt": 0, "part": 1, "paid": 2, "none": 3}
    rows.sort(key=lambda x: (order[x["status"]], x["name"].lower()))
    billed = [x for x in rows if x["status"] != "none"]
    return {
        "month": month, "title": month_name(month), "items": rows,
        "expected": sum(x["due"] for x in billed),
        "collected": sum(min(x["paid"], x["due"]) for x in billed),
        "debt": sum(x["left"] for x in billed),
        "extra": sum(max(x["paid"] - x["due"], 0) for x in billed),
        "counts": {k: sum(1 for x in rows if x["status"] == k) for k in order},
    }


def one(user_id: int, month: str) -> dict | None:
    default_fee = get_settings()["default_fee"]
    paid_map = _paid_by_user(month)
    for r in db.all_students():
        if r["id"] == user_id:
            return _row(r, paid_map, default_fee)
    return None


def history(user_id: int, months: int = 6, now=None) -> list[dict]:
    """O'quvchining oxirgi oylardagi holati (joriy oydan orqaga)."""
    cur = month_now(now)
    start = db.get_meta("pay_start") or cur
    return [{"month": m, "title": month_name(m), **{k: v for k, v in (one(user_id, m) or {}).items() if k in ("due", "paid", "left", "status")}}
            for m in (shift(cur, -i) for i in range(months)) if m >= start]


def status_text(x: dict, month: str) -> str:
    if x["status"] == "none":
        return f"{month_name(month)}: narx belgilanmagan."
    head = {"paid": "✅ To'langan", "part": "🟠 Qisman to'langan", "debt": "🔴 To'lanmagan"}[x["status"]]
    t = f"💰 {month_name(month)}\n{head}\nTo'lash kerak: {som(x['due'])}"
    if x["discount"]:
        t += f" (chegirma {x['discount']}%)"
    t += f"\nTo'langan: {som(x['paid'])}"
    if x["left"]:
        t += f"\nQoldi: {som(x['left'])}"
    return t


def summary_text(month: str, limit: int = 25) -> str:
    rep = report(month)
    out = [
        f"💰 To'lovlar · {rep['title']}",
        "",
        f"Kutilgan: {som(rep['expected'])}",
        f"Yig'ilgan: {som(rep['collected'])}",
        f"Qarz: {som(rep['debt'])}",
        f"✅ {rep['counts']['paid']} · 🟠 {rep['counts']['part']} · 🔴 {rep['counts']['debt']}"
        + (f" · ⚪ {rep['counts']['none']} (narxsiz)" if rep["counts"]["none"] else ""),
    ]
    debtors = [x for x in rep["items"] if x["status"] in ("debt", "part")]
    if debtors:
        out += ["", "Qarzdorlar:"]
        out += [f"• {x['name']} — {som(x['left'])}" for x in debtors[:limit]]
        if len(debtors) > limit:
            out.append(f"… va yana {len(debtors) - limit} ta")
    elif rep["expected"]:
        out += ["", "🎉 Hamma to'lagan!"]
    else:
        out += ["", "Narx belgilanmagan: Mini App → Yana → To'lovlar → Sozlamalar."]
    return "\n".join(out)


def reminder_text(x: dict, month: str) -> str:
    return (f"💰 To'lov eslatmasi — {month_name(month)}\n"
            f"To'lash kerak: {som(x['due'])}\nTo'langan: {som(x['paid'])}\nQoldi: {som(x['left'])}\n\n"
            "Savol bo'lsa, o'qituvchingizga murojaat qiling.")

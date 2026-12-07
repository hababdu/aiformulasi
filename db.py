import os
import sqlite3
import threading
from contextlib import closing

DB_PATH = os.getenv("DB_PATH", "homework.db")

# Baza o'zgarganini bildiradi: persist.py shu belgi bo'yicha kanalga nusxa saqlaydi.
_dirty = threading.Event()
# CSV hisobotlar (archive.py) uchun alohida belgi: ikkalasi ham har yozuvda yoqiladi.
_report_dirty = threading.Event()


def mark_dirty():
    _dirty.set()


def is_dirty() -> bool:
    return _dirty.is_set()


def clear_dirty():
    _dirty.clear()


def mark_report_dirty():
    _report_dirty.set()


def report_is_dirty() -> bool:
    return _report_dirty.is_set()


def clear_report_dirty():
    _report_dirty.clear()


def _commit(c):
    c.commit()
    _dirty.set()
    _report_dirty.set()


def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with closing(_conn()) as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL,
                username TEXT,
                started INTEGER NOT NULL DEFAULT 0,   -- botga /start bosganmi
                in_group INTEGER NOT NULL DEFAULT 0   -- o'quvchilar guruhi a'zosimi
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                deadline TEXT,
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL REFERENCES tasks(id),
                user_id INTEGER NOT NULL REFERENCES users(id),
                content_type TEXT NOT NULL,      -- text | photo | document
                text TEXT,
                file_id TEXT,
                status TEXT NOT NULL DEFAULT 'pending',  -- pending | graded | redo
                grade TEXT,
                comment TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE IF NOT EXISTS announcements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                sent INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        # Eski bazalar uchun ustunlarni qo'shish (yangisida ustun bor, xato e'tiborsiz qoldiriladi)
        for table, col, decl in (
            ("users", "started", "INTEGER NOT NULL DEFAULT 0"),
            ("users", "in_group", "INTEGER NOT NULL DEFAULT 0"),
            ("tasks", "deadline_at", "TEXT"),                       # UTC, tekshirish va eslatmalar uchun
            ("tasks", "late_mode", "TEXT NOT NULL DEFAULT 'mark'"),  # mark = «kechikdi» deb belgilash, block = yopish
            ("tasks", "late_penalty", "INTEGER NOT NULL DEFAULT 0"),  # kechikkan ishdan ayriladigan ball
            ("tasks", "remind1", "INTEGER NOT NULL DEFAULT 0"),      # 1 kun qolganda eslatma yuborilgan
            ("tasks", "remind2", "INTEGER NOT NULL DEFAULT 0"),      # 2 soat qolganda eslatma yuborilgan
            ("submissions", "late", "INTEGER NOT NULL DEFAULT 0"),
        ):
            try:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
            except sqlite3.OperationalError:
                pass
        _commit(c)


# ---------- users ----------
def upsert_user(user_id: int, full_name: str, username: str | None, started: bool = False):
    """Foydalanuvchini saqlaydi. started=True bo'lsa, botga /start bosgan deb belgilanadi."""
    with closing(_conn()) as c:
        c.execute(
            """INSERT INTO users (id, full_name, username, started) VALUES (?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET full_name=excluded.full_name,
                                             username=excluded.username,
                                             started=MAX(started, excluded.started)""",
            (user_id, full_name, username, int(started)),
        )
        _commit(c)


def set_in_group(user_id: int, full_name: str, username: str | None, in_group: bool) -> bool:
    """O'quvchining guruh a'zoligini yozadi (started holatiga tegmaydi).

    A'zolik holati o'zgargan bo'lsa True qaytaradi (yangi qo'shildi yoki chiqib ketdi).
    """
    with closing(_conn()) as c:
        row = c.execute("SELECT in_group FROM users WHERE id=?", (user_id,)).fetchone()
        changed = bool(in_group) if row is None else bool(row["in_group"]) != bool(in_group)
        c.execute(
            """INSERT INTO users (id, full_name, username, in_group) VALUES (?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET full_name=excluded.full_name,
                                             username=excluded.username,
                                             in_group=excluded.in_group""",
            (user_id, full_name, username, int(in_group)),
        )
        _commit(c)
        return changed


def add_announcement(text: str, sent: int) -> int:
    with closing(_conn()) as c:
        cur = c.execute("INSERT INTO announcements (text, sent) VALUES (?, ?)", (text, sent))
        _commit(c)
        return cur.lastrowid


def list_announcements(limit: int = 20) -> list:
    with closing(_conn()) as c:
        return c.execute("SELECT id, text, sent, created_at FROM announcements ORDER BY id DESC LIMIT ?", (limit,)).fetchall()


def broadcast_ids(group_only: bool) -> list[int]:
    """Xabar yuboriladigan o'quvchilar: botga /start bosganlar (va guruh a'zolari)."""
    sql = "SELECT id FROM users WHERE started=1"
    if group_only:
        sql += " AND in_group=1"
    with closing(_conn()) as c:
        return [r["id"] for r in c.execute(sql)]


def group_members():
    with closing(_conn()) as c:
        return c.execute(
            "SELECT full_name, username, started FROM users WHERE in_group=1 ORDER BY full_name"
        ).fetchall()


def is_empty() -> bool:
    """Bazada hali foydalanuvchi ham, vazifa ham yo'qmi (yoki fayl umuman yo'qmi)."""
    if not os.path.exists(DB_PATH):
        return True
    try:
        with closing(_conn()) as c:
            n = c.execute(
                "SELECT (SELECT COUNT(*) FROM users) + (SELECT COUNT(*) FROM tasks)"
            ).fetchone()[0]
        return n == 0
    except sqlite3.Error:
        return True


def export_all() -> dict[str, list[tuple]]:
    """CSV zahira uchun: o'quvchilar, vazifalar va topshiriqlar (ballar bilan)."""
    with closing(_conn()) as c:
        students = c.execute(
            "SELECT id, full_name, username, in_group, started FROM users ORDER BY full_name"
        ).fetchall()
        tasks = c.execute(
            "SELECT id, title, description, deadline, active, created_at FROM tasks ORDER BY id"
        ).fetchall()
        subs = c.execute(
            """SELECT s.id, t.title, u.full_name, u.username, s.content_type, s.text,
                      s.status, s.grade, s.comment, s.created_at
               FROM submissions s
               JOIN tasks t ON t.id = s.task_id
               JOIN users u ON u.id = s.user_id
               ORDER BY s.id"""
        ).fetchall()
    return {
        "students": [tuple(r) for r in students],
        "tasks": [tuple(r) for r in tasks],
        "submissions": [tuple(r) for r in subs],
    }


# ---------- tasks ----------
def add_task(title: str, description: str, deadline: str | None, deadline_at: str | None = None,
             late_mode: str = "mark", late_penalty: int = 0) -> int:
    with closing(_conn()) as c:
        cur = c.execute(
            """INSERT INTO tasks (title, description, deadline, deadline_at, late_mode, late_penalty)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (title, description, deadline, deadline_at, late_mode, late_penalty),
        )
        _commit(c)
        return cur.lastrowid


def update_task(task_id: int, title: str, description: str, deadline: str | None, deadline_at: str | None,
                late_mode: str, late_penalty: int, reset_reminders: bool) -> bool:
    """Vazifani tahrirlaydi. Muddat o'zgargan bo'lsa, eslatmalar qayta yoqiladi."""
    with closing(_conn()) as c:
        cur = c.execute(
            """UPDATE tasks SET title=?, description=?, deadline=?, deadline_at=?, late_mode=?, late_penalty=?,
               remind1 = CASE WHEN ? THEN 0 ELSE remind1 END, remind2 = CASE WHEN ? THEN 0 ELSE remind2 END
               WHERE id=?""",
            (title, description, deadline, deadline_at, late_mode, late_penalty,
             int(reset_reminders), int(reset_reminders), task_id),
        )
        _commit(c)
        return cur.rowcount > 0


def delete_task(task_id: int) -> str:
    """Vazifani o'chiradi. Topshiriqlari bo'lsa o'chirmaydi ('has_submissions'). Qaytaradi: ok | missing | has_submissions."""
    with closing(_conn()) as c:
        if not c.execute("SELECT 1 FROM tasks WHERE id=?", (task_id,)).fetchone():
            return "missing"
        if c.execute("SELECT 1 FROM submissions WHERE task_id=? LIMIT 1", (task_id,)).fetchone():
            return "has_submissions"
        c.execute("DELETE FROM tasks WHERE id=?", (task_id,))
        _commit(c)
        return "ok"


def set_reminder_flags(task_id: int, r1: bool, r2: bool) -> None:
    with closing(_conn()) as c:
        c.execute("UPDATE tasks SET remind1 = MAX(remind1, ?), remind2 = MAX(remind2, ?) WHERE id=?", (int(r1), int(r2), task_id))
        _commit(c)


def reminder_tasks() -> list:
    """Muddati bor, faol va eslatmasi hali to'liq yuborilmagan vazifalar."""
    with closing(_conn()) as c:
        return c.execute(
            """SELECT * FROM tasks WHERE active=1 AND deadline_at IS NOT NULL AND (remind1=0 OR remind2=0)"""
        ).fetchall()


def users_needing_task(task_id: int, candidate_ids: list[int]) -> list[int]:
    """Berilgan o'quvchilardan hali topshirmaganlari (yoki qayta topshirishi kerak bo'lganlari)."""
    with closing(_conn()) as c:
        done = {
            r["user_id"]
            for r in c.execute(
                """SELECT user_id, status FROM submissions
                   WHERE task_id=? AND id IN (SELECT MAX(id) FROM submissions WHERE task_id=? GROUP BY user_id)""",
                (task_id, task_id),
            )
            if r["status"] in ("pending", "graded")
        }
    return [u for u in candidate_ids if u not in done]


def get_task(task_id: int):
    with closing(_conn()) as c:
        return c.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()


def active_tasks():
    with closing(_conn()) as c:
        return c.execute(
            "SELECT * FROM tasks WHERE active=1 ORDER BY id DESC"
        ).fetchall()


def close_task(task_id: int) -> bool:
    with closing(_conn()) as c:
        cur = c.execute("UPDATE tasks SET active=0 WHERE id=?", (task_id,))
        _commit(c)
        return cur.rowcount > 0


# ---------- submissions ----------
def get_user_submission(task_id: int, user_id: int):
    with closing(_conn()) as c:
        return c.execute(
            """SELECT * FROM submissions WHERE task_id=? AND user_id=?
               ORDER BY id DESC LIMIT 1""",
            (task_id, user_id),
        ).fetchone()


def add_submission(task_id, user_id, content_type, text, file_id, late: bool = False) -> int:
    with closing(_conn()) as c:
        cur = c.execute(
            """INSERT INTO submissions (task_id, user_id, content_type, text, file_id, late)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (task_id, user_id, content_type, text, file_id, int(late)),
        )
        _commit(c)
        return cur.lastrowid


def get_submission(sub_id: int):
    with closing(_conn()) as c:
        return c.execute(
            """SELECT s.*, u.full_name, u.username, t.title AS task_title
               FROM submissions s
               JOIN users u ON u.id = s.user_id
               JOIN tasks t ON t.id = s.task_id
               WHERE s.id=?""",
            (sub_id,),
        ).fetchone()


def pending_submissions():
    with closing(_conn()) as c:
        return c.execute(
            """SELECT s.id FROM submissions s WHERE s.status='pending'
               ORDER BY s.id"""
        ).fetchall()


def pending_count_by_task():
    with closing(_conn()) as c:
        return {
            r["task_id"]: r["n"]
            for r in c.execute(
                """SELECT task_id, COUNT(*) AS n FROM submissions
                   WHERE status='pending' GROUP BY task_id"""
            )
        }


def review_submission(sub_id: int, status: str, grade: str | None, comment: str | None):
    with closing(_conn()) as c:
        c.execute(
            "UPDATE submissions SET status=?, grade=?, comment=? WHERE id=?",
            (status, grade, comment, sub_id),
        )
        _commit(c)


def user_results(user_id: int):
    with closing(_conn()) as c:
        return c.execute(
            """SELECT s.*, t.title AS task_title FROM submissions s
               JOIN tasks t ON t.id = s.task_id
               WHERE s.user_id=? ORDER BY s.id DESC LIMIT 20""",
            (user_id,),
        ).fetchall()


# ---------- statistika ----------
def _num(grade) -> float | None:
    try:
        return float(grade)
    except (TypeError, ValueError):
        return None


def stats_snapshot(exclude=()) -> dict:
    """Statistika uchun hamma narsa bir joyda.

    O'quvchi = botga yoki Mini App'ga kirgan yoki guruh a'zosi bo'lgan har kim (o'qituvchilar chiqarib tashlanadi).
    Har bir (vazifa, o'quvchi) juftligi uchun faqat OXIRGI topshiriq hisoblanadi.
    """
    exclude = set(exclude)
    with closing(_conn()) as c:
        students = [
            dict(r)
            for r in c.execute(
                "SELECT id, full_name, username FROM users ORDER BY full_name"
            )
            if r["id"] not in exclude
        ]
        tasks = [dict(r) for r in c.execute("SELECT id, title, active FROM tasks ORDER BY id DESC")]
        subs = [
            dict(r)
            for r in c.execute(
                """SELECT s.task_id, s.user_id, s.status, s.grade, s.late, t.late_penalty
                   FROM submissions s JOIN tasks t ON t.id = s.task_id
                   WHERE s.id IN (SELECT MAX(id) FROM submissions GROUP BY task_id, user_id)"""
            )
        ]
    ids = {s["id"] for s in students}
    subs = [s for s in subs if s["user_id"] in ids]
    for s in subs:
        s["num"] = _num(s["grade"]) if s["status"] == "graded" else None
        if s["num"] is not None and s["late"]:  # kechikkan ishdan jarima ayriladi (0 dan past bo'lmaydi)
            s["num"] = max(0.0, s["num"] - (s["late_penalty"] or 0))

    def avg(vals):
        vals = [v for v in vals if v is not None]
        return sum(vals) / len(vals) if vals else None

    for t in tasks:
        ts = [s for s in subs if s["task_id"] == t["id"]]
        t["submitted"] = len(ts)
        t["pending"] = sum(1 for s in ts if s["status"] == "pending")
        t["redo"] = sum(1 for s in ts if s["status"] == "redo")
        t["avg"] = avg(s["num"] for s in ts)
        done = {s["user_id"] for s in ts}
        t["missing"] = [st for st in students if st["id"] not in done]
    for st in students:
        mine = [s for s in subs if s["user_id"] == st["id"]]
        st["submitted"] = len(mine)
        st["avg"] = avg(s["num"] for s in mine)
        nums = [s["num"] for s in mine if s["num"] is not None]
        st["points"] = sum(nums)  # yig'ilgan ball: baholangan ishlar ballari yig'indisi
        st["graded"] = len(nums)
    return {
        "students": students,
        "tasks": tasks,
        "subs": subs,
        "avg": avg(s["num"] for s in subs),
    }


def user_latest_tasks(user_id: int) -> list:
    """O'quvchining har bir vazifadagi oxirgi topshirig'i (vazifa tartibida) va urinishlar soni."""
    with closing(_conn()) as c:
        return c.execute(
            """SELECT s.task_id, s.status, s.grade, s.late, s.created_at,
                      (SELECT COUNT(*) FROM submissions x WHERE x.task_id=s.task_id AND x.user_id=s.user_id) AS attempts
               FROM submissions s
               WHERE s.user_id=? AND s.id IN (SELECT MAX(id) FROM submissions WHERE user_id=? GROUP BY task_id)
               ORDER BY s.task_id""",
            (user_id, user_id),
        ).fetchall()


def weekly_points(since_utc: str, exclude=()) -> list[dict]:
    """Shu haftada topshirilgan va baholangan ishlar bo'yicha ballar (kechikish jarimasi bilan)."""
    with closing(_conn()) as c:
        rows = c.execute(
            """SELECT s.user_id, u.full_name, s.grade, s.late, t.late_penalty
               FROM submissions s JOIN tasks t ON t.id=s.task_id JOIN users u ON u.id=s.user_id
               WHERE s.status='graded' AND s.created_at >= ?
                 AND s.id IN (SELECT MAX(id) FROM submissions GROUP BY task_id, user_id)""",
            (since_utc,),
        ).fetchall()
    acc: dict[int, dict] = {}
    for r in rows:
        if r["user_id"] in exclude:
            continue
        n = _num(r["grade"])
        if n is None:
            continue
        if r["late"]:
            n = max(0.0, n - (r["late_penalty"] or 0))
        a = acc.setdefault(r["user_id"], {"id": r["user_id"], "full_name": r["full_name"], "points": 0.0, "graded": 0})
        a["points"] += n
        a["graded"] += 1
    return sorted(acc.values(), key=lambda a: (-a["points"], a["full_name"]))


def get_meta(key: str) -> str | None:
    with closing(_conn()) as c:
        r = c.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r["value"] if r else None


def set_meta(key: str, value: str) -> None:
    with closing(_conn()) as c:
        c.execute("INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
        _commit(c)


def student_summary(user_id: int) -> dict:
    """O'quvchining o'z natijalari: nechta vazifa topshirgan va o'rtacha bahosi."""
    snap = stats_snapshot()
    active = [t for t in snap["tasks"] if t["active"]]
    me = next((s for s in snap["students"] if s["id"] == user_id), None)
    done = {s["task_id"] for s in snap["subs"] if s["user_id"] == user_id}
    points = me["points"] if me else 0
    graded = me["graded"] if me else 0
    rank = None
    if graded:
        rank = 1 + sum(1 for st in snap["students"] if st["graded"] and st["points"] > points)
    return {
        "submitted": me["submitted"] if me else 0,
        "avg": me["avg"] if me else None,
        "points": points,
        "graded": graded,
        "rank": rank,
        "ranked_total": sum(1 for st in snap["students"] if st["graded"]),
        "total_tasks": len(snap["tasks"]),
        "active_missing": [t["title"] for t in active if t["id"] not in done],
    }


def checked_submissions(kind: str, limit: int, offset: int) -> tuple[list, int]:
    """Tekshirilgan ishlar. kind='graded' – baholanganlar; kind='redo' – hali qayta topshirilmagan,
    qaytarilgan ishlar. Yangilari birinchi. (qatorlar, jami soni) qaytaradi."""
    if kind == "redo":
        where = """s.status='redo' AND s.id = (SELECT MAX(id) FROM submissions
                   WHERE task_id=s.task_id AND user_id=s.user_id)"""
    else:
        where = "s.status='graded'"
    with closing(_conn()) as c:
        total = c.execute(f"SELECT COUNT(*) FROM submissions s WHERE {where}").fetchone()[0]
        rows = c.execute(
            f"""SELECT s.id, s.grade, s.comment, s.created_at, u.full_name, u.username, t.title AS task_title
                FROM submissions s
                JOIN users u ON u.id = s.user_id
                JOIN tasks t ON t.id = s.task_id
                WHERE {where} ORDER BY s.id DESC LIMIT ? OFFSET ?""",
            (limit, offset),
        ).fetchall()
    return rows, total


def task_submissions(task_id: int) -> list:
    """Vazifa bo'yicha o'quvchilarning oxirgi topshiriqlari (o'qituvchi ko'rinishi uchun)."""
    with closing(_conn()) as c:
        return c.execute(
            """SELECT s.id, s.status, s.grade, s.comment, s.content_type, s.created_at, s.late,
                      u.full_name, u.username
               FROM submissions s JOIN users u ON u.id = s.user_id
               WHERE s.task_id=? AND s.id IN (SELECT MAX(id) FROM submissions
                                              WHERE task_id=? GROUP BY user_id)
               ORDER BY s.id DESC""",
            (task_id, task_id),
        ).fetchall()


def user_task_submissions(task_id: int, user_id: int) -> list:
    """O'quvchining shu vazifadagi hamma topshiriqlari (yangisi birinchi)."""
    with closing(_conn()) as c:
        return c.execute(
            "SELECT * FROM submissions WHERE task_id=? AND user_id=? ORDER BY id DESC",
            (task_id, user_id),
        ).fetchall()

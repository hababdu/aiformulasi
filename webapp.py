"""Telegram Mini App: HTTP API va statik fayllar (bot bilan bir jarayonda, bir xil baza)."""
import asyncio
import hashlib
import hmac
import io
import json
import logging
import mimetypes
import os
import time
from urllib.parse import parse_qsl

from aiogram import Bot
from aiogram.types import BufferedInputFile
from aiohttp import web

import admin_setup
import archive
import badges
import config as cfg
import db
import deadline as dl
import persist
import service
import stats

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(HERE, "miniapp")
AUTH_MAX_AGE = 24 * 3600
MAX_FILE = 15 * 1024 * 1024
MAX_TEXT = 4000

# Baza tiklanib bo'lgach o'rnatiladi (bot.main): shu paytgacha API 503 qaytaradi.
ready = asyncio.Event()


def webapp_url() -> str | None:
    url = os.getenv("WEBAPP_URL") or (
        os.getenv("RENDER_EXTERNAL_URL", "").rstrip("/") + "/app" if os.getenv("RENDER_EXTERNAL_URL") else ""
    )
    return url or None


# ---------- Telegram initData tekshiruvi ----------
def verify_init_data(init_data: str, token: str, max_age: int = AUTH_MAX_AGE, now: float | None = None) -> dict | None:
    """Telegram WebApp initData imzosini tekshiradi. To'g'ri bo'lsa foydalanuvchi (dict) qaytaradi."""
    try:
        parsed = dict(parse_qsl(init_data, keep_blank_values=True))
        got = parsed.pop("hash", "")
        if not got or not token:
            return None
        check = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
        secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc, got):
            return None
        if (now or time.time()) - int(parsed.get("auth_date", "0")) > max_age:
            return None
        user = json.loads(parsed["user"])
        return user if isinstance(user, dict) and "id" in user else None
    except Exception:
        return None


def _err(status: int, msg: str) -> web.Response:
    return web.json_response({"error": msg}, status=status)


@web.middleware
async def auth_mw(request: web.Request, handler):
    if not request.path.startswith("/api/"):
        return await handler(request)
    if not ready.is_set():
        return _err(503, "Bot ishga tushmoqda, birozdan keyin urinib ko'ring")
    user = verify_init_data(request.headers.get("X-Init-Data", ""), request.app["bot"].token)
    if not user:
        return _err(401, "Ilovani Telegram ichida qayta oching")
    full = " ".join(x for x in (user.get("first_name"), user.get("last_name")) if x) or str(user["id"])
    await asyncio.to_thread(db.upsert_user, user["id"], full, user.get("username"))
    request["uid"], request["name"] = user["id"], full
    request["admin"] = cfg.is_admin(user["id"])
    return await handler(request)


def admin_only(fn):
    async def wrapper(request: web.Request):
        if not request["admin"]:
            return _err(403, "Faqat o'qituvchi uchun")
        return await fn(request)
    return wrapper


async def body(request: web.Request) -> dict:
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def pts(v) -> float | int:
    return int(v) if float(v).is_integer() else round(v, 1)


def sub_json(s, full: bool = False) -> dict:
    d = {
        "id": s["id"], "status": s["status"], "grade": s["grade"], "comment": s["comment"],
        "type": s["content_type"], "created_at": s["created_at"], "late": bool(s["late"]) if "late" in s.keys() else False,
    }
    if full:
        d.update(text=s["text"], has_file=bool(s["file_id"]))
    return d


# ---------- umumiy ----------
async def api_me(request):
    return web.json_response({
        "id": request["uid"], "name": request["name"], "admin": request["admin"],
        "channel": bool(cfg.channel_id), "group": bool(cfg.group_id),
        "quick": {"good": service.QUICK_GOOD, "redo": service.QUICK_REDO} if request["admin"] else None,
    })


async def api_tasks(request):
    uid, admin = request["uid"], request["admin"]
    if admin:
        snap = await asyncio.to_thread(db.stats_snapshot, cfg.ADMIN_IDS)
        n = len(snap["students"])
        items = [
            {"id": t["id"], "title": t["title"], "active": bool(t["active"]), "submitted": t["submitted"],
             "pending": t["pending"], "redo": t["redo"], "students": n, "avg": t["avg"]}
            for t in snap["tasks"]
        ]
        return web.json_response({"tasks": items})
    items = []
    for t in await asyncio.to_thread(db.active_tasks):
        mine = await asyncio.to_thread(db.get_user_submission, t["id"], uid)
        items.append({
            "id": t["id"], "title": t["title"], "deadline": t["deadline"],
            "overdue": dl.is_overdue(t["deadline_at"]), "late_mode": t["late_mode"],
            "mine": sub_json(mine) if mine else None,
        })
    return web.json_response({"tasks": items})


async def api_task(request):
    t = await asyncio.to_thread(db.get_task, int(request.match_info["id"]))
    if not t:
        return _err(404, "Vazifa topilmadi")
    out = {"id": t["id"], "title": t["title"], "description": t["description"],
           "deadline": t["deadline"], "active": bool(t["active"]),
           "overdue": dl.is_overdue(t["deadline_at"]), "late_mode": t["late_mode"], "late_penalty": t["late_penalty"],
           "deadline_parsed": bool(t["deadline_at"]), "deadline_input": dl.to_input(t["deadline_at"])}
    if not request["admin"]:
        prev0 = await asyncio.to_thread(db.get_user_submission, t["id"], request["uid"])
        ok0, _late0, why0 = service.can_submit(t, prev0)
        out["can_submit"], out["why"] = ok0, why0
    if request["admin"]:
        rows = await asyncio.to_thread(db.task_submissions, t["id"])
        out["submissions"] = [
            {**sub_json(r), "who": r["full_name"], "username": r["username"]} for r in rows
        ]
    else:
        rows = await asyncio.to_thread(db.user_task_submissions, t["id"], request["uid"])
        out["mine"] = [sub_json(r, True) for r in rows]
    return web.json_response(out)


async def api_submission(request):
    s = await asyncio.to_thread(db.get_submission, int(request.match_info["id"]))
    if not s or (not request["admin"] and s["user_id"] != request["uid"]):
        return _err(404, "Ish topilmadi")
    d = sub_json(s, True)
    d.update(who=s["full_name"], username=s["username"], task=s["task_title"], task_id=s["task_id"])
    return web.json_response(d)


async def api_file(request):
    s = await asyncio.to_thread(db.get_submission, int(request.match_info["id"]))
    if not s or not s["file_id"] or (not request["admin"] and s["user_id"] != request["uid"]):
        return _err(404, "Fayl topilmadi")
    bot: Bot = request.app["bot"]
    try:
        f = await bot.get_file(s["file_id"])
        buf = io.BytesIO()
        await bot.download_file(f.file_path, destination=buf)
    except Exception:
        logging.exception("Faylni olib bo'lmadi")
        return _err(502, "Faylni Telegramdan olib bo'lmadi (hajmi 20 MB dan katta bo'lishi mumkin)")
    mime = mimetypes.guess_type(f.file_path or "")[0] or "application/octet-stream"
    name = os.path.basename(f.file_path or "fayl")
    return web.Response(body=buf.getvalue(), content_type=mime,
                        headers={"Content-Disposition": f'inline; filename="{name}"', "Cache-Control": "private, max-age=3600"})


# ---------- o'quvchi ----------
async def _upload_for_file_id(bot: Bot, data: bytes, filename: str, mime: str) -> tuple[str, str]:
    """Faylni yopiq kanalga (bo'lmasa o'qituvchiga, ovozsiz) yuklab, Telegram file_id va turini oladi."""
    targets = [cfg.channel_id] if cfg.channel_id else list(cfg.ADMIN_IDS)
    last = None
    for chat in targets:
        try:
            f = BufferedInputFile(data, filename=filename)
            if mime.startswith("image/") and mime != "image/gif" and len(data) <= 10 * 1024 * 1024:
                m = await bot.send_photo(chat, f, caption="📎 Mini App orqali yuklangan rasm", disable_notification=True)
                return m.photo[-1].file_id, "photo"
            m = await bot.send_document(chat, f, caption="📎 Mini App orqali yuklangan fayl", disable_notification=True)
            return m.document.file_id, "document"
        except Exception as e:
            last = e
    raise RuntimeError(f"fayl yuklanmadi: {last}")


async def api_submit(request):
    if request["admin"]:
        return _err(403, "O'qituvchi vazifa topshira olmaydi")
    fields, file = {}, None
    if not request.content_type.startswith("multipart/"):  # faqat matn maydonlari (urlencoded)
        form = await request.post()
        fields = {k: str(v)[: MAX_TEXT + 1] for k, v in form.items()}
        reader = None
    else:
        reader = await request.multipart()
    while reader is not None:
        part = await reader.next()
        if part is None:
            break
        if part.name == "file" and part.filename:
            buf = bytearray()
            while True:
                chunk = await part.read_chunk(256 * 1024)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > MAX_FILE:
                    return _err(413, "Fayl 15 MB dan katta bo'lmasligi kerak")
            file = (bytes(buf), part.filename, part.headers.get("Content-Type", "application/octet-stream"))
        else:
            fields[part.name] = (await part.text())[: MAX_TEXT + 1]
    try:
        task_id = int(fields.get("task_id", ""))
    except ValueError:
        return _err(400, "Vazifa ko'rsatilmagan")
    text = (fields.get("text") or "").strip()
    if len(text) > MAX_TEXT:
        return _err(400, f"Matn {MAX_TEXT} belgidan oshmasligi kerak")
    if not text and not file:
        return _err(400, "Matn yozing yoki fayl biriktiring")
    uid = request["uid"]
    t = await asyncio.to_thread(db.get_task, task_id)
    prev = await asyncio.to_thread(db.get_user_submission, task_id, uid)
    ok, late, why = service.can_submit(t, prev)
    if not ok:
        return _err(409, why.rstrip("."))
    ctype, file_id = "text", None
    if file:
        try:
            file_id, ctype = await _upload_for_file_id(request.app["bot"], *file)
        except Exception:
            logging.exception("Fayl yuklash xatosi")
            return _err(503, "Faylni saqlab bo'lmadi. Matn bilan yuboring yoki keyinroq urinib ko'ring")
    sub_id = await asyncio.to_thread(db.add_submission, task_id, uid, ctype, text or None, file_id, late)
    archive.fire(archive.log_submission(request.app["bot"], sub_id))
    return web.json_response({"ok": True, "id": sub_id, "late": late})


def _latest_rows(user_id: int) -> list:
    seen, out = set(), []
    for r in db.user_results(user_id):  # yangisi birinchi
        if r["task_id"] not in seen:
            seen.add(r["task_id"])
            out.append(r)
    return out


async def api_profile(request):
    uid = request["uid"]
    sm = await asyncio.to_thread(db.student_summary, uid)
    rows = await asyncio.to_thread(_latest_rows, uid)
    return web.json_response({
        "name": request["name"], "points": pts(sm["points"]), "avg": sm["avg"], "graded": sm["graded"],
        "rank": sm["rank"], "ranked_total": sm["ranked_total"], "submitted": sm["submitted"],
        "total_tasks": sm["total_tasks"], "missing": sm["active_missing"],
        "items": [{"task_id": r["task_id"], "task": r["task_title"], **sub_json(r)} for r in rows],
        "badges": await asyncio.to_thread(badges.for_user, uid),
    })


async def api_ranking(request):
    snap = await asyncio.to_thread(db.stats_snapshot, cfg.ADMIN_IDS)
    me = request["uid"]
    if request.query.get("period") == "week":
        wk = await asyncio.to_thread(db.weekly_points, dl.week_start_utc(), cfg.ADMIN_IDS)
        top = [{"place": i, "id": s["id"], "name": s["full_name"], "points": pts(s["points"]), "avg": None,
                "graded": s["graded"], "me": s["id"] == me} for i, s in enumerate(wk[:20], 1)]
        mine = next(({"place": i, "points": pts(s["points"])} for i, s in enumerate(wk, 1) if s["id"] == me), None)
        return web.json_response({"top": top, "me": mine, "total": len(wk), "without": 0, "period": "week"})
    rk = stats.ranked(snap)
    top = [{"place": i, "id": s["id"], "name": s["full_name"], "points": pts(s["points"]),
            "avg": s["avg"], "graded": s["graded"], "me": s["id"] == me}
           for i, s in enumerate(rk[:20], 1)]
    mine = next(({"place": i, "points": pts(s["points"])} for i, s in enumerate(rk, 1) if s["id"] == me), None)
    return web.json_response({"top": top, "me": mine, "total": len(rk), "without": len(snap["students"]) - len(rk)})


# ---------- o'qituvchi ----------
@admin_only
async def api_create_task(request):
    d = await body(request)
    title, desc = (d.get("title") or "").strip(), (d.get("description") or "").strip()
    deadline = (d.get("deadline") or "").strip() or None
    if not title or not desc:
        return _err(400, "Nom va tavsifni kiriting")
    if len(title) > 200 or len(desc) > 3500:
        return _err(400, "Matn juda uzun")
    if deadline and dl.parse(deadline)[1] is None:
        return _err(400, "Muddat sanasi noto'g'ri. Format: 25.12.2026 18:00")
    task_id, sent = await service.create_task(
        request.app["bot"], title, desc, deadline, d.get("late_mode", "mark"), d.get("late_penalty", 0)
    )
    return web.json_response({"ok": True, "id": task_id, "sent": sent})


@admin_only
async def api_update_task(request):
    d = await body(request)
    title, desc = (d.get("title") or "").strip(), (d.get("description") or "").strip()
    deadline = (d.get("deadline") or "").strip() or None
    if not title or not desc:
        return _err(400, "Nom va tavsifni kiriting")
    if len(title) > 200 or len(desc) > 3500:
        return _err(400, "Matn juda uzun")
    if deadline and dl.parse(deadline)[1] is None:
        return _err(400, "Muddat sanasi noto'g'ri. Format: 25.12.2026 18:00")
    status, notified = await service.update_task(
        request.app["bot"], int(request.match_info["id"]), title, desc, deadline,
        d.get("late_mode", "mark"), d.get("late_penalty", 0), bool(d.get("notify", True)),
    )
    return web.json_response({"ok": True, "notified": notified}) if status == "ok" else _err(404, "Vazifa topilmadi")


@admin_only
async def api_delete_task(request):
    r = await asyncio.to_thread(db.delete_task, int(request.match_info["id"]))
    if r == "missing":
        return _err(404, "Vazifa topilmadi")
    if r == "has_submissions":
        return _err(409, "Bu vazifada topshirilgan ishlar bor, o'chirib bo'lmaydi. Uni yoping.")
    return web.json_response({"ok": True})


@admin_only
async def api_change_review(request):
    d = await body(request)
    try:
        sub_id = int(d.get("sub_id"))
    except (TypeError, ValueError):
        return _err(400, "Ish ko'rsatilmagan")
    status, delivered = await service.change_review(request.app["bot"], sub_id, str(d.get("grade", "")), d.get("comment"))
    msgs = {"missing": "Ish topilmadi", "pending": "Bu ish hali tekshirilmagan", "not_latest": "O'quvchi bu vazifani qayta topshirgan: faqat oxirgi ishni o'zgartirish mumkin",
            "bad_grade": "Baho 1 dan 10 gacha bo'lishi kerak", "need_comment": "Qaytarilgan ishga izoh yozing", "same": "Hech narsa o'zgarmadi"}
    if status != "ok":
        return _err(404 if status == "missing" else 400 if status in ("bad_grade", "need_comment", "same") else 409, msgs[status])
    return web.json_response({"ok": True, "delivered": delivered})


@admin_only
async def api_close_task(request):
    ok = await asyncio.to_thread(db.close_task, int(request.match_info["id"]))
    return web.json_response({"ok": ok}) if ok else _err(404, "Vazifa topilmadi")


async def _pending_payload() -> dict:
    rows = await asyncio.to_thread(db.pending_submissions)
    if not rows:
        return {"left": 0, "item": None}
    s = await asyncio.to_thread(db.get_submission, rows[0]["id"])
    d = sub_json(s, True)
    d.update(who=s["full_name"], username=s["username"], task=s["task_title"], task_id=s["task_id"])
    return {"left": len(rows) - 1, "item": d}


@admin_only
async def api_pending(request):
    return web.json_response(await _pending_payload())


@admin_only
async def api_review(request):
    d = await body(request)
    try:
        sub_id = int(d.get("sub_id"))
    except (TypeError, ValueError):
        return _err(400, "Ish ko'rsatilmagan")
    status, delivered = await service.apply_review(
        request.app["bot"], sub_id, str(d.get("grade", "")), d.get("comment")
    )
    msgs = {"already": "Bu ish allaqachon tekshirilgan", "need_comment": "Qaytarilgan ishga izoh yozing",
            "bad_grade": "Baho 1 dan 10 gacha bo'lishi kerak"}
    if status != "ok":
        return _err(409 if status == "already" else 400, msgs[status])
    return web.json_response({"ok": True, "delivered": delivered, **(await _pending_payload())})


@admin_only
async def api_checked(request):
    kind = "redo" if request.query.get("kind") == "redo" else "graded"
    page = max(int(request.query.get("page", "0") or 0), 0)
    per = 10
    rows, total = await asyncio.to_thread(db.checked_submissions, kind, per, page * per)
    return web.json_response({
        "kind": kind, "total": total, "page": page, "pages": max((total + per - 1) // per, 1),
        "items": [{"id": r["id"], "grade": r["grade"], "comment": r["comment"], "who": r["full_name"],
                   "username": r["username"], "task": r["task_title"], "created_at": r["created_at"]} for r in rows],
    })


@admin_only
async def api_stats(request):
    snap = await asyncio.to_thread(db.stats_snapshot, cfg.ADMIN_IDS)
    students, tasks, subs = snap["students"], snap["tasks"], snap["subs"]
    active_ids = {t["id"] for t in tasks if t["active"]}
    done = sum(1 for s in subs if s["task_id"] in active_ids)
    return web.json_response({
        "students": len(students), "tasks_active": len(active_ids), "tasks_total": len(tasks),
        "done": done, "possible": len(students) * len(active_ids),
        "graded": sum(1 for s in subs if s["status"] == "graded"),
        "pending": sum(1 for s in subs if s["status"] == "pending"),
        "redo": sum(1 for s in subs if s["status"] == "redo"), "avg": snap["avg"],
        "tasks": [{"id": t["id"], "title": t["title"], "active": bool(t["active"]), "submitted": t["submitted"],
                   "pending": t["pending"], "redo": t["redo"], "avg": t["avg"],
                   "missing": [s["full_name"] + (f" (@{s['username']})" if s["username"] else "") for s in t["missing"]]}
                  for t in tasks],
        "top": [{"place": i, "name": s["full_name"], "points": pts(s["points"]), "avg": s["avg"], "graded": s["graded"]}
                for i, s in enumerate(stats.ranked(snap), 1)],
    })


@admin_only
async def api_students(request):
    rows = await asyncio.to_thread(db.group_members)
    total = None
    if cfg.group_id:
        try:
            total = await request.app["bot"].get_chat_member_count(cfg.group_id)
        except Exception:
            pass
    return web.json_response({
        "group": bool(cfg.group_id), "total": total,
        "items": [{"name": r["full_name"], "username": r["username"], "started": bool(r["started"])} for r in rows],
    })


@admin_only
async def api_announce(request):
    d = await body(request)
    text = (d.get("text") or "").strip()
    if not text:
        return _err(400, "E'lon matnini yozing")
    if len(text) > 3500:
        return _err(400, "Matn juda uzun (3500 belgigacha)")
    _, sent = await service.send_announcement(request.app["bot"], text)
    return web.json_response({"ok": True, "sent": sent})


@admin_only
async def api_announcements(request):
    rows = await asyncio.to_thread(db.list_announcements, 20)
    return web.json_response({"items": [dict(r) for r in rows]})


@admin_only
async def api_journal(request):
    """Excel jurnalni o'qituvchining Telegram chatiga yuboradi (WebView'da fayl yuklash ishonchsiz)."""
    import admin_setup
    await admin_setup.send_journal(request.app["bot"], request["uid"])
    return web.json_response({"ok": True})


@admin_only
async def api_backup(request):
    bot: Bot = request.app["bot"]
    if cfg.channel_id:
        await persist.push(bot)
        await archive.send_report(bot, cfg.channel_id, "Mini App orqali so'raldi")
    await archive.send_report(bot, request["uid"])
    return web.json_response({"ok": True, "channel": bool(cfg.channel_id)})


async def _chat_title(bot: Bot, cid: int) -> dict:
    if not cid:
        return {"id": 0, "title": None}
    try:
        return {"id": cid, "title": (await bot.get_chat(cid)).title}
    except Exception:
        return {"id": cid, "title": None, "unreachable": True}


@admin_only
async def api_settings(request):
    bot = request.app["bot"]
    return web.json_response({"channel": await _chat_title(bot, cfg.channel_id),
                              "group": await _chat_title(bot, cfg.group_id)})


def _connect(kind: str):
    @admin_only
    async def handler(request):
        d = await body(request)
        try:
            chat_id = int(str(d.get("chat_id", "")).strip())
        except ValueError:
            return _err(400, "ID raqam bo'lishi kerak, masalan -1001234567890")
        fn = admin_setup.connect_channel if kind == "channel" else admin_setup.connect_group
        ok, msg = await fn(request.app["bot"], chat_id)
        return web.json_response({"ok": ok, "message": msg}) if ok else _err(400, msg)
    return handler


# ---------- statik fayllar ----------
NOCACHE = {"Cache-Control": "no-cache"}
STATIC = {"app.js": "application/javascript", "style.css": "text/css"}


async def page(request):
    return web.FileResponse(os.path.join(STATIC_DIR, "index.html"), headers=NOCACHE)


async def asset(request):
    name = request.match_info["name"]
    if name not in STATIC:
        raise web.HTTPNotFound()
    return web.FileResponse(os.path.join(STATIC_DIR, name), headers={**NOCACHE, "Content-Type": STATIC[name] + "; charset=utf-8"})


def setup(app: web.Application, bot: Bot) -> None:
    app["bot"] = bot
    app.middlewares.append(auth_mw)
    r = app.router
    r.add_get("/app", page)
    r.add_get("/app/", page)
    r.add_get("/app/{name}", asset)
    r.add_get("/api/me", api_me)
    r.add_get("/api/tasks", api_tasks)
    r.add_post("/api/tasks", api_create_task)
    r.add_get("/api/tasks/{id:\\d+}", api_task)
    r.add_post("/api/tasks/{id:\\d+}/close", api_close_task)
    r.add_post("/api/tasks/{id:\\d+}/update", api_update_task)
    r.add_post("/api/tasks/{id:\\d+}/delete", api_delete_task)
    r.add_post("/api/review/change", api_change_review)
    r.add_post("/api/announce", api_announce)
    r.add_get("/api/announcements", api_announcements)
    r.add_post("/api/journal", api_journal)
    r.add_get("/api/submissions/{id:\\d+}", api_submission)
    r.add_get("/api/file/{id:\\d+}", api_file)
    r.add_post("/api/submit", api_submit)
    r.add_get("/api/profile", api_profile)
    r.add_get("/api/ranking", api_ranking)
    r.add_get("/api/pending", api_pending)
    r.add_post("/api/review", api_review)
    r.add_get("/api/checked", api_checked)
    r.add_get("/api/stats", api_stats)
    r.add_get("/api/students", api_students)
    r.add_post("/api/backup", api_backup)
    r.add_get("/api/settings", api_settings)
    r.add_post("/api/settings/channel", _connect("channel"))
    r.add_post("/api/settings/group", _connect("group"))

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
import pay
import pay_xlsx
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
        fl = db.get_files("sub", s["id"])
        d.update(text=s["text"], has_file=bool(fl), files=[{"i": i, "type": f["kind"], "name": f["name"]} for i, f in enumerate(fl)])
    return d


# ---------- umumiy ----------
async def api_me(request):
    return web.json_response({
        "id": request["uid"], "name": request["name"], "admin": request["admin"],
        "channel": bool(cfg.channel_id), "group": bool(cfg.group_id),
        "owner": cfg.is_owner(request["uid"]),
        "feedback_new": await asyncio.to_thread(db.inbox_new_count, cfg.is_owner(request["uid"])) if request["admin"] else 0,
        "quick": {"good": service.QUICK_GOOD, "redo": service.QUICK_REDO} if request["admin"] else None,
    })


async def api_tasks(request):
    uid, admin = request["uid"], request["admin"]
    if admin:
        snap = await asyncio.to_thread(db.stats_snapshot, cfg.ADMIN_IDS)
        classes = {k["id"]: k["name"] for k in await asyncio.to_thread(db.list_classes)}
        items = [
            {"id": t["id"], "title": t["title"], "active": bool(t["active"]), "submitted": t["submitted"],
             "pending": t["pending"], "redo": t["redo"], "students": t["audience"], "avg": t["avg"],
             "class_id": t["class_id"], "class_name": classes.get(t["class_id"])}
            for t in snap["tasks"]
        ]
        return web.json_response({"tasks": items})
    items = []
    for t in await asyncio.to_thread(db.active_tasks, await asyncio.to_thread(db.user_class, uid)):
        mine = await asyncio.to_thread(db.get_user_submission, t["id"], uid)
        items.append({
            "id": t["id"], "title": t["title"], "deadline": t["deadline"],
            "overdue": dl.is_overdue(t["deadline_at"]), "late_mode": t["late_mode"],
            "mine": sub_json(mine) if mine else None,
        })
    return web.json_response({"tasks": items})


async def api_task(request):
    t = await asyncio.to_thread(db.get_task, int(request.match_info["id"]))
    if not t or (not request["admin"] and not db.for_user(t, await asyncio.to_thread(db.user_class, request["uid"]))):
        return _err(404, "Vazifa topilmadi")
    out = {"id": t["id"], "title": t["title"], "description": t["description"], "class_id": t["class_id"],
           "class_name": (db.get_class(t["class_id"]) or {"name": None})["name"] if t["class_id"] else None,
           "deadline": t["deadline"], "active": bool(t["active"]),
           "overdue": dl.is_overdue(t["deadline_at"]), "late_mode": t["late_mode"], "late_penalty": t["late_penalty"],
           "deadline_parsed": bool(t["deadline_at"]), "deadline_input": dl.to_input(t["deadline_at"]),
           "files": [{"id": f["id"], "type": f["kind"], "name": f["name"]} for f in await asyncio.to_thread(db.get_files, "task", t["id"])]}
    if not request["admin"]:
        prev0 = await asyncio.to_thread(db.get_user_submission, t["id"], request["uid"])
        ok0, _late0, why0 = service.can_submit(t, prev0, await asyncio.to_thread(db.user_class, request["uid"]))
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
    if not s or (not request["admin"] and s["user_id"] != request["uid"]):
        return _err(404, "Fayl topilmadi")
    fl = await asyncio.to_thread(db.get_files, "sub", s["id"])
    try:
        row = fl[int(request.query.get("i", 0))]
    except (ValueError, IndexError):
        return _err(404, "Fayl topilmadi")
    return await _serve_file(request, row["file_id"])


async def api_task_file(request):
    row = await asyncio.to_thread(db.get_file_row, int(request.match_info["id"]))
    if not row or row["owner"] != "task":
        return _err(404, "Fayl topilmadi")
    return await _serve_file(request, row["file_id"])


async def _serve_file(request, file_id: str):
    bot: Bot = request.app["bot"]
    try:
        f = await bot.get_file(file_id)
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
    targets = [cfg.channel_id] if cfg.channel_id else list(cfg.OWNER_IDS)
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


MAX_FILES = 5


async def _read_form(request):
    """multipart/urlencoded so'rovni o'qiydi. Qaytaradi: (maydonlar, [(bayt, nom, mime)]) yoki (None, javob)."""
    fields, files = {}, []
    if not request.content_type.startswith("multipart/"):
        form = await request.post()
        return {k: str(v)[: MAX_TEXT + 1] for k, v in form.items()}, files
    reader = await request.multipart()
    while True:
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
                    return None, _err(413, "Har bir fayl 15 MB dan katta bo'lmasligi kerak")
            if len(files) >= MAX_FILES:
                return None, _err(400, f"Ko'pi bilan {MAX_FILES} ta fayl biriktirish mumkin")
            files.append((bytes(buf), part.filename, part.headers.get("Content-Type", "application/octet-stream")))
        else:
            fields[part.name] = (await part.text())[: MAX_TEXT + 1]
    return fields, files


async def _upload_all(bot, files):
    """Fayllarni Telegram'ga yuklab, [(file_id, kind, nom)] qaytaradi."""
    out = []
    for data, name, mime in files:
        fid, kind = await _upload_for_file_id(bot, data, name, mime)
        out.append((fid, kind, name))
    return out


async def api_submit(request):
    if request["admin"]:
        return _err(403, "O'qituvchi vazifa topshira olmaydi")
    fields, files = await _read_form(request)
    if fields is None:
        return files
    file = files[0] if files else None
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
    ok, late, why = service.can_submit(t, prev, await asyncio.to_thread(db.user_class, uid))
    if not ok:
        return _err(409, why.rstrip("."))
    ctype, file_id, up = "text", None, []
    if files:
        try:
            up = await _upload_all(request.app["bot"], files)
            file_id, ctype = up[0][0], up[0][1]
        except Exception:
            logging.exception("Fayl yuklash xatosi")
            return _err(503, "Faylni saqlab bo'lmadi. Matn bilan yuboring yoki keyinroq urinib ko'ring")
    sub_id = await asyncio.to_thread(db.add_submission, task_id, uid, ctype, text or None, file_id, late, up or None)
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
    files = []
    if request.content_type.startswith("multipart/"):
        fields, files = await _read_form(request)
        if fields is None:
            return files
        try:
            d = json.loads(fields.get("data") or "{}")
        except ValueError:
            return _err(400, "So'rov noto'g'ri")
    else:
        d = await body(request)
    title, desc = (d.get("title") or "").strip(), (d.get("description") or "").strip()
    deadline = (d.get("deadline") or "").strip() or None
    if not title or not desc:
        return _err(400, "Nom va tavsifni kiriting")
    if len(title) > 200 or len(desc) > 3500:
        return _err(400, "Matn juda uzun")
    if deadline and dl.parse(deadline)[1] is None:
        return _err(400, "Muddat sanasi noto'g'ri. Format: 25.12.2026 18:00")
    try:
        up = await _upload_all(request.app["bot"], files) if files else None
    except Exception:
        logging.exception("Vazifa faylini yuklash xatosi")
        return _err(503, "Faylni saqlab bo'lmadi. Keyinroq urinib ko'ring")
    task_id, sent = await service.create_task(
        request.app["bot"], title, desc, deadline, d.get("late_mode", "mark"), d.get("late_penalty", 0), up,
        _class_id(d),
    )
    return web.json_response({"ok": True, "id": task_id, "sent": sent})


@admin_only
async def api_task_files_add(request):
    tid = int(request.match_info["id"])
    if not await asyncio.to_thread(db.get_task, tid):
        return _err(404, "Vazifa topilmadi")
    _, files = await _read_form(request)
    if _ is None:
        return files
    if not files:
        return _err(400, "Fayl tanlanmagan")
    have = len(await asyncio.to_thread(db.get_files, "task", tid))
    if have + len(files) > MAX_FILES:
        return _err(400, f"Vazifaga ko'pi bilan {MAX_FILES} ta fayl biriktirish mumkin")
    try:
        up = await _upload_all(request.app["bot"], files)
    except Exception:
        return _err(503, "Faylni saqlab bo'lmadi")
    await asyncio.to_thread(db.add_files, "task", tid, up)
    return web.json_response({"ok": True})


@admin_only
async def api_task_file_delete(request):
    row = await asyncio.to_thread(db.get_file_row, int(request.match_info["fid"]))
    if not row or row["owner"] != "task" or row["owner_id"] != int(request.match_info["id"]):
        return _err(404, "Fayl topilmadi")
    await asyncio.to_thread(db.delete_file, row["id"])
    return web.json_response({"ok": True})


def _class_id(d: dict):
    try:
        return int(d.get("class_id")) or None
    except (TypeError, ValueError):
        return None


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
        d.get("late_mode", "mark"), d.get("late_penalty", 0), bool(d.get("notify", True)), _class_id(d),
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
    rows = await asyncio.to_thread(db.all_students, cfg.ADMIN_IDS)
    total = None
    if cfg.group_id:
        try:
            total = await request.app["bot"].get_chat_member_count(cfg.group_id)
        except Exception:
            pass
    return web.json_response({
        "group": bool(cfg.group_id), "total": total,
        "items": [{"id": r["id"], "name": r["full_name"], "username": r["username"], "started": bool(r["started"]),
                   "in_group": bool(r["in_group"]), "class_id": r["class_id"], "class_name": r["class_name"]} for r in rows],
        "classes": await asyncio.to_thread(db.list_classes),
    })


@admin_only
async def api_classes_list(request):
    return web.json_response({"items": await asyncio.to_thread(db.list_classes)})


@admin_only
async def api_class_save(request):
    d = await body(request)
    name = (d.get("name") or "").strip()
    if not name or len(name) > 40:
        return _err(400, "Sinf nomini kiriting (40 belgigacha)")
    fee = _int(d.get("fee") or 0) if "fee" in d else None
    if "fee" in d and fee is None:
        return _err(400, "Oylik narxni to'g'ri kiriting")
    cid = request.match_info.get("id")
    if cid:
        r = await asyncio.to_thread(db.rename_class, int(cid), name)
        if r == "missing":
            return _err(404, "Sinf topilmadi")
        if r == "exists":
            return _err(409, "Bunday nomli sinf bor")
        if fee is not None:
            await asyncio.to_thread(pay.set_class_fee, int(cid), fee)
        return web.json_response({"ok": True})
    new = await asyncio.to_thread(db.add_class, name)
    if not new:
        return _err(409, "Bunday nomli sinf bor")
    if fee:
        await asyncio.to_thread(pay.set_class_fee, new, fee)
    return web.json_response({"ok": True, "id": new})


@admin_only
async def api_class_delete(request):
    r = await asyncio.to_thread(db.delete_class, int(request.match_info["id"]))
    if r == "missing":
        return _err(404, "Sinf topilmadi")
    if r == "has_tasks":
        return _err(409, "Bu sinfga vazifalar berilgan, o'chirib bo'lmaydi")
    return web.json_response({"ok": True})


@admin_only
async def api_student_class(request):
    d = await body(request)
    uid = int(request.match_info["id"])
    if cfg.is_admin(uid):
        return _err(400, "O'qituvchini sinfga qo'shib bo'lmaydi")
    ok = await asyncio.to_thread(db.set_user_class, uid, _class_id(d))
    return web.json_response({"ok": True}) if ok else _err(404, "O'quvchi yoki sinf topilmadi")


async def api_teachers(request):
    if not cfg.is_owner(request["uid"]):
        return _err(403, "Faqat bot egasi uchun")
    rows = await asyncio.to_thread(db.list_teachers)
    return web.json_response({"owners": sorted(cfg.OWNER_IDS), "items": rows})


async def api_teacher_add(request):
    if not cfg.is_owner(request["uid"]):
        return _err(403, "Faqat bot egasi uchun")
    st, name = await service.add_teacher(request.app["bot"], str((await body(request)).get("who") or ""))
    msgs = {"notfound": "Bunday foydalanuvchi topilmadi. U avval botga /start bosishi kerak.", "owner": "Bu foydalanuvchi allaqachon ega"}
    return web.json_response({"ok": True, "name": name}) if st == "ok" else _err(400, msgs[st])


async def api_teacher_remove(request):
    if not cfg.is_owner(request["uid"]):
        return _err(403, "Faqat bot egasi uchun")
    ok = await service.remove_teacher(request.app["bot"], int(request.match_info["id"]))
    return web.json_response({"ok": True}) if ok else _err(404, "O'qituvchi topilmadi")


def fb_json(f, full: bool = True) -> dict:
    return {"id": f["id"], "kind": f["kind"], "role": f["role"], "status": f["status"], "text": f["text"],
            "reply": f["reply"], "created_at": f["created_at"], "has_file": bool(f["file_id"]),
            "who": f["full_name"] or str(f["user_id"]), "username": f["username"]}


async def api_feedback_send(request):
    d = await body(request)
    st, fid = await service.send_feedback(request.app["bot"], request["uid"], d.get("kind", ""), d.get("text", ""))
    msgs = {"empty": "Matn yozing", "too_long": "Matn juda uzun (3000 belgigacha)",
            "limit": "Bir soatda ko'pi bilan 5 ta murojaat yuborish mumkin", "bad_kind": "Murojaat turini tanlang"}
    if st != "ok":
        return _err(429 if st == "limit" else 400, msgs[st])
    return web.json_response({"ok": True, "id": fid})


async def api_feedback_mine(request):
    rows = await asyncio.to_thread(db.user_feedback, request["uid"], 30)
    return web.json_response({"items": [fb_json(r) for r in rows]})


@admin_only
async def api_inbox(request):
    status = request.query.get("status") or None
    rows = await asyncio.to_thread(db.inbox, cfg.is_owner(request["uid"]), status, 50)
    return web.json_response({"items": [fb_json(r) for r in rows], "new": await asyncio.to_thread(db.inbox_new_count, cfg.is_owner(request["uid"]))})


async def _inbox_item(request):
    f = await asyncio.to_thread(db.get_feedback, int(request.match_info["id"]))
    if not f or not (cfg.is_owner(request["uid"]) or f["role"] == "student"):
        return None
    return f


@admin_only
async def api_inbox_item(request):
    f = await _inbox_item(request)
    if not f:
        return _err(404, "Murojaat topilmadi")
    if f["status"] == "new":
        await asyncio.to_thread(db.set_feedback, f["id"], "seen")
        f = await asyncio.to_thread(db.get_feedback, f["id"])
    return web.json_response(fb_json(f))


@admin_only
async def api_inbox_reply(request):
    f = await _inbox_item(request)
    if not f:
        return _err(404, "Murojaat topilmadi")
    d = await body(request)
    reply, done = (d.get("text") or "").strip(), bool(d.get("done", True))
    if len(reply) > 3000:
        return _err(400, "Javob juda uzun")
    st = await service.answer_feedback(request.app["bot"], f["id"], reply, done)
    if st == "empty":
        return _err(400, "Javob matnini yozing")
    return web.json_response({"ok": True})


async def api_feedback_file(request):
    f = await asyncio.to_thread(db.get_feedback, int(request.match_info["id"]))
    if not f or not f["file_id"] or not (f["user_id"] == request["uid"] or (request["admin"] and (cfg.is_owner(request["uid"]) or f["role"] == "student"))):
        return _err(404, "Fayl topilmadi")
    return await _serve_file(request, f["file_id"])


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


# ---------- To'lovlar ----------
def _int(v, lo=0, hi=pay.MAX_AMOUNT):
    """Butun son (matn ham bo'ladi, bo'shliqlar olib tashlanadi). Noto'g'ri bo'lsa None."""
    try:
        n = int(str(v).replace(" ", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return n if lo <= n <= hi else None


def _month(request) -> str:
    m = request.query.get("month") or ""
    return m if pay.valid_month(m) else pay.month_now()


@admin_only
async def api_pay(request):
    month = _month(request)
    rep = await asyncio.to_thread(pay.report, month)
    rep["prev"], rep["next"], rep["current"] = pay.shift(month, -1), pay.shift(month, 1), pay.month_now()
    rep["settings"] = await asyncio.to_thread(pay.get_settings)
    return web.json_response(rep)


@admin_only
async def api_pay_user(request):
    uid, month = int(request.match_info["id"]), _month(request)
    x = await asyncio.to_thread(pay.one, uid, month)
    if not x:
        return _err(404, "O'quvchi topilmadi")
    x["payments"] = await asyncio.to_thread(pay.payments_of, uid, month)
    x["month"], x["title"] = month, pay.month_name(month)
    x["history"] = await asyncio.to_thread(pay.history, uid)
    k = await asyncio.to_thread(db.get_class, x["class_id"])
    x["class_fee"] = k["fee"] if k else 0
    x["default_fee"] = (await asyncio.to_thread(pay.get_settings))["default_fee"]
    return web.json_response(x)


@admin_only
async def api_pay_add(request):
    uid, d = int(request.match_info["id"]), await body(request)
    month = d.get("month") if pay.valid_month(d.get("month")) else pay.month_now()
    amount = _int(d.get("amount"), 1)
    if amount is None:
        return _err(400, "Summani to'g'ri kiriting")
    if not await asyncio.to_thread(db.find_user, str(uid)):
        return _err(404, "O'quvchi topilmadi")
    note = (d.get("note") or "").strip()[:200]
    pid = await asyncio.to_thread(pay.add_payment, uid, month, amount, note, request["uid"])
    x = await asyncio.to_thread(pay.one, uid, month)
    if d.get("notify") and x:  # o'quvchiga kvitansiya xabari
        try:
            await request.app["bot"].send_message(uid, f"✅ To'lovingiz qabul qilindi: {pay.som(amount)}\n\n" + pay.status_text(x, month))
        except Exception:
            pass
    return web.json_response({"ok": True, "id": pid})


@admin_only
async def api_pay_delete(request):
    ok = await asyncio.to_thread(pay.delete_payment, int(request.match_info["id"]))
    return web.json_response({"ok": True}) if ok else _err(404, "To'lov topilmadi")


@admin_only
async def api_pay_fee(request):
    uid, d = int(request.match_info["id"]), await body(request)
    raw = d.get("fee")
    fee = None if raw in (None, "") else _int(raw)
    discount = _int(d.get("discount") or 0, 0, 100)
    if (raw not in (None, "") and fee is None) or discount is None:
        return _err(400, "Narx yoki chegirma noto'g'ri (chegirma 0–100%)")
    if not await asyncio.to_thread(pay.set_user_fee, uid, fee, discount):
        return _err(404, "O'quvchi topilmadi")
    return web.json_response({"ok": True})


@admin_only
async def api_pay_settings(request):
    d = await body(request)
    fee, day = _int(d.get("default_fee") or 0), _int(d.get("remind_day") or 0, 0, 28)
    if fee is None or day is None:
        return _err(400, "Narx yoki eslatma kuni noto'g'ri (kun 0–28, 0 = o'chiq)")
    await asyncio.to_thread(pay.save_settings, fee, day)
    return web.json_response({"ok": True})


@admin_only
async def api_pay_remind(request):
    uid, month = int(request.match_info["id"]), _month(request)
    x = await asyncio.to_thread(pay.one, uid, month)
    if not x or x["left"] <= 0:
        return _err(400, "Bu o'quvchida qarz yo'q")
    try:
        await request.app["bot"].send_message(uid, pay.reminder_text(x, month))
    except Exception:
        return _err(409, "Xabar yuborib bo'lmadi: o'quvchi botni ishga tushirmagan")
    return web.json_response({"ok": True})


@admin_only
async def api_pay_excel(request):
    month = _month(request)
    data = await asyncio.to_thread(pay_xlsx.build, month)
    await request.app["bot"].send_document(
        request["uid"], BufferedInputFile(data, filename=f"tolovlar_{month}.xlsx"), caption=f"💰 To'lovlar — {pay.month_name(month)}")
    return web.json_response({"ok": True})


async def api_mypay(request):
    """O'quvchi o'z to'lov holatini ko'radi (faqat o'ziniki)."""
    uid, month = request["uid"], pay.month_now()
    x = await asyncio.to_thread(pay.one, uid, month)
    if not x:
        return _err(404, "Topilmadi")
    hist = await asyncio.to_thread(pay.history, uid)
    return web.json_response({"month": month, "title": pay.month_name(month), "now": {k: x[k] for k in ("due", "paid", "left", "status", "discount")},
                              "history": [h for h in hist if h.get("status") not in (None, "none")],
                              "payments": await asyncio.to_thread(pay.payments_of, uid, month)})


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
    r.add_get("/api/classes", api_classes_list)
    r.add_post("/api/classes", api_class_save)
    r.add_post("/api/classes/{id:\\d+}", api_class_save)
    r.add_post("/api/classes/{id:\\d+}/delete", api_class_delete)
    r.add_post("/api/students/{id:\\d+}/class", api_student_class)
    r.add_get("/api/teachers", api_teachers)
    r.add_post("/api/teachers", api_teacher_add)
    r.add_post("/api/teachers/{id:\\d+}/delete", api_teacher_remove)
    r.add_post("/api/announce", api_announce)
    r.add_post("/api/feedback", api_feedback_send)
    r.add_get("/api/feedback/mine", api_feedback_mine)
    r.add_get("/api/feedback/{id:\\d+}/file", api_feedback_file)
    r.add_get("/api/inbox", api_inbox)
    r.add_get("/api/inbox/{id:\\d+}", api_inbox_item)
    r.add_post("/api/inbox/{id:\\d+}/reply", api_inbox_reply)
    r.add_get("/api/taskfile/{id:\\d+}", api_task_file)
    r.add_post("/api/tasks/{id:\\d+}/files", api_task_files_add)
    r.add_post("/api/tasks/{id:\\d+}/files/{fid:\\d+}/delete", api_task_file_delete)
    r.add_get("/api/announcements", api_announcements)
    r.add_post("/api/journal", api_journal)
    r.add_get("/api/pay", api_pay)
    r.add_post("/api/pay/settings", api_pay_settings)
    r.add_post("/api/pay/excel", api_pay_excel)
    r.add_get("/api/pay/{id:\\d+}", api_pay_user)
    r.add_post("/api/pay/{id:\\d+}/add", api_pay_add)
    r.add_post("/api/pay/{id:\\d+}/fee", api_pay_fee)
    r.add_post("/api/pay/{id:\\d+}/remind", api_pay_remind)
    r.add_post("/api/payments/{id:\\d+}/delete", api_pay_delete)
    r.add_get("/api/mypay", api_mypay)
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
